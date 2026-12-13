"""Empire resource indicators and the galaxy's bottom command bar."""

import pygame as pg

from . import hyperlanes, news
from .branding import draw_atlas_brand
from .galaxy_chrome import GREEN, LIGHT, MIST, RULE, centered, gradient, icon, plate
from .colony_icons import scaled_resource_art
from .display import Canvas
from .empire import summarize_empire
from .treasury import BANKRUPTCY_LIMIT, INTEREST_PERCENT
from .ui import CYAN, GOLD, INK, MUTED, RED, font, shorten, text

NAVIGATION = (
    ("open_empire", "Empire", "open_empire", "empire", "I"),
    ("open_diplomacy", "Diplomacy", "open_diplomacy", "diplomacy", "D"),
    ("open_info", "Info", "open_info", "info", "F1"),
    ("pause", "Menu", "pause", "menu", "Esc"),
    ("open_fleets", "Fleets", "open_fleets", "fleets", "F"),
    ("open_objectives", "Objectives", "open_objectives", "objectives", "V"),
    ("open_news", "Turn news", "open_news", "news", "N"),
)


def resource_card(surface, r, kind, title, value, detail, accent, *, detail_color=MUTED):
    x, width = r.x+11, r.w-22
    detail_width = width
    if kind:
        # On narrow cards leave the entire bottom line available for alerts.
        compact = r.w < 220
        size = 40 if compact else 56
        icon = pg.Rect(r.right-8-size, r.y+5 if compact else r.centery-size//2, size, size)
        width = icon.left-x-8
        if not compact:
            detail_width = width
        if isinstance(surface, Canvas):
            surface.blit_native(scaled_resource_art(kind, max(1, round(size*surface.scale))), icon.topleft)
        else:
            surface.blit(scaled_resource_art(kind, size), icon.topleft)
    text(surface, shorten(title, width, 14, "sans_bold"), (x, r.y+4), 14, accent, "sans_bold")
    value_size = 21 if font(21, "mono_bold").size(value)[0] <= width else 18
    text(surface, shorten(value, width, value_size, "mono_bold"), (x, r.y+22), value_size, INK, "mono_bold")
    text(surface, shorten(detail, detail_width, 14), (x, r.y+49), 14, detail_color)


def card_action(app, key, rect, action, hint):
    app.button(key, "", rect, action, "console_hotspot")
    app.canvas.text_regions.append((rect, hint))


def draw_identity(app, caption):
    surface, r = app.canvas, app.hud_layout.identity
    band = r.unionall(app.hud_layout.cards)
    gradient(surface, band)
    surface.fill(RULE, (0, band.bottom-1, band.w, 1))
    surface.fill(GOLD, (0, band.bottom-1, r.w, 1))
    for slot in app.hud_layout.cards:
        if slot.x:
            surface.fill(RULE, (slot.x, slot.y+14, 1, slot.h-28))
        if slot.y:
            surface.fill(RULE, (slot.x, slot.y, slot.w, 1))
    draw_atlas_brand(surface, r, caption)


def _metric(surface, r, kind, title, value, detail, color, active):
    if active:
        gradient(surface, r, LIGHT)
        surface.fill(GOLD, (r.x, r.bottom-2, r.w, 2))
    margin = 17 if r.w >= 210 else 10 if r.w >= 180 else 7
    size = 34 if r.w >= 210 else 29 if r.w >= 180 else 24
    x = r.x+size+2*margin
    room = r.right-x-8
    art = scaled_resource_art(kind, round(size*surface.scale))
    px = surface.point((r.x+margin+size//2, r.centery))
    pg.Surface.blit(surface, art, art.get_rect(center=px))
    label_color = RED if "DEBT" in title else MIST
    if detail == "Bankruptcy next turn!" and font(14).size(detail)[0] > room:
        detail = "Bankruptcy risk"
    if r.w < 180:
        text(surface, shorten(title, r.w-13, 14, "sans_bold"), (r.x+8, r.y+5), 14, label_color, "sans_bold")
        text(surface, shorten(value, room, 18, "sans_bold"), (x, r.centery-11), 18, INK, "sans_bold")
        text(surface, shorten(detail, r.w-13, 14), (r.x+8, r.bottom-22), 14, color)
        return
    spacing = int(font(14, "sans_bold").size(title)[0]+len(title) < room-8)
    text(surface, shorten(title, room, 14, "sans_bold"), (x, r.centery-24), 14,
         label_color, "sans_bold", spacing)
    available = room-font(14).size(detail)[0]-13
    value_size = next((s for s in (22, 19, 17) if font(s, "sans_bold").size(value)[0] <= available), 16)
    if font(value_size, "sans_bold").size(value)[0] > available:
        # Keep debt, shortages and long stockpiles readable on separate lines.
        text(surface, shorten(value, room, 16, "sans_bold"), (x, r.centery-8), 16, INK, "sans_bold")
        text(surface, shorten(detail, room, 14), (x, r.centery+10), 14, color)
    else:
        amount = text(surface, value, (x, r.centery+8-value_size//2), value_size, INK, "sans_bold")
        left = amount.right+11
        if detail == "Idle" and r.right-left > 45:
            pg.draw.circle(surface, GOLD, (left+1, r.centery+11), 3)
            left += 10
        text(surface, detail, (left, r.centery+3), 14, color)


def draw_galaxy_header(app):
    """Return a live, optional hover report to paint after the map and its controls."""
    game, surface, layout = app.game, app.canvas, app.hud_layout
    report = summarize_empire(game)
    draw_identity(app, game.empire_name)
    unit, plural = ("mothership", "motherships") if game.race_id == "wanderers" else ("colony", "colonies")
    homes = f"{report.colonies} {unit if report.colonies == 1 else plural}"
    bankrupt = game.credits+report.income <= BANKRUPTCY_LIMIT
    income = f"{report.income:+,} CR net / turn"
    budget = (f"{report.gross_income:,} CR gross income. Upkeep {report.maintenance:,} CR, including "
              f"{game.fleet_maintenance():,} CR for ships. Interest {report.interest:,} CR. {income}.")
    if game.credits < 0:
        budget += f" Debt costs {INTEREST_PERCENT}% per turn. Bankruptcy at {BANKRUPTCY_LIMIT:,} CR."
    ledger = [("Gross income", f"{report.gross_income:+,} CR"), ("Upkeep", f"{-report.maintenance:,} CR")]
    if report.interest:
        ledger.append(("Interest", f"{-report.interest:,} CR"))
    if bankrupt:
        ledger.append(("Bankruptcy", "Next turn"))
    ledger.append(("Net per turn", f"{report.income:+,} CR"))

    project = game.technology.project
    active = game.research_state().active
    diverted = sum(hyperlanes.allocations(game, "player").values())
    science = [("Project", project.name if project else "None selected")]
    if diverted:
        science.append(("Hyperlanes", f"{diverted:,} RP"))
    science.append(("Per turn", f"{report.research:+,} RP"))

    def shortage(count):
        return f"{count} local shortage"+("s" if count != 1 else "")

    food = report.food_produced-report.food_consumed
    supply = f"{report.food_produced:,} made / {report.food_consumed:,} used"
    local = shortage(report.food_shortages) if report.food_shortages else "All colonies supplied"
    food_detail = f"{supply} per turn. {local}. Food is supplied locally."
    stocks = f"{game.resources:,} RES stored. {report.resources:+,} RES / turn after fuel used for power generation."

    def show_empire(energy=False):
        if app.screen != "empire":
            app.open_empire()
        if app.screen == "empire":
            app.set_empire_filter("power" if energy and report.energy_shortages else "all")

    def change(n):
        return GREEN if n > 0 else RED if n < 0 else MIST

    hover = None
    slots = iter(layout.cards)

    def card(key, kind, label, amount, detail, color, action, title, rows, link):
        nonlocal hover
        rect = next(slots)
        button = app.button(key, "", rect, action, "chart_region")
        over = app.is_active(button)
        inside = (app.resource_popup and app.resource_popup[0] == key
                  and app.resource_popup[1].collidepoint(app.mouse))
        if (over or inside) and not (app.keyboard_mode or app.dialog or app.map_drag):
            hover = (button, title, rows, link)
        _metric(surface, rect, kind, label, amount, detail, color, over or inside or
                (key == "open_research" and app.screen == "research"))
        return rect

    card("credit_report", "credits", "CREDITS · DEBT" if game.credits < 0 else "CREDITS", f"{game.credits:,}",
         "Bankruptcy next turn!" if bankrupt else f"{report.income:+,} / turn", RED if bankrupt else change(report.income),
         lambda: app.show_resource_detail("Credit budget", budget, "credit_report"), "Credit budget", ledger,
         "Open credit report")
    points = min(game.technology.project_cost, game.technology.progress+game.research) if project else 0
    progress = f"{points:,}/{game.technology.project_cost:,}" if project else f"{game.research:,} RP"
    science.insert(1, ("Banked", f"{game.research:,} RP"))
    research = card("open_research", "research", "RESEARCH", progress,
                    f"{report.research:+,} / turn" if project else "Idle", GREEN if project else GOLD,
                    app.open_research, "Research", science, "Open research  ·  R")
    if active:
        app.technology_info_region(active, research)
    card("food_report", "food", "FOOD", f"{food:+,}", local if report.food_shortages else "/ turn",
         RED if report.food_shortages else MIST,
         lambda: app.show_resource_detail("Food supply", food_detail, "food_report"), "Food supply",
         [("Produced", f"{report.food_produced:,}"), ("Consumed", f"{report.food_consumed:,}"),
          ("Local shortages", str(report.food_shortages))], "Open food report")
    card("resource_report", "resources", "RESOURCES", f"{game.resources:,}", f"{report.resources:+,} / turn",
         change(report.resources), lambda: app.show_resource_detail("Resource stockpile", stocks, "resource_report"),
         "Resources", [("Stored", f"{game.resources:,} RES"), ("After fuel", f"{report.resources:+,} / turn")],
         "Open resource report")
    card("energy_report", "energy", "ENERGY", f"{report.energy_generated:,}",
         shortage(report.energy_shortages) if report.energy_shortages else f"{report.energy_demand:,} needed",
         RED if report.energy_shortages else MIST, lambda: show_empire(True), "Local energy",
         [("Generated", f"{report.energy_generated:,}"), ("Needed", f"{report.energy_demand:,}"),
          ("Local shortages", str(report.energy_shortages))], "View colony power")
    card("population_report", "population", "POPULATION", f"{report.population:,} B", homes, MIST, show_empire,
         "Population", [("Population", f"{report.population:,} B"), (plural.capitalize(), str(report.colonies))],
         "Open empire  ·  I")
    return hover


def draw_resource_popup(app, hover):
    surface = app.canvas
    app.resource_popup = None
    if not hover:
        app.resource_hover = None
        return
    button, title, rows, link = hover
    if not app.resource_hover or app.resource_hover[0] != button.key:
        app.resource_hover = button.key, app.time
    if app.time-app.resource_hover[1] < .25:
        return
    anchor = button.rect
    top = app.hud_layout.chart.top
    rect = pg.Rect(min(anchor.x, surface.get_width()-297), top+6, 290, 92+27*len(rows))
    # Include the short gap so the pointer can travel from the metric to its report.
    hit = pg.Rect(rect.x, top, rect.w, rect.bottom-top)
    app.resource_popup = button.key, hit
    # Tooltips from covered planets or map controls must not replace the report.
    if hit.collidepoint(app.mouse):
        surface.text_regions.clear()
    app.button("details_"+button.key, link, hit, button.action, "chart_region")
    plate(surface, rect, "action", pressed=app.pressed == "details_"+button.key)
    x, right = rect.left+17, rect.right-17
    cx = min(right, max(x, anchor.centerx))
    pg.draw.polygon(surface, (24, 47, 67), [(cx-10, rect.top+1), (cx, top), (cx+10, rect.top+1)])
    text(surface, title.upper(), (x, rect.y+13), 14, GOLD, "sans_bold", 1)
    pg.draw.line(surface, RULE, (x, rect.y+41), (right, rect.y+41))
    for index, (name, value) in enumerate(rows):
        y = rect.y+50+27*index
        last = index == len(rows)-1
        if last:
            pg.draw.line(surface, RULE, (x, y-4), (right, y-4))
        text(surface, name, (x, y), 14, INK if last else MUTED, "sans_bold" if last else "sans")
        color = INK
        if name == "Bankruptcy" or (name == "Local shortages" and value != "0") or (last and value.startswith("-")):
            color = RED
        elif last and value.startswith("+"):
            color = GREEN
        room = right-x-font(14, "sans_bold").size(name)[0]-10
        text(surface, shorten(value, room, 14, "sans_bold"), (right, y), 14, color, "sans_bold", right=True)
    text(surface, link, (x, rect.bottom-30), 14, CYAN)
    icon(surface, "out", (right-6, rect.bottom-21), 17, CYAN)


def draw_galaxy_commands(app, *, compact=False, blocked=None):
    game, surface = app.game, app.canvas
    if compact:
        rects = tuple(pg.Rect(64+i*104, 813, 100, 61) for i in range(7))
    else:
        layout = app.hud_layout
        rects = layout.commands
        y = rects[0].y-1
        gradient(surface, pg.Rect(0, y, layout.size[0], layout.size[1]-y))
        surface.fill(RULE, (0, y, layout.size[0], 1))
        clock = layout.clock
        surface.fill(RULE, (clock.x, clock.y+12, 1, clock.h-24))
        centered(surface, f"YEAR {game.year}", clock.centerx, clock.centery-10, 14, MIST)
        centered(surface, f"Turn {game.turn}", clock.centerx, clock.centery+9, 15)
    unread = news.unread_count(game)
    for index, (key, label, method, symbol, shortcut) in enumerate(NAVIGATION):
        if game.is_observer and key == "open_empire":
            label = "Empires"
        badge = (str(min(unread, 99))+("+" if unread > 99 else "")) if key == "open_news" and unread else ""
        if key == "pause" and (app.fleet_popup or app.map_order_ids or app.route_ship_id is not None or app.sensor_contact_id is not None):
            shortcut = "P"
        rect = rects[index]
        if not compact and rect.x > 1:
            surface.fill(RULE, (rect.x-1, rect.y+15, 1, rect.h-30))
        if key == 'pause' and getattr(app,'campaign_page',None) and app.screen in (
                'research','fleets','diplomacy','colony','exploration','shipyard','fleet','rival','statistics','objectives'):
            key = app.screen+'_pause'
        app.button(key, label, rect, getattr(app, method), "command_dock", enabled=not blocked,
                   icon=symbol, shortcut=shortcut, badge=badge)
    if not compact and layout.galaxy_link is None:
        handoff = game.hotseat and game.hotseat.active == "player" and game.colony_systems("rival")
        subtitle = "Pass to Player 2" if handoff else f"Turn {game.turn+1} · Year {game.year+1}"
        app.button("end_turn", "Pass to P2" if handoff else "End turn", layout.end_turn,
                   app.advance_turn, "command_primary", subtitle=blocked or subtitle, shortcut="E", enabled=not blocked)
