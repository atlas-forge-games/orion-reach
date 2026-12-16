"""Distant settlement art. All positions are derived, never written to saves."""

from functools import lru_cache
from math import sin
from random import Random

import numpy as np
import pygame as pg

# (first billion, horizontal position, foot, width, sprite). The original
# neighbourhood remains in front of this belt, with its own paths and cars.
SITES = (
    (1, .47, .390, 68, 0), (2, .54, .382, 106, 1),
    (3, .15, .404, 120, 1), (3, .82, .396, 95, 0),
    (4, .41, .368, 110, 1), (5, .76, .382, 116, 1),
    (6, .18, .371, 155, 4), (6, .34, .391, 92, 0),
    (7, .84, .367, 135, 3), (7, .63, .385, 110, 1),
    (8, .51, .355, 178, 4), (8, .085, .387, 110, 4),
    (9, .92, .397, 131, 1), (9, .70, .386, 112, 4),
    (10, .78, .349, 201, 5), (10, .24, .385, 139, 4),
    (11, .38, .349, 169, 3), (12, .29, .385, 132, 1),
    (13, .57, .367, 139, 4), (14, .12, .35, 183, 5),
    (15, .68, .354, 136, 3), (16, .95, .38, 118, 4),
)


def districts(seed, population, factories):
    rng = Random("districts:" + seed)
    mirror = rng.choice((True, False))
    result = []
    for threshold, x, y, width, art in SITES:
        if population < threshold:
            break
        x = (1-x if mirror else x) + rng.uniform(-.014, .014)
        result.append((x, y+rng.uniform(-.005, .005), width, art))
    if population >= 2 and factories:
        result.append((.67 if mirror else .33, .408, 113, 2))
        if factories > 1 and population >= 5:
            result.append((.11 if mirror else .89, .409, 126, 2))
    return sorted(result, key=lambda site: site[1])


@lru_cache(maxsize=1)
def _tiles():
    from .ui import ASSETS
    try:
        sheet = pg.image.load(str(ASSETS / "colony" / "districts-v1.png"))
    except (OSError, pg.error):
        return ()
    result = []
    for row in range(2):
        for col in range(3):
            tile = sheet.subsurface((col*512, row*512, 512, 512))
            result.append(tile.subsurface(tile.get_bounding_rect(min_alpha=20)))
    return tuple(result)


@lru_cache(maxsize=5)
def _skyline(size, seed, population, factories):
    w, h = size
    city = pg.Surface((w, max(1, round(h*.44))), pg.SRCALPHA)
    for x, y, width, art in districts(seed, population, factories):
        tile = _tiles()[art]
        # Keep the towers below the sky margin even in ultrawide layouts.
        scale = min(width*w/1392/tile.get_width(), (y-.045)*h/tile.get_height())
        sprite = pg.transform.smoothscale(tile, (max(1, round(tile.get_width()*scale)),
                                                 max(1, round(tile.get_height()*scale))))
        box = sprite.get_rect(midbottom=(round(x*w), round(y*h)))
        shadow = pg.Rect(0, 0, box.w, max(2, round(.018*h)))
        shadow.center = box.midbottom
        pg.draw.ellipse(city, (34, 28, 29, 86), shadow)
        sprite.set_alpha(180 if y < .38 else 220)
        city.blit(sprite, box)
    # Highlight warm window pixels when the local weather switches on lamps.
    lights = pg.Surface(city.get_size())
    rgb = pg.surfarray.array3d(city).astype(np.int16)
    bright = np.clip((rgb[:,:,0]-rgb[:,:,2]-24)*2, 0, 170)
    bright[pg.surfarray.array_alpha(city) < 120] = 0
    pg.surfarray.blit_array(lights, np.stack((bright, bright*2//3, bright//4), axis=2).astype('uint8'))
    return city, lights


def draw(surface, area, seed, population, factories, seconds, lamps):
    if population < 1 or not _tiles():
        return
    city, lights = _skyline(area.size, seed, min(16, int(population)), min(2, factories))
    pg.Surface.blit(surface, city, area.topleft)
    if lamps is not None:
        lamps.lights.append((lights, city.get_rect(topleft=area.topleft)))
    if not seconds or population < 3:
        return
    # High-altitude commuter craft, independent of the street simulation.
    for i, duration in enumerate((33, 47, 39, 55)[:min(4, int(population)//3)]):
        t = (seconds/duration + .21 + i*.27) % 1
        direction = 1 if i%2 == 0 else -1
        x = area.x + round((t if direction == 1 else 1-t)*area.w)
        y = area.y + round((.13+.045*i+.02*sin(6*t+i))*area.h)
        dx = direction*max(2, round(area.w/355))
        pg.draw.line(surface, (141, 196, 221), (x-2*dx,y), (x,y))
        pg.draw.polygon(surface, (49, 59, 75), [(x-dx,y-2),(x+dx,y),(x-dx,y+1)])
        pg.draw.line(surface, (255, 223, 170), (x-dx,y-2), (x,y-1))
