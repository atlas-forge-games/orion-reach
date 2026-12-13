"""Small cached additive lights, in display pixels."""

from functools import lru_cache

import numpy as np
import pygame as pg


def pixel_region(canvas, rect):
    """Use device pixels on a clipped subsurface without resampling the artwork."""
    region = pg.Surface.subsurface(canvas, canvas.rect(rect).clip(pg.Rect((0, 0), canvas.pixel_size)))
    # Pygame preserves a Surface subclass, but skips its __init__ on subsurfaces.
    region.logical_size = pg.Surface.get_size(region)
    region.scale = 1
    region.layout = None
    return region


def scale(c, w):
    return tuple(max(0, min(255, round(x * w))) for x in c)


def pt(p):
    return tuple(map(round, p))


def center(s, img, xy, flags=0):
    pg.Surface.blit(s, img, img.get_rect(center=pt(xy)), special_flags=flags)


def add(s, img, xy):
    center(s, img, xy, pg.BLEND_RGB_ADD)


def make(array):
    return pg.surfarray.make_surface(np.clip(array, 0, 255).astype("uint8").swapaxes(0, 1))


@lru_cache(maxsize=192)
def hot(w, h, c, power):
    x = np.linspace(-1, 1, w, dtype="f")[None, :]
    y = np.linspace(-1, 1, h, dtype="f")[:, None]
    l = np.maximum(0, 1 - np.sqrt(x * x + y * y)) ** power
    return make(l[:, :, None] * np.asarray(c, dtype="f"))


def glow(s, p, w, h, c, st=1, power=2):
    if st < 0.015:
        return
    im = hot(max(2, round(w)), max(2, round(h)), c, power)
    if st < 0.99:
        im = im.copy()
        im.fill((round(255 * st),) * 3, special_flags=pg.BLEND_RGB_MULT)
    add(s, im, p)


def star(s, p, c, b=1, size=1):
    if b < 0.02:
        return
    glow(s, p, round(56 * size), round(56 * size), c, 0.41 * b, 3.8)
    glow(s, p, round(46 * size), round(4 * size), c, 0.84 * b, 2.2)
    glow(s, p, round(4 * size), round(60 * size), c, 0.84 * b, 2.8)
    glow(s, p, round(13 * size), round(13 * size), (255, 255, 255), 0.86 * b, 2.5)
