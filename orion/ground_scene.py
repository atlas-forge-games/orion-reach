"""Frame-based ground battle renderer. All motion is a function of report time."""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, sin

import numpy as np
import pygame as pg

from . import ground_art as art
from .combat_light import center, glow, pt, star
from .ground_replay import (
    DEPLOY,
    IMPACT,
    ceasefire,
    completed_rounds,
    interval,
    survivors,
)
from .victory import transport_losses

FIRE = (255, 116, 34)
ICE = (62, 189, 255)


@dataclass(frozen=True)
class Side:
    name: str
    race: str
    color: tuple


def ease(value):
    t = max(0, min(1, value))
    return t * t * (3 - 2 * t)


@lru_cache(maxsize=32)
def cloud(size, color):
    """Layered soft volume for smoke, ground mist and dust."""
    rng = np.random.default_rng(328)
    y, x = np.ogrid[-1:1:80j, -1:1:80j]
    volume = np.zeros((80, 80))
    for _ in range(18):
        dx, dy = rng.uniform(-0.51, 0.51, 2)
        volume += np.maximum(0, 1 - ((x - dx) ** 2 + (y - dy) ** 2) * rng.uniform(4, 11)) ** 2
    volume = np.minimum(1, volume * 0.75) * np.maximum(0, 1 - x * x - y * y)
    out = pg.Surface((80, 80), pg.SRCALPHA)
    out.fill(color)
    pg.surfarray.pixels_alpha(out)[:] = np.uint8(volume * 232)
    return pg.transform.smoothscale(out, (size, size))


def puff(s, x, y, size, opacity, color=(27, 29, 39)):
    if opacity < 0.01:
        return
    img = cloud(max(16, 16 * round(size / 16)), color)
    img.set_alpha(round(min(1, opacity) * 255))
    center(s, img, (x, y))


def burn(s, x, y, t, scale):
    if t < 0:
        return
    # Smoke rises and drifts with the same wind that moves the standard.
    for i in range(12):
        age = t * 0.52 - i / 12
        if age < 0:
            continue
        a = age % 1
        puff(
            s,
            x + scale * (a * 0.84 + 0.065 * sin(5 * i + 2 * t)),
            y - scale * a * 1.72,
            scale * (0.55 + 1.24 * a),
            0.84 * (1 - a),
        )
    glow(s, (x, y), 1.69 * scale, scale, FIRE, 0.53 + 0.14 * cos(t * 19))
    for i in range(14):
        a = (t * 1.72 + i * 0.289) % 1
        p = x + scale * (0.18 * cos(i * 19) + 0.13 * a), y - scale * (0.49 * a * (0.68 + 0.37 * sin(i)))
        glow(s, p, scale * 0.28, scale * 0.47, FIRE, 0.88 * (1 - a))
        if a < 0.56:
            pg.draw.circle(s, (255, 202, 86), pt(p), max(1, round(scale * 0.032 * (1 - a))))


def burst(s, x, y, t, size, seed):
    if not 0 <= t < 0.96:
        return
    fade = 1 - ease(t / 0.48)
    for i in range(9):
        a = i * 2.39 + seed
        puff(
            s,
            x + size * (0.15 + t * 0.61) * cos(a),
            y + size * (0.33 * sin(a) - t * 0.66),
            size * (0.60 + 0.83 * t),
            0.76 * ease(t * 7) * (1 - t),
        )
    glow(s, (x, y), size * 3.1, size * 2.4, FIRE, 0.93 * fade)
    for i in range(30):
        a = i * 2.399 + seed
        v = size * (0.73 + 0.26 * cos(a * 8)) * 3.2
        vx, vy = v * cos(a), -v * abs(sin(a))

        def particle(age):
            return pt((x + vx * age, y + vy * age + size * 3.76 * age * age))

        head = particle(t)
        if head[1] > y + 0.2 * size:
            continue
        pg.draw.line(s, (255, 133, 44), head, particle(t - 0.032), max(1, round(size / 44)))
        pg.draw.circle(s, (255, 239, 149), head, max(1, round(size / 58)))
    for i in range(7):
        a = seed + i * 2.399
        pos = x + size * cos(a) * 0.37, y + size * (0.25 * sin(a) - t * 0.65)
        glow(s, pos, 0.83 * size, 0.84 * size, (255, 169, 61), fade)
    star(s, (x, y), (255, 202, 112), fade, size / 13)


