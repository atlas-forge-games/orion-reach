"""Shipyard queue and fleet operations screens."""

from functools import lru_cache

import pygame as pg

from .civilisation_art import style

from .colony_view import draw_planet_tabs, turn_label
from .habitat_modules import display_name
from .fleet_art import ship_icon
from .production import MAX_QUEUE, PROJECTS, SHIP_TYPES
from . import production as production_balance
from . import ship_scaling
from .model import PLAYER, RIVAL
from .ui import CYAN, FAINT, GOLD, INK, LINE, MUTED, RED, panel, paragraph, shorten, text

FLEETS_PER_PAGE = 4
QUEUE_PER_PAGE = 5


def draw_shipyard(app):
    surface, game = app.canvas, app.game
    system = game.systems[game.selected_system]
    planet = game.planet_at(system.id, game.selected_planet)
    app.chrome("ONBOARD SHIPYARD" if planet.habitat else "PLANETARY SHIPYARD")
    app.button("shipyard_back", "←  Mothership overview" if planet.habitat else "←  Planet overview", (64, 124, 246, 47), lambda: app.go("planet"), "ghost")
    text(surface, shorten(f"{system.name.upper()} / {planet.name.upper()}", 530, 11, "mono"),
         (347, 143), 11, MUTED, "mono")
    app.button("shipyard_fleets", "Open fleets →", (924, 124, 190, 46), app.open_fleets)
    text(surface, f"{game.resources:,} RES · {game.credits:,} CR", (1376, 141), 12, GOLD, "mono", right=True)
    text(surface, shorten(planet.name, 720, 43, "title"), (64, 185), 43, INK, "title")
    text(surface, f"Shipyard · {game.planet_yields(planet)[0]} industry / turn · {game.empire_name_for(planet.owner)}",
         (66, 249), 14, MUTED)
    draw_planet_tabs(app, "shipyard")
    app.button("shipyard_designer", "Custom ships / designer →", (985, 259, 391, 34), app.open_designer, enabled=planet.owner==PLAYER)

    estimates = game.queue_estimates(planet)
    catalogue = [s for s in SHIP_TYPES.values() if s.id != ("colony_ship" if game._empire(planet.owner or PLAYER).race_id == "wanderers" else "mothership")]
    catalogue_last = (len(catalogue)-1)//4
    app.shipyard_catalog_page = min(max(0, app.shipyard_catalog_page), catalogue_last)
    for index, spec in enumerate(catalogue[app.shipyard_catalog_page*4:app.shipyard_catalog_page*4+4]):
        y = 306+index*122
        panel(surface, (64, y, 585, 116))
        ship_icon(surface, (112, y+44), 1.0, app.empire_color(PLAYER), kind=spec.id, race=app.game.race_id)
        text(surface, spec.name, (153, y+7), 23, INK, "title")
        description = ("50 B capacity · Mobile home · ¼ fleet speed · 180 hull" if spec.id == "mothership" else
                       f"{game.starting_colonists(planet.owner or PLAYER)} B colonists · {spec.hull} hull · Unarmed"
                       if spec.id == "colony_ship" else f"{spec.hull} hull · Planetary refuelling base · Unarmed"
                       if spec.id == "outpost_ship" else f"{spec.hull} hull · {production_balance.TROOP_STRENGTH} invasion attack · Unarmed"
                       if spec.id == "troop_transport" else f"{spec.hull} hull · Surveys & discoveries · Unarmed"
                       if spec.id == "scout" else f"{spec.hull} hull · {game.project_spec(spec.id, planet.owner or PLAYER).damage if ship_scaling.ENABLED else game.beam_for(spec.id, planet.owner or PLAYER).damage} damage / volley")
        if spec.drone_bays:
            description = f"{spec.hull} hull · {spec.drone_bays*2} active drones · {spec.drone_bays*4} launches/battle"
        text(surface, description+f" · {spec.maintenance} CR/turn", (154, y+37), 12, CYAN)
        captions = {"mothership": "Adds 15 ly range to ships travelling with it.", "colony_ship": "Consumed when settling a world.", "frigate": "Engage opposing fleets in the same system.",
                    "outpost_ship": "Consumed on deployment. One outpost per system; any biome.",
                    "troop_transport": "Needs a training module. Includes 8 troops; hull losses follow casualties." if planet.habitat else "Needs barracks. Includes 8 troops; hull losses follow casualties.",
                    "scout": "2× normal fuel range. Surveys systems and finds discoveries."}
        forecast = game.queue_estimates(planet, spec.id)
        eta = f"Ready in {turn_label(forecast[-1])}" if forecast else "Requires a colony"
        text(surface, shorten(f"{game.project_price(spec.id, planet.owner or PLAYER)} RES · {spec.work_cost} work · {eta}", 277, 11),
             (85, y+91), 11, INK)
        reason = game.ship_build_error(system.id, planet.id, spec.id)
        text(surface, shorten(reason or captions.get(spec.id, "Research unlocked this hull for construction and design."), 471, 11), (154, y+61), 11, GOLD if reason else MUTED)
        app.button(f"build_{spec.id}", f"Build {spec.name.lower()}", (367, y+80, 258, 31),
                   lambda kind=spec.id: app.queue_ship(kind), enabled=reason is None)

    app.button("ship_catalog_previous", "←", (64, 798, 64, 27), lambda: setattr(app, "shipyard_catalog_page", app.shipyard_catalog_page-1), enabled=app.shipyard_catalog_page > 0)
    text(surface, f"Ship classes {app.shipyard_catalog_page+1} / {catalogue_last+1}", (144, 804), 11, MUTED)
    app.button("ship_catalog_next", "→", (585, 798, 64, 27), lambda: setattr(app, "shipyard_catalog_page", app.shipyard_catalog_page+1), enabled=app.shipyard_catalog_page < catalogue_last)

    panel(surface, (674, 306, 702, 487))
    text(surface, "SHARED CONSTRUCTION QUEUE", (697, 328), 11, GOLD, "mono", 1)
    text(surface, f"{len(planet.construction_queue)} / {MAX_QUEUE} projects", (1353, 328), 11, MUTED, "mono", right=True)
    text(surface, "Trade Goods active · Queue a ship to resume construction." if planet.trade_goods else
         "Ships and modules use the same onboard industry." if planet.habitat else "Ships and buildings use the same local industry.", (698, 355), 13, MUTED)
    last = max(0, (len(planet.construction_queue)-1)//QUEUE_PER_PAGE)
    app.shipyard_page = min(max(0, app.shipyard_page), last)
    start = app.shipyard_page*QUEUE_PER_PAGE
    for index in range(start, min(start+QUEUE_PER_PAGE, len(planet.construction_queue))):
        project = planet.construction_queue[index]
        definition = project.spec
        y = 394+(index-start)*65
        panel(surface, (697, y, 656, 58), (8, 18, 26))
        text(surface, f"{index+1:02}", (711, y+12), 11, GOLD, "mono")
        text(surface, display_name(definition, planet.habitat), (748, y+7), 16, INK)
        text(surface, "Paused" if planet.trade_goods else turn_label(estimates[index]), (1178, y+9), 12, CYAN, right=True)
        detail = f"{project.progress}/{definition.work_cost} work · Refund {project.refund_text}"
        if index == 0:
            detail += " · "+game.construction_status(planet)
        text(surface, shorten(detail, 429, 11), (749, y+32), 11, MUTED)
        app.button(f"queue_cancel_{index}", "Cancel", (1210, y+9, 128, 38),
                   lambda i=index: app.cancel_construction(i), enabled=planet.owner == PLAYER)
        pg.draw.rect(surface, LINE, (749, y+51, 429, 2))
        pg.draw.rect(surface, GOLD, (749, y+51, int(429*project.progress/definition.work_cost), 2))
    if not planet.construction_queue:
        text(surface, "Trade Goods · Ongoing" if planet.trade_goods else "No projects queued.", (699, 419), 23, INK, "title")
        message = ("The rival chooses its own projects when you end the turn."
                   if planet.owner not in (None, PLAYER) else
                   "Build ships here, or choose modules in the Modules tab." if planet.habitat else
                   "Build ships here, or choose buildings in the Colony tab.")
        paragraph(surface, message, (700, 462), 608, 15, MUTED, 25)
    text(surface, f"PAGE {app.shipyard_page+1} / {last+1}", (699, 754), 10, FAINT, "mono")
    app.button("queue_previous", "← Prev", (1080, 739, 126, 39), lambda: app.change_shipyard_page(-1), enabled=app.shipyard_page>0)
    app.button("queue_next", "Next →", (1220, 739, 133, 39), lambda: app.change_shipyard_page(1), enabled=app.shipyard_page<last)
    if not app.campaign_page:
        app.button("shipyard_pause", "Menu", (64, 834, 126, 45), app.pause)
    app.button("shipyard_save", "Save · F5", (204, 834, 172, 45), app.save_game)
    text(surface, shorten("Fleets · F: travel and fight. Planet overview: settle or invade.", 413, 12, "sans"), (400, 840), 12, MUTED)


def draw_fleets(app):
    if app.campaign_page and app.campaign_page.side:
        return draw_roster(app)
    surface, game = app.canvas, app.game
    ships = game.ships_owned_by()
    app.chrome("FLEET OPERATIONS")
    app.button("fleets_back", "←  Back · F", (64, 124, 190, 46), app.close_fleets, "ghost")
    app.button("fleets_designer", "Ship designer", (459, 124, 212, 46), app.open_designer)
    text(surface, f"YEAR {game.year} · TURN {game.turn}", (1376, 141), 12, GOLD, "mono", right=True)
    text(surface, "Fleet operations", (64, 190), 43, INK, "title")
    text(surface, f"Fleet maintenance: {game.fleet_maintenance()} CR/turn · Paid in orbit and in transit.", (66, 251), 14, MUTED)
    ready = sum(not s.in_transit for s in ships)
    queued = sum(p.is_ship for _, planet in game.settlements(PLAYER) for p in planet.construction_queue)
    stats = [("READY IN ORBIT", ready), ("IN TRANSIT", len(ships)-ready), ("UNDER CONSTRUCTION", queued)]
    for i, (label, value) in enumerate(stats):
        x = 64+i*446
        panel(surface, (x, 289, 420, 84))
        text(surface, label, (x+19, 303), 10, MUTED, "mono", 1)
        text(surface, str(value), (x+18, 327), 28, CYAN)
    text(surface, "YOUR SHIPS", (64, 396), 11, GOLD, "mono", 2)
    text(surface, "Arrival is automatic. Settlement is your choice.", (1376, 397), 12, MUTED, right=True)
    last = max(0, (len(ships)-1)//FLEETS_PER_PAGE)
    app.fleet_page = min(max(0, app.fleet_page), last)
    start = app.fleet_page*FLEETS_PER_PAGE
    for i, ship in enumerate(ships[start:start+FLEETS_PER_PAGE]):
        y = 429+i*87
        panel(surface, (64, y, 1312, 76))
        ship_icon(surface, (100, y+38), .67, app.empire_color(ship.owner), kind=ship.kind, design=ship.design, race=style(app.game, ship.owner))
        text(surface, ship.name, (142, y+12), 18, INK)
        role = (f"{ship.habitat.population}/50 B · Mobile home" if ship.habitat else "Survey & discovery · Unarmed" if ship.kind == "scout" else
                f"{game.starting_colonists()} B colonists · Unarmed" if ship.kind == "colony_ship" else
                f"{production_balance.TROOP_STRENGTH} invasion attack · Unarmed" if ship.kind == "troop_transport" else f"{game.ship_attack(ship)} damage / volley")
        if ship.drone_bays:
            role = f"{ship.drone_bays*2} active drones · {ship.drone_bays*4} launches/battle"
        text(surface, shorten(f"{ship.hull}/{ship.max_hull} hull · {role}", 317, 11), (143, y+38), 11, MUTED)
        text(surface, f"Maintenance: {ship.maintenance} CR/turn", (143, y+56), 10, GOLD)
        origin = game.systems[ship.system_id]
        location = f"{game.system_name(origin.id)} → {game.system_name(ship.destination)}" if ship.has_course else f"{game.system_name(origin.id)} orbit"
        text(surface, shorten(location, 467, 18), (473, y+12), 18, CYAN)
        encounter = not ship.in_transit and bool(game.foreign_fleet(ship.system_id))
        caption = ("Departure queued · editable until End Turn" if ship.departure_pending else
                   f"Arrives in {turn_label(ship.turns_remaining)}" if ship.in_transit else
                   "Opposing fleet here · Engage to begin combat" if encounter else
                   f"Repairing +{ship_scaling.repair_amount(ship.max_hull, production_balance.REPAIR_PER_TURN)} hull / turn" if ship.hull < ship.max_hull and game.can_repair(ship) else "Ready for orders")
        text(surface, caption, (474, y+43), 12, MUTED)
        if ship.in_transit:
            pg.draw.rect(surface, LINE, (474, y+65, 454, 2))
            pg.draw.rect(surface, GOLD, (474, y+65, int(454*(1-ship.turns_remaining/ship.travel_total)), 2))
        target = ship.destination if ship.in_transit else ship.system_id
        app.button(f"ship_view_{ship.id}", "Habitat" if ship.habitat else "System", (966, y+18, 109, 42),
                   (lambda sid=ship.id: app.open_mothership(sid)) if ship.habitat else (lambda s=target: app.open_system(s)))
        app.button(f"ship_send_{ship.id}", "In transit" if ship.in_transit else "Course", (1087, y+18, 137, 42),
                   lambda sid=ship.id: app.plot_course(sid), enabled=not ship.in_transit)
        app.button(f"ship_engage_{ship.id}", "Engage", (1236, y+18, 116, 42),
                   lambda sid=ship.system_id: app.engage_request(sid),
                   enabled=not ship.in_transit and game.engagement_error(ship.system_id) is None)
    if not ships:
        panel(surface, (64, 429, 1312, 248))
        ship_icon(surface, (144, 526), 1.6, app.empire_color(PLAYER))
        text(surface, "Your fleet starts at a shipyard.", (248, 467), 28, INK, "title")
        paragraph(surface, "Build scouts to explore, colony ships to settle, frigates to fight, or troop transports to invade. Finished ships appear here in orbit.",
                  (250, 515), 995, 16, MUTED, 27)
        home = next(((s, p) for s in game.systems for p in s.worlds if p.owner == PLAYER), None)
        if home:
            s, p = home
            app.button("fleet_build_first", "Open colony shipyard", (250, 596, 327, 48),
                       lambda sid=s.id, pid=p.id: app.open_shipyard(sid, pid))
    text(surface, "Research new warships and drone carriers. Engage commits both selected empires' fleets.", (64, 798), 12, MUTED)
    text(surface, f"PAGE {app.fleet_page+1} / {last+1}", (1069, 798), 10, FAINT, "mono", right=True)
    app.button("fleets_previous", "← Prev", (1100, 778, 129, 37), lambda: app.change_fleet_page(-1), enabled=app.fleet_page>0)
    app.button("fleets_next", "Next →", (1243, 778, 133, 37), lambda: app.change_fleet_page(1), enabled=app.fleet_page<last)
    if not app.campaign_page:
        app.button("fleets_pause", "Menu", (64, 834, 126, 45), app.pause)
    app.button("fleets_save", "Save · F5", (204, 834, 172, 45), app.save_game)
    repair = f"{ship_scaling.REPAIR_PERCENT}% of maximum hull (minimum {production_balance.REPAIR_PER_TURN})" if ship_scaling.ENABLED else str(production_balance.REPAIR_PER_TURN)
    text(surface, shorten(f"Repairs: +{repair} / turn at peaceful friendly colonies.", 413, 12, "sans"), (400, 845), 12, MUTED)


def _ship_role(game, ship):
    if ship.habitat:
        return f"{ship.habitat.population}/50 B · Mobile home"
    if ship.kind == "scout":
        return "Survey & discovery"
    if ship.kind == "colony_ship":
        return f"{game.starting_colonists()} B colonists"
    if ship.kind == "outpost_ship":
        return "Outpost construction"
    if ship.kind == "troop_transport":
        return f"{production_balance.TROOP_STRENGTH} invasion strength"
    if ship.drone_bays:
        return f"{ship.drone_bays * 2} drones · {ship.drone_bays * 4} launches"
    return f"{game.ship_attack(ship)} damage / volley"


def _orders(game, ship):
    if ship.departure_pending:
        return "Departing"
    if ship.in_transit:
        return turn_label(ship.turns_remaining)
    if game.foreign_fleet(ship.system_id):
        return "Contact"
    if ship.hull < ship.max_hull and game.can_repair(ship):
        return f"Repair +{ship_scaling.repair_amount(ship.max_hull, production_balance.REPAIR_PER_TURN)}"
    return "Ready"


def draw_roster(app):
    from . import campaign_ui as ui, galaxy_chrome as chart
    from .galaxy_layout import split_row
    from .fleet_art import ship_portrait
    from .colony_icons import draw_icon

    game, s = app.game, app.canvas
    body, side = ui.heading(app, "Fleets", back=("fleets_back", "Back", app.close_fleets))
    x, w, top = ui.GUTTER, body.w - 2 * ui.GUTTER, body.top
    ui.tab(
        app,
        "fleet_roster",
        "Your ships",
        (x + w - 390, top + 69, 172, 45),
        "fleets",
        lambda: setattr(app, "fleet_page", 0),
        True,
    )
    ui.tab(
        app,
        "fleets_designer",
        "Ship designer",
        (x + w - 208, top + 69, 208, 45),
        "rocket",
        app.open_designer,
        False,
    )
    ships = list(game.ships_owned_by())
    ready = sum(not ship.in_transit for ship in ships)
    queued = sum(p.is_ship for _, planet in game.settlements(PLAYER) for p in planet.construction_queue)
    stats = [
        ("orbit", "In orbit", ready),
        ("course", "In transit", len(ships) - ready),
        ("factory", "In production", queued),
        ("credits", "Upkeep", f"{game.fleet_maintenance()} CR / turn"),
    ]
    for (symbol, name, value), r in zip(stats, split_row(x, top + 134, w, 86, 4, 1)):
        chart.gradient(s, r)
        if symbol == "credits":
            draw_icon(s, symbol, (r.x + 30, r.centery), 31)
        elif symbol == "orbit":
            chart.icon(s, symbol, (r.x + 31, r.centery), 32)
        else:
            from .console_theme import draw_console_icon

            draw_console_icon(s, symbol, (r.x + 15, r.centery - 16), 32, chart.BLUE)
        ui.cap(s, name, r.x + 60, r.y + 27)
        ui.label(s, value, r.x + 60, r.y + 59, 20, INK, "sans_bold", width=r.w - 67)
    last = max(0, (len(ships) - 1) // FLEETS_PER_PAGE)
    app.fleet_page = min(max(app.fleet_page, 0), last)
    start = app.fleet_page * FLEETS_PER_PAGE
    visible = ships[start : start + FLEETS_PER_PAGE]
    selected = next((f for f in visible if f.id == app.inspected_ship_id), visible[0] if visible else None)
    if not selected:
        ui.label(s, "No ships in service", x, top + 316, 30, INK, "title")
        home = next(iter(game.settlements(PLAYER)), None)
        if home:
            ui.button(
                app,
                "fleet_build_first",
                "Open colony shipyard",
                (x, top + 374, 315, 47),
                lambda: app.open_shipyard(home[0].id, home[1].id),
                "orbit",
            )
        return
    app.inspected_ship_id = selected.id
    cols = [x + round(w * n) for n in (0.02, 0.32, 0.54, 0.71, 0.85)]
    for i, title in enumerate(("Ship", "Position", "Hull", "Upkeep", "Orders")):
        ui.cap(s, title, cols[i], top + 266, GOLD if not i else chart.MIST)
    rh = min(117, (body.h - 369) // FLEETS_PER_PAGE)
    for i, f in enumerate(visible):
        r = pg.Rect(x, top + 294 + i * rh, w, rh)
        b = app.button(
            f"fleet_select_{f.id}",
            f.name,
            r,
            lambda k=f.id: setattr(app, "inspected_ship_id", k),
            "chart_region",
        )
        ui.row(s, r, f == selected, app.is_active(b))
        center = r.centery
        ship_portrait(s, (x + 13, center - 33, 64, 66), f.kind, design=f.design, race=style(app.game, f.owner))
        ui.label(
            s,
            f.name,
            x + 91,
            center - 15,
            18,
            CYAN if f == selected else INK,
            "sans_bold",
            width=cols[1] - x - 103,
        )
        ui.label(s, _ship_role(game, f), x + 91, center + 17, 15, chart.MIST, width=cols[1] - x - 103)
        ui.label(
            s,
            game.system_name(f.system_id),
            cols[1],
            center - 15,
            18,
            INK,
            "sans_bold",
            width=cols[2] - cols[1] - 17,
        )
        destination = "→ " + game.system_name(f.destination) if f.has_course else "In orbit"
        ui.label(s, destination, cols[1], center + 17, 16, chart.MIST, width=cols[2] - cols[1] - 16)
        integrity = f.hull / max(1, f.max_hull)
        ui.label(
            s,
            f"{f.hull} / {f.max_hull}",
            cols[2],
            center - 15,
            17,
            INK,
            "sans_bold",
            width=cols[3] - cols[2] - 18,
        )
        ui.meter(
            s,
            cols[2],
            center + 16,
            round(w * 0.115),
            integrity,
            chart.GREEN if integrity >= 0.65 else GOLD if integrity > 0.3 else RED,
        )
        ui.label(s, f"{f.maintenance} CR", cols[3], center, 16, MUTED, "sans_bold")
        ui.label(
            s,
            _orders(game, f),
            cols[4],
            center,
            15,
            chart.GREEN if not f.has_course else GOLD,
            "sans_bold",
            width=r.right - cols[4] - 31,
        )
        chart.icon(s, "chev", (r.right - 15, center), 15, chart.BLUE)
        if f.in_transit:
            ui.meter(
                s,
                cols[4],
                center + 19,
                r.right - cols[4] - 32,
                1 - f.turns_remaining / max(1, f.travel_total),
                GOLD,
            )
    if last:
        ui.label(s, f"Page {app.fleet_page + 1} / {last + 1}", x, body.bottom - 37, 16, chart.MIST)
        for k, cmd, name in ((-1, "previous", "← Prev"), (1, "next", "Next →")):
            ui.button(
                app,
                "fleets_" + cmd,
                name,
                (x + w - (251 if k == -1 else 120), body.bottom - 55, 120, 37),
                lambda n=k: app.change_fleet_page(n),
                enabled=0 <= app.fleet_page + k <= last,
            )
    ship_details(app, selected, side)


def ship_details(app, ship, r):
    from . import campaign_ui as ui, galaxy_chrome as chart, system_art
    from .fleet_art import ship_sprite

    s, game = app.canvas, app.game
    x, w, top = r.x + 24, r.w - 48, r.top
    sky = pg.Rect(r.x + 1, top, r.w - 1, 299)
    ui.stars(s, sky)
    clip = s.get_clip()
    s.set_clip(sky)
    if not ship.in_transit and game.system_explored(ship.system_id):
        system = game.known_system(ship.system_id)
        planet = next((p for p in system.worlds if p.owner == PLAYER), None)
        if planet:
            t = app.time if app.settings["animated_background"] else 0
            system_art.world_art(
                s,
                planet,
                f"{game.seed}:{system.id}:{planet.id}",
                (r.right - 38, top + 446),
                505,
                t,
                projection_size=208,
                earth=planet.name == "Earth" and system.name == "Sol",
                living=app.settings["living_environments"] and game.system_visible(system.id),
            )
    sprite = ship_sprite(ship.kind, round(min(296, w * 0.85) * s.scale), design=ship.design, race=style(app.game, ship.owner))
    if sprite:
        ui.artwork(s, _angled_sprite(sprite), (x, top + 52, w, 224))
    s.set_clip(clip)
    origin = game.system_name(ship.system_id)
    title = origin + " → " + game.system_name(ship.destination) if ship.has_course else origin + " orbit"
    ui.label(s, title.upper(), x, top + 31, 15, GOLD, "sans_bold", width=w)
    ui.rule(s, x, top + 51, 63, GOLD)
    ui.label(s, ship.name, x, top + 341, 31, INK, "title", width=w)
    ui.label(s, _ship_role(game, ship), x, top + 382, 17, chart.BLUE, width=w)
    ui.section(s, "Ship status", x, top + 435, w)
    for i, (name, value) in enumerate(
        (
            ("Hull integrity", f"{ship.hull} / {ship.max_hull}"),
            ("Fuel range", f"{game.fuel_range(ships=(ship,))} LY"),
            ("Upkeep", f"{ship.maintenance} CR / turn"),
            ("Orders", _orders(game, ship)),
        )
    ):
        y = top + 477 + 36 * i
        ui.label(s, name, x, y, 16, MUTED)
        ui.label(
            s,
            value,
            r.right - 24,
            y,
            16,
            chart.GREEN if i == 3 else INK,
            "sans_bold",
            right=True,
            width=w - 116,
        )
    target = ship.destination if ship.in_transit else ship.system_id
    engage = not ship.in_transit and game.engagement_error(ship.system_id) is None
    y = r.bottom - (156 if engage else 115)
    ui.button(
        app,
        f"ship_view_{ship.id}",
        "View habitat" if ship.habitat else "View system",
        (x, y, w, 40),
        (lambda: app.open_mothership(ship.id)) if ship.habitat else (lambda: app.open_system(target)),
        "orbit",
    )
    ui.button(
        app,
        f"ship_send_{ship.id}",
        "In transit" if ship.in_transit else "Set course",
        (x, y + 49, w, 40),
        lambda: app.plot_course(ship.id),
        "fleets",
        enabled=not ship.in_transit,
    )
    if engage:
        ui.button(
            app,
            f"ship_engage_{ship.id}",
            "Engage",
            (x, y + 98, w, 40),
            lambda: app.engage_request(ship.system_id),
            "radar",
        )


@lru_cache(maxsize=12)
def _angled_sprite(sprite):
    return pg.transform.rotozoom(sprite, -67, 1)
