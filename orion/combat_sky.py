"""A system-specific horizon. Cache projection and lighting, rotate the surface maps."""

import math
import random
from functools import lru_cache

import numpy as np
import pygame as pg

from . import combat_planets
from . import system_art as art
from .combat_light import glow, make, pixel_region, scale, star
from .ui import ASSETS


def scenery(game):
    battle = game.combat
    system = game.systems[battle.system_id]
    planet = next(
        (combat_planets.planet_for(game, unit) for unit in battle.ships if unit.kind == "missile_base"), None
    )
    if planet is None and game.system_explored(system.id):
        planet = max(
            system.worlds,
            key=lambda p: (p.colonized, p.population, p.name == "Earth", not p.is_gas_giant),
            default=None,
        )
    if planet is None:
        return None, False
    key = (
        "earth"
        if planet.name == "Earth" and system.name == "Sol"
        else "giant"
        if planet.is_gas_giant
        else planet.biome.lower()
    )
    return (key if key in art.SURFACES else "barren"), planet.colonized


@lru_cache(maxsize=1)
def nebula():
    # Bound compositing work independently of the size of the display.
    w, h = 1280, 900

    def plate(name, flipy=False, flipx=False):
        texture = pg.transform.flip(pg.image.load(str(ASSETS / name)), flipx, flipy)
        rgb = pg.transform.smoothscale(texture, (w, h))
        return pg.surfarray.array3d(rgb).swapaxes(0, 1).astype("f")

    z = plate("backgrounds/galaxy-v2.png", True, False)
    x = np.linspace(0, 1, w, dtype="f")[None, :, None]
    y = np.linspace(0, 1, h, dtype="f")[:, None, None]
    z *= 0.6 + 0.35 * x
    z += plate("system/sky.jpg", False, True) * 0.67
    z += plate("backgrounds/galaxy-arm.png", False, True) * 0.36
    z = np.minimum(z, 200) * (0.57 + 0.40 * np.abs(2 * x - 1) + 0.26 * np.abs(2 * y - 1))
    z *= (0.78, 0.93, 1.0)
    z += (2.5, 6.7, 14.4)
    return make(z)


