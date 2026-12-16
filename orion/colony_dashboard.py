"""Live colony and survey views. All orders use the normal campaign rules."""

import pygame as pg

from .civilisation_art import style

from . import campaign_ui as ui
from . import colony_status, defenses, system_art
from . import galaxy_chrome as chart
from .buildings import mineral_label
from .colony_icons import draw_icon
from .colony_scene import draw_colony_scene
from .colony_view import turn_label
from .environments import growth_factor
from .galaxy_layout import split_row
from .habitat_modules import display_name
from .planet_view import ROLE_COLORS, ROLE_LABELS, project_art
from .population import WORKER_ROLES
from .population_info import growth_millions
from .surface_construction import draw_preview
from .ui import CYAN, GOLD, INK, MUTED, RED, font, shorten


def draw(app, system, planet):
    page, s = app.campaign_page, app.canvas
    main, side = page.main, page.side
    game = app.game
    x, top = 26, main.top
    if app.planet_return == "system":
        app.button("planet_return", system.name, (182, top + 2, 166, 35), app.close_planet, "chart_back")
    slots = split_row(round(main.w * 0.53), top + 8, round(main.w * 0.47) - 14, 123, len(system.worlds), 4)
    for p, r in zip(system.worlds, slots):
        b = app.button(
            f"planet_world_{p.id}", p.name, r, lambda pid=p.id: app.open_planet(pid), "chart_region"
        )
        selected = p.id == planet.id
        if selected or app.is_active(b):
            chart.gradient(s, r, chart.LIGHT if selected else chart.BAR)
            s.fill(CYAN, (r.x, r.bottom - 3, r.w, 3))
        chart.globe(s, p.biome, (r.centerx, r.y + 45), min(64, r.w - 4))
        chart.centered(
            s, shorten(p.name, r.w - 6, 15, "sans_bold"), r.centerx, r.y + 94, 15, CYAN if selected else MUTED
        )
        s.text_regions.append((r, f"{p.name} · {p.biome} · {p.size} · {mineral_label(p.richness)}"))
    room = slots[0].x - x - 16
    width = min(room // 2, font(43, "title").size(planet.name)[0] + 28)
    ui.label(s, planet.name, x, top + 86, 43 if width < room // 2 else 31, INK, "title", width=width - 13)
    facts = x + width + 17
    s.fill(chart.RULE, (x + width, top + 61, 2, 51))
    ui.label(
        s,
        f"{planet.biome} · {planet.size} · {mineral_label(planet.richness)} minerals",
        facts,
        top + 70,
        16,
        GOLD,
        width=slots[0].x - facts - 10,
    )
    ui.label(
        s,
        f"{planet.gravity} gravity  ·  {growth_factor(planet, None if planet.colonized else game.race_id)}% growth",
        facts,
        top + 101,
        15,
        MUTED,
        width=slots[0].x - facts - 10,
    )
    terrain = pg.Rect(0, top + 135, main.w, main.h - 317)
    draw_colony_scene(app, terrain, game, system, planet, framed=False, survey_panel=True)
    if not planet.colonized:
        draw_survey(app, system, planet, side, main)
        draw_preview(app, terrain)
        return
    food = game.population_report(planet)
    if planet.ascension_gate:
        ui.button(
            app,
            "planet_objectives",
            f"Ascension Gate · {planet.gate_charge}/5",
            (main.right - 263, terrain.top + 12, 245, 35),
            app.open_objectives,
            "objectives",
        )
    bonuses = game.bonuses_for(planet.owner)
    force = colony_status.forces(planet, bonuses)
    status = [f"{force.garrison} garrison + {force.militia} militia · {force.defence_bonus:+}% firepower"]
    limit = colony_status.training_limit(planet, bonuses)
    if limit:
        status.append(f"Barracks +{colony_status.training_rate(planet, bonuses):g}/turn, limit {limit}")
    if planet.slaves:
        status.append(f"{planet.slaves} B captive workers")
    if any(b in planet.buildings for b in defenses.SHIELD_BUILDINGS):
        cap = defenses.operational_shield_capacity(game, planet)
        status.append(f"Shield {min(cap, planet.shield_points)}/{cap}" if cap else "Shield offline")
    if "missile_base" in planet.buildings:
        status.append(
            "Base offline"
            if not game.building_operational(planet, "missile_base")
            else f"Base {planet.battery_hull or defenses.BASE_HULL}/{defenses.BASE_HULL}"
        )
    draw_local(app, planet, food, main, "  ·  ".join(status))
    chart.gradient(s, side, chart.PANEL)
    s.fill(chart.RULE, (side.x, side.y, 1, side.h))
    draw_population(app, system, planet, food, side)
    draw_jobs(app, planet, side, bonuses.get("food_use_percent", 0) > -100)
    draw_production(app, system, planet, side)
    draw_preview(app, terrain)


def draw_local(app, p, food, main, status):
    g, s = app.game, app.canvas
    top = main.bottom - 182
    chart.gradient(s, (0, top, main.w, 182))
    ui.cap(s, "Colony output", 26, top + 23, GOLD)
    ui.label(s, status, main.right - 25, top + 23, 14, chart.MIST, right=True, width=main.w - 230)
    if font(14).size(status)[0] > main.w - 230:
        s.text_regions.append((pg.Rect(200, top + 8, main.w - 224, 29), status))
    ind, cr, rp = g.planet_yields(p)
    power = g.planet_energy(p)
    values = [
        ("credits", "Net credits", f"{cr:+}", cr < 0),
        ("food", "Food used", f"{food.consumed} / {food.produced}", food.balance < 0),
        ("industry", "Industry", str(ind), False),
        ("research", "Research", f"{rp:+} RP", False),
        ("resources", "Resources", f"{g.planet_resources(p):+}", False),
        (
            "energy",
            "Energy used",
            f"{power.demand} / " + ("∞" if power.unlimited else str(power.generated)),
            power.balance < 0,
        ),
    ]
    for (symbol, title, value, deficit), r in zip(values, split_row(10, top + 43, main.w - 20, 61, 6, 0)):
        key = "mining" if symbol == "resources" else symbol
        button = app.button(
            "local_" + key, title, r, lambda k=key: app.show_output_breakdown(k), "chart_region"
        )
        if app.is_active(button):
            chart.gradient(s, r, chart.LIGHT)
        if r.x > 10:
            s.fill(chart.RULE, (r.x, r.y + 6, 1, r.h - 12))
        draw_icon(s, symbol, (r.x + 24, r.centery), 30)
        ui.label(s, title.upper(), r.x + 47, r.y + 15, 14, chart.MIST, "sans_bold", width=r.w - 50)
        ui.label(s, value, r.x + 47, r.y + 43, 20, RED if deficit else INK, "sans_bold", width=r.w - 50)
    ui.rule(s, 24, top + 111, main.w - 48)
    colony_status.draw_footer(
        app, g.systems[g.selected_system], p, True, split_row(22, top + 120, main.w - 44, 51, 4, 10)
    )


def draw_population(app, system, p, food, r):
    s, x, top = app.canvas, r.x + 25, r.top
    ui.stars(s, pg.Rect(r.x + 1, top, r.w - 1, 182))
    hit = (r.x + 1, top, r.w - 1, 205)
    b = app.button("population_info", "Population", hit, app.show_population_info, "chart_region")
    ui.cap(s, "Population", x, top + 34, CYAN if app.is_active(b) else GOLD)
    ui.label(
        s,
        f"{p.population} B / {food.capacity} B",
        x,
        top + 91,
        23 if r.w > 375 else 19,
        INK,
        "title",
        width=r.w - 181,
    )
    change = growth_millions(food)
    ui.label(
        s,
        f"{change:+,g} M / turn",
        x,
        top + 141,
        17,
        RED if change < 0 else chart.GREEN,
        "sans_bold",
        width=r.w - 180,
    )
    time = app.time if app.settings["animated_background"] else 0
    system_art.world_art(
        s,
        p,
        f"{app.game.seed}:{system.id}:{p.id}",
        (r.right - 89, top + 93),
        131,
        time,
        earth=p.name == "Earth" and system.name == "Sol",
        living=app.settings["living_environments"],
    )
    ui.meter(s, x, top + 191, r.w - 50, p.population / max(1, food.capacity))


def worker_positions(r, count):
    visible = min(7, count)
    step = min(18, max(10, (r.w - 103) // max(1, visible)))
    return [r.right - 11 - (visible - 1 - i) * step for i in range(visible)]


def selected_count(r, count, x):
    if x is None:
        return 1
    points = worker_positions(r, count)
    if not points or x < points[0] - 10:
        return count
    return max(1, sum(x <= p + 6 for p in points))


def draw_jobs(app, planet, r, needs_food):
    s, x, y, w = app.canvas, r.x + 24, r.top + 238, r.w - 48
    ui.section(s, "Workforce", x, y, w)
    if app.worker_source:
        ui.label(s, f"{app.worker_count} selected", r.right - 24, y - 19, 14, CYAN, right=True)
    symbols = dict(farmers="food", workers="industry", scientists="research", miners="resources")
    for i, role in enumerate(WORKER_ROLES):
        count = getattr(planet, role)
        selected = app.worker_source == role
        target = app.worker_source is not None and not selected
        valid = role != "farmers" or needs_food
        rect = pg.Rect(x, y + 24 + i * 59, w - 104, 55)
        b = app.button(
            "worker_" + role,
            ROLE_LABELS[role],
            rect,
            lambda job=role: app.select_worker_role(job),
            "chart_region",
            enabled=bool(count or (target and valid)),
        )
        if selected or app.is_active(b):
            chart.gradient(s, rect, chart.LIGHT)
        cy = rect.centery
        draw_icon(s, symbols[role], (x + 12, cy), 24)
        points = worker_positions(rect, count)
        ui.label(
            s,
            ROLE_LABELS[role].title(),
            x + 34,
            cy,
            15,
            INK,
            "sans_bold",
            width=(points[0] - x - 47 if points else rect.w - 37),
        )
        quantity = app.worker_count if selected else 0
        if not app.worker_source and app.is_active(b) and count:
            quantity = selected_count(rect, count, None if app.keyboard_mode else app.mouse[0])
        for offset, px in enumerate(points):
            draw_icon(
                s, "worker", (px, cy), 19, tint=INK if offset >= len(points) - quantity else ROLE_COLORS[role]
            )

        # Choose the source explicitly, so one click can never silently take
        # population from another job. Arrows retain group-size control.
        def take(job=role):
            if app.worker_source == job:
                app.adjust_worker_selection(1)
            else:
                app.clear_worker_selection()
                app.select_worker_role(job, quantity=1)

        minus = ui.button(
            app,
            "take_" + role,
            "−",
            (r.right - 122, cy - 16, 32, 32),
            take,
            enabled=count > 0 and (not selected or app.worker_count < count),
        )
        plus = ui.button(
            app,
            "give_" + role,
            "+",
            (r.right - 56, cy - 16, 32, 32),
            lambda job=role: app.select_worker_role(job),
            enabled=target and valid,
        )
        s.text_regions.extend(
            ((minus.rect, "Select one more worker to move"), (plus.rect, "Assign selected workers here"))
        )
        ui.label(s, count, r.right - 62, cy, 15, INK, "sans_bold", right=True)
        if i < 3:
            ui.rule(s, x, rect.bottom + 1, w, ui.HAIRLINE)


def draw_production(app, system, p, r):
    s, game, x, w = app.canvas, app.game, r.x + 24, r.w - 48
    y = r.top + 523
    ui.section(s, "Production", x, y, w)
    used = len(p.buildings) + len(p.building_projects)
    slots = p.building_capacity
    ui.label(s, "Building slots", x, y + 40, 16, MUTED)
    s.text_regions.append(
        (
            pg.Rect(x, y + 21, w, 48),
            f"{len(p.buildings)} buildings · {len(p.building_projects)} reserved / {slots} slots",
        )
    )
    ui.label(s, f"{used} / {slots}", x + w, y + 40, 17, INK, "sans_bold", right=True)
    if 0 < slots <= 40:
        for i, seg in enumerate(split_row(x, y + 60, w, 5, slots, 3)):
            s.fill(chart.BLUE if i < len(p.buildings) else GOLD if i < used else chart.RULE, seg)
    else:
        ui.meter(s, x, y + 60, w, used / max(slots, 1))
    q = p.construction_queue
    if q and not p.trade_goods:
        first = q[0]
        project_art(s, first.item_id, (x, y + 84, 58, 50), first.design, race=style(game, p.owner))
        ui.label(s, display_name(first.spec, False), x + 70, y + 93, 16, INK, "sans_bold", width=w - 70)
        eta = turn_label(game.queue_estimates(p)[0])
        ui.label(
            s,
            f"{first.progress} / {first.spec.work_cost} work · {eta}",
            x + 70,
            y + 120,
            14,
            chart.MIST,
            width=w - 70,
        )
        ui.meter(s, x, y + 140, w, first.progress / max(1, first.spec.work_cost))
        ui.label(s, game.construction_status(p), x, y + 161, 14, GOLD, width=w)
    else:
        name = f"Trade Goods · +{game.trade_goods_income(p)} CR / turn" if p.trade_goods else "Queue empty"
        ui.label(s, name, x, y + 103, 18, GOLD, "sans_bold", width=w)
        if q:
            ui.label(s, f"{len(q)} paused", x, y + 139, 15, MUTED)
    buy = q and not p.trade_goods and q[0].is_ship
    ui.button(
        app,
        "planet_change",
        "Change" if buy else "Choose production",
        (x, r.bottom - 62, (w - 8) // 2 if buy else w, 44),
        app.open_production,
        "empire",
    )
    if buy:
        cost = game.buy_construction_cost(system.id, p.id)
        ui.button(
            app,
            "planet_buy",
            f"Buy · {cost} CR",
            (x + w // 2 + 4, r.bottom - 62, w // 2 - 4, 44),
            app.buy_production_request,
            enabled=game.buy_construction_error(system.id, p.id) is None,
        )


def draw_survey(app, system, p, r, main):
    """Reuse the live suitability and order checks for currently surveyed empty worlds."""
    from . import encounters, outposts
    from .population import BASE_FOOD
    from .ui import paragraph

    g, s = app.game, app.canvas
    x, w, top = r.x + 24, r.w - 48, r.y
    chart.gradient(s, r, chart.PANEL)
    ui.stars(s, pg.Rect(r.x + 1, top, r.w - 1, 303))
    ui.cap(s, "Planet survey", x, top + 30, GOLD)
    system_art.world_art(
        s,
        p,
        f"{g.seed}:{system.id}:{p.id}",
        (r.centerx, top + 176),
        218,
        app.time if app.settings["animated_background"] else 0,
        living=app.settings["living_environments"],
    )
    ui.label(s, p.name, x, top + 349, 35, INK, "title", width=w)
    ui.label(s, "Unsettled world", x, top + 394, 18, chart.BLUE)
    chart.gradient(s, (main.x, main.bottom - 182, main.w, 182))
    ui.cap(s, "Settlement conditions", 24, main.bottom - 147, GOLD)
    facts = (
        ("Class", p.biome),
        ("Gravity", p.gravity),
        ("Minerals", mineral_label(p.richness)),
        ("Building slots", p.building_capacity),
        ("Natural food", BASE_FOOD[p.biome]),
        ("Growth", f"{growth_factor(p, g.race_id)}%"),
    )
    for (name, value), slot in zip(facts, split_row(0, main.bottom - 109, main.w, 89, len(facts), 0)):
        if slot.x:
            s.fill(chart.RULE, (slot.x, slot.y + 5, 1, 63))
        ui.label(s, name.upper(), slot.x + 19, slot.y + 16, 14, chart.MIST, "sans_bold", width=slot.w - 23)
        ui.label(s, value, slot.x + 19, slot.y + 52, 19, INK, "sans_bold", width=slot.w - 23)
    guarded = any(
        e.kind == "planet" and e.planet_id == p.id and encounters.known_status(g, e) == "active"
        for e in encounters.known_at(g, system.id)
    )
    if guarded:
        ui.section(s, "Guarded by pirates", x, top + 463, w)
        paragraph(
            s, "Clear the guards before building a colony or an outpost.", (x, top + 516), w, 17, MUTED, 24
        )
        ui.button(
            app,
            "planet_pirates",
            "Inspect guards",
            (x, r.bottom - 78, w, 47),
            lambda: app.open_encounters(system.id),
            "radar",
        )
        return
    for i, (key, name, action, reason, description) in enumerate(
        (
            (
                "colonize_planet",
                "Colonize",
                app.colonize_request,
                g.colonize_error(system.id, p.id),
                "Settle this world with a colony ship.",
            ),
            (
                "establish_outpost",
                "Build outpost",
                app.outpost_request,
                outposts.deployment_error(g, system.id, p.id),
                "Establish a refuelling base.",
            ),
        )
    ):
        y = top + 449 + i * 147
        ui.button(
            app, key, name, (x, y, w, 46), action, "empire" if not i else "orbit", enabled=reason is None
        )
        paragraph(s, reason or description, (x, y + 61), w, 16, MUTED, 23)
