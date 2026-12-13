"""Faction liveries, exhaust, damage, selection and live status bars."""

from math import sin

import numpy as np
import pygame as pg

from .combat_light import glow, scale
from .empires import COLORS, PLAYER
from .monsters import MONSTER, MONSTERS


def color_for(app, ship):
    if ship.owner == MONSTER:
        return MONSTERS[ship.kind].color
    color = tuple(app.empire_color(ship.owner))
    if color == COLORS[0]:
        return (98, 214, 255)
    if color == COLORS[1]:
        return (255, 139, 102)
    return color


def paint(src, color):
    """Light existing panels without replacing a ship's fitted modules."""
    col = pg.surfarray.pixels3d(src)
    a = col.astype("f")
    luminance = a[:, :, 0] * 0.31 + a[:, :, 1] * 0.58 + a[:, :, 2] * 0.11
    x, y = np.ogrid[0 : src.get_width(), 0 : src.get_height()]
    u, v = x / src.get_width(), y / src.get_height()
    side = abs(v - 0.5)
    panel = np.clip((a[:, :, 0] - a[:, :, 2] + 8) / 40, 0, 1) * np.clip((luminance - 59) / 64, 0, 1)
    strip = ((side > 0.19) & (side < 0.38)) | ((u > 0.44) & (u < 0.51))
    tint = np.array(color, dtype="f") / 255
    coat = panel * (0.12 + strip * 0.88)
    out = (a * 0.31 + luminance[..., None] * (0.49 + 0.43 * tint)) * (1.13 - 0.26 * v[..., None])
    out *= 1 - coat[..., None] * (1 - tint) * 1.01
    out += (luminance[..., None] / 255) ** 6 * 42
    glowbits = (a[:, :, 2] - a[:, :, 0]) > 18
    out[glowbits] = a[glowbits, 2, None] * tint * 1.12
    col[:] = np.clip(out, 0, 255).astype("B")
    del col
    return src


ENGINE = {
    "battleship": (-0.228, -0.077, 0.077, 0.228),
    "cruiser": (-0.216, 0, 0.216),
    "destroyer": (-0.29, 0.29),
    "carrier": (-0.319, -0.108, 0.108, 0.319),
    "frigate": (-0.25, 0, 0.25),
}


def tail(d, ship, p, art, t, color, velocity=0, display=False):
    if ship.kind in ("missile_base", "mothership") or ship.owner == MONSTER:
        return
    friendly = ship.owner == "player"
    sign = -1 if friendly else 1
    w, h = art.get_size()
    col = tuple(round(255 * (c / 255) ** 1.85) for c in color)
    core = tuple(min(255, c + 34) for c in color)
    k = 1 if display else 1.24
    for idx, v in enumerate(ENGINE.get(ship.kind, (0,))):
        x = p[0] + sign * w * (0.457 if ship.kind != "battleship" else 0.45)
        y = p[1] + h * v
        size = 0.96 + 0.065 * sin(idx * 3 + 9 * t + ship.id)
        span = round(w * (0.16 + velocity * 0.39) * size * k / 2) * 2
        h0 = max(7, w * 0.082)
        glow(d, (x + sign * span * 0.43, y), span * 1.94, h0 * 2.7, col, 0.66, 2)
        glow(d, (x + sign * span * 0.36, y), span * 1.52, h0 * 0.87, col, 0.97, 1.4)
        glow(d, (x + sign * span * 0.19, y), span * 1.04, h0 * 0.38, core, 0.87, 1.7)
        glow(d, (x, y), h0 * 1.61, h0 * 1.3, core, 0.82, 2)
        if not display:
            pg.draw.aaline(d, core, (x, y), (x + sign * span * 0.32, y))