def flag(s, army, t, height):
    w, h = s.get_size()
    size = max(19, round(min(h * 0.094, w * 0.038)))
    standard = art.standard(army.race, army.color, size)
    x, y = pt((0.809 * w, 0.386 * h))
    top = y - round(0.29 * h)
    pg.draw.line(s, (37, 39, 45), (x, y), (x, top - 5), 4)
    pg.draw.line(s, (226, 211, 172), (x - 1, y), (x - 1, top - 4), 2)
    pg.draw.circle(s, (255, 212, 137), (x, top - 5), 3)
    y0 = top + round((1 - height) * (0.28 * h - size))
    for i in range(0, standard.get_width(), 2):
        dy = round(size * 0.075 * sin(i * 4.9 / size - t * 5) * min(1, i / size * 3))
        s.blit(standard, (x + 2 + i, y0 + dy), (i, 0, 2, size))


def lander(s, color, t, depth, *, preview=False, returning=False):
    """A descent, a short hover during disembarkation, then a climb out of frame."""
    w, h = s.get_size()
    arrive = 0 if preview else ease(t / (1.55 - depth * 0.17))
    depart = 0 if preview else ease((t - 2.28 + depth * 0.18) / 1.4)
    if depart >= 1:
        return
    scale = (1, 0.60, 0.40)[depth]
    size = round(min(0.94 * h, 0.32 * w) * scale)
    dx = (0.232, 0.401, 0.527)[depth]
    x = w * (dx - (1 - arrive) * (0.37 if returning else 0.069) + depart * 0.12)
    ground = h * (0.75, 0.559, 0.452)[depth]
    hover = 0.56 if returning else 0.195 + 0.033 * depth
    y = ground - size * 0.224 - h * (hover * (1 - arrive) + 0.89 * depart) + sin(t * 5 + depth) * size * 0.004
    shadow_size = (0.69 + 0.31 * arrive) * (1 - depart)
    if shadow_size > 0.1:
        center(
            s,
            art.shadow(
                max(3, round(size * 0.75 * shadow_size / 8) * 8),
                max(3, round(size * 0.12 * shadow_size / 4) * 4),
            ),
            (x, ground),
        )
    for offset in (-0.30, 0.078):
        px = x + size * offset
        py = y + size * (0.153 if offset < 0 else 0.19)
        hot = min(size * 0.28, max(size * 0.053, ground - py))
        glow(s, (px, py + hot * 0.5), size * 0.145, hot * 2.75, ICE, 0.88)
        glow(s, (px, py + hot * 0.18), size * 0.086, hot * 1.62, (153, 236, 255))
        if arrive > 0.45:
            for i in range(12):
                a = (t * 1.3 + i / 12) % 1
                puff(
                    s,
                    px + size * (a * 0.32) * cos(i * 9.38),
                    ground - size * a * 0.088,
                    size * (0.11 + 0.17 * a),
                    0.69 * (1 - a) * arrive * (1 - depart),
                    (186, 167, 133),
                )
    center(s, art.sprite("lander", color, 0, size), (x, y))
    for u, v in ((-0.304, 0.158), (0.076, 0.19)):
        glow(s, (x + size * u, y + size * v), size * 0.18, size * 0.102, ICE, 0.81)
        star(s, (x + size * u, y + size * v), ICE, 0.88, size / 224)


def group_count(initial, remaining):
    if not initial:
        return 0
    return (remaining * min(initial, 12) + initial - 1) // initial


def position(width, height, index, side, front, deployment, drift):
    """Project the same group for drawing, walking and the moment it falls."""
    row = (2, 0, 1)[index % 3]
    column = index // 3
    x_offset = (0.085, 0.075, 0.102)[row] + column * (0.051, 0.057, 0.063)[row] + 0.010 * cos(index * 4.68)
    y = (0.578, 0.724, 0.90)[row] + 0.019 * sin(index * 19.3 + side)
    size = round(min(width * 0.135, height * 0.313) * (0.54, 0.77, 0.94)[row])
    if side:
        x = min(0.956, front + x_offset + 0.084 * (1 - drift))
        progress = 1.0
    else:
        progress = ease((deployment - 0.075 * column) / (1 - 0.075 * column))
        x = (front - x_offset) * progress + (0.30 - 0.052 * column + 0.012 * row) * (1 - progress)
        y = 0.692 + (y - 0.692) * (0.55 + 0.45 * progress)
    return round(x * width), round(y * height), size, progress


