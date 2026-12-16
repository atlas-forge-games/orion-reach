"""Clickable tactical battlefield, per-ship orders, weapon effects and results."""

import math
from functools import lru_cache

import pygame as pg

from .civilisation_art import style

from . import (
    combat_art,
    combat_camera,
    combat_hud,
    combat_layout,
    combat_planets,
    combat_projectiles,
    combat_sky,
    flagships,
    fleet_support,
    projectile_art,
)
from . import combat_geometry as geometry
from .combat import (
    BEAMS,
    BOARD_COLUMNS,
    in_range,
    reachable,
)
from .combat_camera import BOARD, CELL
from .combat_camera import VISIBLE_ROWS as VISIBLE_ROWS
from .combat_flashes import Flashes
from .combat_light import pixel_region
from .fleet_art import load_ship_art, ship_icon, ship_sprite
from .model import PLAYER
from .monsters import MONSTERS
from .ui import (
    CYAN,
    GOLD,
    LINE,
    MUTED,
    RIVAL_COLOR,
    paragraph,
    shorten,
    text,
)

SHIP_LENGTHS = {
    "combat_drone": 13,
    "scout": 19,
    "frigate": 25,
    "destroyer": 32,
    "cruiser": 39,
    "carrier": 44,
    "battleship": 47,
    "titan": 52,
    "mothership": 53,
    "colony_ship": 31,
    "outpost_ship": 29,
    "troop_transport": 30,
}
SUPPORT_COLORS = {
    "escort_interception": (95, 236, 205),
    "command_accuracy": (108, 169, 255),
    "jamming": (204, 144, 255),
}


