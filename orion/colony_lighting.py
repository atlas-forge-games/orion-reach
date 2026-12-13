"""Small additive light maps aligned with the actual buildings, roads and vehicles."""

from functools import lru_cache
from math import cos, dist, sin, tau

import numpy as np
import pygame as pg

from . import colony_layout, colony_roads
from .buildings import facility_family

AMBER = (253, 164, 71)
BLUE = (83, 200, 252)
WHITE = (186, 218, 249)
# Endpoints on each cropped sprite, count, window height and light colour.
# Coordinates are percentages, so later upgrades and resolution changes keep
# the same relationship between a facade and its light sources.
WINDOWS = {
    "headquarters": ((18, 60, 29, 63, 5, 9, AMBER), (65, 72, 76, 75, 5, 10, AMBER),
                     (43, 21, 54, 18, 4, 33, BLUE), (40, 65, 45, 62, 3, 15, AMBER)),
    "research_lab": ((6, 74, 25, 77, 7, 5, WHITE), (68, 75, 82, 81, 5, 6, WHITE),
                     (34, 30, 66, 30, 6, 9, BLUE), (48, 65, 54, 64, 3, 13, BLUE)),
    "factory": ((11, 58, 18, 61, 4, 9, AMBER), (34, 74, 42, 78, 4, 8, AMBER),
                (57, 78, 75, 67, 6, 4, AMBER)),
    "shipyard": ((32, 38, 59, 49, 8, 3, AMBER), (81, 23, 91, 24, 6, 3, BLUE),
                 (16, 75, 33, 67, 6, 2, WHITE), (30, 84, 55, 74, 7, 2, WHITE)),
    "hydroponic_farm": tuple((x, y, x+29, y-27, 9, 3, (93, 220, 165))
                             for x, y in ((9, 48), (22, 61), (38, 73))),
    "space_hub": ((35, 29, 47, 33, 3, 22, BLUE), (7, 57, 22, 61, 4, 4, WHITE)),
    "fusion_plant": ((31, 33, 71, 34, 10, 4, BLUE),),
    "home": ((34, 49, 82, 27, 8, 8, AMBER), (34, 73, 52, 65, 4, 9, AMBER),
             (8, 40, 21, 45, 3, 7, AMBER), (8, 64, 20, 70, 3, 9, AMBER)),
}


def _add(target, source, pos):
    pg.Surface.blit(target, source, pos, special_flags=pg.BLEND_RGB_ADD)


