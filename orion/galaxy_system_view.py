"""Survey-aware system overview and direct planet links beside the galaxy map."""

import pygame as pg

from . import monsters, defenses, motherships, hyperlanes, encounters, black_holes
from .buildings import mineral_label
from .galaxy_labels import known_owners
from .colony_view import turn_label
from .fleet_art import load_ship_art, ship_icon, ship_sprite
from .fleets import group_fleets
from .galaxy_chrome import GREEN, LIGHT, MIST, PANEL, RULE, centered, globe, gradient, icon, star_portrait
from .galaxy_fleet_icons import visible_course
from .planet_art import draw_planet
from .system_views import visual_seed
from .ui import CYAN, GOLD, INK, MUTED, RED, font, paragraph, shorten, text

PLANETS_PER_PAGE = 4


def system_entries(game, system):
    return [s.habitat for s in motherships.visible_at(game, system.id)]+list(system.worlds)


def entry_key(world):
    return f"galaxy_mothership_{-world.id}" if world.habitat else f"galaxy_world_{world.id}"


def allegiance(game, system):
    owners = set(known_owners(game, system))
    homes = motherships.visible_at(game, system.id)
    if homes and len(owners) == 1:
        return "Wanderer anchorage"
    if len(owners) > 1:
        return "Shared system"
    if "player" in owners:
        return game.empire_name if any(p.owner == "player" for p in system.worlds) else "Your refuelling outpost"
    return next((game.empire_name_for(owner) for owner in game.opponents if owner in owners), "Unclaimed")


def _title(app, star, known, live, r):
    game, surface = app.game, app.canvas
    x = r.x+21
    width = min(r.w, round(r.h*2.35))
    portrait = pg.Rect(r.right-width, r.y, width, round(width*400/632))
    surface.fill((10, 20, 34), r)
    star_portrait(surface, star.kind, portrait)
    room = portrait.x+round(.58*width)-x
    name = game.system_name(star.id)
    size = min(43, round(r.h*.28))
    while size > 22 and font(size, "title").size(name)[0] > room-6:
        size -= 1
    caption = "SYSTEM OVERVIEW" if live else "UNCHARTED"
    if known and not live:
        caption = f"LAST SEEN · T{game.exploration.survey(star.id).last_seen}"
    top = r.y+round(r.h*.11)
    text(surface, caption, (x, top), 14, GOLD, "sans_bold", int(room > 174))
    gradient(surface, (x, top+21, 136, 1), (GOLD, (16, 29, 44)), horizontal=True)
    text(surface, shorten(name, room-3, size, "title"), (x-2, r.centery-round(size*.64)), size, INK, "title")
    text(surface, star.kind, (x, r.bottom-(54 if r.h >= 142 else 44)), 15, MUTED)
    owners = known_owners(game, known) if known else ()
    color = (CYAN if owners == ("player",) else app.empire_color(owners[0]) if len(owners) == 1 else MIST)
    icon(surface, "flag", (x+7, r.bottom-21), 15, color)
    label = allegiance(game, known) if known else "Survey required"
    text(surface, shorten(label, r.w-55, 14, "sans_bold"), (x+21, r.bottom-30), 14, color, "sans_bold")


def _stats(surface, r, worlds, entries):
    surface.fill((18, 37, 55), r)
    surface.fill(RULE, (r.x, r.y, r.w, 1))
    surface.fill(RULE, (r.x, r.bottom-1, r.w, 1))
    count = sum(p.colonized for p in entries)
    homes = any(p.habitat for p in entries)
    units = ("Home", "Homes") if homes else ("Colony", "Colonies")
    suitable = sum(p.habitability >= 35 and not p.is_gas_giant for p in worlds)
    totals = (("World" if len(worlds) == 1 else "Worlds", len(worlds)),
              ("Habitable", suitable), (units[0] if count == 1 else units[1], count))
    for n, (label, value) in enumerate(totals):
        x = r.x+round(r.w*(n+.5)/3)
        centered(surface, value, x, r.centery-10, 21 if r.h >= 58 else 17)
        centered(surface, label, x, r.centery+13, 14, MIST, "sans")
        if n:
            surface.fill((51, 72, 92), (r.x+round(r.w*n/3), r.y+10, 1, r.h-20))


