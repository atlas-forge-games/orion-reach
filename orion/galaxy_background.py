"""Cached, purely decorative artwork behind the galaxy map."""

from functools import lru_cache
from math import ceil, sin, tau

import pygame as pg

from .display import Canvas
from .ui import ASSETS, panel

BACKGROUND_PATH = ASSETS / "backgrounds" / "galaxy-v2.png"
MAP_COLOR = (7, 17, 25)
# Relative camera movement and extra artwork beyond the edges of the viewport.
ATLAS_LAYERS = ((BACKGROUND_PATH.name, .09, 1.04),
                ("galaxy-arm.png", .235, 1.10),
                ("galaxy-dust.png", .50, 1.08))


@lru_cache(maxsize=3)
def _texture(name):
    try:
        image = pg.image.load(str(BACKGROUND_PATH.with_name(name))).convert()
    except (OSError, pg.error):
        return None
    if name == BACKGROUND_PATH.name:
        # Leave headroom for the additive clouds and stellar coronas.
        image.fill((131, 147, 158), special_flags=pg.BLEND_RGB_MULT)
    return image


@lru_cache(maxsize=1)
def _scaled_layers(size, zoom):
    """Scale once per zoom step. A pan only changes the source rectangles."""
    layers = []
    for name, depth, margin in ATLAS_LAYERS:
        source = _texture(name)
        if source is None:
            return ()
        cover = max(size[0]/source.get_width(), size[1]/source.get_height())
        factor = cover*margin*(1+depth*(zoom-1))
        extent = tuple(ceil(n*factor) for n in source.get_size())
        # Avoid allocating a multi-screen texture at 4x zoom on a 4K monitor.
        if extent[0]*extent[1] > 8_000_000:
            layers.append((source, depth, factor))
        else:
            layers.append((pg.transform.smoothscale(source, extent), depth, 1))
    return tuple(layers)


@lru_cache(maxsize=1)
def _atlas_view(size, zoom, offset, drift):
    """Keep the current composite while the camera and integer crop stay still."""
    layers = _scaled_layers(size, zoom)
    if not layers:
        return None
    frame = pg.Surface(size).convert()
    for index, (layer, depth, factor) in enumerate(layers):
        movement = drift if index == 1 else (0, 0)
        crop = pg.Rect(0, 0, *(max(1, round(n/factor)) for n in size))
        crop.center = tuple(mid-round((delta*depth+wind)/factor)
                            for mid, delta, wind in zip(layer.get_rect().center, offset, movement))
        crop.clamp_ip(layer.get_rect())
        tile = layer.subsurface(crop)
        if tile.get_size() != size:
            tile = pg.transform.smoothscale(tile, size)
        frame.blit(tile, (0, 0), special_flags=pg.BLEND_RGB_ADD if index else 0)
    return frame


def _draw_atlas(surface, interior, camera, time):
    pixels = surface.rect(interior) if isinstance(surface, Canvas) else interior
    zoom = camera.zoom if camera else 1
    offset = ((round(camera.offset_x*pixels.w/interior.w),
               round(camera.offset_y*pixels.h/interior.h)) if camera else (0, 0))
    # Bounded drift keeps the edge of the nebula outside the chart on long turns.
    phase = tau*time/96
    drift = (round(.015*pixels.h*sin(phase)), round(-.008*pixels.h*sin(phase)))
    image = _atlas_view(pixels.size, zoom, offset, drift)
    if image is None:
        return False
    pg.Surface.blit(surface, image, pixels)
    return True


@lru_cache(maxsize=4)
def map_artwork(size):
    """Cover the map without stretching; load and dim only once per size."""
    try:
        source = pg.image.load(str(BACKGROUND_PATH)).convert_alpha()
    except (OSError, pg.error):
        return None
    scale = max(size[0] / source.get_width(), size[1] / source.get_height())
    scaled = pg.transform.smoothscale(source, (ceil(source.get_width() * scale),
                                              ceil(source.get_height() * scale)))
    scaled.set_alpha(205)
    result = pg.Surface(size).convert()
    result.fill(MAP_COLOR)
    result.blit(scaled, scaled.get_rect(center=result.get_rect().center))
    return result


@lru_cache(maxsize=1)
def camera_artwork(size, zoom, offset_x, offset_y):
    image = map_artwork(size)
    if image is None:
        return None
    width, height = size
    source = pg.Rect(round(width/2-(width/2+offset_x)/zoom),
                     round(height/2-(height/2+offset_y)/zoom),
                     max(1, round(width/zoom)), max(1, round(height/zoom)))
    source.clamp_ip(image.get_rect())
    return pg.transform.smoothscale(image.subsurface(source), size)


def draw_galaxy_background(surface, rect, enabled=True, camera=None, *, atlas=False, time=0):
    """Retain the plain map when disabled or when the optional image is absent."""
    panel(surface, rect, MAP_COLOR)
    if enabled:
        interior = pg.Rect(rect).inflate(-4, -4)
        if atlas and _draw_atlas(surface, interior, camera, time):
            return
        zoomed = camera is not None and camera.zoom > 1
        image = (camera_artwork(rect.size, camera.zoom, camera.offset_x, camera.offset_y) if zoomed else
                 map_artwork(interior.size))
        if image is not None:
            clip = surface.get_clip()
            surface.set_clip(clip.clip(interior))
            surface.blit(image, rect if zoomed else interior)
            surface.set_clip(clip)
