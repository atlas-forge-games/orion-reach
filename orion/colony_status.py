"""Colony infrastructure, ground forces and administration on the planet overview."""

import pygame as pg

from . import administration, campaign_navigation, specialists
from .accession_view import open_panel as open_populations
from .ground_combat import forces, training_limit, training_rate
from .model import PLAYER
from .ui import CYAN, GOLD, INK, LINE, MUTED, font, shorten, text, wrapped_lines


def draw_summary(surface, rect, planet, bonuses, live):
    if getattr(surface, "layout", None):
        bounds = surface.slot(rect)
        with surface.native_space():
            return draw_summary(surface, bounds, planet, bonuses, live)
    rect = pg.Rect(rect)
    pg.draw.line(surface, LINE, rect.topleft, rect.bottomleft)
    x, y = rect.x+12, rect.y
    width = max(1, rect.right-x)
    defence = forces(planet, bonuses)
    slots = f"{len(planet.buildings)} buildings · {len(planet.building_projects)} reserved / {planet.building_capacity} slots"
    ground = f"{defence.garrison} garrison + {defence.militia} militia · {defence.defence_bonus:+}% firepower"
    extra = ""
    if not live:
        extra = "Last observed"
    elif limit := training_limit(planet, bonuses):
        extra = f"Barracks +{training_rate(planet, bonuses):g}/turn, limit {limit}"
    # Reserve room for both headings and the barracks or survey note. Long values
    # wrap in a narrow pane and retain their full text on hover if abbreviated.
    size = 16 if width >= 290 else 14
    line_height = font(size).get_height()
    heading_height = font(14, "mono").get_height()
    slot_lines = wrapped_lines(slots, width, size)
    ground_lines = wrapped_lines(ground, width, size)
    available = max(2, (rect.h-2*heading_height-6-(line_height if extra else 0))//line_height)
    slot_count = min(len(slot_lines), available-1)
    ground_count = min(len(ground_lines), available-slot_count)
    ground_height = heading_height+ground_count*line_height+(font(14).get_height() if extra else 0)
    ground_y = max(y+heading_height+slot_count*line_height+6, min(rect.centery, rect.bottom-ground_height))
    for heading, lines, count, y in (("BUILDING SLOTS", slot_lines, slot_count, rect.top),
                                    ("GROUND DEFENSE", ground_lines, ground_count, ground_y)):
        text(surface, shorten(heading, width, 14, "mono"), (x, y), 14, MUTED, "mono")
        y += heading_height
        for line in lines[:count-1]:
            text(surface, line, (x, y), size, CYAN)
            y += line_height
        text(surface, shorten(" ".join(lines[count-1:]), width, size), (x, y), size, CYAN)
    if extra:
        text(surface, shorten(extra, width, 14), (x, ground_y+heading_height+ground_count*line_height), 14, MUTED)


def draw_strain_bar(surface, rect, total):
    if getattr(surface, "layout", None):
        bounds = surface.slot(rect)
        with surface.native_space():
            return draw_strain_bar(surface, bounds, total)
    rect = pg.Rect(rect)
    label = "Strain"
    text(surface, label, (rect.centerx-font(16).size(label)[0]//2, rect.y+6), 16, INK)
    track = pg.Rect(rect.x+12, rect.bottom-20, max(5, rect.w-24), 9)
    pg.draw.rect(surface, (98, 124, 137), track, border_radius=3)
    inside = track.inflate(-2, -2)
    pg.draw.rect(surface, (6, 16, 24), inside, border_radius=2)
    if total > 0 and administration.MAX_STRAIN > 0:
        fill = inside.copy()
        fill.w = max(1, round(inside.w*min(1, total/administration.MAX_STRAIN)))
        pg.draw.rect(surface, GOLD, fill, border_radius=2)


def footer_rects(surface):
    # Compact views flow the left and right footer groups onto separate rows.
    # Use the actual Galaxy map edge when the two groups share a row.
    area = surface.slot((24, 820, 772, 54))
    layout = surface.layout
    galaxy, _ = campaign_navigation.rects(layout.size if layout else surface.get_size())
    if area.top < galaxy.bottom and galaxy.top < area.bottom:
        area.w = min(area.w, galaxy.left-12-area.left)
    gap = 8
    room = area.w-3*gap
    edges = [0, round(room*.19), round(room*.49), round(room*.70), room]
    return [surface.source_slot(pg.Rect(area.x+edges[i]+i*gap, area.y, edges[i+1]-edges[i], area.h))
            for i in range(4)]


def draw_footer(app, system, planet, live, rects=None):
    surface, game = app.canvas, app.game
    strain_rect, leader_rect, population_rect, specialist_rect = rects or footer_rects(surface)
    owned = planet.owner == PLAYER and live
    show_strain = owned or (live and game.is_observer)
    if show_strain:
        app.button("planet_strain", "", strain_rect, app.show_strain_info)
        draw_strain_bar(surface, strain_rect, game.strain_report(planet).total)
    if owned:
        staff = specialists.employed(game)
        leader = next((p for p in staff if p.spec.role == "leader" and
                       (p.system_id, p.planet_id) == (system.id, planet.id)), None)

        def open_leader():
            app.open_specialists()
            app.specialist_set_tab("hired")
            if leader:
                from .specialist_view import PAGE_SIZE
                app.specialist_page = staff.index(leader)//PAGE_SIZE
                app.specialist_select(leader.id)

        label = "Leader · None assigned"
        detail = ""
        if leader:
            label, detail = leader.spec.name, f"Leader · Level {leader.level}"
        elif font(17).size(label)[0]+24 > surface.slot(leader_rect).w:
            label, detail = "Leader", "None assigned"
        app.button("planet_leader", label, leader_rect, open_leader, subtitle=detail)
        if leader:
            from .specialist_art import draw_portrait
            bounds = surface.slot(leader_rect)
            text_width = max(font(17).size(label)[0], font(14).size(detail)[0])
            if bounds.w >= text_width+68:
                portrait = pg.Rect(bounds.right-48, bounds.centery-20, 40, 40)
                draw_portrait(surface, leader.spec, surface.source_slot(portrait))
    else:
        population_rect = leader_rect if show_strain else strain_rect
    app.button("planet_populations", "Populations", population_rect,
               lambda: open_populations(app, system.id, planet.id))
    if owned:
        visitors = len(specialists.visitors(game))
        count = f"{visitors} visitor" if visitors == 1 else f"{visitors} visitors"
        label = f"Specialists · {count}"
        stacked = font(17).size(label)[0]+24 > surface.slot(specialist_rect).w
        app.button("planet_specialists", "Specialists" if stacked else label, specialist_rect,
                   app.open_specialists, subtitle=count if stacked else "")
