"""Procedural light and debris, driven only by the resolved animation events."""

import math
import random
from functools import lru_cache

import numpy as np
import pygame as pg

from .combat_camera import BOARD
from .combat_light import add, glow, make, pt, scale, star


@lru_cache(maxsize=1)
def _mesh():
    # Project the hex lattice onto a hemisphere, compressing it towards the rim.
    y, x = np.mgrid[-1.04:1.04:145j, -1.04:1.04:209j].astype("f")
    r = np.hypot(x, y)
    ax = np.abs((np.arcsin(x.clip(-1, 1)) * 9 + 0.866) % 1.732 - 0.866)
    ay = np.abs((np.arcsin(y.clip(-1, 1)) * 6 + 1.5) % 3 - 1.5)
    dist = np.minimum(
        np.maximum(ax, ax * 0.5 + ay * 0.866), np.maximum(0.866 - ax, (0.866 - ax) * 0.5 + (1.5 - ay) * 0.866)
    )
    edge = np.clip((dist - 0.77) * 11, 0, 1)
    return x, y, np.exp(-np.abs(r - 1) * 49), np.clip((1 - r) * 54, 0, 1), edge


@lru_cache(maxsize=48)
def _ripple(direction, frame):
    x, y, rim, mask, edge = _mesh()
    angle = math.pi * direction / 12
    dot = np.clip(x * math.cos(angle) + y * math.sin(angle), -1, 1)
    phi = np.arccos(dot)
    t = frame / 20
    front = 0.38 + 2.55 * t**0.75
    peak = np.exp(-np.abs(front - phi) * 14) * 0.66 + np.exp(-np.abs(front - phi + 0.16) * 23) * 0.38
    cap = np.clip((front - phi + 0.27) * 3, 0, 1) * np.exp(-phi * 1.7)
    exposure = (0.64 + 0.36 * dot) ** 2
    veil = (cap * (0.45 + edge * 0.9) + peak * exposure * 0.69) * mask
    rgb = veil[..., None] * np.array([36, 135, 237], "f") + (rim * exposure)[..., None] * np.array(
        [81, 166, 248], "f"
    )
    rgb += (mask * exposure * edge * peak)[..., None] * np.array([120, 199, 254], "f")
    return make(rgb * max(0, 1 - ((t / 0.55) ** 2)))


def _sparks(d, p, angle, age, unit, seed):
    rng = random.Random(seed)
    for i in range(38):
        theta = angle + rng.uniform(-1.85, 1.85)
        speed = unit * rng.uniform(0.38, 1.34)
        t = age - rng.random() * 0.14
        duration = rng.uniform(0.12, 0.42)
        tint = rng.choice(((232, 211, 172), (96, 211, 255), (255, 179, 93), (200, 232, 255)))
        if 0 < t < duration:

            def at(q):
                r = speed * (1 - math.exp(-q * 4.2))
                return p[0] + r * math.cos(theta), p[1] + r * math.sin(theta)

            a, b = at(t), at(max(0, t - 0.021))
            pg.draw.aaline(d, scale(tint, 1 - t / duration), a, b)


class Flashes:
    """Map the logical animation to the same clipped pixel grid as the hulls."""

    def __init__(self, d, battle, camera):
        self.d = d
        self.battle = battle
        self.camera = camera
        self.factor = d.get_width() / BOARD.w
        self.unit = max(22, min(150, camera.cell_size * self.factor))

    def point(self, p):
        return pt(((p[0] - BOARD.left) * self.factor, (p[1] - BOARD.top) * self.factor))

    def beam(self, start, tip, shade, age):
        a, b = self.point(start), self.point(tip)
        unit = self.unit
        # Clip before allocating a glow buffer for long diagonals at high zoom.
        segment = self.d.get_rect().inflate(40, 40).clipline(a, b)
        if not segment:
            return
        (x, y), (u, v) = segment
        strength = 0.9 + 0.1 * math.cos(49 * age)
        pad = round(0.18 * unit)
        x0, y0 = min(x, u) - pad, min(y, v) - pad
        layer = pg.Surface((abs(u - x) + 2 * pad + 1, abs(v - y) + 2 * pad + 1))
        for width, gain in ((0.32, 0.08), (0.20, 0.17), (0.11, 0.40), (0.057, 0.8)):
            pg.draw.line(
                layer,
                scale(shade, gain * strength),
                (x - x0, y - y0),
                (u - x0, v - y0),
                max(1, round(width * unit)),
            )
        self.d.blit(layer, (x0, y0), special_flags=pg.BLEND_RGB_ADD)
        star(self.d, a, shade, strength, unit / 32)
        glow(self.d, b, unit * 0.7, unit * 0.6, (202, 239, 254), strength)

    def label(self, effect, message, color, age):
        from .ui import text_image

        ship = self.battle.ship(effect.target_id)
        if ship is None:
            return
        box = self.camera.ship_rect(ship)
        x, y = self.point(box.midtop)
        ink = text_image(message, max(14, min(25, round(self.unit * 0.2))), tuple(color), "mono")
        label = ink.get_rect(midbottom=(x, y - 4 - round(24 * age))).inflate(11, 5)
        if label.top < 1:
            label.top = round(y + self.factor * box.h + 4)
        label.clamp_ip(self.d.get_rect())
        if self.d.get_rect().collidepoint(self.point(box.center)):
            pg.draw.rect(self.d, (4, 14, 24), label, border_radius=4)
            self.d.blit(ink, ink.get_rect(center=label.center))

    def impact(self, effect, source, target, age):
        d = self.d
        ship = self.battle.ship(effect.target_id)
        if ship is None:
            return
        box = self.camera.ship_rect(ship)
        cx, cy = self.point(box.center)
        a, b = self.point(source)
        rx, ry = max(4, round(box.w * self.factor * 0.525)), max(4, round(box.h * self.factor * 0.52))
        angle = math.atan2((b - cy) / ry, (a - cx) / rx)
        if not d.get_rect().inflate(rx * 4, ry * 4).collidepoint(cx, cy):
            return
        hit = self.point(target)
        if effect.absorbed and age < 0.55:
            ripple = _ripple(round(angle * 12 / math.pi), round(age * 20))
            size = (round(rx * 2.08), round(ry * 2.08))
            add(d, pg.transform.smoothscale(ripple, size), (cx, cy))
            hit = pt((cx + rx * math.cos(angle), cy + ry * math.sin(angle)))
        if effect.absorbed or effect.damage:
            flash = (max(0, 1 - age / 0.46)) ** 2
            tint = (65, 153, 255) if effect.absorbed else (255, 111, 40)
            unit = self.unit
            glow(d, hit, unit * 2.75, unit * 2.45, tint, flash, 2.4)
            glow(d, hit, unit * 2.6, unit * 0.09, (196, 234, 255), flash)
            star(d, hit, (185, 234, 255) if effect.absorbed else (255, 212, 117), flash, unit / 27)
            _sparks(d, hit, angle, age, unit, ship.id)
        if effect.destroyed:
            for i, (dx, dy) in enumerate(((0, 0), (0.34, -0.23), (-0.41, 0.2), (-0.11, -0.36))):
                t = age - i * 0.12
                if 0 <= t < 0.53:
                    p = pt((cx + dx * rx, cy + dy * ry))
                    size = self.unit * (1.15 + t * 2.2)
                    glow(d, p, size, size, (255, 115, 38), 1 - t / 0.53)
                    star(d, p, (255, 201, 101), 1 - t / 0.53, self.unit / 37)
                    _sparks(d, p, angle + i * 2, t, self.unit, ship.id + i)
