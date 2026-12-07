"""Compact faction-colored fleets, drawn at their final pixel size."""

from functools import lru_cache
import math
import pygame as pg

from .ui import ASSETS
from .model import PLAYER
from .display import Canvas

ICON_BOX = 28
# Upright hull sizes before the one-pixel outline, in map UI pixels.
FLEET_SIZE = (16, 20)
MOTHERSHIP_SIZE = (21, 22)
ART_SCALE = 8
SILVER = (238, 245, 255)
OUTLINE = (8, 15, 24)


def visible_course(app, ship):
    """Keep map lines and icon placement from revealing queued enemy orders."""
    return ship.has_course and (ship.owner == PLAYER or app.game.is_observer or not app.game.fog_of_war)


def flight_heading(app, ship):
    """Clockwise degrees from north, measured in the displayed map coordinates."""
    if not visible_course(app, ship):
        return 0.0
    start = app.star_pos(app.game.systems[ship.system_id])
    end = app.star_pos(app.game.systems[ship.destination])
    return math.degrees(math.atan2(end[0]-start[0], start[1]-end[1])) % 360


@lru_cache(maxsize=2)
def icon_master(habitat=False):
    """Prepare a bright neutral hull with a wider footprint for the habitat's rings."""
    path = ASSETS / ("ships/mothership-v1.png" if habitat else "map/fleet-icon-v1.png")
    try:
        image = pg.image.load(str(path))
    except (OSError, pg.error):
        image = None
    bounds = image.get_bounding_rect(min_alpha=32) if image is not None else None
    hull = image.subsurface(bounds) if bounds else fallback_art(habitat)
    width, height = MOTHERSHIP_SIZE if habitat else FLEET_SIZE
    master = pg.transform.grayscale(pg.transform.smoothscale(hull, (width*ART_SCALE, height*ART_SCALE)))
    # Compress the shadows so the spine and wing panels survive downsampling.
    master.fill((110, 110, 110), special_flags=pg.BLEND_RGB_MULT)
    master.fill((145, 145, 145), special_flags=pg.BLEND_RGB_ADD)
    return master


def fallback_art(habitat):
    """Keep fleets visible even if an installation is missing its PNG files."""
    image = pg.Surface((32, 40), pg.SRCALPHA)
    if habitat:
        pg.draw.ellipse(image, "silver", (1, 6, 30, 16), 4)
        pg.draw.ellipse(image, "silver", (0, 20, 32, 16), 4)
        pg.draw.polygon(image, "white", [(16, 0), (19, 8), (19, 35), (16, 39), (13, 35), (13, 8)])
    else:
        pg.draw.polygon(image, "white", [(16, 0), (21, 19), (31, 32), (19, 28), (19, 39),
                                         (13, 39), (13, 28), (0, 32), (11, 19)])
    return image


@lru_cache(maxsize=64)
def accented_master(color, habitat=False):
    hull = icon_master(habitat).copy()
    width, height = hull.get_size()
    wing = width//3
    hull.fill(color, (0, 0, wing, height), special_flags=pg.BLEND_RGB_MULT)
    hull.fill(SILVER, (wing, 0, width-2*wing, height), special_flags=pg.BLEND_RGB_MULT)
    hull.fill(color, (width-wing, 0, wing, height), special_flags=pg.BLEND_RGB_MULT)
    return hull


@lru_cache(maxsize=384)
def icon_sprite(color, habitat=False, heading=0, pixels=ICON_BOX):
    rotated = pg.transform.rotate(accented_master(color, habitat), -heading)
    # A change in heading rotates the ship about its center at the same scale.
    scale = pixels/(ICON_BOX*ART_SCALE)
    size = (max(1, round(rotated.get_width()*scale)), max(1, round(rotated.get_height()*scale)))
    artwork = pg.transform.smoothscale(rotated, size)
    sprite = pg.Surface((pixels, pixels), pg.SRCALPHA)
    rect = artwork.get_rect(center=(pixels//2, pixels//2))
    edge = pg.mask.from_surface(artwork, 80).to_surface(setcolor=(*OUTLINE, 255), unsetcolor=(0, 0, 0, 0))
    stroke = max(1, round(pixels/ICON_BOX))
    for dx, dy in ((-stroke, 0), (stroke, 0), (0, -stroke), (0, stroke)):
        sprite.blit(edge, rect.move(dx, dy))
    sprite.blit(artwork, rect)
    return sprite


def draw_map_ship(surface, center, color, habitat=False, heading=0, *, box=ICON_BOX):
    # One-degree bins avoid new cache entries from floating-point zoom roundoff.
    scale = surface.scale if isinstance(surface, Canvas) else 1
    sprite = icon_sprite(tuple(color), habitat, round(heading) % 360,
                         max(1, round(box*scale)))
    position = surface.point(center) if isinstance(surface, Canvas) else center
    pg.Surface.blit(surface, sprite, sprite.get_rect(center=position))
