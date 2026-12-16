"""Read-only inspection of a ship in the galaxy fleet picker."""

from collections import Counter
from dataclasses import dataclass

import pygame as pg

from .civilisation_art import style

from . import combat, motherships, production
from .colony_view import turn_label
from .console_theme import console_panel
from .designer_info import module_effects
from .fleet_art import ship_portrait
from .galaxy_fleet_icons import visible_course
from .model import Ship
from .ship_fitting import mounts_for
from .ui import CYAN, GOLD, INK, LINE, MUTED, PANEL, panel, shorten, text, wrapped_lines
from .weapons import BEAMS


@dataclass(frozen=True)
class ShipInfo:
    ship: Ship
    subtitle: str
    stats: tuple[tuple[str, str], ...]
    overview: tuple[tuple[str, str], ...]
    equipment: tuple[tuple[str, str], ...]


def equipment_sections(design):
    if design is None:
        return ()
    slots = {m.id: m.name for m in mounts_for(design.kind)}
    levels = dict(design.improvements)
    sections = []
    for (identifier, module), count in Counter(zip(design.modules, design.specs)).items():
        locations = [slots[slot] for slot, fitted in design.mounts if fitted == identifier]
        lines = [" · ".join(locations)] if locations else []
        lines.append(f"Per module · {module.resource_cost:,} RES · {module.work_cost:,} production work")
        power = levels.get(identifier + ":power", 0)
        manufacturing = levels.get(identifier + ":manufacturing", 0)
        if power or manufacturing:
            lines.append(f"Fitted improvements · Power {power} · Manufacturing {manufacturing}")
        lines.extend(module_effects(design.kind, identifier, module))
        sections.append((f"{count}× {module.name}", "\n".join(lines)))
    return tuple(sections)


def describe(app, ship):
    game = app.game
    hull = production.SHIP_TYPES[ship.kind]
    spec = ship.design or hull
    unit = combat.battle_ship(game, ship)
    location = "In transit" if ship.in_transit else f"At {game.system_name(ship.system_id)}"
    show_course = visible_course(app, ship)
    if show_course:
        destination = game.system_name(ship.destination)
        if ship.departure_pending:
            location += f" · Course set for {destination}"
        else:
            location = f"En route to {destination}"
        location += f" · {turn_label(ship.turns_remaining)}"
    subtitle = f"{hull.name} · {game.empire_name_for(ship.owner)} · {location}"
    cost = game.project_price(ship.kind, ship.owner, spec=spec)
    stats = (("Hull", f"{ship.hull:,} / {ship.max_hull:,}"),
             ("Shields", f"{unit.max_shields:,}"),
             ("Volley damage", f"{unit.damage:,}"),
             ("Tactical movement", f"{unit.movement} cells"),
             ("Build cost", f"{cost:,} RES"),
             ("Upkeep", f"{ship.maintenance:,} CR / turn"))

    weapons = []
    for (identifier, damage, reach), count in Counter(unit.weapons).items():
        beam = BEAMS[identifier]
        shots = count * beam.shots
        weapons.append(f"{count}× {beam.name} · {count * damage} damage in {shots} "
                       f"{'shot' if shots == 1 else 'shots'} · {reach} cells · {beam.accuracy}% base accuracy")
    overview = [("Armament", "\n".join(weapons) or "No mounted weapons")]
    if unit.drone_bays:
        bays = ", ".join(f"{n}× {role}" for role, n in unit.drone_bay_counts.items())
        overview.append(("Drone bays", f"{bays} · {unit.drone_bays * combat.DRONES_PER_BAY} active drones · "
                         f"{unit.drone_reserve} launches per battle"))

    equipment = equipment_sections(ship.design)
    if equipment:
        overview.append(("Installed equipment", " · ".join(name for name, _ in equipment)))

    if ship.habitat is not None:
        overview.append(("Mobile colony", f"{ship.habitat.population:,} / {motherships.CAPACITY} billion inhabitants"))
    elif ship.kind == "colony_ship":
        overview.append(("Colony mission", f"Founds a colony with {game.starting_colonists(ship.owner)} billion settlers."))
    elif ship.kind == "outpost_ship":
        overview.append(("Outpost mission", "Deploys a refuelling outpost to extend fleet range."))
    elif ship.kind == "troop_transport":
        overview.append(("Troop transport", "Carries troops for planetary invasions."))
    elif ship.kind == "scout":
        overview.append(("Exploration", "A fleet made up entirely of scouts has double the normal fuel range."))
    cruise = (ship.cruise_speed * (100 + ship.speed_bonus) if show_course
              else production.SHIP_SPEED * (100 + game.ship_speed_bonus(ship.owner, slow=ship.habitat is not None)))
    reach = game.fuel_range(ship.owner, ships=(ship,))
    overview.append(("Operations", f"{reach:g} ly solo fuel range · {cruise:g} ly / turn cruise speed\n"
                     f"{spec.work_cost:,} production work to build"))
    if ship.disabled_turns:
        overview.append(("Disabled", f"Recovers in {turn_label(ship.disabled_turns)}."))
    return ShipInfo(ship, subtitle, stats, tuple(overview), equipment)


