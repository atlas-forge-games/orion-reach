"""Ground-level gravel streets, loading aprons and roadside equipment."""

from functools import lru_cache
from math import hypot, sin
from random import Random

import pygame as pg

from . import colony_layout, colony_roads
from .building_art import building_sprite
from .buildings import facility_family


# Gravel bed and exposed soil, in the light of each planet's surface painting.
MATERIALS = {
    "Terran": ((151, 139, 116), (115, 96, 65)),
    "Gaia": ((146, 136, 110), (111, 100, 66)),
    "Desert": ((179, 147, 112), (143, 102, 66)),
    "Ice": ((150, 169, 180), (112, 137, 153)),
    "Barren": ((139, 133, 123), (104, 96, 85)),
    "Ocean": ((166, 152, 123), (133, 118, 87)),
    "Volcanic": ((122, 114, 110), (80, 68, 61)),
    "Toxic": ((149, 139, 102), (111, 99, 61)),
}
SCALE = 2  # Subpixel texture and soft shoulders, rasterized only on a cache miss.


def shade(rgb, delta, alpha=255):
    return (*(max(0, min(255, v+delta)) for v in rgb), alpha)


def profile(points, width):
    """Project the width of a road onto the ground plane, narrower in the distance."""
    section = []
    for i, (x, y) in enumerate(points):
        ax, ay = points[max(0, i-1)]
        bx, by = points[min(len(points)-1, i+1)]
        dx, dy = bx-ax, (by-ay)/.52
        length = hypot(dx, dy) or 1
        half = width*(5.8+.014*(y-160))*(1+.045*sin(x*.13+y*.22))
        section.append((x, y, -dy*half/length, .52*dx*half/length))
    return section


def ribbon(image, bounds, section, color, left, right):
    if len(section) < 2:
        return
    points = [(round((x+nx*left-bounds.x)*SCALE), round((y+ny*left-bounds.y)*SCALE))
              for x, y, nx, ny in section]
    points.extend((round((x+nx*right-bounds.x)*SCALE), round((y+ny*right-bounds.y)*SCALE))
                  for x, y, nx, ny in reversed(section))
    pg.draw.polygon(image, color, points)


