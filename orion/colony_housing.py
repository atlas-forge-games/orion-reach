"""Residential sites and footpaths on the colony's existing surface coordinate grid."""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, dist, sin, tau
from zlib import crc32

import pygame as pg

from . import colony_layout, colony_roads


# Two courtyards, one below the civic centre and one beside the western lane.
# Each entry gives the base centre, width and ordinary apartment illustration.
LOTS = ((613, 285, 67, 1), (707, 289, 58, 2), (299, 234, 59, 1),
        (365, 252, 51, 2), (310, 286, 54, 1), (659, 242, 54, 2))
LOCAL_OFFSETS = sorted(((dx, dy) for dx in range(-120, 121, 12) for dy in range(-72, 73, 9)),
                       key=lambda p: p[0]**2+(1.6*p[1])**2)


@dataclass(frozen=True)
class Residence:
    lot: int
    x: int
    bottom: int
    width: int
    art: int
    mirrored: bool

    @property
    def porch(self):
        return self.x+round(self.width*(.08 if self.mirrored else -.08)), self.bottom+4


@dataclass(frozen=True)
class Neighborhood:
    homes: tuple
    paths: tuple
    # Each footpath can join another path on its way to a public street.
    street_stops: tuple
    courts: tuple = ()


def _house_lots(seed, buildings, streets, biome):
    yard = next(site for name, site in buildings if name == "shipyard")
    capital = any(name == "headquarters" for name, _ in buildings)
    home_yard = colony_layout.preferred("shipyard")
    dx, dy = yard[0]-home_yard[0], yard[1]-home_yard[1]
    if not capital:
        # The first frontier homes cluster by the landing yard.
        dx += 265
        dy += 14
    variation = crc32(seed.encode())
    dx += variation % 13 - 6
    dy += (variation >> 8) % 7 - 3

    blocked = [pg.Rect(round(x-w*.43), round(y-h*.52), round(w*.86), round(h*.52)+5)
               for _, (x, y, w, h) in buildings]
    blocked.extend(pg.Rect(x-5, y-3, 11, 7) for street in streets for x, y in street)
    bounds = pg.Rect(5, colony_roads.TOP+7, colony_layout.WIDTH-10,
                     colony_layout.HEIGHT-colony_roads.TOP-15)
    terrain = colony_roads.terrain_costs(biome)
    taken = []
    chosen = {}

    def place(i, x, y, width):
        pad = pg.Rect(round(x-width*.34)-1, y-round(width*.20), round(width*.68)+2, round(width*.20)+5)
        lot = pg.Rect(x-width//2-2, y-round(width*.68), width+4, round(width*.68)+5)
        if (not bounds.contains(pad) or lot.left < 2 or lot.right >= colony_layout.WIDTH-2
                or pad.collidelist(blocked) >= 0 or lot.collidelist(taken) >= 0
                or terrain[colony_roads.cell((x, y))] > 18):
            return False
        chosen[i] = (x, y, width)
        taken.append(lot)
        return True

    # Reserve unobstructed original lots before moving an affected neighbour.
    # The six physical sites are independent of population and sprite tier.
    for i, (x, y, width, _) in enumerate(LOTS):
        place(i, x+dx, y+dy, width)
    for i, (x, y, width, _) in enumerate(LOTS):
        if i in chosen:
            continue
        for ox, oy in LOCAL_OFFSETS:
            if place(i, x+dx+ox, y+dy+oy, width):
                break
        if i not in chosen:
            # A crowded or manually relocated colony can use compact infill elsewhere.
            grid = ((px, py) for py in range(175, 389, 18)
                    for px in range(32, colony_layout.WIDTH-31, 24))
            for px, py in sorted(grid, key=lambda p: dist(p, (x+dx, y+dy))):
                if place(i, px, py, round(width*.76)):
                    break
    return tuple((i, *chosen[i]) for i in sorted(chosen))


@lru_cache(maxsize=96)
def neighborhood(biome, seed, completed, reserved, population):
    if not population or not completed:
        return Neighborhood((), (), ())
    streets = colony_roads.plan(biome, completed)
    buildings = completed+reserved
    lots = _house_lots(seed, buildings, streets, biome)
    count = min(len(LOTS), max(1, population//2))
    upgraded = max(0, (population-12)//2)
    homes = []
    for i, x, y, width in lots[:count]:
        art = LOTS[i][3]
        if population < 3:
            art = 0
        elif i < upgraded:
            art = 3
        homes.append(Residence(i, x, y, width, art, i in (1, 3, 4)))
    # Walkways use the same terrain/foundation costs as the streets. A lone
    # frontier prefab has a footpath to the yard before its first road opens.
    yard = next(b for b in completed if b[0] == "shipyard")
    road_points = [p for street in streets for p in street] or [colony_roads.gate(yard)]
    targets = {colony_roads.cell(p): p for p in road_points}
    street_exit = {p: p for p in targets.values()}
    pads = tuple(("housing", (h.x, h.bottom, h.width, round(h.width*.63))) for h in homes)
    costs = colony_roads.street_costs(biome, buildings+pads)
    paths, stops = [], []
    courts, court_targets = [], {}
    central = [h for h in homes if h.lot in (0, 1)]
    if len(central) == 2 and dist(central[0].porch, central[1].porch) < 112:
        x = (central[0].x+central[1].x)//2
        y = (central[0].bottom+central[1].bottom)//2+2
        ring = tuple((x+round(10*cos(i*tau/24)), y+round(5*sin(i*tau/24))) for i in range(25))
        if (all(costs[colony_roads.cell(p)] < 8 for p in ring)
                and all(abs(x-px) > 16 or abs(y-py) > 9 for px, py in road_points)):
            lane = colony_roads.curve(colony_roads.connect((x, y+5), targets, costs))
            courts.append((x, y))
            paths.extend((ring, lane))
            for p in ring:
                court_targets[colony_roads.cell(p)] = p
                street_exit[p] = lane[-1]
    for home in homes:
        nearby = court_targets if home.lot in (0, 1) and court_targets else targets
        path = colony_roads.curve(colony_roads.connect(home.porch, nearby, costs))
        stop = street_exit[path[-1]]
        paths.append(path)
        stops.append(stop)
        for p in path[3:-1]:
            cell = colony_roads.cell(p)
            if cell not in targets:
                targets[cell] = p
                street_exit[p] = stop
    return Neighborhood(tuple(homes), tuple(paths), tuple(stops), tuple(courts))
