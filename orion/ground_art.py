"""Static scenery and original Cycles sprite atlases for the invasion theatre."""

import random
from functools import lru_cache

import numpy as np
import pygame as pg

from .building_art import building_sprite
from .colony_life_art import _apartment
from .colony_scene import landscape
from .combat_light import center, glow, make, pt, star
from .planet_surface_art import load_surface_art
from .race_art import draw_race_emblem
from .system_art import _limb, _still_globe
from .ui import ASSETS


def chassis(race):
    if race in ("kharuun", "lithar", "varkesh"):
        return "heavy"
    if race in ("skirr", "xenonflora"):
        return "swarm"
    if race in ("aetheri", "remnant", "nexus"):
        return "orb"
    return "scout"


@lru_cache(maxsize=5)
def atlas(model):
    return pg.image.load(str(ASSETS / "ground" / (model + ".png"))).convert_alpha()


@lru_cache(maxsize=320)
def sprite(model, color, side, size, frame=0):
    """Use blue paint coverage as the team mask, retaining white armor and shadows."""
    source = atlas(model)
    if model != "lander":
        cell = source.get_width() // 4
        source = source.subsurface((frame % 4 * cell, frame // 4 * cell, cell, cell))
    out = pg.transform.smoothscale(source, (size, size))
    pixels = pg.surfarray.pixels3d(out)
    rgb = pixels.astype("f")
    blue = np.maximum(0, rgb[..., 2] - rgb[..., 0] - 12) / 180
    pixels[:] = np.clip(rgb + blue[..., None] * (np.asarray(color, dtype="f") - (32, 132, 229)), 0, 255)
    del pixels
    return pg.transform.flip(out, True, False) if side else out


@lru_cache(maxsize=48)
def shadow(width, height):
    s = pg.Surface((width, height), pg.SRCALPHA)
    for i in range(5):
        pg.draw.ellipse(s, (4, 9, 17, 26 + 25 * i), s.get_rect().inflate(-width * i // 8, -height * i // 8))
    return s


def hangar(s, rng):
    """Open observation bays, a planet beyond the atmospheric curtain and a deck."""
    w, h = s.get_size()
    s.fill((4, 10, 23))
    glow(s, (0.58 * w, 0.24 * h), w, h * 1.6, (37, 80, 148))
    for _ in range(w // 3):
        value = rng.randrange(70, 224)
        s.set_at((rng.randrange(w), rng.randrange(h // 2)), (value, value, 255))
    diameter = round(0.98 * h)
    planet = pg.transform.smoothscale(_still_globe("terran", 304, 1.3, 1.41, True), (diameter, diameter))
    pg.surfarray.pixels_alpha(planet)[:] = _limb(diameter)
    center(s, planet, (0.30 * w, 0.565 * h))
    glow(s, (0.30 * w, 0.066 * h), h * 0.87, h * 0.12, (26, 95, 160))
    for i in range(7):
        x = i * w / 6
        pg.draw.lines(
            s,
            (20, 33, 54),
            False,
            [(x - 0.04 * w, 0), (x, 0.10 * h), (x, 0.34 * h), (x - 0.04 * w, 0.43 * h)],
            round(h * 0.08),
        )
        pg.draw.line(s, (92, 163, 206), (x - h * 0.022, 0.10 * h), (x - h * 0.022, 0.34 * h), 2)
        star(s, (x, 0.11 * h), (67, 174, 255), size=h / 220)
    pg.draw.rect(s, (40, 62, 80), (0, 0.4 * h, w, h))
    for i in range(-10, 11):
        pg.draw.line(s, (13, 24, 34), (0.5 * w + i * 0.045 * w, 0.40 * h), (0.5 * w + i * 0.15 * w, h), 3)
    for y in (0.40, 0.46, 0.54, 0.66, 0.82):
        pg.draw.line(s, (18, 30, 43), (0, y * h), (w, y * h), 4)
        pg.draw.line(s, (103, 140, 166), (0, y * h + 3), (w, y * h + 3))
    for i in range(24):
        x = i * w / 24
        pg.draw.line(s, (144, 228, 255), (x, 0.4 * h), (x + w / 34, 0.4 * h), 3)
        glow(s, (x, 0.4 * h), w / 10, h * 0.19, (39, 114, 197), 0.76)


def terrain(s, biome, seed):
    w, h = s.get_size()
    source = load_surface_art(biome)
    if source is None:
        s.blit(landscape(biome, seed, (w, h), True), (0, 0))
        return
    # Retain sky and foreground on ultrawide displays. A narrow window can
    # crop the panorama horizontally without turning the horizon into a wall.
    sw, sh = source.get_size()
    cw = min(sw, round(sh * w / h))
    crop = source.subsurface(((sw - cw) // 2, 0, cw, sh))
    s.blit(pg.transform.smoothscale(crop, (w, h)), (0, 0))
    # Daylight scatters through the dark limb. Add only the lit crescent to the sky.
    diameter = max(18, round(min(0.125 * h, 0.06 * w)))
    moon = pg.transform.smoothscale(_still_globe("barren", 128, 1.2, 0, False), (diameter, diameter))
    mask = _limb(diameter)
    moon.fill((152, 169, 179), special_flags=pg.BLEND_RGB_MULT)
    pg.surfarray.pixels3d(moon)[mask == 0] = 0
    center(s, moon, (0.398 * w, 0.078 * h), pg.BLEND_RGB_ADD)


def skyline(s, mobile, fortified, rng):
    w, h = s.get_size()
    scale = min(h, w * 0.365)
    if not mobile:
        for i in range(18):
            block = _apartment(i % 4, i % 3 == 0, round(scale * rng.uniform(0.08, 0.15)))
            if block:
                art = block[0]
                s.blit(
                    art, art.get_rect(midbottom=pt(((0.608 + i * 0.024) * w, h * rng.uniform(0.36, 0.44))))
                )
    for key, x, y, extent in (
        ("factory", 0.72, 0.435, 0.189),
        ("research_lab", 0.956, 0.42, 0.202),
        ("headquarters", 0.855, 0.495, 0.355),
        ("administration_centre", 0.964, 0.543, 0.25),
        ("fortifications" if fortified else "barracks", 0.765, 0.542, 0.218),
        ("fusion_plant", 0.909, 0.578, 0.165),
    ):
        size = round(scale * extent)
        art = building_sprite(key, (size, size), mobile)
        box = art.get_rect(midbottom=pt((x * w, y * h)))
        center(s, shadow(box.w, max(4, box.h // 6)), (box.centerx, box.bottom - box.h * 0.06))
        s.blit(art, box)


@lru_cache(maxsize=2)
def battlefield(size, biome, seed, mobile, tomb, fortified):
    """Bake the terrain, atmospheric grade, horizon and city once per location."""
    s = pg.Surface(size)
    w, h = size
    rng = random.Random(seed)
    if mobile:
        hangar(s, rng)
    else:
        terrain(s, biome, seed)
    x = np.linspace(-1, 1, 256, dtype="f")[None, :]
    y = np.linspace(0, 1, 128, dtype="f")[:, None]
    light = 0.97 - 0.33 * x**4 - 0.49 * y**2 - 0.23 * np.exp(-y * 10)
    grade = make(light[..., None] * (197, 218, 249))
    s.blit(pg.transform.smoothscale(grade, size), (0, 0), special_flags=pg.BLEND_RGB_MULT)
    s.fill((2, 6, 14), special_flags=pg.BLEND_RGB_ADD)
    skyline(s, mobile, fortified, rng)
    if tomb:
        size = round(min(0.42 * h, 0.2 * w))
        ruin = building_sprite("space_hub", (size, size))
        s.blit(ruin, ruin.get_rect(midbottom=pt((w * 0.115, h * 0.6))))
    glow(s, (0.085 * w, 0.48 * h), w * 0.72, h, (14, 47, 85), 0.52)
    glow(s, (0.89 * w, 0.38 * h), w * 0.71, h, (106, 48, 17), 0.37)
    return s


@lru_cache(maxsize=20)
def standard(race, color, size):
    flag = pg.Surface((size * 3 // 2, size), pg.SRCALPHA)
    flag.fill(tuple(round(v * 0.76) for v in color))
    for edge in (0, size - 2):
        flag.fill(color, (0, edge, flag.get_width(), 2))
    draw_race_emblem(flag, race, flag.get_rect().center, round(size * 0.44))
    return flag
