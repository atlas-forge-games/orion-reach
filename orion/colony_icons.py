"""Colony and empire HUD pictograms, rasterized at their final display size."""

from functools import lru_cache

import pygame as pg

from .display import Canvas
from .ui import ASSETS, font


# The sheet is four columns wide. Its last cell is a neutral worker in coveralls.
ICON_ORDER = ("population", "credits", "food", "industry", "research", "resources", "energy", "worker")
ICON_COLORS = {
    "population": (135, 211, 250), "credits": (245, 204, 106),
    "food": (153, 215, 121), "industry": (126, 207, 220),
    "research": (185, 164, 242), "resources": (239, 163, 112),
    "energy": (251, 220, 106), "worker": (244, 241, 230),
}


@lru_cache(maxsize=1)
def _sheet():
    try:
        return pg.image.load(str(ASSETS / "resources" / "colony-icons.png"))
    except (OSError, pg.error):
        return None


@lru_cache(maxsize=len(ICON_ORDER))
def resource_art(kind):
    row, col = divmod(ICON_ORDER.index(kind), 4)
    sheet = _sheet()
    if sheet is not None:
        cell = sheet.get_width() // 4
        return sheet.subsurface((col * cell, row * cell, cell, cell))

    # Older installs can still display their individual resource illustrations.
    try:
        legacy = pg.image.load(str(ASSETS / "resources" / f"{kind}-v1.png"))
        return pg.transform.smoothscale(legacy, (192, 192))
    except (OSError, pg.error):
        art = pg.Surface((64, 64), pg.SRCALPHA)
        if kind in ("population", "worker"):
            centers = ((16, 29), (48, 29), (32, 24)) if kind == "population" else ((32, 24),)
            for x, y in centers:
                pg.draw.circle(art, ICON_COLORS[kind], (x, y-8), 7)
                pg.draw.ellipse(art, ICON_COLORS[kind], (x-11, y+1, 22, 24))
        else:
            units = {"credits": "CR", "food": "F", "industry": "IND", "research": "RP",
                     "resources": "RES", "energy": "E"}
            mark = font(25, "sans_bold").render(units[kind], True, ICON_COLORS[kind])
            art.blit(mark, mark.get_rect(center=(32, 32)))
        return art


@lru_cache(maxsize=192)
def scaled_resource_art(kind, pixels, tint=None):
    icon = pg.transform.smoothscale(resource_art(kind), (pixels, pixels))
    if tint is not None:
        icon.fill((*tint, 255), special_flags=pg.BLEND_RGBA_MULT)
    return icon


def draw_icon(surface, kind, center, size, *, tint=None):
    box = pg.Rect(0, 0, size, size)
    box.center = center
    bounds = surface.rect(box) if isinstance(surface, Canvas) else box
    pixels = min(bounds.size)
    if pixels > 0:
        icon = scaled_resource_art(kind, pixels, tint)
        pg.Surface.blit(surface, icon, icon.get_rect(center=bounds.center))