def _planet_row(app, known, world, row, prize):
    game, surface = app.game, app.canvas
    action = (lambda: app.open_mothership(-world.id)) if world.habitat else (lambda: app.open_planet(world.id))
    button = app.button(entry_key(world), "", row, action, "chart_region")
    active = app.is_active(button)
    selected = world.id == game.selected_planet
    owner = world.owner or world.outpost_owner or (world.orbital_station.owner if world.orbital_station else None)
    color = CYAN if owner == "player" else app.empire_color(owner) if owner else MIST
    x, y, right = row.x+81, row.centery, row.right-21
    if selected or active:
        gradient(surface, row, LIGHT, horizontal=True)
        surface.fill(CYAN if selected else GOLD, (row.x, row.y, 4, row.h))
        surface.fill((64, 125, 154), (row.x+4, row.y, row.w-26, 1))
    if owner:
        surface.fill(color, (row.x, y-15, 3, 30))
    surface.fill(RULE, (row.x+20, row.bottom-1, row.w-40, 1))
    size = min(row.h-4, 58 if selected or active else 54)
    center = (row.x+41, y)
    if world.habitat:
        draw_planet(surface, world, center, size-4, visual_seed(game, known, world))
    else:
        globe(surface, world.biome, center, size)

    population = f"{world.workforce:,} B" if world.colonized else ""
    if world.habitat:
        value, detail = "HOME", "Mobile habitat"
    elif world.is_gas_giant:
        value, detail = "—", "Gas giant"
    else:
        value = f"{world.habitability}%"
        detail = f"{world.biome} · {world.size} · {mineral_label(world.richness)}"
    tag = "Station" if world.orbital_station else "Outpost" if world.outpost_owner else prize
    if tag:
        detail = f"{tag} · {detail}"
    name_width = right-x-56
    if population:
        name_width -= font(14, "sans_bold").size(population)[0]+32
    name_size = 16 if row.h >= 58 else 15
    title = shorten(world.name, name_width-4, name_size, "sans_bold")
    rendered = text(surface, title, (x, y-21), name_size, INK, "sans_bold")
    if population:
        icon(surface, "people", (rendered.right+16, y-11), 16, color)
        text(surface, population, (rendered.right+29, y-20), 14, color, "sans_bold")

    short = detail.replace("Medium", "Med.") if font(14).size(detail)[0] > right-x-57 else detail
    text(surface, shorten(short, right-x-57, 14), (x, y+5), 14, MUTED if selected else (176, 198, 217))
    h = world.habitability
    tint = GREEN if h >= 75 else GOLD if h >= 35 else RED if h else MIST
    if world.is_gas_giant or world.habitat:
        tint = MIST
    else:
        surface.fill(RULE, (right-48, y+10, 48, 4))
        if h:
            surface.fill(tint, (right-48, y+10, round(48*h/100), 4))
    text(surface, value, (right, y-20), 14, tint, "sans_bold", right=True)
    allegiance_text = (game.empire_name_for(owner) if owner else
                       "Not colonizable" if world.is_gas_giant else "Uncolonized")
    surface.text_regions.append((row, f"{world.name} · {detail} · {allegiance_text}"))


