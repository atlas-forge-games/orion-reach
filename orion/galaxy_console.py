"""Frame the galaxy's secondary panels without changing other screens."""

import pygame as pg

from .console_theme import console_frame, console_row, draw_console_button
from .galaxy_chrome import PANEL, RULE as DIVIDER, gradient
from .ui import GOLD, shorten, text


def console_panel(surface, rect, *, accent=DIVIDER):
    r = pg.Rect(rect)
    gradient(surface, r, PANEL)
    surface.fill(accent, (r.x, r.y, 1, r.h))
    surface.fill(DIVIDER, (r.x, r.bottom-1, r.w, 1))


def header_plate(surface, rect, label, *, color=GOLD):
    r = pg.Rect(rect)
    text(surface, shorten(label, r.w-16, 14, "sans_bold"), (r.x+11, r.y+11), 14, color, "sans_bold")
    gradient(surface, (r.x+11, r.bottom+9, min(r.w-11, 150), 1), (color, PANEL[0]), horizontal=True)


__all__ = (
    "DIVIDER", "console_frame", "console_panel", "console_row",
    "draw_console_button", "header_plate",
)