def cabinet(image, pos, size):
    """Small shaded metal service box or freight crate on its concrete pad."""
    x, y = pos
    w, h = round(size*SCALE), max(3, round(size*SCALE*.62))
    p = [(x-w,y-h), (x,y-h*1.5), (x+w,y-h), (x,y-h*.47)]
    pg.draw.ellipse(image, (63, 54, 41, 135), (x-w, y-h//2, 3*w, h))
    pg.draw.polygon(image, (117, 112, 87), (p[0], p[3], (x,y), (x-w,y-h*.53)))
    pg.draw.polygon(image, (75, 76, 65), (p[3], p[2], (x+w,y-h*.53), (x,y)))
    pg.draw.polygon(image, (168, 161, 133), p)
    pg.draw.line(image, (190, 181, 145), p[0], p[1], SCALE)


@lru_cache(maxsize=8)
def street_layer(biome, seed, buildings, entrances, pixel_size):
    streets = colony_roads.plan(biome, buildings)
    gates = [colony_roads.gate(building) for building in buildings]
    points = [p for street in streets for p in street] + list(entrances)
    left = max(0, min(x for x, _ in points)-40)
    top = max(0, min(y for _, y in points)-28)
    bounds = pg.Rect(left, top, max(x for x, _ in points)-left+41, max(y for _, y in points)-top+30)
    bounds = bounds.clip(pg.Rect(0, 0, colony_layout.WIDTH, colony_layout.HEIGHT))
    image = pg.Surface((bounds.w*SCALE, bounds.h*SCALE), pg.SRCALPHA)
    bed, soil = MATERIALS.get(biome, MATERIALS["Terran"])

    def pos(x, y):
        return round((x-bounds.x)*SCALE), round((y-bounds.y)*SCALE)

    trunk = buildings[0][0] == "headquarters"
    paths = [(street, 1.0 if trunk and i == 0 else .78) for i, street in enumerate(streets)]
    for (identifier, _), entrance, gate in zip(buildings, entrances, gates):
        # A tapered apron reaches the actual sprite entrance even in a reflowed view.
        width = 1.22 if identifier == "shipyard" else .85
        paths.append((colony_roads.curve([entrance, gate]), width))

    # A maintenance turnout belongs to the original road and has a visible access lane.
    turnout = None
    if trunk and len(streets[0]) > 12:
        junction = streets[0][len(streets[0])//3]
        candidate = junction[0]+6, junction[1]+14
        clear = all(abs(candidate[0]-x) > w*.5+8 or not bottom-h*.35 < candidate[1] < bottom+10
                    for _, (x, bottom, w, h) in buildings)
        if clear and candidate[1] < colony_layout.HEIGHT-7:
            turnout = candidate
            paths.append((colony_roads.curve([junction, turnout]), .54))

    aprons = []
    for (identifier, _), (x, y), (gx, gy) in zip(buildings, entrances, gates):
        if facility_family(identifier) != "factory" and identifier != "shipyard":
            continue
        section = profile(((gx, gy), ((gx+x)/2, (gy+y)/2), (x, y)), 1.0)
        apron = [(px, py, nx*w, ny*w) for (px, py, nx, ny), w in zip(section, (.55, 1.16, 1.65))]
        ribbon(image, bounds, apron, shade(bed, -19, 215), -1.05, 1.05)
        ribbon(image, bounds, apron, shade(bed, 2, 231), -1, 1)
        aprons.append((identifier, apron[1], gx, gy))
    sections = [profile(path, width) for path, width in paths]
    # Paint the whole network one material at a time so branches meet flush.
    for color, half in ((shade(soil, -7, 70), 1.35), (shade(soil, 3, 155), 1.16),
                        (shade(bed, -12, 213), .99)):
        for section in sections:
            ribbon(image, bounds, section, color, -half, half)
    for section in sections:
        ribbon(image, bounds, section, shade(bed, 14, 224), -.70, -.33)
        ribbon(image, bounds, section, shade(bed, 12, 219), .33, .70)
    for section in sections:
        if len(section) < 2:
            continue
        rng = Random(f"{seed}/{section[0][:2]}")
        for (x, y, nx, ny), (xx, yy, _, _) in zip(section, section[1:]):
            for _ in range(round(hypot(xx-x, yy-y)*2.1)):
                along, across = rng.random(), rng.uniform(-1.22, 1.22)
                px, py = pos(x+(xx-x)*along+across*nx, y+(yy-y)*along+across*ny)
                color = shade(bed if abs(across) < .96 else soil, rng.randrange(-35, 29), 211)
                pg.draw.line(image, color, (px, py), (px+rng.randrange(1, 4), py), 1)

    for identifier, (px, py, nx, ny), gx, gy in aprons:
        for side in (-1, 1):
            pole = pos(px+side*nx, py+side*ny)
            cap = pole[0], pole[1]-3*SCALE
            pg.draw.line(image, (81, 77, 65), pole, cap, 2*SCALE)
            pg.draw.line(image, (220, 181, 99), cap, (cap[0], cap[1]+SCALE), SCALE)
        if identifier != "shipyard":
            cabinet(image, pos(gx+13, gy-3), 3.8)
            cabinet(image, pos(gx+19, gy-1), 3)
    if turnout:
        px, py = pos(*turnout)
        pg.draw.ellipse(image, shade(bed, -8, 236), (px-11*SCALE, py-5*SCALE, 22*SCALE, 10*SCALE))
        cabinet(image, (px, py+SCALE), 6.4)

    sx, sy = pixel_size[0]/colony_layout.WIDTH, pixel_size[1]/colony_layout.HEIGHT
    offset = round(bounds.x*sx), round(bounds.y*sy)
    size = max(1, round(bounds.right*sx)-offset[0]), max(1, round(bounds.bottom*sy)-offset[1])
    return pg.transform.smoothscale(image, size), offset


def draw_roads(surface, rect, biome, seed, buildings):
    """Draw the streets and return their sprite-aligned entrances for local traffic."""
    if len(buildings) < 2:
        return ()
    native = surface.rect(rect) if hasattr(surface, "rect") else pg.Rect(rect)
    entrances = []
    for identifier, site in buildings:
        box = pg.Rect(colony_layout.sprite_box(rect, site))
        sprite = building_sprite(identifier, box.size).get_rect(midbottom=box.midbottom)
        slot = surface.rect(sprite) if hasattr(surface, "rect") else sprite
        if getattr(surface, "layout", None):
            slot = sprite.fit(slot)
        u, v, _, _ = colony_roads.door(identifier)
        entrances.append((round((slot.x+u*slot.w-native.x)*colony_layout.WIDTH/native.w),
                          round((slot.y+v*slot.h-native.y)*colony_layout.HEIGHT/native.h)))
    image, (x, y) = street_layer(biome, seed, buildings, tuple(entrances), native.size)
    # The streets occupy the same plane as the hit regions. Aspect-fitting a
    # transparent overlay like a sprite would move their junctions on resize.
    pg.Surface.blit(surface, image, (native.x+x, native.y+y))
    return tuple(entrances)
