"""Drawing primitives and native-resolution icon art for the galaxy chart."""
from functools import lru_cache

import pygame as pg

from .ui import ASSETS, CYAN, GOLD, INK, font, shorten, text

MIST = (164, 187, 207)
BLUE = (145, 199, 218)
RULE = (45, 68, 88)
GREEN = (137, 223, 188)
BAR = ((16, 33, 49), (8, 20, 32))
PANEL = ((13, 29, 44), (8, 19, 30))
LIGHT = ((25, 60, 83), (17, 39, 55))
ICONS = ("empire", "diplomacy", "info", "menu", "fleets", "objectives", "news",
         "fit", "center", "radar", "panel", "orbit", "chev", "dchev", "out", "flag",
         "people", "minus", "plus")
WORLD_TILES = ("Barren", "Volcanic", "Terran", "Desert", "Ocean", "Ice", "Gas Giant", "Toxic", "Gaia")
STAR_TILES = ("Yellow dwarf", "Orange dwarf", "Blue star", "Red dwarf", "White star")


@lru_cache(maxsize=3)
def _sheet(filename):
    return pg.image.load(str(ASSETS / "map" / filename))


@lru_cache(maxsize=128)
def _icon(name, size, color, flipped):
    sheet = _sheet("command-icons.svg")
    side = sheet.get_height()
    region = sheet.subsurface(ICONS.index(name)*side, 0, side, side)
    art = pg.transform.smoothscale(region, (size, size))
    art.fill(color, special_flags=pg.BLEND_RGB_MULT)
    return pg.transform.flip(art, True, False) if flipped else art


def icon(surface, name, center, size=20, color=BLUE, *, flipped=False):
    image = _icon(name, max(1, round(surface.scale*size)), tuple(color), flipped)
    pg.Surface.blit(surface, image, image.get_rect(center=surface.point(center)))


