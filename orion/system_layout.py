"""Responsive geometry for a surveyed star. All targets are independent of time."""

from dataclasses import dataclass, replace
from math import ceil

import pygame as pg

from . import motherships, monsters
from .galaxy_layout import GalaxyLayout

DIAMETERS = {"Tiny": 90, "Small": 126, "Medium": 144, "Large": 160, "Huge": 180}


def _columns(width):
    return min(8, max(3, int(width*.84/134)))


def system_layout(worlds, *, with_motherships=False, area=None):
    """Return world, globe center, diameter and clickable globe-plus-caption."""
    if not worlds:
        return []
    if area is None:
        area = pg.Rect(0, 189, 1440, 525-(78 if with_motherships else 0))
    rows = ceil(len(worlds)/_columns(area.w))
    columns = ceil(len(worlds)/rows)
    height = area.h/rows
    results = []
    for i, world in enumerate(worlds):
        row, column = divmod(i, columns)
        count = min(columns, len(worlds)-row*columns)
        step = area.w*.84/count
        if count == 4 and rows == 1:
            # Give the inner pair a little less room to leave space for the colony orbit.
            x = area.x+round(area.w*(.234, .402, .6235, .87)[column])
            width = round(area.w*(.147, .18, .24, .208)[column])
        else:
            x = area.x+round(area.w*.145+(column+.5)*step)
            width = round(step-5)
        width = min(width, 420)
        cap = min(width-22, height-119, 236)
        factor = min(1, cap/200)
        size = 200 if world.is_gas_giant else DIAMETERS[world.size]
        if world.colonized:
            size = min(215, size*1.48)
        diameter = max(30, round(min(cap, size*factor)))
        radius = diameter//2
        top = area.top+round(row*height)
        ideal = round(height*(.485 if column%2 == 0 else .273))
        y = top+max(radius+22, min(ideal, int(height)-radius-97))
        hit = pg.Rect(x-width//2, y-radius-18, width, diameter+105)
        results.append((world, (x, y), diameter, hit))
    return results


@dataclass(frozen=True)
class SystemLayout:
    hud: GalaxyLayout
    space: pg.Rect
    title: pg.Rect
    worlds: pg.Rect
    detail: pg.Rect
    homes: pg.Rect | None
    structure: pg.Rect | None

    @property
    def star(self):
        """Shared endpoint for the camera and the live system view."""
        radius = round(min(self.space.h*.4, self.space.w*.164))
        return (-round(radius*.187), self.space.y+round(self.space.h*.607)), radius

    @classmethod
    def fit(cls, available, game, system):
        width, height = available
        narrow = width < 1040
        # The standard resource header and command bar can wrap independently.
        bar = GalaxyLayout.fit(available, collapsed=True, observer=game.is_observer)
        home_count = len(motherships.visible_at(game, system.id))
        row_count = max(1, ceil(len(system.worlds)/_columns(width)))
        home_h = (135 if width < 900 else 79) if home_count else 0
        structure_h = 81 if system.megastructure else 0
        detail_h = 145 if narrow else 123 if width >= 1360 else 98
        title_h = 122 if width >= 1280 else 108 if width >= 900 else 160
        if width < 900 and motherships.is_wanderer(game) and game.encounters.enabled:
            title_h += 43
        if monsters.known_status(game, system.id) or not game.system_visible(system.id) or game.opponents_at(system.id):
            title_h += 70 if narrow else 54
        minimum = title_h+row_count*245+detail_h+home_h+structure_h
        if bar.chart.h < minimum:
            height = bar.size[1]+minimum-bar.chart.h
            bar = GalaxyLayout.fit((width, height), collapsed=True, observer=game.is_observer)
        top = bar.chart.top
        back = pg.Rect(20, top+11, 161, 37)
        bar = replace(bar, galaxy_link=back)
        detail = pg.Rect(0, bar.chart.bottom-detail_h, width, detail_h)
        space = pg.Rect(0, top, width, detail.top-top-home_h-structure_h)
        title = pg.Rect(0, top, width, title_h)
        worlds = pg.Rect(0, title.bottom, width, space.bottom-title.bottom)
        homes = pg.Rect(0, space.bottom, width, home_h) if home_h else None
        structure = pg.Rect(0, detail.y-structure_h, width, structure_h) if structure_h else None
        return cls(bar, space, title, worlds, detail, homes, structure)