@lru_cache(maxsize=256)
def tactical_sprite(kind, color, facing, cell_size=CELL, footprint=(1, 1), design=None, race=None):
    """Scale the saved ship's assembled artwork directly to its zoomed footprint."""
    length = SHIP_LENGTHS.get(kind, 50) * cell_size / 56
    width, height = footprint
    max_width = length if width == 1 else (width - 0.2) * cell_size
    max_height = min(38 * cell_size / CELL, length) if height == 1 else (height - 0.21) * cell_size
    source = load_ship_art(kind, design, race)
    if source is not None:
        sw, sh = source.get_size()
        oriented_w, oriented_h = (sh, sw) if facing else (sw, sh)
        ratio = min(max_width / oriented_w, max_height / oriented_h)
        sprite = ship_sprite(kind, max(1, round(sh * ratio)), facing, design, race).copy()
        if kind != "mothership" and facing:
            if race and race != "terran":
                tinted = combat_art.paint(sprite.copy(), color)
                tinted.set_alpha(72)
                sprite.blit(tinted, (0, 0))
            else:
                combat_art.paint(sprite, color)
        return sprite
    # Procedural guardians and missing-asset fallbacks are drawn large first.
    paint_scale = max(1.0, 2 * max(max_width, max_height) / 60)
    edge = math.ceil(100 * paint_scale)
    art = pg.Surface((edge, edge), pg.SRCALPHA)
    ship_icon(art, (edge // 2, edge // 2), paint_scale, color, kind=kind, facing=facing, design=design)
    bounds = art.get_bounding_rect(min_alpha=16)
    if not bounds.w or not bounds.h:
        return pg.Surface((1, 1), pg.SRCALPHA)
    ratio = min(max_width / bounds.w, max_height / bounds.h)
    return pg.transform.smoothscale(
        art.subsurface(bounds), (max(1, round(bounds.w * ratio)), max(1, round(bounds.h * ratio)))
    )


def draw_support_ranges(surface, battle, selected, project, scale=1):
    if selected is None or selected.hull <= 0:
        return
    # Circular overlays need the battlefield scale as well as the UI scale.
    radius_scale = surface.slot(BOARD).w / BOARD.w if hasattr(surface, "slot") else 1
    for key, _, radius in fleet_support.auras(selected):
        if not battle.accuracy and key != "escort_interception":
            continue
        color = SUPPORT_COLORS[key]
        pg.draw.circle(
            surface, color, project(geometry.center(selected)), round(radius * CELL * scale * radius_scale), 1
        )
        for ally in battle.fleet(selected.owner):
            if (
                ally.id != selected.id
                and fleet_support.eligible(ally, key)
                and math.dist(geometry.center(ally), geometry.center(selected)) <= radius
            ):
                pg.draw.circle(
                    surface, color, project(geometry.center(ally)), round(23 * scale * radius_scale), 1
                )
    # Selecting a supported ship also shows the providers it depends on.
    for key in fleet_support.EFFECTS:
        if not battle.accuracy and key != "escort_interception":
            continue
        for source, _ in fleet_support.sources(battle, selected, key):
            pg.draw.line(
                surface,
                tuple(c // 2 for c in SUPPORT_COLORS[key]),
                project(geometry.center(source)),
                project(geometry.center(selected)),
                1,
            )
    if battle.accuracy and (leader := flagships.source(battle, selected)):
        pg.draw.line(
            surface, (55, 87, 108), project(geometry.center(leader)), project(geometry.center(selected)), 1
        )


def draw_flagship_auras(app, battle, camera):
    """Quiet, always-visible command coverage; follows movement and camera zoom."""
    rings = []
    leaders = {ship.id for owner in battle.sides if (ship := flagships.select(battle, owner))}
    if not leaders:
        return leaders
    for identifier in leaders:
        ship = battle.ship(identifier)
        effect = app.combat_animation
        position = (
            effect.moving_position()
            if effect and effect.kind == "move" and effect.ship_id == ship.id
            else ship.position
        )
        cx, cy = camera.project(geometry.center(ship, position))
        centre = cx - BOARD.x, cy - BOARD.y
        color = tuple(app.empire_color(ship.owner))
        selected = ship.id == app.combat_ship_id
        radius = round(flagships.radius(ship) * camera.cell_size)
        rings.append((centre, color, radius, selected))
    dest = app.canvas.rect(BOARD)
    image = _aura_image(tuple(rings), camera.zoom, dest.size)
    pg.Surface.blit(app.canvas, image, dest)
    return leaders


@lru_cache(maxsize=1)
def _aura_image(rings, zoom, size):
    overlay = pg.Surface(BOARD.size, pg.SRCALPHA)
    for centre, color, radius, selected in rings:
        pg.draw.circle(overlay, (*color, 5 if selected else 3), centre, radius)
        pg.draw.circle(overlay, (*color, 56 if selected else 30), centre, radius, 1)
        pg.draw.circle(overlay, (*color, 30), centre, max(1, round(24 * zoom)))
        pg.draw.circle(overlay, (*color, 95), centre, max(1, round(24 * zoom)), 1)
    return pg.transform.smoothscale(overlay, size)


def cell_center(cell, camera_row=0):
    return round(BOARD.x + (cell[0] + 0.5) * CELL), round(BOARD.y + (cell[1] - camera_row + 0.5) * CELL)


def sprite_for(ship, color, cell, game=None):
    footprint = geometry.size(ship)
    if footprint == (1, 1):
        # Small craft keep their relative scale while filling more of the cell.
        cell *= 1.33 if ship.kind == "combat_drone" else 1.72 if ship.kind in ("scout", "frigate") else 1
    return tactical_sprite(
        ship.kind,
        tuple(color),
        1 if ship.owner == PLAYER else -1,
        max(1, round(cell)),
        footprint,
        ship.design,
        style(game, ship.owner),
    )


def device_rect(d, r):
    factor = d.get_width() / BOARD.w
    return pg.Rect(
        round((r.x - BOARD.x) * factor),
        round((r.y - BOARD.y) * factor),
        round(r.w * factor),
        round(r.h * factor),
    )


def movement_targets(ship, paths):
    """Map reachable hull cells to placements by their exposed leading edge."""
    targets, scores = {}, {}
    width, height = geometry.size(ship)
    for destination, path in paths.items():
        cx, cy = geometry.center(ship, destination)
        # Use the edge entering new cells, so a one-cell move stays clickable
        # even when a faster ship could place its centre under the same pointer.
        if destination[0] != ship.x:
            cx = destination[0] + (width - 1 if destination[0] > ship.x else 0)
        if destination[1] != ship.y:
            cy = destination[1] + (height - 1 if destination[1] > ship.y else 0)
        for cell in geometry.cells(ship, destination):
            score = ((cell[0] - cx) ** 2 + (cell[1] - cy) ** 2, len(path), destination)
            if cell not in scores or score < scores[cell]:
                targets[cell], scores[cell] = destination, score
    return targets


def draw_movement_preview(surface, ship, destination, path, camera):
    """Show the exact landing footprint, including cells over the current hull."""
    scale = camera.zoom
    pg.draw.lines(
        surface,
        CYAN,
        False,
        [camera.project(geometry.center(ship, point)) for point in path],
        max(1, round(2 * scale)),
    )
    overlay = pg.Surface(BOARD.size, pg.SRCALPHA)
    for cell in geometry.cells(ship, destination):
        rect = camera.cell_rect(cell, inset=max(1, round(scale))).move(-BOARD.x, -BOARD.y)
        pg.draw.rect(overlay, (*CYAN, 38), rect)
        pg.draw.rect(overlay, (*CYAN, 145), rect, max(1, round(scale)))
    surface.blit(overlay, BOARD)
    pg.draw.rect(
        surface,
        CYAN,
        camera.ship_rect(ship, destination, inset=max(1, round(scale))),
        max(1, round(2 * scale)),
    )


@lru_cache(maxsize=1)
def grid_image(camera, row_count, cells, ready_range, targets, pixel_size):
    """Reuse the reach and grid overlay until a visible input changes."""
    overlay = pg.Surface(BOARD.size, pg.SRCALPHA)

    def local(r):
        return r.move(-BOARD.x, -BOARD.y)

    if cells and ready_range:
        for x in camera.columns():
            for y in camera.rows(row_count):
                if any(math.dist((x, y), cell) <= ready_range for cell in cells):
                    pg.draw.rect(overlay, (204, 97, 135, 9), local(camera.cell_rect((x, y))))
        reach = round(ready_range * camera.cell_size)
        footprint = camera.cell_rect(cells[0]).union(camera.cell_rect(cells[-1]))
        margin = round((ready_range - 0.5) * camera.cell_size)
        pg.draw.rect(
            overlay,
            (231, 117, 131, 72),
            local(footprint.inflate(2 * margin, 2 * margin)),
            1,
            border_radius=reach,
        )
    radius = max(1, round(2 * camera.zoom))
    for cell in targets:
        rect = camera.cell_rect(cell, inset=max(1, round(camera.zoom)))
        if BOARD.colliderect(rect):
            pg.draw.rect(overlay, (38, 181, 225, 31), local(rect), border_radius=radius)
            pg.draw.rect(overlay, (86, 214, 255, 54), local(rect), 1, border_radius=radius)
    start = local(camera.cell_rect((0, 0))).topleft
    end = local(camera.cell_rect((BOARD_COLUMNS - 1, row_count - 1))).bottomright
    cols, rows = camera.columns(), camera.rows(row_count)
    grid = (119, 174, 225, 23)
    for x in range(cols.start, cols.stop + 1):
        px = local(camera.cell_rect((x, 0))).left
        pg.draw.line(overlay, grid, (px, start[1]), (px, end[1]))
    for y in range(rows.start, rows.stop + 1):
        py = local(camera.cell_rect((0, y))).top
        pg.draw.line(overlay, grid, (start[0], py), (end[0], py))
        for x in range(cols.start, cols.stop + 1):
            px = local(camera.cell_rect((x, 0))).left
            pg.draw.line(overlay, (144, 204, 238, 58), (px - 1, py), (px + 1, py))
    return pg.transform.smoothscale(overlay, pixel_size)


def draw_battlefield(app):
    surface, battle = app.canvas, app.game.combat
    combat_camera.clamp(app)
    camera = combat_camera.view(app)
    project, scale = camera.project, camera.zoom
    size = lambda value: max(1, round(value * scale))
    offset = lambda value: round(value * scale)
    effect = app.combat_animation
    player_turn = app.combat_input_ready()
    selected, preview_target = combat_art.selection(app)
    old_clip = surface.get_clip()
    surface.set_clip(BOARD)
    pixels = pixel_region(surface, BOARD)
    cinema = app.settings["cinematic_combat"]
    flashes = Flashes(pixels, battle, camera) if cinema and effect else None
    cell_pixels = camera.cell_size * pixels.get_width() / BOARD.w
    t = app.time if cinema and app.settings["animated_background"] else 0
    paths = reachable(battle, selected) if selected and player_turn else {}
    targets = movement_targets(selected, paths) if paths else {}
    can_fire = selected and player_turn and battle.can_fire(selected)
    shade = grid_image(
        camera,
        battle.rows,
        tuple(geometry.cells(selected)) if can_fire else (),
        selected.ready_range if can_fire else 0,
        tuple(targets),
        pixels.get_size(),
    )
    pg.Surface.blit(pixels, shade, (0, 0))
    current_cells = set(geometry.cells(selected)) if selected else set()
    move_preview = None
    for cell, destination in targets.items():
        rect = camera.cell_rect(cell, inset=size(1))
        if BOARD.colliderect(rect):
            # The current hull remains selectable. Its exposed destination
            # edges provide movement targets even when the hulls overlap.
            if cell in current_cells:
                continue
            app.button(
                f"combat_cell_{cell[0]}_{cell[1]}",
                "",
                BOARD.clip(rect),
                lambda point=destination: app.move_combat_ship(*point),
                "chart_region",
            )
            if rect.collidepoint(app.mouse):
                move_preview = destination

    draw_support_ranges(surface, battle, selected, project, scale)
    flag_ids = draw_flagship_auras(app, battle, camera)
    if (
        selected
        and preview_target
        and player_turn
        and preview_target.hull > 0
        and any(not BEAMS[w].projectile for w, _, _ in selected.ready_weapons)
    ):
        obstacle = geometry.blocker(battle, selected, preview_target)
        if obstacle:
            start, _ = geometry.firing_points(selected, preview_target)
            stop = geometry.nearest(obstacle, start)
            pg.draw.line(surface, (163, 71, 65), project(start), project(stop), size(1))
            pg.draw.rect(surface, (163, 71, 65), camera.ship_rect(obstacle, inset=size(2)), size(1))
    # Planets remain on the battlefield after their batteries are destroyed.
    for unit in battle.ships:
        planet = combat_planets.planet_for(app.game, unit)
        if planet is None:
            continue
        cx, cy = project(unit.position)
        cell = camera.cell_rect(unit.position)
        if not BOARD.colliderect(cell):
            continue
        surface.set_clip(BOARD.clip(cell))
        before_impact = effect and effect.pre_impact_damage(unit.id) is not None
        combat_planets.draw_base(
            surface,
            app.game,
            unit,
            (cx, cy),
            app.empire_color(unit.owner),
            1 if unit.owner == PLAYER else -1,
            diameter=40 * scale,
            destroyed=unit.hull <= 0 and not before_impact,
        )
        text(
            surface,
            shorten(planet.name, cell.w - size(6), max(6, size(8))),
            (cell.x + size(3), cell.y),
            max(6, size(8)),
            app.empire_color(unit.owner),
        )
        if unit.hull <= 0 and not before_impact:
            text(surface, "BASE LOST", (cx - offset(19), cy + offset(10)), max(5, size(6)), MUTED, "mono")
        surface.set_clip(BOARD)
    if effect and effect.kind == "move":
        moving_ship = battle.ship(effect.ship_id)
        effect.draw(surface, lambda point: project(geometry.center(moving_ship, point)))
    for ship in battle.ships:
        pending_damage = effect.pre_impact_damage(ship.id) if effect else None
        before_impact = pending_damage is not None
        if ship.hull <= 0 and not before_impact:
            continue
        position = (
            effect.moving_position()
            if effect and effect.kind == "move" and effect.ship_id == ship.id
            else ship.position
        )
        cell = camera.ship_rect(ship, position)
        if not BOARD.colliderect(cell):
            continue
        cx, cy = project(geometry.center(ship, position))
        color = combat_art.color_for(app, ship)
        is_selected = ship is selected
        targeted = ship is preview_target
        targetable = bool(
            selected
            and player_turn
            and ship.owner != PLAYER
            and battle.can_fire(selected)
            and in_range(selected, ship, battle)
        )
        box = camera.ship_rect(ship, position, inset=size(2))
        area = device_rect(pixels, cell)
        hull, shields = combat_art.condition(ship, effect)
        planetary = combat_planets.planet_for(app.game, ship) is not None
        if not planetary:
            icon_color = BEAMS[ship.weapon].color if ship.kind == "combat_drone" else color
            sprite = sprite_for(ship, icon_color, cell_pixels, app.game)
            center = area.centerx, area.centery - max(1, round(cell_pixels * 0.018))
            pixels.blit(sprite, sprite.get_rect(center=center))
            if cinema:
                moving = effect and effect.kind == "move" and effect.ship_id == ship.id
                speed = math.sin(math.pi * min(1, effect.elapsed / effect.duration)) if moving else 0
                combat_art.tail(pixels, ship, center, sprite, t, color, speed)
                combat_art.damage_marks(pixels, ship, center, sprite, t, hull)
        if is_selected or targeted or box.collidepoint(app.mouse):
            combat_art.brackets(pixels, device_rect(pixels, box), color, is_selected)
        elif targetable:
            pg.draw.circle(pixels, color, (area.right - 5, area.top + 5), 3, 1)
        combat_art.readout(pixels, ship, area, color, hull, shields)
        if ship.id in flag_ids:
            pole = cell.right - size(23), cell.y + size(4)
            pg.draw.line(surface, color, pole, (pole[0], pole[1] + size(9)), size(1))
            pg.draw.polygon(
                surface, color, (pole, (pole[0] + size(6), pole[1] + size(2)), (pole[0], pole[1] + size(5)))
            )
        if ship.graviton_slow:
            text(
                surface,
                "SLOW",
                (cx - offset(17), cy + offset(4)),
                max(5, size(7)),
                BEAMS["graviton"].color,
                "mono",
            )
        for index, (key, _, _) in enumerate(fleet_support.auras(ship)):
            pg.draw.circle(
                surface, SUPPORT_COLORS[key], (cell.x + size(8 + index * 6), cell.bottom - size(6)), size(2)
            )
        if ship.owner == PLAYER and ship.hull > 0 and not planetary:
            for dx, available in (
                (12, battle.can_move(ship)),
                (19, battle.can_fire(ship) or battle.can_launch(ship)),
            ):
                pg.draw.circle(
                    surface,
                    CYAN if available else LINE,
                    (cell.right - size(25 - dx), cell.y + size(10)),
                    size(2),
                )
        if BOARD.colliderect(box):
            app.button(
                f"combat_ship_{ship.id}",
                "",
                BOARD.clip(box),
                lambda side=ship.owner, sid=ship.id: app.select_combat_ship(side, sid),
                "chart_region",
                enabled=player_turn and ship.hull > 0,
            )
    moving = {f["id"] for f in effect.flights} if effect and effect.kind == "ordnance" else set()
    for shot in battle.projectiles:
        if shot.id in moving:
            continue
        target = battle.ship(shot.target_id)
        position = project(shot.position)
        if not BOARD.inflate(size(30), size(30)).collidepoint(position):
            continue
        shade = BEAMS[shot.weapon].color
        target_center = geometry.nearest(target, shot.position)
        projectile_art.draw(
            surface,
            position,
            (target_center[0] - shot.x, target_center[1] - shot.y),
            shot.weapon,
            zoom=scale,
            phase=t * 12 + shot.id,
        )
        if {shot.source_id, shot.target_id} & {app.combat_ship_id, app.combat_target_id}:
            text(
                surface,
                f"~{combat_projectiles.eta(shot, target)}r",
                (position[0] + size(5), position[1] - size(14)),
                max(7, size(9)),
                shade,
                "mono",
            )

    def anchor(unit):
        center = project(geometry.center(unit))
        return (
            combat_planets.surface_anchor(center, 1 if unit.owner == PLAYER else -1, diameter=40 * scale)
            if combat_planets.planet_for(app.game, unit)
            else center
        )

    if effect and effect.kind == "ordnance":
        anchors = {
            unit.id: anchor(unit) for unit in battle.ships if combat_planets.planet_for(app.game, unit)
        }
        effect.draw(
            surface,
            project,
            explosion_scale=scale * CELL / 56,
            anchors=anchors,
            planet_explosion_scale=0.35 * scale,
            projectile_zoom=scale,
            live_projectile_ids={shot.id for shot in battle.projectiles},
            flashes=flashes,
        )
    if effect and effect.kind in ("fire", "launch_projectile"):
        attacker, target = battle.ship(effect.ship_id), battle.ship(effect.target_id)
        origin = (
            anchor(attacker) if combat_planets.planet_for(app.game, attacker) else project(effect.path[0])
        )
        impact = anchor(target) if combat_planets.planet_for(app.game, target) else project(effect.path[1])
        if flashes and effect.kind == "fire":
            if not combat_planets.planet_for(app.game, attacker):
                origin = contact(camera.ship_rect(attacker), impact, 0.84)
            if effect.absorbed and not effect.missed and not combat_planets.planet_for(app.game, target):
                impact = contact(camera.ship_rect(target), origin, 1.05)
        effect.draw(
            surface,
            project,
            origin=origin,
            target=impact,
            flashes=flashes,
            explosion_scale=scale
            * (
                0.35
                if combat_planets.planet_for(app.game, target)
                else SHIP_LENGTHS.get(target.kind, 50) / 47
            ),
            projectile_zoom=scale,
        )
    if move_preview is not None:
        draw_movement_preview(surface, selected, move_preview, paths[move_preview], camera)
        ghost = sprite_for(selected, combat_art.color_for(app, selected), cell_pixels, app.game).copy()
        ghost.set_alpha(129)
        dest = device_rect(pixels, camera.ship_rect(selected, move_preview))
        pixels.blit(ghost, ghost.get_rect(center=dest.center))
    surface.set_clip(old_clip)


def contact(box, toward, fraction):
    """Point on the apparent ellipse of a hull, along the line of sight."""
    dx, dy = toward[0] - box.centerx, toward[1] - box.centery
    distance = math.hypot(dx / box.w, dy / box.h)
    if not distance:
        return box.center
    f = min(1.0, 0.5 * fraction / distance)
    return round(box.centerx + dx * f), round(box.centery + dy * f)


def results(app, area):
    surface, game, battle = app.canvas, app.game, app.game.combat
    simulator = getattr(app, "combat_simulator", False)
    enemy = battle.enemy(PLAYER)
    x, y, width = area.x + 16, area.top + 22, area.w - 32
    title = (
        "Victory"
        if battle.status == "player_victory"
        else "Fleet withdrawn"
        if battle.status == "player_retreat"
        else "Enemy withdrew"
        if battle.status.endswith("_retreat")
        else "Defeat"
    )
    text(surface, title, (x, y), 29, GOLD, "title")
    lost = {
        side: sum(
            s.hull == 0 and s.kind not in ("combat_drone", "missile_base", "mothership")
            for s in battle.fleet(side, alive=False)
        )
        for side in (PLAYER, enemy)
    }
    text(surface, f"Your ships lost: {lost[PLAYER]}", (x, y + 50), 16, CYAN)
    text(
        surface,
        f"{'Guardians' if battle.guardian else 'Enemy ships'} lost: {lost[enemy]}",
        (x, y + 81),
        16,
        RIVAL_COLOR,
    )
    details_y = y + 112
    disabled = sum(s.kind == "mothership" and s.hull == 0 for s in battle.ships)
    if disabled:
        text(surface, f"{disabled} motherships disabled", (x, details_y), 11, GOLD)
        details_y += 27
    if any(s.kind == "missile_base" for s in battle.ships):
        bases_lost = {
            side: sum(s.hull == 0 and s.kind == "missile_base" for s in battle.fleet(side, alive=False))
            for side in (PLAYER, enemy)
        }
        text(
            surface,
            shorten(f"Missile bases lost: {bases_lost[PLAYER]} yours · {bases_lost[enemy]} enemy", width, 14),
            (x, details_y),
            12,
            MUTED,
        )
        details_y += 27
    if any(s.drone_bays for s in battle.ships):
        text(
            surface,
            shorten("Surviving drones return to their carriers.", width, 14),
            (x, details_y),
            11,
            MUTED,
        )
        details_y += 27
    caption = "Surviving ships remain in orbit. Hull damage is retained; colonies keep their current owners."
    if battle.retreat_destination is not None:
        caption = f"The withdrawing fleet is travelling to {game.system_name(battle.retreat_destination)}. Surviving ships retain their hull damage."
    elif battle.encounter_id is not None:
        caption = (
            "Pirates defeated. Their bounty and recovered stores have been added to your reserves. Return to the system to review any remaining threats."
            if battle.status == "player_victory"
            else "The pirate fleet remains. Surviving raiders retain their hull damage; bring a stronger escort."
        )
    elif battle.guardian:
        spec = MONSTERS[battle.guardian.kind]
        caption = (
            f"{spec.reward}. Protected worlds are now open for colonization. Bring colony ships to settle them."
            if battle.status == "player_victory"
            else "The guardian still controls this system. Assemble a stronger fleet to claim its worlds."
        )
        from . import black_holes

        if site := black_holes.at(game, battle.system_id):
            caption = (
                f"Recovered {black_holes.RELICS[site.relic_id].name}. View it in Info → Legendary artifacts. Placement and bonuses remain planned."
                if battle.status == "player_victory"
                else "The legendary guardian still protects the relic. A retreat or defeat earns no reward."
            )
        if battle.status == "player_victory" and spec.research_reward:
            caption = f"Ancient ruins recovered: +{spec.research_reward} RP added to your research. The rich world is now open for colonization."
    if disabled:
        caption = "Open a disabled mothership in the system view to board it with troop transports, raid its stores or destroy it for salvage."
    if simulator:
        from .combat_sandbox import battle_report

        report = battle_report(game)
        caption = (
            f"{battle.round} rounds · {battle.shots_fired} shots. "
            f"Ship hull remaining: {report['player']['hull_remaining']} yours / {report['rival']['hull_remaining']} enemy. "
            "Rematch restores the original fleets, equipment and seed. Edit fleets to change the matchup."
        )
    if area.w > 500:
        paragraph(surface, caption, (area.centerx, y), area.w // 2 - 20, 16, MUTED, 24)
    else:
        paragraph(surface, caption, (x, details_y + 4), width, 15, MUTED, 21)


def draw_combat(app):
    surface = app.canvas
    regions = combat_layout.regions(*surface.layout.size)
    with surface.native_space():
        combat_sky.draw(app, regions.field)
    draw_battlefield(app)
    combat_hud.draw(app, regions, results, lambda ship, tint, cell: sprite_for(ship, tint, cell, app.game))