@lru_cache(maxsize=48)
def _world(biome, size):
    sheet = _sheet("system-worlds.png")
    side = sheet.get_width()//3
    index = WORLD_TILES.index(biome)
    tile = sheet.subsurface(index%3*side, index//3*side, side, side)
    return pg.transform.smoothscale(tile, (size, size))


def globe(surface, biome, center, size):
    image = _world(biome, max(1, round(size*surface.scale)))
    pg.Surface.blit(surface, image, image.get_rect(center=surface.point(center)))


@lru_cache(maxsize=6)
def _star(kind, size):
    sheet = _sheet("system-stars.png")
    height = sheet.get_height()//len(STAR_TILES)
    tile = sheet.subsurface(0, STAR_TILES.index(kind)*height, sheet.get_width(), height)
    return pg.transform.smoothscale(tile, size)


def star_portrait(surface, kind, rect):
    pixels = surface.rect(rect)
    pg.Surface.blit(surface, _star(kind, pixels.size), pixels, special_flags=pg.BLEND_RGB_ADD)


@lru_cache(maxsize=10)
def _gradient(size, colors, horizontal):
    strip = pg.Surface((2, 1) if horizontal else (1, 2))
    strip.set_at((0, 0), colors[0])
    strip.set_at((1, 0) if horizontal else (0, 1), colors[1])
    return pg.transform.smoothscale(strip, size)


def gradient(surface, rect, colors=BAR, *, horizontal=False):
    pixels = surface.rect(rect)
    pg.Surface.blit(surface, _gradient(pixels.size, colors, horizontal), pixels)


def _corners(r, cut, bevel):
    x, y = r.topleft
    right, bottom = r.right-1, r.bottom-1
    other = cut if bevel else 0
    return [(x+cut, y), (right-other, y), (right, y+other), (right, bottom-cut),
            (right-cut, bottom), (x+other, bottom), (x, bottom-other), (x, y+cut)]


@lru_cache(maxsize=32)
def _plate(size, scale, kind, active, pressed):
    image = pg.Surface(size, pg.SRCALPHA)
    rect = image.get_rect()
    if kind == "primary":
        colors = ((255, 227, 163), (250, 189, 98)) if active else ((249, 210, 135), (228, 166, 86))
        edge = (255, 225, 160)
    elif kind == "tool" and not active:
        colors, edge = ((9, 25, 39), (6, 18, 30)), (76, 102, 123)
    else:
        colors = ((34, 71, 96), (19, 48, 69)) if active else ((24, 47, 67), (12, 26, 40))
        edge = CYAN if active else (80, 116, 142)
    if pressed:
        colors = colors[::-1]
    cut = round(scale*(9 if kind == "primary" else 6))
    points = _corners(rect, cut, kind == "tool")
    pg.draw.polygon(image, "white", points)
    image.blit(_gradient(size, colors, False), (0, 0), special_flags=pg.BLEND_RGB_MULT)
    pg.draw.aalines(image, edge, True, points)
    if kind == "primary":
        rim = max(2, round(scale*3))
        pg.draw.aalines(image, (158, 111, 54), True,
                        _corners(rect.inflate(-2*rim, -2*rim), cut-rim//2, False))
    return image


def plate(surface, rect, kind="action", active=False, pressed=False):
    pixels = surface.rect(rect)
    pg.Surface.blit(surface, _plate(pixels.size, surface.scale, kind, active, pressed), pixels)


def centered(surface, value, x, y, size, color=INK, family="sans_bold", spacing=0):
    width, height = font(size, family).size(str(value))
    left = x-(width+spacing*(len(str(value))-1))//2
    text(surface, value, (left, y-height//2), size, color, family, spacing)


def draw_button(button, surface, active, pressed):
    """Draw the chart controls while retaining normal button keyboard and mouse handling."""
    kind = button.style.removeprefix("chart_")
    if kind == "region":
        return  # The resource, planet or fleet row supplies its own content and highlight.
    r = button.rect
    enabled = button.enabled
    active = enabled and (active or kind == "active")
    x, y = r.centerx, r.centery+int(pressed and enabled)
    fg = INK if enabled else (111, 133, 152)
    tint = CYAN if active else BLUE if enabled else fg
    if button.shortcut:
        hint = f"{button.label}  ·  {button.shortcut}"
        if button.subtitle:
            hint += "   "+button.subtitle
        surface.text_regions.append((r, hint))
    if kind == "back":
        icon(surface, "out", (r.x+17, y), 23, CYAN, flipped=True)
        text(surface, button.label, (r.x+39, y-11), 16, CYAN if active else fg, "sans_bold")
        return
    if kind in ("dock", "camera"):
        if active:
            gradient(surface, r, LIGHT if not pressed else BAR)
            surface.fill(CYAN, (r.x+4, r.bottom-2, r.w-8, 2))
    else:
        plate(surface, r, "tool" if kind == "active" or not enabled else kind, active, pressed)
    if kind == "camera" or button.key == "toggle_inspector":
        icon(surface, button.icon, (x, y), 19, tint, flipped=button.key == "galaxy_planets_previous" or button.label == "Show panel")
    elif kind == "primary":
        size = 16 if r.w >= 165 else 14
        chevron = r.w >= 152
        centered(surface, button.label.upper(), x-10 if chevron else x, y, size, (37, 28, 17) if enabled else fg,
                 spacing=int(chevron))
        if chevron:
            icon(surface, "dchev", (r.right-30, y), 19, (61, 40, 20) if enabled else fg)
    elif kind == "action":
        if button.icon in ICONS and font(14, "sans_bold").size(button.label)[0]+80 <= r.w:
            icon(surface, button.icon, (r.left+22, y), 20, tint)
            icon(surface, "out", (r.right-22, y), 17, tint)
        centered(surface, shorten(button.label, r.w-10, 14, "sans_bold"), x, y, 14, fg)
    else:
        size = 15 if r.w >= 145 else 14
        badge_w = 30 if button.badge else 0
        available = r.w-badge_w-8
        label = button.label
        width = font(size, "sans_bold").size(label)[0]
        if button.icon in ICONS and width+33 <= available:
            icon(surface, button.icon, (x-(width+33+badge_w)//2+10, y), 21, tint)
            x += 16
        elif button.icon in ICONS and width > available:
            icon(surface, button.icon, (x-badge_w//2, y), 21, tint)
            label = ""
        if label:
            centered(surface, label, x-badge_w//2, y, size, fg)
        if button.badge:
            centered(surface, button.badge, r.right-18, y, 14, GOLD)
