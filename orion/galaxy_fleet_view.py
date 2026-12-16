"""Clickable galaxy fleets, their ship manifest, and destination previews."""

from dataclasses import replace
from functools import lru_cache, wraps
from math import floor, hypot, sin
import pygame as pg

from .civilisation_art import style

from .colony_view import turn_label
from .fleet_art import ship_icon, ship_portrait
from .monster_art import draw_guardian_symbol
from .fleets import group_fleets
from .frame_cache import cached_in_frame
from .model import PLAYER, RIVAL
from .galaxy_labels import label_size, system_label
from .galaxy_console import console_panel, header_plate
from .galaxy_chrome import PANEL as CHART_PANEL, RULE, gradient
from .galaxy_style import clean_map, map_style
from . import galaxy_light
from .galaxy_star_art import star_hit_radius, star_zoom_scale
from .galaxy_fleet_icons import ICON_BOX, draw_map_ship, flight_heading, visible_course
from . import monsters, navigation, black_holes, hyperlanes
from .hyperlane_art import LANE_COLOR
from .black_hole_view import hit_rect
from .production import SHIP_TYPES
from . import production as production_balance
from .designs import HULLS
from .ui import CYAN, FAINT, GOLD, INK, LINE, MUTED, RED, RIVAL_COLOR, font, panel, paragraph, shorten, text

FLEET_SHIPS_PER_PAGE = 6
PICKER_COLUMNS = 4
PICKER_SHIPS_PER_PAGE = PICKER_COLUMNS*3
SELECTED_BORDER = (67, 170, 255)
HULL_BLUE = (100, 203, 255)
HULL_TRACK = (43, 62, 77)
DOCK_OFFSET = (22, 22)
DOCK_SPACING = 30
DOCK_COLUMNS = 3


def _map_layout_in_frame(build):
    """Share read-only marker geometry across layers of a single map draw."""
    @cached_in_frame
    def layout(game, app, bounds):
        return build(app, pg.Rect(bounds))

    @wraps(build)
    def lookup(app, map_rect):
        return layout(app.game, app, tuple(map_rect))
    return lookup


def draw_dashed_route(surface, color, origin, destination):
    """Screen-sized dashes whose phase stays anchored to the route while panning."""
    dx, dy = destination[0]-origin[0], destination[1]-origin[1]
    length = hypot(dx, dy)
    clipped = surface.get_clip().clipline(origin, destination)
    if length < 1 or not clipped:
        return
    ux, uy = dx/length, dy/length
    first, last = ((point[0]-origin[0])*ux+(point[1]-origin[1])*uy for point in clipped)
    # Skip off-screen dashes without restarting the pattern at the viewport edge.
    offset = max(0, floor(first/11)*11)
    while offset <= min(length, last+1):
        end = min(offset+6, length)
        start_point = (round(origin[0]+ux*offset), round(origin[1]+uy*offset))
        end_point = (round(origin[0]+ux*end), round(origin[1]+uy*end))
        pg.draw.line(surface, color, start_point, end_point, 1)
        offset += 11