def open_at(app, position):
    tile = next((b for b in app.buttons if b.key.startswith("fleet_select_") and b.rect.collidepoint(position)), None)
    if tile is None:
        return False
    ship = next((s for s in app.viewed_fleet() if f"fleet_select_{s.id}" == tile.key), None)
    if ship is None:
        return False
    app.dialog = {"ship_info": describe(app, ship), "info_tab": "overview", "info_page": 0,
                  "return_focus": app.focus}
    app.focus = "dialog_close"
    app.pressed = None
    app.buttons = []
    app.keyboard_mode = False
    return True


def draw(app):
    dialog, surface = app.dialog, app.canvas
    info = dialog["ship_info"]
    width, height = surface.get_size()
    bounds = pg.Rect(0, 0, min(780, width - 28), min(565 if info.equipment else 470, height - 28))
    bounds.center = width // 2, height // 2
    console_panel(surface, bounds, accent=GOLD)
    compact = bounds.h < 450
    pad = 14 if bounds.w < 520 else 24
    left, top = bounds.x + pad, bounds.y
    inner = bounds.w - 2 * pad
    header = 74 if compact else 94
    portrait = pg.Rect(bounds.right - pad - header, top + 6, header, header - 12)
    ship_portrait(surface, portrait, info.ship.kind, app.empire_color(info.ship.owner), design=info.ship.design, race=style(app.game, info.ship.owner))
    title_size = 23 if compact else 30
    title_width = portrait.left - left - 8
    text(surface, "SHIP INFORMATION", (left, top + 6), 13, GOLD, "mono", 1)
    text(surface, shorten(info.ship.name, title_width, title_size, "title"),
         (left, top + (24 if compact else 27)), title_size, INK, "title")
    text(surface, shorten(info.subtitle, title_width, 14), (left, top + header - 22), 14, CYAN)

    columns = 2 if inner < 490 else 3
    cell_h = 39 if compact else 49
    stat_box = pg.Rect(left, top + header, inner, (len(info.stats) // columns) * cell_h)
    panel(surface, stat_box, PANEL, LINE)
    for i, (label, value) in enumerate(info.stats):
        row, column = divmod(i, columns)
        x, y = left + 14 + column * inner // columns, stat_box.top + row * cell_h
        text(surface, label.upper(), (x, y + (3 if compact else 6)), 12, MUTED, "mono")
        text(surface, value, (x, y + (18 if compact else 22)), 16 if compact else 20, INK)

    y = stat_box.bottom + (6 if compact else 12)
    tab = dialog["info_tab"]
    if info.equipment:
        for i, (key, label) in enumerate((("overview", "Overview"), ("equipment", "Equipment"))):
            app.button("ship_tab_" + key, label, (left + i * 128, y, 122, 30),
                       lambda k=key: dialog.update(info_tab=k, info_page=0), "console_primary" if key == tab else "console_tool")
        y += 34 if compact else 40
    sections = info.equipment if tab == "equipment" else info.overview
    rows = []
    for heading, body in sections:
        if rows and not compact:
            rows.append(("", MUTED))
        rows.extend((line, GOLD) for line in wrapped_lines(heading, inner, 15))
        for paragraph in body.splitlines():
            rows.extend((line, INK) for line in wrapped_lines(paragraph, inner, 15))
    footer = bounds.bottom - (38 if compact else 48)
    leading = 18 if compact else 21
    per_page = max(1, (footer - y - 4) // leading)
    last = max(0, (len(rows) - 1) // per_page)
    page = min(last, max(0, dialog["info_page"]))
    dialog["info_page"] = page
    for i, (line, color) in enumerate(rows[page * per_page:(page + 1) * per_page]):
        text(surface, line, (left, y + i * leading), 15, color)
    if last:
        app.button("ship_info_prev", "←", (left, footer, 42, 30),
                   lambda: dialog.update(info_page=page-1), enabled=page > 0)
        text(surface, f"{page+1} / {last+1}", (left + 52, footer + 6), 14, MUTED)
        app.button("ship_info_next", "→", (left + 112, footer, 42, 30),
                   lambda: dialog.update(info_page=page+1), enabled=page < last)
    app.button("dialog_close", "Close · Esc", (bounds.right - pad - 112, footer, 112, 30), app.cancel_dialog)
