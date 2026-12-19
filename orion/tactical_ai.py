"""Deterministic one-order planner. No stored plans or access to future rolls."""
import math
from . import combat_geometry as geo, flagships, fleet_support
from .weapons import BEAMS


def role_for(state, ship):
    if ship.drone_bays:
        return "carrier"
    if fleet_support.anchor_for(state, ship):
        return "escort"
    if not ship.damage:
        return "civilian"
    if all(
            BEAMS[w].projectile for w, _, _ in ship.weapons):
        return "artillery"
    if ship.kind in ("frigate", "combat_drone", "scout"):
        return "skirmisher"
    return "flagship" if flagships.is_flagship(state, ship) else "brawler"


def incoming(state, target):
    from .combat import hit_damage
    return sum(hit_damage(state, target, p.weapon, p.strength)[0] * p.chance / 100
               for p in state.projectiles if p.target_id == target.id)


def choose_target(game, ship, targets):
    from .combat import expected_volley
    state = game.combat

    def priority(enemy):
        damage = expected_volley(game, ship, enemy)
        pending = incoming(state, enemy)
        left = max(1, enemy.hull - pending)
        # Expected volley counts shield removal at 65% of its face value.
        direct = any(not BEAMS[w].projectile for w, _ in ship.volley(enemy, state))
        durability = left + (.65 * enemy.shields if direct else 0)
        lethal = min(1, damage / durability)
        value = (1 + .35 * bool(enemy.drone_bays) + .25 * bool(fleet_support.auras(enemy))
                 + .15 * flagships.is_flagship(state, enemy)
                 + .25 * (1 - enemy.hull / enemy.max_hull))
        threat = enemy.damage + 12 * enemy.drone_bays
        score = value * (min(damage, durability) + lethal * (.65 * threat + .2 * ship.ready_damage))
        if pending >= enemy.hull:
            score *= .08
        if not threat and not fleet_support.auras(enemy):
            score *= .15
        return score, -enemy.id

    return max(targets, key=priority)


def plan(game, ship, targets):
    """Return a destination or a target. Re-evaluate after each actual order."""
    from .combat import reachable
    state = game.combat
    current = choose_target(game, ship, targets) if targets else None
    paths = reachable(state, ship)
    if not paths:
        return None, current

    role = role_for(state, ship)
    allies = [a for a in state.fleet(ship.owner) if a.id != ship.id and a.damage]
    leader = flagships.select(state, ship.owner)
    anchor = fleet_support.anchor_for(state, ship)
    radius = min((r for key, _, r in fleet_support.auras(ship)
                  if anchor and fleet_support.eligible(anchor, key)), default=0)
    hp = ship.hull / ship.max_hull
    caution = 1 if hp >= .7 else 1.5 if hp >= .4 else 2.5 if hp >= .2 else 4
    escape = role == "civilian" or (hp < .2 and allies and not anchor)
    can_fire = state.can_fire(ship)
    guns = ship.ready_weapons if can_fire else ship.weapons
    power = max(1, sum(d for _, d, _ in guns))
    reach = max((r for _, _, r in guns), default=0)
    fraction = {"carrier": .95, "artillery": .97, "skirmisher": .8,
                "escort": .85, "flagship": .72}.get(role, .55)
    desired = reach * min(1, fraction + .12 * (caution - 1))
    enemies = state.fleet(state.enemy(ship.owner))
    threats = [e for e in enemies if e.damage or e.drone_bays] or enemies
    profile = [(e, e.weapons, e.movement) for e in threats]
    focus = min(threats, key=lambda e: (geo.distance(ship, e) + 2 * e.hull / e.max_hull
                                      - bool(e.drone_bays or fleet_support.auras(e)), e.id))
    wing = 1 if ship.id % 2 else -1
    durability = max(1, ship.hull + ship.shields)
    center = geo.center

    def evaluate(cell):
        point = center(ship, cell)
        exposure = best = 0
        distance = geo.distance(ship, focus, cell)
        for enemy, weapons, speed in profile:
            gap = geo.distance(ship, enemy, cell)
            clear = None
            if gap <= reach:
                clear = geo.clear_line(state, ship, enemy, cell)
                strength = sum(d for w, d, r in guns if gap <= r and (clear or BEAMS[w].projectile))
                best = max(best, strength / power * (1 - .025 * max(0, gap - 2)))
            for w, d, r in weapons:
                if gap <= r + speed:
                    if clear is None and gap <= r and not BEAMS[w].projectile:
                        clear = geo.clear_line(state, ship, enemy, cell)
                    risk = 1 if gap <= r and (clear or BEAMS[w].projectile) else .3
                    exposure += risk * d / durability
        formation = 0
        if anchor and radius:
            formation -= 12 * max(0, math.dist(point, center(anchor)) - radius)
        elif leader and leader != ship and ship.kind != "combat_drone":
            formation += (.6 if hp < .4 else .24) * (math.dist(point, center(leader)) <= flagships.radius(leader))
        elif leader == ship:
            formation += .08 * min(4, sum(math.dist(point, center(a)) <= flagships.radius(ship) for a in allies))
        if role == "skirmisher" and allies:
            formation += .09 * min(3, max(-3, wing * (point[1] - center(focus)[1])))
        steps = len(paths[cell])-1 if cell in paths else 0
        risk = caution * min(2, exposure)
        if escape:
            score = min(geo.distance(ship, e, cell) for e in threats) - risk + formation
        else:
            # Close decisively before contact. On reload, screen behind friendly hulls.
            score = (formation - .37 * abs(distance - desired)
                     + (5 if can_fire else .35) * best - (.7 if can_fire else 1.4) * risk)
        return score - .05 * steps, best

    here, now = evaluate(ship.position)
    score, strength, dest = max((*evaluate(cell), cell) for cell in paths)
    if current:
        # Keep a shot in hand unless moving opens a substantially better volley.
        if score <= here or strength <= now + .16 or escape:
            return None, current
    if score > here + .04:
        return dest, None
    # Do not let two cautious fleets wait just outside each other's range.
    if can_fire and not current and not escape and not anchor:
        close = min(paths, key=lambda cell: (geo.distance(ship, focus, cell), len(paths[cell]), cell))
        if geo.distance(ship, focus, close) < geo.distance(ship, focus):
            return close, None
    return None, current
