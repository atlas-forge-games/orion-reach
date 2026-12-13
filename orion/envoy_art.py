"""Lighting and a projected orrery for the diplomatic chamber, in device pixels."""

from functools import lru_cache
from math import cos, sin, tau

import pygame as pg

from .combat_light import glow, pixel_region, pt, scale, star
from .envoy import FPS
from .race_art import draw_race_portrait
from .races import RACES

BLUE = (84, 212, 255)
AMBER = (255, 181, 81)
EMBER = (255, 80, 56)


def mood(state):
    if state.at_war or state.relations < 0:
        return EMBER
    return AMBER if state.relations >= 25 else BLUE


@lru_cache(maxsize=3)
def shade(size, tint):
    """Keep the text side dark, leaving light on the brass emitter to the right."""
    w, h = size
    ramp = pg.Surface((4, 17), pg.SRCALPHA)
    for i in range(17):
        for j in range(4):
            alpha = max(0, min(1, (i - 10) / 4))
            if i < 10:
                color = (*scale(tint, 0.46), round(20 * max(0, 1 - i / 8)))
            else:
                color = (1, 7, 14, round((222 if j < 3 else 92) * alpha))
            ramp.set_at((j, i), color)
    return pg.transform.smoothscale(ramp, size)


def orrery(s, x, y, radius, t, tint, brass):
    """Project three inclined orbits, with a slow precession about the vertical."""
    r = radius
    a = max(1, round(r / 95))
    cy = y - r * (0.71 + 0.017 * sin(t * 1.9))
    source = (x, y)
    if not brass:
        for dy, w, h, c in (
            (0.05, 0.86, 0.17, (4, 12, 23)),
            (0.018, 0.83, 0.15, (80, 103, 116)),
            (0, 0.78, 0.13, (12, 25, 38)),
        ):
            pg.draw.ellipse(s, c, (x - w * r / 2, y + (dy - h / 2) * r, w * r, h * r))
    glow(s, source, r * 1.03, r * 0.12, tint, 0.97)
    glow(s, source, r * 0.63, r * 0.032, (255, 255, 255))
    glow(s, (x, cy), r * 2.35, r * 1.25, tint, 0.30)
    # A translucent cone between the emitter and the moving bodies.
    projection = pg.Surface((round(r * 2.3), round(r * 1.45)))
    ox, oy = projection.get_width() // 2, round(r * 1.34)
    for n in range(-18, 19):
        u = n / 18
        pg.draw.aaline(
            projection,
            scale(tint, 0.08 + 0.04 * sin(t * 2 + n * 0.7)),
            (ox + u * r * 0.17, oy),
            (ox + u * r * 0.69, oy - r * (0.68 + u * 0.16)),
        )
    pg.Surface.blit(s, projection, (round(x - ox), round(y - oy)), special_flags=pg.BLEND_RGB_ADD)
    glow(s, (x, (cy + y) * 0.5), r * 0.035, r * 1.4, tint, 0.77)
    glow(s, (x, (cy + y) * 0.5), r * 0.45, r * 1.42, tint, 0.28)
    for i, (orbit, speed) in enumerate(((1.0, 0.51), (0.77, -0.73), (0.49, 1.12))):
        node = 0.22 + 0.055 * sin(0.27 * t + i)
        inclination = 0.265 + 0.067 * cos(0.49 * t + i * 1.7)

        def project(angle):
            u, v = cos(angle), sin(angle)
            return x + r * orbit * u, cy + r * orbit * (inclination * v - node * u)

        path = [project(n * tau / 84) for n in range(84)]
        pg.draw.aalines(s, scale(tint, 0.70), True, path)
        for k in range(i, 84, 7):
            pg.draw.circle(s, tint, pt(path[k]), a)
        angle = t * speed + 2.6 - i * 1.4
        p = project(angle)
        d = max(2, round(r * (0.037 + sin(angle) * 0.005)))
        glow(s, p, d * 8, d * 8, tint, 0.69)
        pg.draw.circle(s, (211, 247, 255), pt(p), d)
        pg.draw.circle(s, scale(tint, 0.7), pt((p[0] + cos(angle) * d * 0.34, p[1])), round(d * 0.71))
    core = pt((x, cy))
    glow(s, core, r * 0.8, r * 0.8, tint, 0.71)
    pg.draw.circle(s, scale(tint, 0.84), core, round(r * 0.14))
    pg.draw.circle(s, (236, 255, 246), core, round(r * 0.14), a)
    star(s, core, (215, 248, 255), 1, r / 55)
    glow(s, core, r * 0.33, r * 0.33, (255, 196, 98), 0.89)
    star(s, source, tint, 0.95, r / 100)