def selection(app):
    """Follow the current action on both the tactical grid and its readouts."""
    battle, effect = app.game.combat, app.combat_animation
    ship = battle.ship(app.combat_ship_id)
    target = battle.ship(app.combat_target_id)
    if effect and effect.kind in ("move", "fire", "launch_projectile"):
        actor = battle.ship(effect.ship_id)
        victim = battle.ship(effect.target_id)
        if actor and actor.owner == PLAYER:
            return actor, victim or target
        if actor:
            return victim or ship, actor
    return ship, target


def condition(ship, effect):
    """Show the previous readout until the animation reaches the ship."""
    damage = effect.pre_impact_damage(ship.id) if effect else None
    if damage is None:
        return ship.hull, ship.shields
    absorbed = (
        effect.absorbed
        if effect.kind == "fire"
        else sum(f.get("absorbed", 0) for f in effect.flights if f["impact"] and f["target_id"] == ship.id)
    )
    return min(ship.hull + damage, ship.max_hull), min(ship.shields + absorbed, ship.max_shields)


def damage_marks(d, ship, p, art, t, hull):
    if hull > 0.4 * ship.max_hull or ship.kind == "missile_base" or ship.owner == MONSTER:
        return
    w, h = art.get_size()
    for i, portion in enumerate((-0.24, 0.12)):
        x = p[0] + round(w * portion)
        y = p[1] + round(h * 0.08 * (-1) ** i)
        pulse = 0.67 + 0.29 * sin(t * 9 + ship.id * 1.7 + i)
        radius = max(2, w * 0.046)
        fissure = [
            (round(x + rx * radius), round(y + ry * radius))
            for rx, ry in ((-1.1, 0.38), (-0.42, -0.33), (-0.06, 0.02), (0.31, -0.42), (1.0, -0.76))
        ]
        pg.draw.lines(d, (50, 35, 34), False, fissure, max(2, round(radius * 0.69)))
        pg.draw.aalines(d, (240, 116, 43), False, fissure[1:4])
        glow(d, (x, y), w * 0.27, w * 0.18, (255, 96, 26), pulse, 2.4)
        glow(d, (x, y), w * 0.075, w * 0.054, (255, 221, 107), pulse)
        for k in range(3):
            phase = (t * 1.8 + i + k / 3) % 1
            q = (x + round(phase * w * 0.11 * sin(k * 7 + i)), y - round(phase * h * 0.31))
            pg.draw.circle(d, scale((254, 167, 84), 1 - phase * 0.65), q, 1)


def brackets(d, r, c, selected=False):
    width = max(1, min(3, r.w // 55))
    span = max(4, min(r.w // 4, r.h // 4, 18))
    corner = min(5, span // 2)
    for x, dx in ((r.left, 1), (r.right, -1)):
        for y, dy in ((r.top, 1), (r.bottom, -1)):
            pg.draw.lines(
                d,
                c,
                False,
                [(x, y + span * dy), (x, y + dy * corner), (x + dx * corner, y), (x + span * dx, y)],
                width,
            )
    if selected:
        x = r.centerx
        pg.draw.polygon(d, c, [(x - 5, r.top + 2), (x + 5, r.top + 2), (x, r.top + 7)])


def readout(d, ship, r, color, hull, shields):
    w = min(r.w - 4, max(20, min(110, round(r.w * 0.45))))
    h = max(2, min(5, round(0.028 * r.h)))
    x = r.centerx - w // 2
    y = r.bottom - h - 2 - (h if ship.max_shields else 0)
    bg = pg.Rect(x - 2, y - 2, w + 4, r.bottom - y + 2)
    pg.draw.rect(d, (4, 12, 22), bg, border_radius=2)
    pg.draw.rect(d, (44, 64, 76), (x, y, w, h))
    if hull > 0:
        pg.draw.rect(d, color, (x, y, max(1, round(w * hull / ship.max_hull)), h))
    if ship.max_shields:
        pg.draw.rect(d, (40, 69, 101), (x, y + h + 1, w, h - 1))
        pg.draw.rect(d, (113, 178, 255), (x, y + h + 1, round(w * shields / ship.max_shields), h - 1))
