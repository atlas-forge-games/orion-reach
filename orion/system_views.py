"""Surveyed system overview. The display and hover state never advance the simulation."""

import pygame as pg

from . import encounters, defenses, monsters, motherships, system_art
from .buildings import mineral_label
from .exploration_view import draw_unsurveyed_system
from .fleet_art import ship_icon
from .galaxy_chrome import GREEN, MIST, RULE, centered, gradient, icon, plate
from .galaxy_hud import draw_galaxy_commands, draw_galaxy_header, draw_resource_popup
from .galaxy_layout import split_row
from .hyperlane_view import draw_system_portal
from .model import PLAYER
from .observer_view import draw_observer_header
from .system_layout import system_layout
from .ui import CYAN, GOLD, INK, MUTED, RED, font, shorten, text

STAR_COLORS = {"Yellow dwarf": (230, 207, 141), "Blue star": (113, 181, 231),
               "Red dwarf": (221, 124, 108), "White star": (217, 228, 239), "Orange dwarf": (235, 170, 106)}
MOTHERSHIPS_PER_PAGE = 4


def visual_seed(game, system, planet):
    return f"{game.seed}:{system.id}:{planet.id}"


def _action(app, key, label, rect, action, symbol, *, arrow=False, size=15):
    """Retain the button semantics and use the same icon treatment as the map."""
    button = app.button(key, label, rect, action, "chart_region", icon=symbol)
    surface = app.canvas
    active = app.is_active(button)
    plate(surface, rect, "action", active, active and app.pressed == key)
    art = {"megastructures": "orbit", "encounters": "radar", "hyperlanes": "fit"}.get(symbol, symbol)
    icon(surface, art, (rect.x+24, rect.centery), 23, CYAN)
    room = rect.w-(84 if arrow else 54)
    label = shorten(label, room, size, "sans_bold")
    text(surface, label, (rect.x+44, rect.centery-font(size, "sans_bold").get_height()//2), size, INK, "sans_bold")
    if arrow:
        icon(surface, "out", (rect.right-25, rect.centery), 21, CYAN)


def _title(app, system, homes):
    r = app.solar_layout.title
    surface, game = app.canvas, app.game
    actions = [("megastructures", "Megastructures", lambda: app.go("megastructure"))]
    if game.encounters.enabled:
        actions.append(("encounters", "Encounters & search", lambda: app.open_encounters(system.id)))
    if motherships.is_wanderer(game):
        actions.append(("hyperlanes", "Forgotten hyperlanes", lambda: app.go("hyperlane")))
    # At high text scales the tools wrap under the title, leaving their full captions.
    below = r.w < 900
    widths = [font(15, "sans_bold").size(label)[0]+61 for _, label, _ in actions]
    start = r.w-26-sum(widths)-(len(widths)-1)*10
    x = 20 if below else start
    y = r.top+(111 if below else 26)
    for (symbol, caption, click), width in zip(actions, widths):
        if below and x+width > r.w-10:
            x, y = 20, y+43
        _action(app, "system_"+symbol, caption, pg.Rect(x, y, width, 39 if below else 45), click, symbol)
        x += width+10

    count = len(system.worlds)
    colonies = sum(world.colonized for world in system.worlds)
    habitable = sum(world.habitability >= 35 and not world.is_gas_giant for world in system.worlds)
    summary = f"{count} world{'s' if count != 1 else ''}   ·   {habitable} habitable   ·   "
    summary += f"{colonies} {'colony' if colonies == 1 else 'colonies'}"
    if homes:
        summary += f"   ·   {len(homes)} habitat{'s' if len(homes) != 1 else ''}"
    size = 58 if r.w >= 1280 else 37
    room = r.w-56 if below else max(157, start-48)
    name = system.name
    while size > 26 and font(size, "title").size(name)[0] > room-236:
        size -= 2
    name = shorten(name, max(120, room-225), size, "title")
    center = r.y+(82 if r.w >= 1280 else 75)
    result = text(surface, name, (28, center-font(size, "title").get_height()//2), size, INK, "title")
    x = result.right+25
    if room-x < 179 and not below:
        # Only the back button and the title fit left of three tools.
        x = result.right+12
        text(surface, shorten(system.kind, r.w-x-32, 15), (x, center+1), 15, GOLD)
        text(surface, summary, (27, r.y+91), 14, MUTED)
    else:
        surface.fill((102, 125, 146), (x, center-22, 1, 44))
        text(surface, system.kind, (x+19, center-22), 18 if size > 44 else 16, GOLD)
        text(surface, shorten(summary, r.w-x-43, 16), (x+19, center+5), 16, MUTED)


def _activity(app, system, live, fleet, status, guardian):
    game, surface = app.game, app.canvas
    r = app.solar_layout.title
    narrow = r.w < 1040
    rivals = sum(s.owner != PLAYER for s in fleet)
    ships = len(fleet)-rivals
    label, hint = "", ""
    color = MIST
    if not live:
        last = game.exploration.survey(system.id).last_seen
        label = f"Last observed on turn {last}  ·  Activity unknown"
        hint = "Send a ship to refresh this survey."
    elif rivals:
        label = f"{ships} friendly  ·  {rivals} foreign ship{'s' if rivals != 1 else ''}"
    if guardian:
        color = RED if status == "alive" else CYAN
        label += ("   ·   " if label else "")+guardian.spec.name
        label += "  ·  Guarded" if status == "alive" else "  ·  Defeated"
        cleared = status == "defeated"
        hint = monsters.reward_caption(guardian, defeated=cleared)+"  ·  "+monsters.prize_details(guardian, defeated=cleared)
    bases = defenses.bases(game, system.id) if live else []
    enemies = sum(p.owner != PLAYER for p in bases)
    engage = live and (ships or len(bases) > enemies) and (rivals or enemies or status == "alive")
    if not (label or engage):
        return
    line = r.bottom-(65 if narrow else 51)
    right = r.right-24
    if engage:
        opponents = game.opponents_at(system.id)
        reason = game.engagement_error(system.id)
        caption = ("Face guardian" if status == "alive" else
                   "Engage orbital defenses" if enemies else "Engage opposing fleet")
        button = pg.Rect(right-233, r.bottom-44, 233, 39)
        app.button("system_engage", caption, button, lambda: app.engage_request(system.id),
                   "chart_tool", enabled=reason is None)
        if reason:
            surface.text_regions.append((button, str(reason)))
        right = button.x-12
        if len(opponents) > 1 and status != "alive":
            if app.rival_id not in opponents:
                app.rival_id = opponents[0]
            app.button("system_target_next", "→", (right-43, button.y, 43, 39),
                       lambda: app.change_rival(1, system.id), "chart_tool")
            right -= 52
            name = shorten("Target  "+game.empire_name_for(app.rival_id), min(255, right-25), 14)
            text(surface, name, (right, button.y+10), 14, app.empire_color(app.rival_id), right=True)
            right -= font(14).size(name)[0]+15
    x = 26
    if guardian and not narrow:
        ship_icon(surface, (49, line+21), .7, kind=guardian.kind)
        x = 80
    room = (r.right-22 if narrow and engage else right)-x
    if not label and enemies:
        label = "Orbital defenses"
    text(surface, shorten(label, room, 15, "sans_bold"), (x, line), 15, color, "sans_bold")
    if hint:
        if narrow and engage:
            surface.text_regions.append((pg.Rect(x, line, room, 20), hint))
        else:
            text(surface, shorten(hint, room, 14), (x, line+22), 14, INK)


def _homes(app, system, ships):
    if not ships:
        return
    surface, r = app.canvas, app.solar_layout.homes
    gradient(surface, r)
    surface.fill(RULE, (0, r.top, r.w, 1))
    if app.system_mothership_system != system.id:
        app.system_mothership_system = system.id
        selected = next((i for i, s in enumerate(ships) if s.habitat.id == app.game.selected_planet), 0)
        app.system_mothership_page = selected//MOTHERSHIPS_PER_PAGE
    last = (len(ships)-1)//MOTHERSHIPS_PER_PAGE
    page = app.system_mothership_page = min(app.system_mothership_page, last)
    start = page*MOTHERSHIPS_PER_PAGE
    if last:
        for key, label, step, x, enabled in (("previous", "←", -1, 6, page > 0),
                                            ("next", "→", 1, r.w-49, page < last)):
            app.button("system_motherships_"+key, label, (x, r.centery-20, 43, 40),
                       lambda delta=step: setattr(app, "system_mothership_page", page+delta),
                       "chart_tool", enabled=enabled)
    columns = 2 if r.w < 900 else 4
    margin = 54 if last else 16
    left = margin
    if r.w >= 1040:
        text(surface, "HABITATS", (left+4, r.centery-21), 14, GOLD, "sans_bold")
        population = sum(ship.habitat.workforce for ship in ships)
        text(surface, f"{population:,} B", (left+4, r.centery+1), 16, CYAN)
        left += 107
    row_h = r.h//(4//columns)
    slots = [slot for row in range(4//columns) for slot in
             split_row(left, r.y+row*row_h+4, r.w-margin-left, row_h-8, columns, 6)]
    for ship, rect in zip(ships[start:start+MOTHERSHIPS_PER_PAGE], slots):
        button = app.button(f"system_mothership_{ship.id}", "", rect,
                            lambda sid=ship.id: app.open_mothership(sid), "chart_region")
        active = app.is_active(button) or ship.habitat.id == app.game.selected_planet
        color = app.empire_color(ship.owner)
        plate(surface, rect, active=active)
        ship_icon(surface, (rect.x+28, rect.centery), .57, color, kind="mothership")
        text(surface, shorten(ship.name, rect.w-62, 15), (rect.x+55, rect.centery-21), 15, GOLD if active else INK)
        info = f"{ship.habitat.population} / 50 B  ·  {ship.hull} hull"
        text(surface, shorten(info, rect.w-62, 14), (rect.x+55, rect.centery+3), 14, color)


def _owner(world):
    return world.owner or world.outpost_owner or (world.orbital_station.owner if world.orbital_station else None)


def _caption(app, tile, active, tags, ships):
    world, (x, y), diameter, hit = tile
    surface = app.canvas
    y += diameter//2
    big = hit.w >= 200
    title = 23 if big else 17
    width = hit.w-4
    center_y = y+(36 if big else 25)
    system_art.caption_shadow(surface, (x, center_y+17), min(width+22, 246), 119)
    name = shorten(world.name, width, title, "sans_bold")
    centered(surface, name, x, center_y, title, GOLD if active else INK)
    owner = _owner(world)
    if owner:
        color = app.empire_color(owner)
        mark = (x+round(.45*diameter), y-round(.93*diameter))
        if world.orbital_station:
            pg.draw.ellipse(surface, color, (mark[0]-7, mark[1]-4, 14, 8), 2)
        elif world.outpost_owner:
            pg.draw.rect(surface, color, (mark[0]-4, mark[1]-4, 9, 9), 2)
        else:
            pg.draw.circle(surface, color, mark, 4)
    description = world.biome
    pct = "" if world.is_gas_giant else f"{world.habitability}%"
    size = 16 if big else 14
    tint = GREEN if world.habitability >= 70 else GOLD if world.habitability >= 35 else MIST
    cy = center_y+(25 if big else 21)
    if pct:
        size = min(size, 14 if width < 147 else 16)
        suffix = font(size, "sans_bold").size(pct)[0]
        description = shorten(description, width-suffix-17, size)
        left = x-(font(size).size(description)[0]+17+suffix)//2
        extent = text(surface, description, (left, cy-size//2-1), size, MUTED)
        pg.draw.circle(surface, MIST, (extent.right+8, cy), 1.6)
        text(surface, pct, (extent.right+17, cy-size//2-1), size, tint, "sans_bold")
    else:
        centered(surface, description, x, cy, size, MUTED, "sans")
    if ships:
        tags.append((f"{ships} ship{'s' if ships != 1 else ''} in orbit", CYAN))
    if tags:
        value = "  ·  ".join(t[0] for t in tags)
        color = tags[0][1]
        show_icon = ships and len(tags) == 1 and width > 151
        row = y+(84 if big else 68)
        shown = shorten(value, width-(25 if show_icon else 0), 14, "sans_bold")
        if show_icon:
            icon(surface, "fleets", (x-font(14, "sans_bold").size(shown)[0]//2-11, row), 18, color)
        centered(surface, shown, x+11 if show_icon else x, row, 14, color)


def _details(app, world, live):
    r, surface = app.solar_layout.detail, app.canvas
    gradient(surface, r)
    surface.fill((65, 98, 125), (0, r.y, r.w, 1))
    surface.fill(CYAN, (0, r.y+14, 3, r.h-28))
    if world is None:
        centered(surface, "No planets detected", r.centerx, r.centery, 22, MIST)
        return
    owner = _owner(world)
    color = app.empire_color(owner) if owner else MIST
    identity = app.game.empire_name_for(owner) if owner else "No surface" if world.is_gas_giant else "Unsettled"
    wide = r.w >= 1040
    x = 29 if wide else 18
    start = round(r.w*.17) if wide else 14
    size = 37 if r.w >= 1360 else 25
    name_width = start-x-8 if wide else r.w-251
    mid = r.centery if wide else r.top+35
    while size > 18 and font(size, "title").size(world.name)[0] > name_width:
        size -= 2
    text(surface, shorten(world.name, name_width, size, "title"), (x, mid-size), size, INK, "title")
    icon(surface, "flag" if owner else "orbit", (x+10, mid+20), 19, color)
    text(surface, shorten(identity, name_width-24, 16), (x+26, mid+10), 16, color)
    bw = 232 if r.w >= 1360 else 198
    action = pg.Rect(r.right-bw-22, mid-26, bw, 52)
    open_home = live and world.colonized and world.owner == PLAYER
    _action(app, "system_open_planet", "Open colony" if open_home else "View planet", action,
            lambda: app.open_planet(world.id), "empire" if open_home else "orbit",
            arrow=True, size=17 if bw > 200 else 15)

    stop = action.left-11 if wide else r.right-10
    weights = (0, .165, .331, .533, .792, 1)
    cy = r.centery if wide else r.bottom-38
    values = (("Class", world.biome), ("Size", world.size), ("Minerals", mineral_label(world.richness)),
              ("Habitability", "—" if world.is_gas_giant else f"{world.habitability}%"),
              ("Population", "—" if world.is_gas_giant else f"{world.workforce:,} B"))
    for i, (name, value) in enumerate(values):
        left = start+round((stop-start)*weights[i])
        right = start+round((stop-start)*weights[i+1])
        pad = 28 if r.w >= 1360 else 13 if wide else 5
        if i or wide:
            surface.fill(RULE, (left, cy-28, 1, 56))
        x = left+pad
        width = right-x-pad//2
        if width < font(14, "sans_bold").size(name.upper())[0]:
            name = ("Class", "Size", "Ore", "Hab.", "Pop.")[i]
        text(surface, name.upper(), (x, cy-28), 14, MIST, "sans_bold")
        size = 23 if r.w >= 1360 else 18 if wide else 15
        while size > 14 and font(size, "sans_bold").size(value)[0] > width:
            size -= 1
        color = INK
        if i == 3 and not world.is_gas_giant:
            color = GREEN if world.habitability >= 70 else GOLD if world.habitability >= 35 else MIST
        extent = text(surface, shorten(value, width, size, "sans_bold"), (x, cy-1), size, color, "sans_bold")
        if i == 3 and not world.is_gas_giant:
            bar_w = min(85, right-extent.right-pad-14)
            if bar_w >= 36:
                bar = pg.Rect(extent.right+14, cy+10, bar_w, 5)
                surface.fill(RULE, bar)
                bar.w = round(bar.w*world.habitability/100)
                if bar.w:
                    surface.fill(color, bar)


def _planets(app, system, live, fleet, guardian, t):
    game, surface = app.game, app.canvas
    view = app.solar_layout
    tiles = system_layout(system.worlds, area=view.worlds)
    sun_center, radius = view.star
    old_clip = surface.get_clip()
    surface.set_clip(view.space)
    living = live and app.settings["living_environments"] and app.settings["animated_background"]
    inspecting = app.orbit_inspection if living else None
    # Once the close-up fills the view, skip all obscured bodies and orbits.
    covered = inspecting and (not app.settings["system_zoom"] or t-inspecting[1] >= .48)
    if not covered:
        system_art.backdrop(surface, view.space, sun_center, radius, system.kind, tiles, t, view.title.h)
    # Anchor one representative orbit at a settlement. Fleet membership is system-wide.
    anchor = next((w for w in system.worlds if w.owner == PLAYER), None)
    if anchor is None:
        anchor = next((w for w in system.worlds if w.colonized), system.worlds[0] if tiles else None)
    if not tiles:
        if fleet:
            caption = f"{len(fleet)} ship{'s' if len(fleet) != 1 else ''} in orbit"
            centered(surface, caption, view.worlds.centerx, view.worlds.centery, 24, MIST, "title")
    prizes = monsters.prize_ids(system, guardian) if guardian else ()
    guards = {e.planet_id for e in encounters.known_at(game, system.id)
              if e.kind == "planet" and encounters.known_status(game, e) == "active"}
    for world, center, diameter, hit in tiles:
        button = app.button(f"world_{world.id}", "", hit, lambda pid=world.id: app.open_planet(pid), "chart_region")
        if app.is_active(button) and app.screen == "system":
            app.preview_world = world.id
    # Keep the last hover target while crossing empty space to the action button.
    active = next((w for w in system.worlds if w.id == app.preview_world), None)
    if active is None:
        active = next((w for w in system.worlds if w.id == game.selected_planet), anchor)
    inspection = None
    if inspecting:
        selected, _ = inspecting
        target = next((tile for tile in tiles if tile[0].id == selected), None)
        if target:
            active = target[0]
            ships = fleet[:3 if target[3].w >= 200 else 1] if active is anchor else []
            inspection = target, ships
            if covered:
                surface.set_clip(old_clip)
                _details(app, active, live)
                return inspection
    for tile in tiles:
        world, center, diameter, hit = tile
        ships = fleet if world is anchor else []
        samples = ships[:3 if hit.w >= 200 else 1]
        if ships:
            system_art.orbit(surface, center, diameter, hit.w, samples, t, game=app.game, front=False)
        system_art.world_art(surface, world, visual_seed(game, system, world), center, diameter, t,
                             earth=world.biome == "Terran" and world.name == "Earth",
                             living=living)
        if world is active:
            system_art.selection(surface, center, diameter, t)
        if ships:
            system_art.orbit(surface, center, diameter, hit.w, samples, t, game=app.game, front=True)
        tags = []
        if world.id in guards:
            tags.append(("Pirate guard", encounters.COLOR))
        if world.id in prizes:
            tags.append(("Ancient ruins" if guardian.kind == "ancient_sentinel" else "Prize world", GOLD))
        if world.orbital_station:
            tags.append(("Orbital station", app.empire_color(world.orbital_station.owner)))
        elif world.outpost_owner:
            tags.append(("Outpost", app.empire_color(world.outpost_owner)))
        elif world.is_gas_giant:
            tags.append(("No surface", GOLD))
        _caption(app, tile, world is active, tags, len(ships))
    draw_system_portal(app, system)
    surface.set_clip(old_clip)
    _details(app, active, live)
    return inspection


def _inspect_world(app, system, t, tile, ships):
    """Hold the secondary mouse button for a closer look without navigating."""
    _, start = app.orbit_inspection
    view, surface = app.solar_layout, app.canvas
    world, pos, size, hit = tile
    area = view.space
    blend = min(1., max(0., (t-start)/.48)) if app.settings["system_zoom"] else 1.
    blend = blend*blend*(3-2*blend)
    focus = pg.Vector2(pos).lerp(area.center, blend)
    diameter = size+(min(area.w*.83, area.h*.81)-size)*blend
    clip = surface.get_clip()
    surface.set_clip(area)
    sky = system_art.inspect_sky(surface.rect(area).size)
    sky.set_alpha(None if blend >= .25 else round(255*blend*4))
    pg.Surface.blit(surface, sky, surface.rect(area))
    width = hit.w+(area.w*.91-hit.w)*blend
    if ships:
        system_art.orbit(surface, focus, diameter, width, ships, t, game=app.game, front=False, track_visible=False)
    system_art.world_art(surface, world, visual_seed(app.game, system, world), focus, diameter, t,
                         earth=world.biome == "Terran" and world.name == "Earth",
                         living=True, inspect=True, projection_size=round(area.h*.81*surface.scale))
    if ships:
        system_art.orbit(surface, focus, diameter, width, ships, t, game=app.game, front=True, track_visible=False)
    if blend == 1:
        centered(surface, "Release to return to the system", area.centerx, area.bottom-21, 14, MIST)
    surface.set_clip(clip)


def draw_hyperlane_button(app, x):
    label = "Forgotten hyperlanes"
    slot = app.canvas.slot((x, 124, 224, 48))
    slot.w = max(slot.w, font(17).size(label)[0] + 28)
    app.button("system_hyperlanes", label, app.canvas.source_slot(slot), lambda: app.go("hyperlane"))


def draw_system(app):
    from .black_holes import KIND
    if app.game.systems[app.game.selected_system].kind == KIND:
        app.draw_galaxy()
        return
    game = app.game
    system = game.known_system(game.selected_system)
    if system is None:
        draw_unsurveyed_system(app, game.systems[game.selected_system])
        from .hyperlanes import connections
        if connections(game, game.selected_system):
            draw_hyperlane_button(app, 64)
        return
    live = game.system_visible(system.id)
    homes = motherships.visible_at(game, system.id)
    fleet = [s for s in game.visible_ships() if s.system_id == system.id and not s.in_transit] if live else []
    status = monsters.known_status(game, system.id)
    guardian = monsters.at(game, system.id) if status else None
    t = app.time if app.settings["animated_background"] else 0
    hover = (draw_observer_header if game.is_observer else draw_galaxy_header)(app)
    inspection = _planets(app, system, live, fleet, guardian, t)
    _title(app, system, homes)
    _activity(app, system, live, fleet, status, guardian)
    _homes(app, system, homes)
    if system.megastructure:
        from .megastructure_view import draw_ribbon
        draw_ribbon(app, system, live)
    if inspection:
        _inspect_world(app, system, t, *inspection)
    draw_galaxy_commands(app)
    from .campaign_navigation import draw as draw_navigation
    draw_navigation(app)
    draw_resource_popup(app, hover)
