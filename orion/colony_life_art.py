"""Draw residential landscaping, apartments and small directional traffic sprites."""

from functools import lru_cache
from math import atan2, cos, sin, tau

import pygame as pg

from . import colony_layout, colony_housing, colony_traffic, road_art
from .ui import ASSETS


@lru_cache(maxsize=2)
def _sheet(name):
    try:
        return pg.image.load(str(ASSETS / "colony" / (name+"-v1.png")))
    except (OSError, pg.error):
        return None


@lru_cache(maxsize=192)
def _apartment(art, mirrored, width):
    sheet = _sheet("housing")
    if sheet is None:
        return None
    tile = sheet.get_width()//2
    cell = sheet.subsurface((art%2*tile, art//2*tile, tile, tile))
    source = cell.subsurface(cell.get_bounding_rect(min_alpha=4))
    height = max(1, round(width*source.get_height()/source.get_width()))
    facade = pg.transform.smoothscale(source, (width, height))
    if mirrored:
        facade = pg.transform.flip(facade, True, False)
    shadow = max(2, round(width*.10))
    image = pg.Surface((width+2*shadow, height+shadow), pg.SRCALPHA)
    for fraction, alpha in ((1.0, 36), (.87, 67)):
        base = pg.Rect(0, 0, max(1, round(width*fraction)), max(2, round(height*.19*fraction)))
        base.midbottom = image.get_width()//2+shadow//2, height+shadow//2
        pg.draw.ellipse(image, (50, 42, 30, alpha), base)
    image.blit(facade, (shadow, 0))
    return image, shadow


@lru_cache(maxsize=320)
def _vehicle(kind, heading, size):
    sheet = _sheet("traffic")
    if sheet is None:
        return None
    # 96 headings per vehicle, in sixteen columns. Every tile shares its axle centre.
    tile = sheet.get_width()//16
    i = heading+(96 if kind == "freight" else 0)
    source = sheet.subsurface((i%16*tile, i//16*tile, tile, tile))
    return pg.transform.smoothscale(source, (size, size))


@lru_cache(maxsize=12)
def _walkways(biome, paths, courts, size):
    points = [p for path in paths for p in path]
    left = min(p[0] for p in points)-3
    top = min(p[1] for p in points)-3
    width = max(p[0] for p in points)-left+4
    height = max(p[1] for p in points)-top+4
    image = pg.Surface((width*2, height*2), pg.SRCALPHA)
    bed, soil = road_art.MATERIALS.get(biome, road_art.MATERIALS["Terran"])
    for path in paths:
        if len(path) < 2:
            continue
        pixels = [((x-left)*2, (y-top)*2) for x, y in path]
        pg.draw.lines(image, (*soil, 153), False, pixels, 6)
        pg.draw.lines(image, road_art.shade(bed, 25, 205), False, pixels, 3)
    for x, y in courts:
        center = ((x-left)*2, (y-top)*2)
        lush = biome in ("Terran", "Gaia", "Ocean")
        for dx, dy, radius in ((-6, -1, 3), (0, 1, 4), (7, -2, 3), (3, -4, 2)):
            color = (100+dx, 115+radius, 66) if lush else road_art.shade(bed, -12+dx)
            pg.draw.circle(image, color, (center[0]+dx, center[1]+dy), radius)
    sx, sy = size[0]/colony_layout.WIDTH, size[1]/colony_layout.HEIGHT
    offset = round(left*sx), round(top*sy)
    target = max(1, round((left+width)*sx)-offset[0]), max(1, round((top+height)*sy)-offset[1])
    return pg.transform.smoothscale(image, target), offset


def prepare(surface, rect, biome, seed, completed, reserved, population, entrances, active, seconds, *, lamps=None):
    """Paint the ground, then return props in descending depth for the existing city painter."""
    district = colony_housing.neighborhood(biome, seed, completed, reserved, population)
    if lamps:
        lamps.roads(biome, completed, district.paths)
    if not district.homes:
        return []
    native = surface.rect(rect) if hasattr(surface, "rect") else pg.Rect(rect)
    sx, sy = native.w/colony_layout.WIDTH, native.h/colony_layout.HEIGHT
    scale = min(sx, sy)

    def pixel(x, y):
        return native.x+round(x*sx), native.y+round(y*sy)

    ground, offset = _walkways(biome, district.paths, district.courts, native.size)
    pg.Surface.blit(surface, ground, (native.x+offset[0], native.y+offset[1]))
    props = []
    for home in district.homes:
        art = _apartment(home.art, home.mirrored, max(1, round(home.width*scale)))
        if art:
            image, foot = art
            x, y = pixel(home.x, home.bottom)
            placed = image.get_rect(midbottom=(x, y+foot))
            props.append((home.bottom, image, placed))
            if lamps:
                lamps.home(image, placed, foot, home.mirrored)
    stops = tuple((h.lot, p) for h, p in zip(district.homes, district.street_stops))
    for service in colony_traffic.services(biome, completed, entrances, active, stops):
        (x, y), angle = service.pose(seconds)
        direction = round(96*atan2(sin(angle)*sy, cos(angle)*sx)/tau) % 96
        size = max(3, round(52*scale*(.96+.00075*(y-240))))
        sprite = _vehicle(service.kind, direction, size)
        if sprite is not None:
            props.append((y, sprite, sprite.get_rect(center=pixel(x, y))))
            if lamps:
                lamps.vehicle(service.kind, direction, size, pixel(x, y))
    props.sort(key=lambda item: item[0], reverse=True)
    return props