@cached_in_frame
def _issued_courses(game, app):
    """Only courses visible to the current player can affect the map."""
    routes = {}
    for ship in game.visible_ships():
        if visible_course(app, ship):
            start, end = sorted((ship.system_id, ship.destination))
            routes[(ship.owner, start, end)] = tuple(c*3//5 for c in app.empire_color(ship.owner))
    return routes


def draw_clean_fleet_routes(app, map_rect):
    """Show issued courses immediately and preview the selected fleet's target."""
    if not clean_map(app):
        return
    surface, game = app.canvas, app.game
    clip = surface.get_clip()
    surface.set_clip(clip.clip(map_rect))
    routes = _issued_courses(game, app).copy()
    ships = [s for s in ordered_ships(app) if s.owner == PLAYER and not s.in_transit]
    if ships and not game.strategy_error():
        ship = ships[0]
        target = app.fleet_route_target()
        if target != ship.system_id:
            keeping = all(s.departure_pending and s.destination == target for s in ships)
            blocked = not keeping and not game.can_reach(target, ships=ships)
            start, end = sorted((ship.system_id, target))
            routes[(ship.owner, start, end)] = RED if blocked else GOLD
    for (_, start, end), color in routes.items():
        draw_dashed_route(surface, color, app.star_pos(game.systems[start]),
                          app.star_pos(game.systems[end]))
    surface.set_clip(clip)


def draw_fleet_exhaust(app, map_rect):
    """Draw behind names and stars. Only the light changes between turns."""
    surface = app.canvas
    for ships, marker, _ in compact_fleet_markers(app, map_rect):
        ship = ships[0]
        if not (ship.in_transit and visible_course(app, ship)):
            continue
        pulse = sin(5*app.time+ship.id) if app.settings["animated_background"] else 0
        galaxy_light.add_light(surface, surface.point(marker.center), galaxy_light.EXHAUST,
                               (100+7*pulse)*surface.scale, heading=flight_heading(app, ship))


def docking_slots(app, groups):
    """Retain occupied dock slots across arrivals, splits, panning and renaming.

    This is disposable view state only. A campaign's ship records never change.
    Existing ship membership keeps its slot; new groups fill the first free one.
    """
    previous_game, previous = getattr(app, "_fleet_docking_slots", (None, {}))
    if previous_game is not app.game:
        previous = {}
    docked = [ships for ships in groups if not ships[0].in_transit and not visible_course(app, ships[0])]
    # Reserve established groups before placing newly arrived groups.
    docked.sort(key=lambda ships: (not any((ships[0].system_id, s.id) in previous for s in ships), ships[0].id))
    occupied, result, retained = {}, {}, {}
    for ships in docked:
        sid = ships[0].system_id
        used = occupied.setdefault(sid, set())
        old_slots = sorted({previous[(sid, s.id)] for s in ships if (sid, s.id) in previous})
        slot = next((slot for slot in old_slots if slot not in used), None)
        if slot is None:
            slot = 0
            while slot in used:
                slot += 1
        used.add(slot)
        result[ships[0].id] = slot
        retained.update({(sid, s.id): slot for s in ships})
    app._fleet_docking_slots = (app.game, retained)
    return result


@_map_layout_in_frame
def compact_fleet_markers(app, map_rect):
    """Docked icons keep fixed slots; queued icons line up at their route's start."""
    groups = group_fleets(app.game.visible_ships())
    slots = docking_slots(app, groups)
    scale = star_zoom_scale(app.map_camera.zoom)
    docks = {}
    dock_obstacles = {}
    for ships in groups:
        ship = ships[0]
        if ship.id not in slots:
            continue
        slot = slots[ship.id]
        x, y = app.star_pos(app.game.systems[ship.system_id])
        rect = pg.Rect(0, 0, ICON_BOX, ICON_BOX)
        rect.center = (round(x+DOCK_OFFSET[0]*scale+(slot % DOCK_COLUMNS)*DOCK_SPACING),
                       round(y+DOCK_OFFSET[1]*scale+(slot // DOCK_COLUMNS)*DOCK_SPACING))
        docks[ship.id] = rect
        dock_obstacles.setdefault(ship.system_id, []).append(rect)
    result = []
    for ships in groups:
        ship = ships[0]
        anchor = app.map_pos(*navigation.position(app.game, ship))
        if not map_rect.collidepoint(anchor):
            continue
        x, y = anchor
        if visible_course(app, ship) and ship.turns_remaining == ship.travel_total:
            end = app.star_pos(app.game.systems[ship.destination])
            dx, dy = end[0]-x, end[1]-y
            length = hypot(dx, dy)
            if length:
                # Keep an unadvanced icon near the origin and behind its first real
                # travel step. A fixed clearance can otherwise place it halfway
                # along a short route, then make it jump back on End Turn.
                first_step = replace(ship, departure_pending=False,
                                     turns_remaining=max(0, ship.travel_total-1))
                next_x, next_y = app.map_pos(*navigation.position(app.game, first_step))
                limit = min(length*.1, hypot(next_x-x, next_y-y)/2)
                distance = min(32*scale, limit)
                # Closer docks must not hide a just-departing fleet's click target.
                # Avoid them only within the departure area; never fake progress
                # just to make room for a click target on a crowded route.
                candidate = pg.Rect(0, 0, ICON_BOX, ICON_BOX)
                while distance < limit:
                    candidate.center = round(x+dx/length*distance), round(y+dy/length*distance)
                    if candidate.collidelist(dock_obstacles.get(ship.system_id, [])) == -1:
                        break
                    distance = min(distance+2, limit)
                x += dx/length*distance
                y += dy/length*distance
        elif not ship.in_transit:
            x, y = docks[ship.id].center
        rect = pg.Rect(0, 0, ICON_BOX, ICON_BOX)
        rect.center = round(x), round(y)
        if rect.colliderect(map_rect):
            result.append((ships, rect, anchor))
    return result


def ordered_ships(app):
    identifiers = app.map_order_ids or ((app.route_ship_id,) if app.route_ship_id is not None else ())
    return [s for s in app.game.ships if s.id in identifiers]


def fleet_cruise_speed(game, ships):
    bonus = game.ship_speed_bonus(slow=any(s.habitat for s in ships))
    return production_balance.SHIP_SPEED*(100+bonus)


def draw_fuel_range(app, map_rect):
    """The actual union of supply areas, with no lines inside overlapping circles."""
    game = app.game
    if not (app.map_order_ids or app.route_ship_id is not None):
        return
    rx, ry = app.map_camera.radii(game.fuel_range(ships=ordered_ships(app)), map_rect)
    ellipses = []
    for system in game.supply_centers():
        x, y = app.star_pos(system)
        ellipses.append((round(x-map_rect.x-rx), round(y-map_rect.y-ry), max(1, round(rx*2)), max(1, round(ry*2))))
    app.canvas.blit(fuel_range_overlay(map_rect.size, tuple(ellipses), app.empire_color(PLAYER)), map_rect.topleft)


@lru_cache(maxsize=8)
def fuel_range_overlay(size, ellipses, color):
    # A margin prevents the viewport's clipping edge becoming a false range boundary.
    shape = pg.Surface((size[0]+4, size[1]+4), pg.SRCALPHA)
    for ellipse in ellipses:
        pg.draw.ellipse(shape, (255, 255, 255, 255), pg.Rect(ellipse).move(2, 2))
    union = pg.mask.from_surface(shape)
    interior = union.copy()
    for offset in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        interior = interior.overlap_mask(union, offset)
    boundary = union.copy()
    boundary.erase(interior, (0, 0))
    fill = union.to_surface(setcolor=(*color, 19), unsetcolor=(0, 0, 0, 0))
    edge = boundary.to_surface(setcolor=(*color, 90), unsetcolor=(0, 0, 0, 0))
    fill.blit(edge, (0, 0))
    return fill.subsurface((2, 2, *size)).copy()


@lru_cache(maxsize=1)
def marker_offsets():
    # A nearby free badge keeps dense clusters and newly departed ships clickable.
    return sorted(((x*8, y*8) for x in range(-120, 121) for y in range(-72, 73)),
                  key=lambda p: (p[0]**2+p[1]**2, p[1], p[0]))


def _name_position(preferred, anchor, bounds, obstacles, routes):
    """Try adjacent spots before a dense layout needs the general grid search."""
    x, y = anchor
    rect = pg.Rect(preferred)
    gap = rect.x-x
    for left, top in ((rect.x, rect.y), (rect.x, rect.y-9), (rect.x, rect.y+9),
                      (x-rect.w//2, y+gap), (x-rect.w//2, y-gap-rect.h),
                      (x-gap-rect.w, rect.y)):
        slot = pg.Rect((left, top), rect.size)
        if not bounds.contains(slot) or slot.collidelist(obstacles) != -1:
            continue
        clearance = slot.inflate(6, 6)
        if not any(clearance.clipline(line) for line in routes):
            return slot
    return None


@lru_cache(maxsize=8)
def marker_layout(bounds, star_obstacles, preferred_rects, padding=4, *, anchors=(), routes=()):
    """Only recompute placement when fleet positions or membership change."""
    bounds = pg.Rect(bounds)
    obstacles = [pg.Rect(rect) for rect in star_obstacles]
    result = []
    for index, preferred in enumerate(preferred_rects):
        if anchors:
            slot = _name_position(preferred, anchors[index], bounds, obstacles, routes)
            if slot is not None:
                obstacles.append(slot.inflate(padding, padding))
                result.append(tuple(slot))
                continue
        rect = pg.Rect(preferred).clamp(bounds)
        for dx, dy in marker_offsets():
            candidate = pg.Rect(preferred).move(dx, dy)
            if bounds.contains(candidate) and candidate.collidelist(obstacles) == -1:
                rect = candidate
                break
        else:
            # A map with fleets at nearly every star can need gaps between the
            # coarse grid positions. Search those gaps before accepting overlap.
            best_distance = float("inf")
            for y in range(bounds.top, bounds.bottom-rect.h+1, 2):
                for x in range(bounds.left, bounds.right-rect.w+1, 2):
                    distance = (x-preferred[0])**2+(y-preferred[1])**2
                    if distance >= best_distance:
                        continue
                    candidate = pg.Rect(x, y, rect.w, rect.h)
                    if candidate.collidelist(obstacles) == -1:
                        rect, best_distance = candidate, distance
        obstacles.append(rect.inflate(padding, padding))
        result.append(tuple(rect))
    return tuple(result)


@_map_layout_in_frame
def star_label_rects(app, map_rect):
    """Keep names inside the rectangular map and clear of nearby stars and names."""
    systems = app.map_systems()
    style = map_style(app)
    scale = star_zoom_scale(app.map_camera.zoom) if style == "clean" else 1
    radius = star_hit_radius(app.map_camera.zoom) if style == "clean" else 15
    obstacles = []
    named_ids = []
    preferred = []
    anchors = []
    routes = ()
    for system in systems:
        x, y = app.star_pos(system)
        hole = system.kind == black_holes.KIND
        obstacles.append(hit_rect((x, y)) if hole else
                         pg.Rect(round(x)-radius, round(y)-radius, 2*radius, 2*radius))
        label = system_label(app.game, system, style)
        if label:
            width, height = label_size(label, style, app.canvas.scale)
            top = round(y)-height//2 if style == "clean" else round(y)-9
            offset = 36 if hole else round(24*scale) if style == "clean" else 17
            named_ids.append(system.id)
            if style == "clean":
                anchors.append((round(x), round(y)))
            preferred.append((round(x)+offset, top, width, height))
    obstacles.extend(app.map_overlays())
    if style == "clean":
        obstacles.extend(rect.inflate(4, 4) for _, rect, _ in compact_fleet_markers(app, map_rect))
        systems_by_id = app.game.systems
        segments = (map_rect.clipline(app.star_pos(systems_by_id[start]), app.star_pos(systems_by_id[end]))
                    for _, start, end in _issued_courses(app.game, app))
        routes = tuple(line for line in segments if line)
    rectangles = marker_layout(tuple(map_rect.inflate(-10, -10)),
                               tuple(tuple(r) for r in obstacles), tuple(preferred),
                               anchors=tuple(anchors), routes=routes)
    return {sid: pg.Rect(rect) for sid, rect in zip(named_ids, rectangles)}


def star_obstacles(app, map_rect, radius=21):
    if clean_map(app):
        radius = round(radius*star_zoom_scale(app.map_camera.zoom))
    obstacles = app.map_overlays()
    for system in app.map_systems():
        x, y = app.star_pos(system)
        obstacles.append(hit_rect((x, y)) if system.kind == black_holes.KIND else
                         pg.Rect(int(x)-radius, int(y)-radius, radius*2, radius*2))
    # Label bounds include the bold glyphs; keep a one-pixel gap on each side.
    obstacles.extend(rect.inflate(2, 2) for rect in star_label_rects(app, map_rect).values())
    if clean_map(app):
        obstacles.extend(rect.inflate(4, 4) for _, rect, _ in compact_fleet_markers(app, map_rect))
    return obstacles


@_map_layout_in_frame
def guardian_markers(app, map_rect):
    """Known threats have their own symbol and hit target; hidden deaths stay private."""
    guardians = [g for g in app.game.guardians if monsters.known_status(app.game, g.system_id) == "alive"
                 and map_rect.collidepoint(app.star_pos(app.game.systems[g.system_id]))]
    if not guardians:
        return []
    obstacles = star_obstacles(app, map_rect)
    anchors = [app.star_pos(app.game.systems[g.system_id]) for g in guardians]
    preferred = [(round(x)-34, round(y)-33, 24, 24) for x, y in anchors]
    rectangles = marker_layout(tuple(map_rect.inflate(-8, -8)), tuple(tuple(r) for r in obstacles), tuple(preferred))
    return [(g, pg.Rect(rect), anchor) for g, rect, anchor in zip(guardians, rectangles, anchors)]


def draw_map_guardians(app, map_rect):
    old_clip = app.canvas.get_clip()
    app.canvas.set_clip(map_rect)
    compact = clean_map(app)
    for guardian, rect, anchor in guardian_markers(app, map_rect):
        color = guardian.spec.color
        if not compact:
            pg.draw.line(app.canvas, tuple(c//3 for c in color), anchor, rect.center, 1)
            panel(app.canvas, rect, (9, 17, 28), color)
        draw_guardian_symbol(app.canvas, rect.center, guardian.kind, 13 if compact else 18)
        app.map_button(f"guardian_{guardian.system_id}", rect,
                       lambda sid=guardian.system_id: app.select_star(sid))
    app.canvas.set_clip(old_clip)


@_map_layout_in_frame
def pirate_markers(app, map_rect):
    from . import encounters
    systems = sorted({e.system_id for e in app.game.encounters.fleets
                      if encounters.known_status(app.game, e) in ("active", "incoming")
                      and map_rect.collidepoint(app.star_pos(app.game.systems[e.system_id]))})
    if not systems:
        return []
    obstacles = star_obstacles(app, map_rect)
    obstacles.extend(rect.inflate(3, 3) for _, rect, _ in guardian_markers(app, map_rect))
    anchors = [app.star_pos(app.game.systems[sid]) for sid in systems]
    preferred = [(round(x)+17, round(y)-33, 24, 24) for x, y in anchors]
    rectangles = marker_layout(tuple(map_rect.inflate(-8, -8)), tuple(tuple(r) for r in obstacles), tuple(preferred))
    return [(sid, pg.Rect(rect), anchor) for sid, rect, anchor in zip(systems, rectangles, anchors)]


def draw_map_pirates(app, map_rect):
    from .encounter_view import draw_pirate_badge
    from .encounters import COLOR
    clip = app.canvas.get_clip()
    app.canvas.set_clip(map_rect)
    compact = clean_map(app)
    for sid, rect, anchor in pirate_markers(app, map_rect):
        if not compact:
            pg.draw.line(app.canvas, tuple(c//3 for c in COLOR), anchor, rect.center, 1)
            panel(app.canvas, rect, (9, 17, 28), COLOR)
        draw_pirate_badge(app.canvas, rect.center, 13 if compact else 18)
        app.map_button(f"pirates_{sid}", rect, lambda system_id=sid: app.open_encounters(system_id))
    app.canvas.set_clip(clip)


def fleet_markers(app, map_rect):
    """Clean has fixed anchors; Classic retains its collision-avoiding badges."""
    if clean_map(app):
        return compact_fleet_markers(app, map_rect)
    # Reserve each star's full click target; extra halo padding can consume the
    # last free badge positions on a 72-system map with multiple fleets per star.
    obstacles = star_obstacles(app, map_rect, radius=18)
    obstacles.extend(rect.inflate(4, 4) for _, rect, _ in guardian_markers(app, map_rect))
    obstacles.extend(rect.inflate(4, 4) for _, rect, _ in pirate_markers(app, map_rect))
    bounds = map_rect.inflate(-8, -8)
    anchors, preferred_rects = [], []
    groups = []
    for ships in sorted(group_fleets(app.game.visible_ships()), key=lambda ships: (ships[0].has_course, ships[0].id)):
        ship = ships[0]
        nx, ny = navigation.position(app.game, ship)
        x, y = app.map_pos(nx, ny)
        if not map_rect.collidepoint((x, y)):
            continue
        groups.append(ships)
        anchors.append((x, y))
        preferred = (x+12, y+12) if ship.has_course else (x+18, y+23)
        width = max(44, 32+font(11, "mono_bold").size(str(len(ships)))[0])
        habitat = any(s.habitat is not None for s in ships)
        preferred_rects.append(tuple(pg.Rect(*preferred, max(72, width) if habitat else width, 42 if habitat else 23)))
    rectangles = marker_layout(tuple(bounds), tuple(tuple(r) for r in obstacles), tuple(preferred_rects), padding=2)
    # Very crowded full-galaxy views can need smaller badges to leave room for
    # navigation. Keep every fleet clickable instead of accepting an overlap.
    occupied = list(obstacles)
    crowded = False
    for rectangle in rectangles:
        badge = pg.Rect(rectangle)
        crowded |= badge.collidelist(occupied) != -1
        occupied.append(badge)
    if crowded:
        smaller = tuple((x, y, max(40, width-4), height if height > 23 else 20) for x, y, width, height in preferred_rects)
        rectangles = marker_layout(tuple(bounds), tuple(tuple(r) for r in obstacles), smaller, padding=0)
    return [(ships, pg.Rect(rect), anchor) for ships, rect, anchor in zip(groups, rectangles, anchors)]


def draw_map_fleets(app, map_rect):
    surface, game = app.canvas, app.game
    clip = surface.get_clip()
    surface.set_clip(map_rect)
    markers = fleet_markers(app, map_rect)
    compact = clean_map(app)
    # A visible route can cross the viewport while its fleet is off screen.
    for ships in group_fleets(game.visible_ships()):
        ship = ships[0]
        if ship.has_course and not compact:
            color = LANE_COLOR if ship.hyperlane and ship.owner == PLAYER else app.empire_color(ship.owner)
            origin = app.star_pos(game.systems[ship.system_id])
            end = app.star_pos(game.systems[ship.destination])
            pg.draw.line(surface, tuple(c//3 for c in color), origin, end, 1)
    order_ids = app.map_order_ids or ((app.route_ship_id,) if app.route_ship_id is not None else ())
    if order_ids and not compact:
        ship = next((s for s in game.ships if s.id == order_ids[0]), None)
        if ship:
            origin = app.star_pos(game.systems[ship.system_id])
            target = app.fleet_route_target() if app.map_order_ids else game.selected_system
            end = app.star_pos(game.systems[target])
            keeping = ship.departure_pending and target == ship.destination
            blocked = target != ship.system_id and not keeping and not game.can_reach(target, ships=ordered_ships(app))
            pg.draw.line(surface, RED if blocked else GOLD, origin, end, 2)
    for ships, rect, anchor in markers:
        faction_color = app.empire_color(ships[0].owner)
        selected = any(s.id in order_ids for s in ships)
        color = GOLD if selected else faction_color
        habitat = any(s.habitat is not None for s in ships)
        if compact:
            center = rect.center
            if selected:
                pg.draw.rect(surface, color, rect, 1, border_radius=3)
        else:
            pg.draw.line(surface, tuple(c//2 for c in color), anchor, rect.center, 1)
            pg.draw.circle(surface, color, (int(anchor[0]), int(anchor[1])), 2)
            panel(surface, rect, (11, 27, 36), color)
            pg.draw.line(surface, color, (rect.left+6, rect.top), (rect.right-7, rect.top))
            center = (rect.x+(20 if habitat else 14), rect.centery)
            if habitat:
                text(surface, str(len(ships)), (rect.x+42, rect.y+7), 11, color, "mono_bold")
                caption = f"{ships[0].turns_remaining}T" if ships[0].in_transit else "SHIPS" if len(ships)>1 else "HOME"
                text(surface, caption, (rect.x+42, rect.y+25), 8, MUTED)
            else:
                text(surface, str(len(ships)), (rect.x+28, rect.y+5), 11, color, "mono_bold")
        draw_map_ship(surface, center, faction_color, habitat, flight_heading(app, ships[0]),
                      box=min(ICON_BOX, rect.h))
        app.map_button(f"map_fleet_{ships[0].id}", rect,
                       lambda sid=ships[0].id: app.open_map_fleet(sid))
    surface.set_clip(clip)


def draw_fleet_tile(app, ship, tile, editable, owner_color):
    surface = app.canvas
    selected = editable and ship.id in app.fleet_selected_ids
    button = app.button(f"fleet_select_{ship.id}", "", tile,
                        lambda: app.toggle_fleet_ship(ship.id), "hotspot", enabled=editable)
    active = editable and app.is_active(button)
    fill = (26, 48, 65) if active else (15, 33, 48) if selected else (12, 23, 32)
    border = SELECTED_BORDER if selected else MUTED if active else LINE
    pg.draw.rect(surface, fill, tile, border_radius=6)
    pg.draw.rect(surface, border, tile, 2 if selected else 1, border_radius=6)
    if active and app.keyboard_mode:
        pg.draw.rect(surface, INK, tile.inflate(-10, -10), 1, border_radius=3)

    bar = pg.Rect(tile.x+8, tile.bottom-11, tile.w-16, 5)
    art = pg.Rect(tile.x+5, tile.y+4, tile.w-10, bar.top-tile.y-8)
    ship_portrait(surface, art, ship.kind, owner_color, design=ship.design, race=style(app.game, ship.owner))
    pg.draw.rect(surface, HULL_TRACK, bar, border_radius=3)
    hull = min(max(0, ship.hull), ship.max_hull)
    if hull > 0:
        filled = bar.copy()
        filled.w = max(1, round(bar.w*hull/ship.max_hull))
        pg.draw.rect(surface, HULL_BLUE, filled, border_radius=3)

    if ship.habitat:
        home = pg.Rect(tile.right-25, tile.y+3, 22, 22)
        app.button(f"mothership_open_{ship.id}", "", home, lambda: app.open_mothership(ship.id))
        x, y = home.center
        pg.draw.lines(surface, INK, False, [(x-7, y), (x, y-6), (x+7, y)], 2)
        pg.draw.lines(surface, INK, False, [(x-5, y), (x-5, y+6), (x+5, y+6), (x+5, y)], 2)


def destination_detail(game, target):
    """Report only information from the player's survey and current visibility."""
    known = game.known_system(target.id)
    enemy_count = len(game.foreign_fleet(target.id)) if game.system_visible(target.id) else 0
    targets = sum(not p.colonized and game.can_settle(p) for p in known.worlds) if known else 0
    detail = ("Unsurveyed · Planets unknown" if known is None else
              "Last survey · Activity unknown" if not game.system_visible(target.id) else
              f"{enemy_count} rival ships in orbit" if enemy_count else f"{targets} worlds available to settle")
    danger = black_holes.risk(game, target.id) or monsters.known_status(game, target.id) == "alive"
    if black_holes.at(game, target.id):
        detail = "FATAL APPROACH · Fleet will be lost" if black_holes.risk(game, target.id) else "Black-hole expedition · Guardian site"
    elif danger:
        detail = f"Guardian at destination · {monsters.at(game, target.id).spec.name}"
    return detail, danger


def draw_route_preview(app, target, ships, rect):
    """Show the proposed order below the portraits without changing selection."""
    game, surface = app.game, app.canvas
    first = ships[0]
    origin = game.systems[first.system_id]
    if target.id == origin.id:
        return
    keeping = first.departure_pending and first.destination == target.id
    lane = first.hyperlane if keeping else hyperlanes.connects(game, origin.id, target.id)
    blocked = not keeping and not game.can_reach(target.id, ships=ships)
    x, y, width = rect.left+12, rect.bottom+5, rect.width-24
    surface.fill(RULE, (x, y, width, 1))
    heading = "FORGOTTEN HYPERLANE · 1 TURN" if lane else "DESTINATION"
    text(surface, heading, (x, y+12), 12, GOLD, "mono")
    name = game.system_name(target.id)
    text(surface, shorten(name, width, 19, "title"), (x, y+33), 19, INK, "title")
    if keeping:
        status = f"Saved course kept · {turn_label(first.turns_remaining)}"
    elif blocked:
        status = "Out of range"
    else:
        duration = game.travel_turns(origin, target, ships=ships)
        status = f"Arrival in {turn_label(duration)}"
    text(surface, status, (x, y+62), 15, RED if blocked else CYAN)
    if lane:
        fuel = "No fuel limit"
    else:
        distance = game.supply_distance(target.id)
        fuel = f"{distance:.1f} / {game.fuel_range(ships=ships):g} ly from supply"
    text(surface, fuel, (x, y+85), 14, MUTED)
    detail, danger = destination_detail(game, target)
    text(surface, shorten(detail, width, 14), (x, y+107), 14, RED if danger else MUTED)


def draw_fleet_popup(app, target=None):
    """Draw four ship portraits per row in the galaxy chart's fleet picker."""
    surface, game = app.canvas, app.game
    ships = app.sync_fleet_selection()
    if not ships:
        app.close_fleet_popup()
        return
    first = ships[0]
    editable = first.owner == PLAYER and not first.in_transit and game.strategy_error(PLAYER) is None
    app.map_order_ids = tuple(sorted(app.fleet_selected_ids)) if editable else ()
    owner_color = app.empire_color(first.owner)

    pane = app.galaxy_layout.inspector
    columns = PICKER_COLUMNS
    gap, margin, header = 6, 12, 81
    width = min(pane.w, 2*margin+columns*84+(columns-1)*gap)
    tile_w = (width-2*margin-(columns-1)*gap)//columns
    rows = (min(len(ships), PICKER_SHIPS_PER_PAGE)+columns-1)//columns
    pages = (len(ships)+PICKER_SHIPS_PER_PAGE-1)//PICKER_SHIPS_PER_PAGE
    pager_h = 40 if pages > 1 else 0
    tile_h = min(tile_w+4, (pane.h-header-margin-pager_h-(rows-1)*gap)//rows)
    grid_h = rows*tile_h+(rows-1)*gap
    rect = pg.Rect(0, pane.y, width, header+grid_h+margin+pager_h)
    rect.centerx = pane.centerx
    app.fleet_popup_rect = rect
    app.button("fleet_popup_panel", "", rect, lambda: None, "chart_region")
    gradient(surface, pane, CHART_PANEL)
    surface.fill(RULE, (pane.x, pane.y, 1, pane.h))
    title = "Fleet in transit" if first.in_transit else f"Fleet at {game.system_name(first.system_id)}"
    x = rect.x+margin
    text(surface, shorten(title, width-69, 21, "title"), (x, rect.y+13), 21, INK, "title")
    summary = game.empire_name_for(first.owner)
    if editable:
        summary = f"{len(app.fleet_selected_ids)} / {len(ships)} selected"
    elif first.in_transit and visible_course(app, first):
        summary = f"{game.system_name(first.destination)} · Arrives in {turn_label(first.turns_remaining)}"
    text(surface, shorten(summary, width-30, 14), (x, rect.y+45), 14, CYAN if editable else MUTED)
    surface.fill(RULE, (x, rect.y+70, width-2*margin, 1))
    close = pg.Rect(rect.right-43, rect.y+11, 31, 31)
    app.button("fleet_popup_close", "", close, app.close_fleet_popup, "chart_tool")
    x, y = close.center
    pg.draw.line(surface, INK, (x-4, y-4), (x+4, y+4))
    pg.draw.line(surface, INK, (x-4, y+4), (x+4, y-4))

    start = app.manifest_page*PICKER_SHIPS_PER_PAGE
    for index, ship in enumerate(ships[start:start+PICKER_SHIPS_PER_PAGE]):
        row, column = divmod(index, columns)
        tile = pg.Rect(rect.x+margin+column*(tile_w+gap), rect.y+header+row*(tile_h+gap), tile_w, tile_h)
        draw_fleet_tile(app, ship, tile, editable, owner_color)

    if pages > 1:
        y = rect.y+header+grid_h+10
        app.button("fleet_page_previous", "←", (rect.centerx-83, y, 44, 30),
                   lambda: app.change_manifest_page(-1), "chart_tool", enabled=app.manifest_page > 0)
        app.button("fleet_page_next", "→", (rect.centerx+39, y, 44, 30),
                   lambda: app.change_manifest_page(1), "chart_tool", enabled=app.manifest_page+1 < pages)
        label = f"{app.manifest_page+1}/{pages}"
        text(surface, label, (rect.centerx-font(14).size(label)[0]//2, y+6), 14, MUTED)

    if editable and target is not None and app.fleet_selected_ids:
        selected = [s for s in ships if s.id in app.fleet_selected_ids]
        if selected:
            draw_route_preview(app, target, selected, rect)


def draw_fleet(app):
    surface, game = app.canvas, app.game
    ships = app.sync_fleet_selection()
    app.chrome("FLEET OVERVIEW")
    text(surface, f"YEAR {game.year} · TURN {game.turn}", (1376, 141), 12, GOLD, "mono", right=True)
    if not ships:
        text(surface, "This fleet is no longer here.", (64, 206), 36, INK, "title")
        text(surface, "Return to the galaxy map to select another fleet.", (66, 266), 17, MUTED)
        return
    first = ships[0]
    own = first.owner == PLAYER
    commandable = own and not first.in_transit and game.strategy_error() is None
    origin = game.systems[first.system_id]
    title = "Fleet in transit" if first.in_transit else f"Fleet at {game.system_name(origin.id)}"
    text(surface, shorten(title, 960, 40, "title"), (64, 190), 40, INK, "title")
    location = (f"{game.system_name(origin.id)} → {game.system_name(first.destination)} · Arrives in {turn_label(first.turns_remaining)}"
                if first.in_transit else f"{game.system_name(origin.id)} orbit · {'Select the ships you want to send' if own else 'Rival fleet · Inspection only'}")
    text(surface, location, (66, 246), 15, MUTED)
    text(surface, shorten(game.empire_name_for(first.owner), 415, 16), (1376, 250), 16,
         app.empire_color(first.owner), right=True)
    app.button("fleet_select_all", "Select all", (64, 289, 155, 37), app.select_fleet_ships, enabled=commandable)
    app.button("fleet_select_none", "Clear", (233, 289, 123, 37), lambda: app.select_fleet_ships(False), enabled=commandable)
    caption = f"{len(app.fleet_selected_ids)} of {len(ships)} selected" if commandable else f"{len(ships)} ships · Read only"
    text(surface, caption, (382, 299), 13, CYAN if commandable else MUTED)
    start = app.manifest_page*FLEET_SHIPS_PER_PAGE
    for index, ship in enumerate(ships[start:start+FLEET_SHIPS_PER_PAGE]):
        y = 346+index*70
        rect = pg.Rect(64, y, 876, 62)
        selected = ship.id in app.fleet_selected_ids
        panel(surface, rect, (15, 33, 43) if selected else (10, 20, 29), CYAN if selected else LINE)
        if commandable:
            box = pg.Rect(83, y+22, 18, 18)
            pg.draw.rect(surface, CYAN if selected else FAINT, box, 1, border_radius=2)
            if selected:
                pg.draw.lines(surface, CYAN, False, [(86, y+30), (91, y+35), (98, y+25)], 2)
        ship_icon(surface, (139, y+31), .55, app.empire_color(first.owner), kind=ship.kind, design=ship.design, race=style(app.game, ship.owner))
        text(surface, ship.name, (190, y+8), 19, INK)
        role = ("Survey & discovery · Unarmed" if ship.kind == "scout" else
                f"{game.ship_attack(ship)} damage / volley" if ship.damage else f"{production_balance.TROOP_STRENGTH} invasion attack · Unarmed"
                if ship.kind == "troop_transport" else f"{game.starting_colonists(first.owner)} B colonists · Unarmed")
        if ship.drone_bays:
            role = f"{ship.drone_bays*2} active drones · {ship.drone_bays*4} launches/battle"
        text(surface, role, (191, y+36), 12, MUTED)
        text(surface, f"{ship.hull} / {ship.max_hull} hull", (918, y+11), 13, INK, right=True)
        pg.draw.rect(surface, LINE, (774, y+39, 144, 4), border_radius=2)
        pg.draw.rect(surface, app.empire_color(first.owner), (774, y+39, round(144*ship.hull/ship.max_hull), 4), border_radius=2)
        if commandable:
            app.button(f"fleet_select_{ship.id}", "", rect, lambda sid=ship.id: app.toggle_fleet_ship(sid), "hotspot")
    last = max(0, (len(ships)-1)//FLEET_SHIPS_PER_PAGE)
    text(surface, f"PAGE {app.manifest_page+1} / {last+1}", (65, 790), 10, FAINT, "mono")
    app.button("fleet_page_previous", "← Prev", (660, 778, 130, 37), lambda: app.change_manifest_page(-1), enabled=app.manifest_page>0)
    app.button("fleet_page_next", "Next →", (804, 778, 136, 37), lambda: app.change_manifest_page(1), enabled=app.manifest_page<last)

    panel(surface, (966, 289, 410, 526))
    text(surface, "SELECTED FOR DEPARTURE" if commandable else "FLEET MANIFEST", (990, 312), 11, GOLD, "mono", 1)
    selected = [s for s in ships if s.id in app.fleet_selected_ids] if commandable else ships
    text(surface, f"{len(selected)} {'ship' if len(selected)==1 else 'ships'}", (990, 348), 35, INK, "title")
    for index, (kind, spec) in enumerate({**SHIP_TYPES, **HULLS}.items()):
        count = sum(s.kind == kind for s in selected)
        x, y = 991+(index//6)*190, 406+(index%6)*19
        text(surface, shorten(spec.name, 142, 11), (x, y), 11, MUTED)
        text(surface, str(count), (x+171, y), 11, CYAN, right=True)
    pg.draw.line(surface, LINE, (990, 524), (1352, 524))
    text(surface, f"{sum(s.hull for s in selected)} hull · {sum(game.ship_attack(s) for s in selected)} damage / volley", (991, 540), 14, INK)
    description = ("Choose a destination, then click a star on the map to send the selected ships. Unchecked ships stay in orbit."
                   if commandable else "These ships are travelling together. Advance turns to reach their destination; courses cannot be changed in flight."
                   if first.in_transit else "You can inspect this fleet, but only its empire can issue movement orders.")
    paragraph(surface, description, (991, 586), 351, 15, MUTED, 24)
    if commandable:
        app.button("fleet_choose_destination", "Choose destination", (990, 720, 362, 58), app.plot_fleet_course,
                   "primary" if selected else "normal", enabled=bool(selected))
    else:
        destination = first.destination if first.in_transit else first.system_id
        app.button("fleet_view_system", "View destination" if first.in_transit else "View system",
                   (990, 720, 362, 58), lambda sid=destination: app.open_system(sid))
    if not app.campaign_page:
        app.button("fleet_pause", "Menu", (64, 834, 126, 45), app.pause)
    app.button("fleet_save", "Save · F5", (204, 834, 172, 45), app.save_game)
    text(surface, shorten("Ships sharing an orbit form a fleet. Send a selection to split it.", 413, 12, "sans"), (400, 845), 12, MUTED)


def draw_order_panel(app, target):
    surface, game = app.canvas, app.game
    r = app.galaxy_layout.inspector
    x, width = r.x+16, r.w-32
    ships = [s for s in game.ships if s.id in app.map_order_ids]
    if not ships:
        return
    origin = game.systems[ships[0].system_id]
    duration = game.travel_turns(origin, target, ships=ships)
    console_panel(surface, r)
    header_plate(surface, (r.x+5, r.y+5, width, 28), "CHOOSE DESTINATION")
    text(surface, f"{len(ships)} {'ship' if len(ships)==1 else 'ships'} selected", (x, r.y+65), 25, INK, "title")
    departure = f"Departing {game.system_name(origin.id)} · {fleet_cruise_speed(game, ships):g} ly/turn"
    text(surface, shorten(departure, width, 14), (x, r.y+109), 14, CYAN)
    counts = {}
    for ship in ships:
        counts[ship.kind] = counts.get(ship.kind, 0)+1
    types = {**SHIP_TYPES, **HULLS}
    for index, (kind, count) in enumerate(counts.items()):
        label = f"{count} × {types[kind].name}"
        text(surface, shorten(label, width//2-8, 14), (x+(index%2)*(width//2), r.y+145+(index//2)*20), 14, MUTED)
    pg.draw.line(surface, LINE, (x, r.y+251), (r.right-16, r.y+251))
    text(surface, "DESTINATION PREVIEW", (x, r.y+273), 10, GOLD, "mono")
    text(surface, game.system_name(target.id) if duration else "Choose a star", (x, r.y+306), 26, INK, "title")
    if duration:
        text(surface, f"Arrival in {turn_label(duration)}", (x, r.y+350), 16, CYAN)
        blocked = not game.can_reach(target.id, ships=ships)
        fuel = ("Hyperlane · No fuel limit" if hyperlanes.connects(game, origin.id, target.id) else
                f"{'Out of range' if blocked else 'In range'} · {game.supply_distance(target.id):.1f} / {game.fuel_range(ships=ships)} ly")
        text(surface, fuel,
             (x, r.y+408), 12, RED if blocked else CYAN)
        detail, danger = destination_detail(game, target)
        text(surface, shorten(detail, width, 14), (x, r.y+385), 13, RED if danger else MUTED)
    else:
        text(surface, "Ships are still in orbit.", (x, r.y+350), 15, MUTED)
    paragraph(surface, "Click a destination star to send. Hover to preview travel time. Escape returns to ship selection.",
              (x, r.y+430), width, 14, MUTED, 23)
    app.button("edit_fleet_selection", "←  Change selection", (x, r.bottom-61, width, 43), app.cancel_map_order)
