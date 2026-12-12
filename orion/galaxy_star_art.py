"""Radiant stars with steady cores, slow halos and survey-aware ownership rings."""

from functools import lru_cache
from math import cos, exp, pi, sin, sqrt
import pygame as pg

from . import galaxy_light as light
from .display import Canvas
from .system_views import STAR_COLORS
from .ui import GOLD

MARKER_BOX = 52
CORONAS = {STAR_COLORS["Yellow dwarf"]: light.YELLOW, STAR_COLORS["Orange dwarf"]: light.ORANGE,
           STAR_COLORS["Red dwarf"]: light.RED, STAR_COLORS["Blue star"]: light.BLUE,
           STAR_COLORS["White star"]: light.WHITE}


def star_zoom_scale(zoom):
    """Grow more slowly than system distances, without changing UI text or ships."""
    return min(2.0, max(.75, sqrt(max(0, zoom))))


def star_hit_radius(zoom):
    return round(18*star_zoom_scale(zoom))


def _pulse(star_id, time):
    period = 4+(star_id*17 % 21)/10
    phase = star_id*2.39996323
    return sin(2*pi*time/period+phase)


def _compass(image, center, scale, color, outpost):
    """Keep the bearings fixed. A separate light travels along the inner arc."""
    def point(angle, radius):
        return (round(center[0]+cos(angle)*radius*scale),
                round(center[1]+sin(angle)*radius*scale))

    highlight = tuple(min(255, c+19) for c in color)
    shadow = tuple(round(c*.71) for c in color)
    for quarter in range(4):
        axis = quarter*pi/2
        for radius, gap, opacity, weight in ((17.3, .17, 244, 1.05), (19.25, .4, 175, .58)):
            step = (pi/2-2*gap)/32
            arc = [point(axis+gap+i*step, radius) for i in range(33)]
            pg.draw.lines(image, (*color, opacity), False, arc, max(1, round(weight*scale)))
        # Leave the lower bearing open for the existing outpost marker.
        if quarter == 1 and outpost:
            continue
        needle = [point(axis, 13.4), point(axis-.137, 17.4),
                  point(axis, 23.9 if quarter % 2 else 21.9), point(axis+.137, 17.4)]
        pg.draw.polygon(image, highlight, needle)
        pg.draw.polygon(image, shadow, needle[:3])


@lru_cache(maxsize=384)
def star_sprite(color, known=True, owners=(), selection=None, outpost=None, pixels=MARKER_BOX):
    # Supersample the small curves once per cached style/scale, not the map.
    samples = 3
    size = pixels*samples
    scale = size/MARKER_BOX
    center = (size//2, size//2)
    image = pg.Surface((size, size), pg.SRCALPHA)
    brightness = 1.0 if known else .85
    for radius in range(round(4.2*scale), 0, -1):
        r = radius/scale
        tint = min(1, (r/4.2)**2)*.35
        core = tuple(round(c*tint+255*(1-tint)) for c in color)
        alpha = round(255*brightness*exp(-(r/3.1)**4))
        pg.draw.circle(image, (*core, alpha), center, radius)

    radius, stroke = round(11*scale), max(1, round(1.3*scale))
    ring = pg.Rect(0, 0, radius*2, radius*2)
    ring.center = center
    if len(owners) == 1:
        pg.draw.circle(image, owners[0], center, radius, stroke)
    elif owners:
        sweep = 2*pi/len(owners)
        gap = min(.10, sweep*.15)
        for index, owner in enumerate(owners):
            start = pi/2+index*sweep
            pg.draw.arc(image, owner, ring, start+gap/2, start+sweep-gap/2, stroke)
    if outpost:
        rect = pg.Rect(0, 0, round(7*scale), round(5*scale))
        rect.midtop = (center[0], center[1]+round(14*scale))
        pg.draw.rect(image, outpost, rect, max(1, round(scale)))
    if selection:
        _compass(image, center, scale, selection, outpost)
    sprite = pg.transform.smoothscale(image, (pixels, pixels))
    # Smoothscale may turn opaque alpha into 254. Keep the white centre fully
    # opaque so the changing light layer cannot flicker through it.
    pg.draw.circle(sprite, (255, 255, 255, 255), (pixels//2, pixels//2),
                   max(1, round(1.2*pixels/MARKER_BOX)))
    return sprite


def draw_atlas_star(surface, center, color, known=True, owners=(), selection=None, outpost=None,
                    *, zoom=1, time=0, star_id=0, animated=True):
    scale = (surface.scale if isinstance(surface, Canvas) else 1)*star_zoom_scale(zoom)
    position = surface.point(center) if isinstance(surface, Canvas) else center
    if owners:
        # Shared systems retain every owner on the segmented ring.
        tint = tuple(sum(channel)//len(owners) for channel in zip(*owners))
        light.add_light(surface, position, light.HALO, 164*scale, tint)
    pulse = _pulse(star_id, time) if animated else 0
    base = 108 if selection else 101 if owners else 95
    diameter = (base+4*sin(star_id*54)+5*pulse)*scale
    # Odd diameters keep the diffraction spikes centered as the halo breathes.
    light.add_light(surface, position, CORONAS.get(tuple(color), light.WHITE),
                    round(diameter) | 1, None if known else (205, 205, 205))
    sprite = star_sprite(tuple(color), known, tuple(owners), selection, outpost,
                         max(1, round(MARKER_BOX*scale)))
    pg.Surface.blit(surface, sprite, sprite.get_rect(center=position))
    if selection and animated:
        angle = 2*pi*time/15-.96
        glint = (position[0]+round(cos(angle)*17.3*scale),
                 position[1]+round(sin(angle)*17.3*scale))
        light.add_light(surface, glint, light.GLINT, 17*scale,
                        (255, 180, 90) if selection == GOLD else selection)
