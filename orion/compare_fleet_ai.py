"""Run paired Combat Simulator battles without opening a window."""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

from . import combat
from .combat_sandbox import PRESETS, ROUND_LIMIT, SIDES, battle_report, build_game, preset


def battle(job, *, movement_accuracy=True):
    index, seed, tactical = job
    scenario = preset(index)
    scenario.seed = seed
    game = build_game(scenario)
    game.movement_accuracy = movement_accuracy
    game.combat_policies = {side: "tactical" if tactical in (side, "both") else "legacy"
                            for side in SIDES}
    state = game.combat
    moves = dict.fromkeys(SIDES, 0)
    opportunities = dict.fromkeys(SIDES, 0)
    counted = set()
    while state.status == "active" and state.round <= ROUND_LIMIT:
        side = state.active_owner
        key = state.round, side
        if key not in counted and state.shots_fired:
            counted.add(key)
            opportunities[side] += sum(state.can_move(s) and s.kind != "combat_drone"
                                       for s in state.fleet(side))
        event = combat.ai_action(game, side)
        if event["kind"] == "move" and state.shots_fired:
            moves[side] += state.ship(event["ship_id"]).kind != "combat_drone"
    report = battle_report(game)
    winner = ""
    if state.status != "active":
        side, result = state.status.rsplit("_", 1)
        winner = side if result == "victory" else state.enemy(side)
    row = dict(scenario=scenario.name, seed=seed, first=scenario.first,
               tactical=tactical, winner=winner, status=state.status if winner else "limit",
               rounds=min(ROUND_LIMIT, state.round), shots=state.shots_fired)
    for side in SIDES:
        units = report[side]
        row[side+"_lost"] = units["started"] - units["survived"]
        row[side+"_moves"] = moves[side]
        row[side+"_opportunities"] = opportunities[side]
    return row


def summarize(rows):
    for name in (*PRESETS, "Overall"):
        group = [r for r in rows if name == "Overall" or r["scenario"] == name]
        paired = [r for r in group if r["tactical"] in SIDES]
        wins = sum(r["winner"] == r["tactical"] for r in paired)
        draws = sum(not r["winner"] for r in paired)
        print(f"{name:22} tactical W/L/limit {wins}/{len(paired)-wins-draws}/{draws}"
              f"   mean rounds {mean(r['rounds'] for r in paired):.1f}")
    groups = {"Tactical": [], "Legacy": [], "Legacy mirror": [], "Tactical mirror": []}
    for row in rows:
        mode = row["tactical"]
        for side in SIDES:
            if mode in SIDES:
                label = "Tactical" if side == mode else "Legacy"
            else:
                label = "Tactical mirror" if mode == "both" else "Legacy mirror"
            groups[label].append((row, side))
    for label, entries in groups.items():
        if not entries:
            continue
        moves = sum(r[s+"_moves"] for r, s in entries)
        chances = sum(r[s+"_opportunities"] for r, s in entries)
        print(f"{label:18} moves {moves}/{chances} ({moves/max(1,chances):.1%})   losses per fleet "
              f"{mean(r[s+'_lost'] for r, s in entries):.2f}   rounds "
              f"{mean(r['rounds'] for r, s in entries):.1f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", default=10, type=int)
    parser.add_argument("--start", default=2408, type=int)
    parser.add_argument("--workers", default=1, type=int)
    parser.add_argument("--mirrors", action="store_true", help="Also run legacy/legacy and tactical/tactical")
    parser.add_argument("--csv", default="fleet-ai.csv")
    args = parser.parse_args()
    if min(args.seeds, args.workers) < 1 or not 0 <= args.start <= 10**9-args.seeds:
        parser.error("Choose positive counts and seeds from 0 to 999999999")
    modes = (*SIDES, "none", "both") if args.mirrors else SIDES
    jobs = [(i, seed, mode) for seed in range(args.start, args.start+args.seeds)
            for i in reversed(range(len(PRESETS))) for mode in modes]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(battle, jobs))
    with open(args.csv, "w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    summarize(rows)


if __name__ == "__main__":
    main()
