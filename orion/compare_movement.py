"""Matched tactical-vs-tactical battles with movement modifiers off and on."""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from statistics import mean
from unittest.mock import patch

from . import combat
from .combat_sandbox import PRESETS
from .compare_fleet_ai import battle


def run(job):
    index, seed, enabled = job
    # Observe actual fire orders only. Forecast calls made by the AI are excluded.
    fire = combat.fire
    chances = []

    def observe(game, ship_id, target_id, owner="player"):
        state = game.combat
        ship, target = state.ship(ship_id), state.ship(target_id)
        for weapon, _ in ship.volley(target, state):
            chance = combat.accuracy_breakdown(game, ship, target, weapon)["chance"]
            chances.extend([chance] * combat.BEAMS[weapon].shots)
        return fire(game, ship_id, target_id, owner)

    with patch.object(combat, "fire", observe):
        row = battle((index, seed, "both"), movement_accuracy=enabled)
    if len(chances) != row["shots"]:
        raise RuntimeError("Shot count disagrees with combat engine")
    row.update(movement="on" if enabled else "off", chance_sum=sum(chances),
               losses=row["player_lost"] + row["rival_lost"])
    return row


def summarize(rows):
    for name in (*PRESETS, "Overall"):
        subset = [r for r in rows if name == "Overall" or r["scenario"] == name]
        for mode in ("off", "on"):
            games = [r for r in subset if r["movement"] == mode]
            chance = sum(r["chance_sum"] for r in games) / max(1, sum(r["shots"] for r in games))
            print(f"{name:22} {mode:3}   rounds {mean(r['rounds'] for r in games):5.2f}"
                  f"   shots {mean(r['shots'] for r in games):6.1f}   chance {chance:.2f}%"
                  f"   losses {mean(r['losses'] for r in games):.2f}"
                  f"   player wins {sum(r['winner']=='player' for r in games)}"
                  f"   limits {sum(not r['winner'] for r in games)}")
    print("Pairs with changed winners", sum(a["winner"] != b["winner"] for a, b in zip(rows[::2], rows[1::2])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--start", type=int, default=2408)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--csv", default="AOTS-movement-v09930.csv")
    args = parser.parse_args()
    if min(args.seeds, args.workers) < 1 or not 0 <= args.start <= 10**9 - args.seeds:
        parser.error("Choose positive counts and seeds from 0 to 999999999")
    jobs = [(i, seed, enabled) for seed in range(args.start, args.start + args.seeds)
            for i in reversed(range(len(PRESETS))) for enabled in (False, True)]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(run, jobs))
    with open(args.csv, "w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    summarize(rows)


if __name__ == "__main__":
    main()