def _glow(lamps, radius):
    image = lamps.copy()
    for r in (radius, max(1, radius//4)):
        diffuse = pg.transform.box_blur(lamps, r)
        _add(image, diffuse, (0, 0))
    return image


@lru_cache(maxsize=128)
def _facade(sprite, size, kind, mirror):
    scaled = pg.transform.smoothscale(sprite, size)
    colors = pg.surfarray.array3d(scaled).astype(np.int16)
    r, g, b = colors.transpose(2, 0, 1)
    # Use existing coloured glass, furnaces and entrance markings on all
    # structures, including ones with no hand-placed windows.
    warm = np.clip((r-b-29)*1.6, 0, 113)*(g > 71)
    cool = np.clip((b-r-24)*1.85, 0, 109)*(g > 61)
    if kind == "solar_array":
        cool *= .23
    glow = warm[..., None]*np.array(AMBER)/255+cool[..., None]*np.array(BLUE)/255
    image = pg.surfarray.make_surface(glow.astype("B"))
    w, h = size
    for x, y, end_x, end_y, count, height, color in WINDOWS.get(facility_family(kind), ()):
        for i in range(count):
            u = i/(count-1)
            px = round(w*((x+(end_x-x)*u)/100))
            py = round(h*((y+(end_y-y)*u)/100))
            if mirror:
                px = w-1-px
            pg.draw.line(image, color, (px, py), (px, py+max(1, int(height*h/100))), max(1, w//80))
    # Never illuminate transparent corners or the cast shadow of a building.
    pg.surfarray.pixels3d(image)[pg.surfarray.array_alpha(scaled) < 121] = 0
    # Add a little light reflected onto neighbouring parts of the facade.
    bloom = _glow(image, max(2, w//22))
    reflected = pg.transform.box_blur(bloom, max(3, w//11))
    _add(bloom, _dim(reflected, .56), (0, 0))
    return bloom


@lru_cache(maxsize=24)
def _bulb(radius, color):
    y, x = np.mgrid[-radius:radius+1, -radius:radius+1].astype("f")/radius
    d = x*x+y*y
    f = .82*np.exp(-d*72)+.32*np.exp(-d*10)+.18*np.exp(-d*3)
    f += .19*np.exp(-((y-.32)**2*36+x*x*2))
    image = pg.Surface((radius*2+1,)*2)
    pg.surfarray.pixels3d(image)[:] = np.minimum(f.T[..., None]*color, 255)
    return image


def _lamp(layer, x, y, radius, color):
    _add(layer, _bulb(radius, color), (round(x)-radius, round(y)-radius))


@lru_cache(maxsize=4)
def _streets(size, biome, buildings, paths):
    # Rasterize once per settlement layout. The same paths feed vehicle routes.
    w, h = size
    sx, sy = w/colony_layout.WIDTH, h/colony_layout.HEIGHT
    radius = max(3, round(min(sx, sy)*8))
    layer = pg.Surface(size)
    for route in colony_roads.plan(biome, buildings)+paths:
        step = 9.
        for start, end in zip(route, route[1:]):
            length = dist(start, end)
            while step < length:
                x = start[0]+(end[0]-start[0])*step/length
                y = start[1]+(end[1]-start[1])*step/length
                _lamp(layer, x*sx, y*sy-2*sy, radius, AMBER)
                step += 24
            step -= length
    return layer


@lru_cache(maxsize=192)
def _headlights(kind, heading, size):
    angle = heading*tau/96
    dx, dy = cos(angle), sin(angle)
    layer = pg.Surface((2*size, 2*size))
    length = size*(.31 if kind == "freight" else .23)*(1-.24*abs(dy))
    for sign, color in ((1, WHITE), (-1, (238, 58, 17))):
        for side in (-1, 1):
            x = size+sign*dx*length+side*dy*.042*size
            y = size+sign*dy*length-side*dx*.042*size+.045*size
            _lamp(layer, x, y, max(2, size//10), color)
    for k in range(5):
        distance = length+size*(.09+.06*k)
        _lamp(layer, size+dx*distance, size+dy*distance+.07*size,
              max(3, size//7), (15, 20, 23))
    return layer


def _dim(image, gain):
    if gain >= 1:
        return image
    copy = image.copy()
    copy.fill((round(255*gain),)*3, special_flags=pg.BLEND_RGB_MULT)
    return copy


class Lamps:
    """Collect pixel positions during the normal painter pass, before UI labels."""
    def __init__(self, native, night):
        self.native = native
        self.night = night
        self.streets = None
        self.lights = []
        self.vehicles = []

    def roads(self, biome, buildings, paths):
        self.streets = _streets(self.native.size, biome, buildings, paths)

    def home(self, image, placed, foot, mirror):
        # Exclude transparent padding around the apartment.
        box = placed.inflate(-2*foot, 0)
        box.height -= foot
        self.lights.append((_home(image, foot, mirror), box))

    def vehicle(self, kind, heading, size, center):
        self.vehicles.append((_headlights(kind, heading, size), (center[0]-size, center[1]-size)))

    def building(self, surface, kind, sprite, placed):
        box = surface.rect(placed) if hasattr(surface, "rect") else placed
        if getattr(surface, "layout", None):
            box = placed.fit(box)
        if box.w and box.h:
            self.lights.append((_facade(sprite, box.size, kind, False), box))

    def draw(self, surface):
        if self.streets:
            _add(surface, _dim(self.streets, self.night), self.native)
        for image, box in self.lights:
            # Lights come on block by block as dusk progresses.
            lag = ((box.x-self.native.x)*37 % 31)/90
            gain = max(0., min(1., (self.night-lag)*1.6))
            _add(surface, _dim(image, gain), box)
        for image, pos in self.vehicles:
            _add(surface, _dim(image, self.night), pos)


@lru_cache(maxsize=64)
def _home(image, foot, mirror):
    crop = image.subsurface((foot, 0, image.get_width()-2*foot, image.get_height()-foot))
    return _facade(crop, crop.get_size(), "home", mirror)