def formation(s, army, side, start, count, front, deploy, drift, t, walking, returning):
    """Stagger three rows in perspective. A figure stands for a group in large battles."""
    model = art.chassis(army.race)
    poses = []
    direction = -1 if side or returning else 1
    w, h = s.get_size()
    for i in range(group_count(start, count)):
        x, y, size, progress = position(w, h, i, side, front, deploy, drift)
        if progress <= 0:
            continue
        # Walking phase tracks distance, including walking backwards on a retreat.
        frame = round(x * direction / size * 34 + i * 7) % 16 if walking else 0
        if model == "orb":
            frame = (round(t * 19) + i * 7) % 16
        body = art.sprite(model, army.color, direction < 0, size, frame)
        shadow = art.shadow(round(size * 0.68), round(size * 0.115))
        if progress < 0.065:
            alpha = round(255 * ease(progress / 0.065))
            body, shadow = body.copy(), shadow.copy()
            body.set_alpha(alpha)
            shadow.set_alpha(alpha)
        center(s, shadow, (x + size * 0.034, y))
        foot = 0.85 if model == "swarm" else 0.91
        r = body.get_rect(midtop=(x, round(y - size * foot)))
        poses.append(
            (
                y,
                body,
                r,
                (x + round(direction * size * 0.14), round(y - size * (0.33 if model == "swarm" else 0.51))),
                size,
            )
        )
    return poses


def crossfire(s, units, armies, phase, index):
    if not all(units):
        return
    for side, group in enumerate(units):
        targets = units[1 - side]
        color = armies[side].color
        for i in range(min(4, len(group))):
            start = i * 0.147 + side * 0.075
            age = (phase - start) / 0.26
            if not 0 <= age < 1:
                continue
            _, _, _, (x, y), size = group[(i + index) % len(group)]
            _, _, _, (tx, ty), _ = targets[(i + index * 2) % len(targets)]
            ty += round(size * 0.054 * cos(i + index))

            def point(u):
                return pt((x + (tx - x) * u, y + (ty - y) * u))

            head, tail = point(age), point(max(0, age - 0.168))
            width = max(1, round(size * 0.023))
            pg.draw.line(s, color, tail, head, width * 2)
            pg.draw.line(s, (255, 247, 213), tail, head, width)
            glow(s, head, 0.65 * size, 0.38 * size, color, 0.93)
            star(s, (x, y), color, 1 - age, size / 52)


def advance(report, t):
    """Interpolate the line between recorded strengths, including the final advance."""
    n = len(report.rounds)
    pos = min(n, max(0, (t - DEPLOY) / interval(report)))

    def line(i):
        a, b = survivors(report, i)
        return 0.5 + 0.135 * (a - b) / max(1, a + b)

    k = int(pos)
    front = line(k) + (line(min(k + 1, n)) - line(k)) * ease(pos - k)
    finish = ease((t - ceasefire(report)) / 1.28)
    if not report.captured:
        return front
    destination = 0.405 if report.cause in ("raid", "mothership_raid") else 0.825
    return front + (destination - front) * finish


def weather(s, biome, t):
    if biome not in ("Ice", "Toxic", "Volcanic", "Desert"):
        return
    w, h = s.get_size()
    color = {
        "Ice": (222, 239, 250),
        "Volcanic": (255, 163, 66),
        "Toxic": (193, 219, 127),
        "Desert": (234, 198, 120),
    }[biome]
    for i in range(70):
        x = (i * 0.618 + t * (0.04 + i % 4 * 0.015)) % 1
        y = (i * 0.297 + t * (0.137 if biome == "Ice" else -0.067) + 0.019 * sin(t + i)) % 1
        if biome == "Ice" or y > 0.28:
            pg.draw.circle(s, color, pt((w * x, h * y)), 1 + int(i % 11 == 0 and w >= 1300))


