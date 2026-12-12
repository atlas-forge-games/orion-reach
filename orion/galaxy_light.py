"""Reusable additive light sprites for the Star Atlas. All sizes are in pixels."""
from functools import lru_cache

import pygame as pg

from .ui import ASSETS


YELLOW, ORANGE, RED, BLUE, WHITE, HALO, EXHAUST, GLINT = range(8)


@lru_cache(maxsize=1)
def _sheet():
    try:
        image = pg.image.load(str(ASSETS / "map" / "atlas-light.png"))
    except (OSError, pg.error):
        return None
    if image.get_width() != 8*image.get_height():
        return None
    return image.convert() if pg.display.get_surface() is not None else image


@lru_cache(maxsize=192)
def _light(tile, pixels, tint, heading):
    sheet = _sheet()
    if sheet is None:
        return None
    side = sheet.get_height()
    source = sheet.subsurface(tile*side, 0, side, side)
    if heading:
        source = pg.transform.rotate(source, -heading)
        # Rotation can enlarge the bounding box. Keep the same world scale.
        pixels = round(pixels*source.get_width()/side)
    sprite = pg.transform.smoothscale(source, (pixels, pixels))
    if tint is not None:
        sprite.fill(tint, special_flags=pg.BLEND_RGB_MULT)
    return sprite


def add_light(surface, position, tile, pixels, tint=None, heading=0):
    sprite = _light(tile, max(1, round(pixels)), tint, round(heading) % 360)
    if sprite is not None:
        pg.Surface.blit(surface, sprite, sprite.get_rect(center=position),
                        special_flags=pg.BLEND_RGB_ADD)