def atmosphere(s, left, w, h, race, t):
    """Wind, window traffic and light patterns stay behind the speaker."""
    c = RACES[race].color
    if race in ("kharuun", "terran", "varkesh", "wanderers", "concord", "serevan", "remnant"):
        for i in range(4):
            x = left + w * (0.834 + 0.07 * sin(t * 0.17 + i * 1.8))
            y = h * (0.26 + 0.047 * i + 0.007 * sin(0.4 * t + i))
            glow(s, (x, y), w * 0.26, h * 0.084, (190, 206, 244), 0.084, 1.55)
        for i in range(3):
            u = (0.34 + i * 0.29 + t * (0.044 + i * 0.018)) % 1
            if i == 1:
                u = 1 - u
            x = left + w * (0.71 + u * 0.31)
            y = h * (0.31 - i * 0.059 - u * 0.097)
            a = w * (0.018 - i * 0.004) * min(1, u * 19, (1 - u) * 19)
            if a < 2:
                continue
            pg.draw.polygon(
                s,
                (43, 54, 76),
                [
                    (x - a, y + 0.21 * a),
                    (x + a, y - 0.22 * a),
                    (x + 0.27 * a, y + 0.11 * a),
                    (x - a * 0.6, y + 0.31 * a),
                ],
            )
            star(s, (x + (0.72 if i == 1 else -0.72) * a, y), BLUE, 0.89, a / 35)
            pg.draw.aaline(s, (236, 214, 178), (x - 0.41 * a, y + 0.03 * a), (x + 0.38 * a, y - 0.13 * a))
    for i in range(25):
        phase = i * 2.39
        x = left + w * (0.83 + 0.133 * sin(phase))
        y = h * (0.46 + 0.085 * cos(phase * 1.58))
        strength = (0.5 + 0.5 * sin(t * (1.55 + i * 0.041) + phase)) ** 3
        glow(s, (x, y), w * 0.014, w * 0.019, c, strength * 0.76)
    if race in ("xenonflora", "skirr", "aelari", "lithar", "aetheri", "nexus"):
        for i in range(30):
            u = (0.64 * i + 0.053 * t * (1 + i % 3 * 0.36)) % 1
            x = left + w * (0.76 + 0.198 * sin(i * 1.97) + 0.013 * sin(t + i))
            y = h * (0.81 - u * 0.82)
            p = sin(u * tau * 0.5)
            if race == "aelari":
                pg.draw.circle(s, scale(c, 0.8), pt((x, y)), max(1, round(w * (0.0011 + i % 5 * 0.00065))), 1)
            else:
                glow(s, (x, y), w * 0.014, h * 0.026, c, p * 0.73)
                glow(s, (x, y), w * 0.004, h * 0.006, c, p)


@lru_cache(maxsize=2)
def border(gap, h):
    ramp = pg.Surface((4, 1), pg.SRCALPHA)
    for i, alpha in enumerate((255, 235, 190, 0)):
        ramp.set_at((i, 0), (2, 9, 16, alpha))
    strip = pg.transform.smoothscale(ramp, (gap + h // 6, h))
    return strip, pg.transform.flip(strip, True, False)


def draw(app, field, channel, state):
    target = pixel_region(app.canvas, field)
    size = target.get_size()
    t, index = channel.tick(app)
    tint = mood(state)
    animated = app.settings["animated_background"]
    # Reuse the current video frame and all its lighting between decoder ticks.
    # Controls, text and hover highlights still run at the full display rate.
    key = (size, animated, int(t * FPS), index, tint)
    if channel.backdrop_key != key:
        if channel.backdrop is None or channel.backdrop.get_size() != size:
            channel.backdrop = pg.Surface(size)
        paint(channel.backdrop, channel, t, index, tint, animated)
        channel.backdrop_key = key
    pg.Surface.blit(target, channel.backdrop, (0, 0))
    return t


def paint(s, channel, t, index, tint, animated):
    w, h = s.get_size()
    # Keep both the face and the emitter in frame on square displays.
    width = round(min(max(w, h * 1.33), h * 1.76))
    bias = 0.74 if channel.race == "kharuun" else 0.52
    left = round((w - width) * (0.5 if width < w else bias))
    art = channel.film.get(index, (width, h))
    if art is None:
        s.fill((10, 20, 32))
        size = min(w, h)
        draw_race_portrait(s, channel.race, ((w - size) // 2, 0, size, size))
    else:
        if left > 0:
            edge = max(2, width // 12)
            for x, dx, d in ((0, 0, left), (width - edge, left + width, w - left - width)):
                if d:
                    strip = pg.transform.flip(art.subsurface((x, 0, edge, h)), True, False)
                    pg.Surface.blit(s, pg.transform.scale(strip, (d, h)), (dx, 0))
        pg.Surface.blit(s, art, (left, 0))
        if left > 0:
            darken = border(left, h)
            pg.Surface.blit(s, darken[0], (0, 0))
            pg.Surface.blit(s, darken[1], (w - darken[1].get_width(), 0))
        atmosphere(s, left, width, h, channel.race, t)
    glow(s, (0, h * 0.36), w * 0.61, h * 1.32, tint, 0.23 + 0.06 * sin(t * 1.1))
    glow(s, (w, h * 0.49), w * 0.51, h * 1.32, tint, 0.15 + 0.04 * sin(t * 1.45))
    pg.Surface.blit(s, shade((w, h), tint), (0, 0))
    brass = channel.race == "kharuun" and art is not None
    r = min(w * 0.13, h * 0.203)
    x = left + width * 0.844 if brass else min(w - r * 1.08, left + width * 0.829)
    r = min(r, (w - x) * 0.94)
    y = h * (0.784 if brass else 0.825)
    orrery(s, x, y, r, t, tint, brass)
    if channel.mode == "greeting" and animated and t < 0.82:
        # The picture locks on in less than a second. Input is live from frame one.
        u = t / 0.82
        top = round(h * u)
        s.fill((round(182 * (1 - u)),) * 3, (0, top, w, h - top), special_flags=pg.BLEND_RGB_SUB)
        glow(s, (w * 0.5, top), w * 2, h * 0.075, tint, (1 - u) * 0.86)