def draw(s, report, armies, biome, seed, time, *, plan=False):
    """Draw into the clipped, device-pixel field only. Never mutate the campaign."""
    mobile = report.cause in ("boarding", "mothership_raid")
    tomb = report.cause == "tomb"
    transfer = report.captured and report.cause not in ("raid", "mothership_raid")
    w, h = s.get_size()
    scale = min(h, w * 0.38)
    s.blit(art.battlefield((w, h), biome, seed, mobile, tomb, report.defence_bonus > 0), (0, 0))
    t = 0 if plan else time
    end = ceasefire(report)
    after = ease((t - end) / 1.28)
    if not report.colony_razed or after < 0.5:
        if transfer and after > 0.5:
            flag(s, armies[0], time, after * 2 - 1)
        else:
            flag(s, armies[1], time, 1 - after * 2 if transfer or report.colony_razed else 1)
    if tomb:
        glow(s, (0.114 * w, 0.39 * h), 0.27 * w, 0.74 * h, (55, 255, 170), 0.66 + 0.22 * sin(t * 8))
        for i in range(8):
            star(
                s,
                ((0.078 + i * 0.011) * w, (0.56 - (t * 0.32 + 0.31 * i) % 0.35) * h),
                (109, 255, 194),
                0.64,
                scale / 292,
            )
    elif not mobile:
        # Keep the landing plan at an approach pose until an actual order is given.
        lost, _ = transport_losses(report.transports, report.attacker_survivors)
        if not report.rounds and not plan and t >= 2.28:
            lander(s, armies[0].color, 2.24 + 0.03 * sin(t * 3), 0)
            for depth in range(1, min(3, report.transports)):
                lander(s, armies[0].color, time, depth)
        elif after and report.transports > lost:
            # One returning shuttle collects squads that can re-embark.
            lander(s, armies[0].color, min(t - end, 1.66) + 0.036 * sin(t * 3), 0, returning=True)
        elif t < 3.7:
            for depth in reversed(range(min(3, report.transports))):
                lander(s, armies[0].color, time, depth, preview=plan)
    else:
        glow(s, (w * 0.061, h * 0.49), w * 0.22, h * 0.86, armies[0].color, 0.67 + 0.16 * sin(time * 5))
    if report.rounds and not plan:
        for i, (x, y) in enumerate(((0.767, 0.471), (0.932, 0.502), (0.702, 0.382))):
            burn(s, w * x, h * y, t - DEPLOY - 0.47 - i * 1.18, scale * (0.176 if i == 0 else 0.13))
    n = completed_rounds(report, t)
    initial = survivors(report, 0)
    counts = survivors(report, n)
    drift = ease((t - 1.08) / 1.75)
    deploy = max(0, min(1, (t - 1.12) / 1.56))
    front = advance(report, t)
    armies_drawn = []
    for side, army in enumerate(armies):
        appear = 1 if side or plan else deploy
        edge = front
        if plan:
            if not side and not mobile:
                # The landing party is still aboard the ships.
                appear = 0
            elif not side:
                edge = 0.395
        walking = not plan and (1.08 if side else 1.12) < t < end + 1.23
        returning = not side and not transfer and report.captured and t >= end
        troops = formation(
            s, army, side, initial[side], counts[side], edge, appear, drift, time, walking, returning
        )
        armies_drawn.append(troops)
    for _, body, rect, _, _ in sorted(armies_drawn[0] + armies_drawn[1], key=lambda unit: unit[0]):
        s.blit(body, rect)
    step = interval(report)
    if DEPLOY <= t < end:
        pos = (t - DEPLOY) / step
        crossfire(s, armies_drawn, armies, pos % 1, int(pos))
    for i in range(max(0, n - 4), n):
        round_data = report.rounds[i]
        impact = DEPLOY + (i + IMPACT) * step
        if t - impact >= 0.96:
            continue
        line = advance(report, impact)
        previous = survivors(report, i)
        remaining = survivors(report, i + 1)
        for side, loss in enumerate((round_data.attacker_losses, round_data.defender_losses)):
            if not loss:
                continue
            before = group_count(initial[side], previous[side])
            active = group_count(initial[side], remaining[side])
            # Center the impact on a disappearing group. Small losses can
            # reduce the counter while leaving the number of groups unchanged.
            index = active if active < before else (i + side) % before
            x, y, size, _ = position(w, h, index, side, line, 1, 1)
            burst(s, x, y - size * 0.34, t - impact, size * 0.67, i + side * 23)
    if not mobile:
        weather(s, biome, time)
