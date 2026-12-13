"""Campaign pages share the chart's resource reports, keyboard targets and command dock."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import lru_cache

import pygame as pg

from . import envoy, galaxy_chrome as chart
from .galaxy_hud import draw_galaxy_commands, draw_galaxy_header, draw_resource_popup
from .galaxy_layout import GalaxyLayout
from .ui import CYAN, GOLD, INK, MUTED, font, shorten, text
from .window_layout import (
    COMPACT_ROWS,
    SINGLE_COLUMN,
    LayoutAxis,
    Pane,
    PanelFlow,
    view_profile,
)

# Forced decisions, tactical play and read-only views have their own navigation.
PAGES = frozenset(
    (
        "research",
        "fleets",
        "planet",
        "production",
        "empire",
        "diplomacy",
        "news",
        "objectives",
        "statistics",
        "specialists",
        "rival",
        "exploration",
        "fleet",
        "colony",
        "shipyard",
        "designer",
        "megastructure",
        "encounters",
        "hyperlane",
    )
)
ACTIVE = {
    "fleet": "fleets",
    "designer": "fleets",
    "rival": "diplomacy",
    "statistics": "diplomacy",
    "specialists": "empire",
}
DARK = (7, 19, 30)
HAIRLINE = (32, 53, 71)
SELECTED = ((21, 58, 81), (13, 36, 55))
GUTTER = 26


@dataclass(frozen=True)
class Page:
    hud: GalaxyLayout
    main: pg.Rect
    side: pg.Rect | None
    logical: tuple
    layout: PanelFlow | None = None


def inspector_width(width):
    return min(455, max(340, width // 4))


def fit(app, screen, available):
    g = app.game
    if screen not in PAGES or not g or g.result or g.is_observer or getattr(app, "combat_simulator", False):
        return None
    width, height = available
    if screen == "diplomacy" and envoy.live(app):
        hud = GalaxyLayout.fit(available, collapsed=True)
        return Page(hud, hud.chart, None, hud.size)
    native = screen in ("fleets", "diplomacy")
    if screen == "research":
        from .research import BRANCHES
        from .research_fields import is_modern

        native = app.research_overview and app.research_mode != "improvements" and is_modern(BRANCHES)
    if screen == "planet" and g.selected_planet is not None and not app.selected_habitat():
        p = g.known_system(g.selected_system).worlds[g.selected_planet]
        native = (
            g.system_visible(g.selected_system)
            and not p.is_gas_giant
            and (p.colonized and p.owner == "player" or not p.colonized and not p.outpost_owner)
        )
    if screen == "empire" or (width >= 1200 and native):
        # The empire directory has its own scrolling rows. Keep its header
        # and dock on screen even when the text scale is at its maximum.
        if screen == "empire":
            hud = GalaxyLayout.fit(available, collapsed=True, collapsed_minimum=264)
        else:
            hud = GalaxyLayout.fit((width, max(900, height)), collapsed=True)
        body = hud.chart.copy()
        side = None
        if width >= 1200 and body.h >= 740:
            sw = inspector_width(width)
            side = pg.Rect(body.right - sw, body.top, sw, body.h)
            body.width -= sw
        return Page(hud, body, side, hud.size)
    return framed(screen, view_profile(app) if app.screen != "pause" else screen, available)


def framed(screen, profile, available):
    """Fit authored pages between the live bars. Keep their original hit coordinates.

    Reflow compact pages using their normal panel boundaries. The two extra panes
    give the HUD its own independent coordinates even on a wrapped page.
    """
    width, height = available
    standard = screen not in ("designer", "planet", "production")
    start = 110 if standard else 0
    base = GalaxyLayout.fit(available, collapsed=True)
    head = base.chart.y + 38
    foot = base.size[1] - base.chart.bottom
    minimum = 900 - start
    if width < 1200:
        body = PanelFlow.build(COMPACT_ROWS.get(profile, SINGLE_COLUMN), (width, 0), profile)
        panes = [p for p in body.panes if p.source.bottom > start]
        # Never crop a pane which spans the normal header boundary.
        origin = min(p.target.y for p in panes)
        panes = [replace(p, target=p.target.move(0, head - origin)) for p in panes]
        end = max(max(p.target.bottom for p in panes), height - foot)
    else:
        end = max(height - foot, head + round(minimum * 0.79))
        panes = [
            Pane(
                pg.Rect(0, start, 1440, minimum),
                pg.Rect(0, head, width, end - head),
                LayoutAxis(1440, width, 36, 36),
            )
        ]
    hud = GalaxyLayout.fit((width, end + foot), collapsed=True)
    # The original page occupies logical y=0..899. Bands map back to their
    # native slots without changing the existing worker, queue or designer maths.
    for y, dest, length in ((900, 0, head), (900 + head, end, foot)):
        panes.append(
            Pane(pg.Rect(0, y, 1440, length), pg.Rect(0, dest, width, length), LayoutAxis(1440, width))
        )
    layout = PanelFlow(tuple(panes), hud.size)
    return Page(hud, hud.chart, None, (1440, 900 + head + foot), layout)


@contextmanager
def native_bars(app):
    surface = app.canvas
    if surface.layout is None:
        yield
        return
    mouse = app.mouse
    start, tech = len(app.buttons), len(app.technology_regions)
    if mouse != (-1, -1):
        app.mouse = tuple(map(round, surface.layout.place(mouse)))
    try:
        with surface.native_space():
            yield
    finally:
        app.mouse = mouse
    for b in app.buttons[start:]:
        b.rect = surface.source_slot(b.rect)
    for i in range(tech, len(app.technology_regions)):
        key, rect = app.technology_regions[i]
        app.technology_regions[i] = key, surface.source_slot(rect)


def section_title(app, title):
    """Retain the module name after the map link on secondary pages."""
    with native_bars(app):
        r = app.hud_layout.chart
        app.canvas.fill(chart.RULE, (178, r.y + 10, 1, 19))
        label(app.canvas, title, 196, r.y + 19, 14, chart.MIST, "sans_bold", width=r.w - 210)


def bars(app):
    from .campaign_navigation import blocked_reason, return_to_galaxy

    with native_bars(app):
        hud = app.campaign_page.hud
        hover = draw_galaxy_header(app)
        blocked = blocked_reason(app)
        draw_galaxy_commands(app, blocked=blocked)
        if not envoy.live(app):
            app.button(
                "galaxy_map",
                "Galaxy map",
                (13, hud.chart.y + 2, 166, 35),
                lambda: return_to_galaxy(app),
                "chart_back",
                shortcut="G",
                enabled=not blocked,
            )
        draw_resource_popup(app, hover)


def label(s, message, x, y, size=17, color=INK, family="sans", *, width=None, right=False):
    if width is not None:
        message = shorten(str(message), width, size, family)
    return text(s, message, (x, y - font(size, family).get_height() // 2), size, color, family, right=right)


def cap(s, message, x, y, color=chart.MIST):
    return text(s, message.upper(), (x, y - 9), 14, color, "sans_bold", 1)


def rule(s, x, y, w, color=chart.RULE):
    if w > 0:
        s.fill(color, (x, y, w, 1))


def meter(s, x, y, w, ratio, color=CYAN, h=5):
    s.fill((40, 64, 84), (x, y, w, h))
    if ratio > 0:
        s.fill(color, (x, y, round(w * min(1, ratio)), h))


def section(s, message, x, y, w):
    r = cap(s, message, x, y, GOLD)
    rule(s, r.right + 14, y, x + w - r.right - 14)


def heading(app, title, *, back=None):
    page, s = app.campaign_page, app.canvas
    r = page.main
    if back:
        key, name, action = back
        app.button(key, name, (183, r.y + 2, 166, 35), action, "chart_back")
    label(s, title, GUTTER, r.y + 83, 40, INK, "title", width=r.w - 60)
    rule(s, GUTTER, r.y + 114, r.w - 2 * GUTTER)
    if page.side:
        chart.gradient(s, page.side, chart.PANEL)
        s.fill(chart.RULE, (r.right, r.y, 1, r.h))
    return r, page.side


def tab(app, key, title, rect, symbol, action, selected):
    from .console_theme import draw_console_icon

    s, r = app.canvas, pg.Rect(rect)
    b = app.button(key, title, r, action, "chart_region", icon=symbol)
    if selected or app.is_active(b):
        chart.gradient(s, r, chart.LIGHT if selected else chart.BAR)
        s.fill(CYAN, (r.x, r.bottom - 3, r.w, 3 if selected else 1))
    color = CYAN if selected else chart.BLUE
    if symbol in chart.ICONS:
        chart.icon(s, symbol, (r.x + 21, r.centery), 21, color)
    else:
        draw_console_icon(s, symbol, (r.x + 9, r.centery - 12), 24, color)
    label(s, title, r.x + 41, r.centery, 16, INK if selected else MUTED, "sans_bold", width=r.w - 46)


def row(s, r, selected=False, hover=False):
    chart.gradient(s, r, SELECTED if selected else chart.LIGHT if hover else chart.PANEL, horizontal=True)
    if selected:
        s.fill(CYAN, (r.x, r.y, 4, r.h))
    rule(s, r.x, r.bottom - 1, r.w, HAIRLINE)


@lru_cache(maxsize=12)
def scaled_art(source, size):
    return pg.transform.smoothscale(source, size)


def artwork(surface, source, rect):
    """Fit the selected item without resampling the same artwork on each frame."""
    dest = source.get_rect().fit(surface.rect(rect))
    pg.Surface.blit(surface, scaled_art(source, dest.size), dest)


def stars(s, r):
    from .system_art import inspect_sky

    dest = s.rect(r)
    pg.Surface.blit(s, inspect_sky(dest.size), dest)


def button(app, key, title, r, action, symbol="", *, enabled=True):
    return app.button(key, title, r, action, "chart_action", icon=symbol, enabled=enabled)


@lru_cache(maxsize=3)
def shaded_sky(size):
    from .system_art import inspect_sky

    image = inspect_sky(size).copy()
    image.blit(
        chart._gradient(size, ((161, 168, 180), (107, 123, 143)), False),
        (0, 0),
        special_flags=pg.BLEND_RGB_MULT,
    )
    return image


def background(app):
    """Tile a bounded star field on tall, scrollable pages."""
    s = app.canvas
    r = app.campaign_page.hud.chart
    dest = pg.Rect(0, round(r.y * s.scale), s.pixel_size[0], round(r.height * s.scale))
    # Limit the size of the background texture on scrollable, large-text pages.
    image = shaded_sky((dest.w, min(dest.h, round(dest.w * 0.75))))
    for y in range(dest.y, dest.bottom, image.get_height()):
        pg.Surface.blit(s, image, (0, y), (0, 0, dest.w, dest.bottom - y))
