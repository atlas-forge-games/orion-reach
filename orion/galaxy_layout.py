"""Geometry shared by the strategic chart, its controls and pointer input."""
from dataclasses import dataclass

import pygame as pg


def split_row(left, top, width, height, count, gap):
    usable = width-gap*(count-1)
    return tuple(pg.Rect(left+i*gap+round(usable*i/count), top,
                         round(usable*(i+1)/count)-round(usable*i/count), height)
                 for i in range(count))


def _header(width, observer):
    if observer:
        # The read-only dashboard has five statistics and its own captions.
        columns = 6 if width >= 1150 else 3 if width >= 640 else 2
        return tuple(slot for i in range(6//columns)
                     for slot in split_row(0, i*78, width, 78, columns, 0))
    if width >= 1150:
        brand = min(304, width//5)
        height = 67 if width >= 1360 else 76
        return (pg.Rect(0, 0, brand, height), *split_row(brand, 0, width-brand, height, 6, 0))
    # Keep the six metrics in reading order when a larger UI scale wraps them.
    if width >= 800:
        return (*split_row(0, 0, width, 64, 4, 0), *split_row(0, 64, width, 64, 3, 0))
    columns = 3 if width >= 630 else 2
    return (pg.Rect(0, 0, width, 55),
            *(slot for i in range(6//columns) for slot in split_row(0, 55+i*62, width, 62, columns, 0)))


def _commands(width, top, height, system_view):
    """The year and current turn sit immediately to the left of the primary action."""
    rows = 2 if height > 80 else 1
    row_h = height//rows
    y = top+height-row_h
    end_w = 192 if width >= 1280 else 157 if width >= 800 else 134
    end = pg.Rect(width-18-end_w, y+8, end_w, row_h-16)
    clock_w = 120 if width >= 1280 else 102
    clock = pg.Rect(end.left-clock_w, y+1, clock_w, row_h-2)
    back = pg.Rect(clock.x-150, end.y, 146, end.h) if system_view else None
    limit = (back or clock).left
    if rows == 2:
        first = 5 if system_view else 4
        dock = split_row(0, top+1, width, row_h-2, first, 2)
        dock += split_row(0, y+1, limit, row_h-2, 7-first, 2)
    else:
        # Give longer captions a little more width without shrinking hit targets.
        weights = (17, 19, 14, 15, 16, 19, 19)
        breaks = [round(limit*sum(weights[:n])/sum(weights)) for n in range(8)]
        dock = tuple(pg.Rect(left+1, y+1, right-left-2, row_h-2)
                     for left, right in zip(breaks, breaks[1:]))
    return dock, end, clock, back


@dataclass(frozen=True)
class GalaxyLayout:
    size: tuple
    identity: pg.Rect
    cards: tuple
    chart: pg.Rect
    inspector: pg.Rect | None
    commands: tuple
    end_turn: pg.Rect
    clock: pg.Rect
    galaxy_link: pg.Rect | None

    @classmethod
    def fit(cls, available, *, collapsed=False, system_view=False, observer=False, collapsed_minimum=375):
        width, height = available
        slots = _header(width, observer)
        top = slots[-1].bottom
        stacked = width < 1120 and not collapsed
        dock_h = 116 if width < (1330 if system_view else 1120) else 63
        chart_w = width if stacked or collapsed else width-330
        extra = 600 if stacked else 0
        if stacked:
            min_chart_h = max(375, round(chart_w*.52))
        else:
            min_chart_h = collapsed_minimum if collapsed else 574
        footer = max(height-dock_h, top+min_chart_h+extra)
        chart = pg.Rect(0, top, chart_w, footer-top-extra)
        inspector = None
        if stacked:
            inspector = pg.Rect(0, chart.bottom, width, extra)
        elif not collapsed:
            inspector = pg.Rect(chart.right, top, width-chart_w, chart.h)
        return cls((width, footer+dock_h), slots[0], slots[1:], chart, inspector,
                   *_commands(width, footer, dock_h, system_view))

    @property
    def camera_tools(self):
        r = self.chart
        return pg.Rect(r.x+18, r.y+16, 199, 35)

    @property
    def panel_toggle(self):
        r = self.chart
        return pg.Rect(r.right-54, r.y+16, 37, 35)

    @property
    def sensors(self):
        toggle = self.panel_toggle
        return pg.Rect(toggle.x-122, toggle.y, 113, toggle.h)

    @property
    def order_strip(self):
        r = self.chart
        return pg.Rect(r.x+8, r.bottom-52, min(r.w-16, 595), 44)


DEFAULT_LAYOUT = GalaxyLayout.fit((1440, 900))