def _planets(app, known, entries, area, guardian):
    surface = app.canvas
    last = max(0, (len(entries)-1)//PLANETS_PER_PAGE)
    if app.galaxy_page_system != known.id:
        app.galaxy_page_system = known.id
        selected = next((i for i, p in enumerate(entries) if p.id == app.game.selected_planet), 0)
        app.galaxy_planet_page = selected//PLANETS_PER_PAGE
    page = app.galaxy_planet_page = max(0, min(app.galaxy_planet_page, last))
    heading = max(35, min(46, round(.135*area.h)))
    x, y = area.x+21, area.y+heading//2
    if not entries:
        centered(surface, "No planets detected", area.centerx, area.centery-16, 19, INK, "title")
        centered(surface, "Only the central star is present.", area.centerx, area.centery+13, 14, MIST, "sans")
        return
    title = "LOCATIONS" if any(p.habitat for p in entries) else "PLANETS"
    text(surface, title, (x, y-9), 14, GOLD, "sans_bold", 1)
    if last:
        for name, step, dx, enabled in (("previous", -1, -39, page > 0), ("next", 1, 39, page < last)):
            cx = area.right-80+dx
            app.button("galaxy_planets_"+name, name.capitalize()+" page", (cx-15, y-15, 30, 30),
                       lambda delta=step: app.change_galaxy_planet_page(delta), "chart_camera",
                       icon="chev", shortcut="PgUp" if step < 0 else "PgDn", enabled=enabled)
        centered(surface, f"{page+1}/{last+1}", area.right-80, y, 14, MIST)
    else:
        text(surface, "HABITABILITY", (area.right-21, y-9), 14, MIST, "sans_bold", right=True)
    start = page*PLANETS_PER_PAGE
    prizes = monsters.prize_ids(known, guardian) if guardian else ()
    for i, world in enumerate(entries[start:start+PLANETS_PER_PAGE]):
        top = area.y+heading+round((area.h-heading)*i/PLANETS_PER_PAGE)
        bottom = area.y+heading+round((area.h-heading)*(i+1)/PLANETS_PER_PAGE)
        row = pg.Rect(area.x, top, area.w, bottom-top)
        prize = ""
        if world.id in prizes:
            prize = "Ruins" if guardian.kind == "ancient_sentinel" else "Prize"
        _planet_row(app, known, world, row, prize)


def _fleet_portrait(surface, rect, ship, tint):
    art = load_ship_art(ship.kind, ship.design)
    if art is None:
        ship_icon(surface, rect.center, min(rect.size)/78, tint, ship.kind, 1, ship.design)
        return
    pixels = surface.rect(rect)
    # Atlas hull art faces north. Use the same cached, design-aware sprite as the fleet picker.
    height = min(pixels.w, round(pixels.h*art.get_height()/art.get_width()))
    image = ship_sprite(ship.kind, max(1, height), facing=1, design=ship.design)
    pg.Surface.blit(surface, image, image.get_rect(center=pixels.center))


def _fleets(app, sid, live, area):
    """Only charted ships can appear. A stored survey contains no live rival fleet data."""
    game, surface = app.game, app.canvas
    if app.fleet_page_system != sid:
        app.fleet_page_system, app.orbit_page = sid, 0
    ships = game.visible_ships()
    orbit = [s for s in ships if live and s.system_id == sid and not s.in_transit]
    incoming = [s for s in ships if s.destination == sid and visible_course(app, s)]
    groups = group_fleets(orbit)+sorted(group_fleets(incoming), key=lambda group: group[0].turns_remaining)
    x, right, y = area.x+21, area.right-21, area.y+9
    surface.fill(RULE, (area.x, area.y, area.w, 1))
    surface.fill(RULE, (x, area.bottom-1, right-x, 1))
    if not groups:
        if live:
            title, message = "IN ORBIT", "No ships in orbit"
        elif game.known_system(sid) is None:
            title, message = "INBOUND", "No ships on approach"
        else:
            title, message = "SURVEY", "Stored survey · Enemy activity unknown"
        text(surface, title, (x, y), 14, GOLD, "sans_bold", 1)
        text(surface, message, (x, area.centery+2), 14, MIST)
        return
    page = app.orbit_page % len(groups)
    fleet = groups[page]
    ship = fleet[0]
    inbound = ship.destination == sid
    text(surface, "INBOUND" if inbound else "IN ORBIT", (x, y), 14, GOLD, "sans_bold", 1)
    count = "1 ship" if len(fleet) == 1 else f"{len(fleet)} ships"
    if len(groups) > 1:
        def cycle():
            app.orbit_page = (page+1) % len(groups)
        nav = app.button("orbit_next", "Next fleet", (right-125, y-6, 132, 30), cycle, "chart_region")
        text(surface, f"{count} · {page+1}/{len(groups)}", (right-17, y), 14,
             INK if app.is_active(nav) else MIST, right=True)
        icon(surface, "chev", (right, y+9), 14)
        surface.text_regions.append((nav.rect, "Next fleet in orbit or on approach"))
    else:
        text(surface, count, (right, y), 14, MIST, right=True)
    row = pg.Rect(area.x+1, y+24, area.w-2, area.bottom-y-25)
    button = app.button("galaxy_fleet", "Inspect fleet", row, lambda: app.open_map_fleet(ship.id), "chart_region")
    if app.is_active(button):
        gradient(surface, row, LIGHT, horizontal=True)
    tint = CYAN if ship.owner == "player" else app.empire_color(ship.owner)
    _fleet_portrait(surface, pg.Rect(x-2, row.y+4, 65, row.h-8), ship, tint)
    name = ship.name if len(fleet) == 1 else game.empire_name_for(ship.owner)+" fleet"
    detail = game.empire_name_for(ship.owner) if len(fleet) == 1 else f"{ship.name} +{len(fleet)-1}"
    if inbound:
        detail = ("Course set · " if ship.departure_pending else "Arrives in ")+turn_label(ship.turns_remaining)
    elif ship.departure_pending and visible_course(app, ship):
        detail = "Bound for "+game.system_name(ship.destination)
    text(surface, shorten(name, right-x-95, 15, "sans_bold"), (x+76, row.centery-21), 15, INK, "sans_bold")
    text(surface, shorten(detail, right-x-95, 14), (x+76, row.centery+1), 14, tint)
    icon(surface, "chev", (right-6, row.centery), 16, MIST)


def _survey_note(game, known, own_bases, enemy_bases, live):
    sid = known.id
    if routes := hyperlanes.connections(game, sid):
        return f"{len(routes)} forgotten hyperlane{'s' if len(routes) != 1 else ''} · 1-turn passages"
    if project := hyperlanes.project_at(game, sid):
        return f"Hyperlane research · {project.progress}/{project.cost} RP"
    if own_bases or enemy_bases:
        return (f"{enemy_bases} missile bases · Read only" if game.is_observer else
                f"Missile bases: {own_bases} yours · {enemy_bases} opposing")
    if known.megastructure:
        m = known.megastructure
        return f"{m.spec.name} · stage {m.stage}/4"+(" · last seen" if not live else "")
    if game.is_observer:
        return "Observer · Read only"
    if not live:
        return "Last survey · Revisit to update"
    search = encounters.search_at(game, sid)
    scouts = encounters.available_scouts(game, sid, "player")
    if search:
        if search.completed_turn:
            return "Search complete"
        if any(s.id == search.ship_id for s in scouts):
            return "Search in progress"
    if game.encounters.enabled and scouts:
        return "Scout available for search"
    if sid in game.exploration.scanned_player:
        return "Scout survey complete"
    if scouts:
        return "Scout on station"
    return "Scout required to search" if game.encounters.enabled else "Scout required to survey"


def _actions(app, sid, r, other=None):
    """Keep the original campaign actions and confirmation flow on the new panel."""
    width = (r.w-8)//2 if other else r.w
    app.button("open_system", "System view" if other else "Full system view", (r.x, r.y, width, r.h),
               lambda: app.open_system(sid), "chart_action", icon="orbit")
    if other:
        key, label, action, enabled = other
        app.button(key, label, (r.x+width+8, r.y, r.w-width-8, r.h), action, "chart_action", enabled=enabled)


def _unknown(app, star, area, buttons):
    surface, game = app.canvas, app.game
    x, width = buttons.x, buttons.w
    surface.fill(RULE, (area.x, area.y, area.w, 1))
    text(surface, "EXPLORATION", (x, area.y+29), 14, GOLD, "sans_bold", 1)
    paragraph(surface, "Send a ship to reveal this system's planets, resources and inhabitants.",
              (x, area.y+66), width, 15, MUTED, 24)
    app.button("galaxy_build_scout", "Build a scout", (x, area.bottom-66, width, 38), app.open_scout_shipyard,
               "chart_action", icon="fleets", enabled=game.headquarters() is not None)
    if not game.is_observer:
        _fleets(app, star.id, False, pg.Rect(area.x, area.bottom, area.w, buttons.top-area.bottom-16))
    routes = hyperlanes.connections(game, star.id)
    other = ("galaxy_hyperlanes", "Hyperlanes", lambda: app.go("hyperlane"), True) if routes else None
    if routes:
        text(surface, f"{len(routes)} forgotten hyperlane{'s' if len(routes) != 1 else ''} · 1-turn passages",
             (x, area.bottom-100), 14, CYAN)
    _actions(app, star.id, buttons, other)


def draw_system_panel(app, star):
    if star.kind == black_holes.KIND:
        from . import black_hole_view
        black_hole_view.draw_panel(app, star)
        return
    surface, game, sid = app.canvas, app.game, star.id
    r = app.galaxy_layout.inspector
    known = game.known_system(sid)
    live = game.system_visible(sid)
    gradient(surface, r, PANEL)
    # Reserve four planet rows even at the smallest supported inspector height.
    room = min(1, max(0, (r.h-574)/196))
    head = pg.Rect(r.x, r.y, r.w, 117+round(41*room))
    stats = pg.Rect(r.x, head.bottom, r.w, 49+round(19*room))
    foot = pg.Rect(r.x, r.bottom-165-round(42*room), r.w, 165+round(42*room))
    area = pg.Rect(r.x, stats.bottom, r.w, foot.y-stats.bottom)
    buttons = pg.Rect(r.x+19, r.bottom-46-round(8*room), r.w-38, 36+round(4*room))
    _title(app, star, known, live, head)
    if known is None:
        _unknown(app, star, stats.union(area), buttons)
        surface.fill(RULE, (r.x, r.y, 1, r.h))
        return
    entries = system_entries(game, known)
    _stats(surface, stats, known.worlds, entries)
    status = monsters.known_status(game, sid)
    guardian = monsters.at(game, sid) if status else None
    _planets(app, known, entries, area, guardian)

    # Enemy positions and defensive installations require current visibility.
    pirates = [e for e in encounters.known_at(game, sid) if encounters.known_status(game, e) in ("active", "incoming")]
    bases = defenses.bases(game, sid) if live else []
    own_bases = sum(p.owner == "player" for p in bases)
    enemy_bases = len(bases)-own_bases
    opponents = game.opponents_at(sid) if live else []
    can_face = (live and not game.is_observer and (game.fleet_at(sid) or own_bases)
                and (game.foreign_fleet(sid) or enemy_bases or status == "alive"))
    target = app.rival_id if app.rival_id in opponents else opponents[0] if opponents else None
    reason = game.engagement_error(sid, target=target) if can_face else None
    scan = reason or _survey_note(game, known, own_bases, enemy_bases, live)
    alert = None
    if guardian:
        alert = (("GUARDED" if live else "LAST SEEN GUARDED")+" · "+guardian.spec.name
                 if status == "alive" else "Guardian defeated · Worlds accessible")
    elif pirates:
        alert = "PIRATE ACTIVITY · Inspect the orange flag"
    x, width = buttons.x, buttons.w
    line_y = buttons.top-17-round(7*room)
    fleet_bottom = line_y-15-round(7*room)
    if alert:
        # Keep the warning visible alongside the fleet even in compact mode.
        text(surface, shorten(alert, width, 14, "sans_bold"), (x, foot.y+3), 14,
             RED if status == "alive" else encounters.COLOR if pirates else CYAN, "sans_bold")
        foot.y += 22
    _fleets(app, sid, live, pg.Rect(r.x, foot.y, r.w, fleet_bottom-foot.y))
    if can_face and len(opponents) > 1 and status != "alive":
        text(surface, shorten("Target: "+game.empire_name_for(target), width-39, 14),
             (x, line_y-9), 14, app.empire_color(target))
        app.button("galaxy_target_next", "Next target", (buttons.right-30, line_y-14, 30, 28),
                   lambda: app.change_rival(1, sid), "chart_camera", icon="chev")
    else:
        icon(surface, "radar", (x+12, line_y), 18, MIST)
        text(surface, shorten(scan, width-30, 14), (x+29, line_y-9), 14, RED if reason else MIST)
    other = None
    if can_face:
        label = "Face guardian" if status == "alive" else "Engage defenses" if enemy_bases else "Engage fleet"
        other = ("galaxy_engage", label, lambda: app.engage_request(sid, target), reason is None)
    elif pirates:
        other = ("galaxy_pirates", "Pirates", lambda: app.open_encounters(sid), True)
    elif motherships.is_wanderer(game):
        other = ("galaxy_hyperlanes", "Hyperlanes", lambda: app.go("hyperlane"), True)
    _actions(app, sid, buttons, other)
    surface.fill((57, 84, 110), (r.x, r.y, 1, r.h))
