"""Campaign ship styles, derived at draw time from the owning empire."""

from functools import lru_cache
import json

import pygame as pg

from .ui import ASSETS

ROOT = ASSETS / "ships" / "civilisations"


def style(game, owner):
    if owner == "player":
        return getattr(game, "race_id", None)
    empire = getattr(game, "opponents", {}).get(owner)
    return getattr(empire, "race_id", None)


@lru_cache(maxsize=1)
def _atlas():
    try:
        return json.loads((ROOT / "atlas.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=2)
def _sheet(filename):
    try:
        return pg.image.load(str(ROOT / filename))
    except (OSError, pg.error):
        return None


@lru_cache(maxsize=36)
def hull(race, kind):
    entry = _atlas().get(race)
    if not entry or kind not in entry["hulls"]:
        return None
    sheet = _sheet(entry["sheet"])
    region = pg.Rect(entry["hulls"][kind])
    if sheet is None or not sheet.get_rect().contains(region):
        return None
    return sheet.subsurface(region).copy()


@lru_cache(maxsize=128)
def sockets(race, kind, limits):
    """Fit sockets to opaque plating once per silhouette and hull profile."""
    image = hull(race, kind)
    w, h = image.get_size()
    mask = pg.mask.from_surface(image, 150)
    weapons, cores, bays = limits
    positions = {}

    def add(key, x, y, width, height, radius):
        cx, cy = round(w*x), round(h*y)
        rw, rh = max(6, round(w*width)), max(6, round(h*height))
        # Prefer solid plating and keep mirrored fittings on their own side.
        def score(point):
            i, j = point
            if key.startswith("weapon_") and abs(i/w-.5) < .157:
                return 100*w
            if not mask.get_at(point):
                return 50*w
            coverage = sum(mask.get_at((i+dx, j+dy))
                           for dx in (-rw//3, 0, rw//3)
                           for dy in (-rh//3, 0, rh//3))
            return (9-coverage)*w + abs(i-cx) + 2*abs(j-cy)
        span = round(w*radius)
        candidates = ((i,j) for i in range(max(rw,cx-span),min(w-rw,cx+span+1),3)
                      for j in range(max(rh//2+1, cy-12),min(h-rh//2-1,cy+13),3))
        i,j = min(candidates, key=score, default=(cx,cy))
        positions[key] = i/w, j/h, width, height

    rows = (weapons+1)//2
    for i in range(weapons):
        y = .37 + .31*(i//2)/max(1,rows-1)
        if bays:
            y = .30 if i < 2 else .75
        add(f"weapon_{i+1}", .255 if i%2 == 0 else .745, y, .108, .079, .19)
    for i in range(cores):
        add(f"core_{i+1}", .5, .5 + (i-(cores-1)/2)*.17, .125, .10, .035)
    for i in range(bays):
        add(f"hangar_{i+1}", (i+.5)/bays, .53, .13, .27, .14)
    add("armor", .5, .185, .105, .064, .045)
    add("engine", .5, .875, .14, .09, .09)
    return positions


def rectangles(race, kind, limits, body):
    result = {}
    for key, (x,y,w,h) in sockets(race, kind, limits).items():
        rect = pg.Rect(0, 0, max(1,round(w*body.w)), max(1,round(h*body.h)))
        rect.center = body.x+round(x*body.w), body.y+round(y*body.h)
        result[key] = rect
    return result