@lru_cache(maxsize=1)
def sky(size, seed):
    w, h = size
    base = pg.transform.smoothscale(nebula(), (w + 32, h + 32))
    rng = random.Random(84001 + seed)
    points = []
    for _ in range(min(1400, w * h // 2600)):
        p = (rng.randrange(w + 32), rng.randrange(h + 32))
        c = rng.choice(((93, 165, 237), (141, 185, 246), (228, 150, 86), (147, 217, 220)))
        if rng.random() < 0.033:
            points.append((p, c, rng.random() * math.tau))
        else:
            pg.draw.aaline(base, scale(c, rng.uniform(0.16, 0.73)), p, (p[0] + 0.4, p[1]))
    return base, points


@lru_cache(maxsize=2)
def projection(key, d):
    y, x = np.mgrid[:d, :d].astype("f")
    x = (x + 0.5) / d + 0.226
    y = (y + 0.5) / d - 1.026
    r = np.hypot(x, y)
    z = np.sqrt(np.clip(1 - r * r, 0, 1))
    lon = np.arctan2(0.82 * x - 0.572 * y, z)
    lat = np.arcsin(np.clip(0.572 * x + 0.82 * y, -1, 1))
    land = art._uv(lon, lat, art._land(key)[1])
    clouds = art._uv(lon, lat, art._mask("cloud")[1]) if key in ("earth", "terran", "ocean", "gaia") else None
    lights = art._uv(lon, lat, art._mask("lights")[1])
    alpha = np.clip((1 - r) * d + 0.5, 0, 1)
    limb = np.clip(0.74 * x - 0.67 * y, 0, 1)
    sun = np.clip((0.55 * x - 0.72 * y - z * 1.41) * 1.48 + 0.06, 0, 1) ** 0.7
    rim = (np.exp(-abs(1 - r) * 58) * 0.79 + np.exp(-abs(1 - r) * 13) * 0.38) * limb
    edge = np.exp(-abs(1 - r) * 110) * limb
    color = np.array(art.SURFACES[key][2], "f")
    shade = art._rgb(((0.135 + 0.54 * sun) * (1 - 0.20 * rim))[..., None] * [255, 255, 255])
    haze = rim[..., None] * 0.81 * color + edge[..., None] * [108, 162, 210] + [1, 4, 11]
    ext = (1 - alpha) * limb * (np.exp(-np.maximum(0, r - 1) * 16) * 0.48 + edge * 0.88)
    atmosphere = art._rgb(ext[..., None] * color * 0.85)
    return (
        land,
        clouds,
        lights,
        shade.convert(),
        art._rgb(haze).convert(),
        atmosphere.convert(),
        (255 * alpha).astype("B"),
        (1 - sun) ** 2,
    )


@lru_cache(maxsize=1)
def horizon(key, lit, d, frame):
    n = min(344, d)
    land, clouds, lights, shade, haze, atmosphere, alpha, night = projection(key, n)
    phase = math.tau * 0.48 + frame * 0.00165
    pixels = art._sample(art._land(key), land, phase)
    world = pg.image.frombuffer(pixels, (n, n), "RGBA").convert_alpha()
    if clouds is not None:
        cover = art._sample(art._mask("cloud"), clouds, math.tau * 0.337 + frame * 0.00225)
        layer = pg.Surface((n, n), pg.SRCALPHA)
        layer.fill((215, 234, 254))
        pg.surfarray.pixels_alpha(layer)[:] = (cover.T * 0.8).astype("B")
        world.blit(layer, (0, 0))
    world.blit(shade, (0, 0), special_flags=pg.BLEND_RGB_MULT)
    if lit:
        light = art._sample(art._mask("lights"), lights, phase)
        world.blit(
            make((light * night)[..., None] * np.array([1.0, 0.71, 0.38], "f")),
            (0, 0),
            special_flags=pg.BLEND_RGB_ADD,
        )
    world.blit(haze, (0, 0), special_flags=pg.BLEND_RGB_ADD)
    pg.surfarray.pixels_alpha(world)[:] = alpha.T
    # Match the display channel order once per texture update, not at every blit.
    return pg.transform.smoothscale(world, (d, d)), pg.transform.smoothscale(atmosphere, (d, d))


def draw(app, area):
    canvas = app.canvas
    dest = pixel_region(canvas, area)
    w, h = dest.get_size()
    motion = app.settings["cinematic_combat"] and app.settings["animated_background"]
    t = app.time if motion else 0
    base, points = sky((w, h), app.game.combat.system_id)
    pan = math.sin(t * 0.19)
    dx, dy = -16 + round(10 * pan), -16 + round(6 * math.cos(t * 0.2))
    dest.blit(base, (dx, dy))
    for (x, y), c, phase in points:
        star(dest, (x + dx, y + dy), c, 0.53 + 0.26 * math.sin(phase + 0.82 * t), 0.63)
    key, lit = scenery(app.game)
    if key is not None:
        d = round(min(w * 0.407, h * 0.686))
        x, y = round(-0.035 * d + pan * 5), h - round(0.935 * d)
        world, air = horizon(key, lit and app.settings["living_environments"], d, round(t * 8))
        dest.blit(world, (x, y))
        dest.blit(air, (x, y), special_flags=pg.BLEND_RGB_ADD)
        sun = (x + d * 0.34, y + d * 0.202)
        color = art.SURFACES[key][2]
        glow(dest, sun, d * 0.37, d * 0.34, color, 0.57, 3.5)
        glow(dest, sun, d * 0.4, d * 0.009, (157, 190, 250), 0.48, 3.3)
        star(dest, sun, (195, 239, 255), 0.83, d / 267)
