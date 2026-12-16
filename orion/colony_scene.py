"""Planet landscapes and a clickable city derived from existing colony data."""

from dataclasses import dataclass
from collections import Counter
from functools import lru_cache
import math
import random
import pygame as pg

from .building_art import building_sprite, draw_building_art
from .buildings import BUILDINGS, facility_family
from .console_theme import console_frame
from . import colony_development, colony_layout, colony_life_art, road_art
from .economy import building_status, energy_report
from .model import PLAYER, RIVAL
from .planet_surface_art import surface_background
from .planet_weather import Environment
from .production import SHIP_TYPES
from .ui import CYAN, GOLD, INK, MUTED, RIVAL_COLOR, panel, text, text_image


@dataclass(frozen=True)
class SceneBuilding:
    asset_id: str
    label: str
    completed: int = 0
    queued: int = 0
    slot: int | None = None
    site_id: str = ''

    @property
    def key(self):
        return self.site_id or self.asset_id


def is_headquarters(game, system_id, planet):
    if not planet.colonized:
        return False
    if not game.system_visible(system_id):
        survey = game.exploration.survey(system_id)
        return bool(survey and 0 <= planet.id < len(survey.worlds)
                    and "headquarters" in survey.worlds[planet.id].get("surface_layout", {}))
    home = game.headquarters(planet.owner)
    return bool(home and (system_id, planet.id) == (home[0].id, home[1].id))


def scene_buildings(game, system_id, planet):
    """Each completed or queued building has its own site and selection index."""
    if not planet.colonized:
        return []
    items = []
    if is_headquarters(game, system_id, planet):
        items.append(SceneBuilding("headquarters", "Headquarters palace", 1))
    ships = sum(project.is_ship for project in planet.construction_queue)
    items.append(SceneBuilding("shipyard", "Shipyard", 1, ships))
    projects = planet.building_projects
    entries = planet.buildings+[p.item_id for _, p in projects]
    counts, numbered = Counter(entries), Counter()
    for slot, (building_id, key) in enumerate(zip(entries, colony_layout.structure_keys(planet))):
        numbered[building_id] += 1
        label = BUILDINGS[building_id].name
        if counts[building_id] > 1:
            label += f' {numbered[building_id]}'
        built = int(slot < len(planet.buildings))
        items.append(SceneBuilding(building_id, label, built, 1-built, slot, key))
    return items


# Sky, horizon, distant ridge, ground, foreground. No new gameplay biome rules.
PALETTES = {
    "Terran": ((31, 64, 87), (143, 179, 181), (58, 90, 92), (63, 85, 64), (29, 47, 42)),
    "Gaia": ((21, 81, 101), (164, 214, 191), (52, 122, 111), (60, 128, 80), (23, 69, 51)),
    "Ocean": ((27, 66, 102), (139, 190, 206), (49, 103, 130), (35, 91, 123), (17, 47, 72)),
    "Desert": ((72, 71, 83), (211, 174, 125), (126, 104, 83), (155, 123, 79), (87, 72, 52)),
    "Ice": ((91, 142, 184), (220, 235, 245), (145, 181, 204), (213, 231, 240), (161, 195, 215)),
    "Barren": ((12, 19, 34), (67, 75, 94), (57, 62, 72), (90, 90, 91), (48, 51, 62)),
    "Volcanic": ((41, 26, 35), (148, 82, 59), (82, 52, 53), (70, 59, 58), (32, 34, 42)),
    "Toxic": ((80, 87, 40), (181, 180, 91), (98, 106, 56), (135, 127, 69), (65, 72, 38)),
}


def blend(a, b, value):
    return tuple(round(x+(y-x)*value) for x, y in zip(a, b))


def landscape(biome, seed, size, settled):
    """Detailed artwork, with a seeded fallback if its PNG is unavailable."""
    artwork = surface_background(biome, size)
    return artwork if artwork is not None else fallback_landscape(biome, seed, size, settled)


@lru_cache(maxsize=24)
def fallback_landscape(biome, seed, size, settled):
    if size != (928, 473):
        return pg.transform.smoothscale(fallback_landscape(biome, seed, (928, 473), settled), size)
    width, height = size
    if biome == "Gas Giant":
        from .planet_art import gas_clouds
        return gas_clouds(seed, size)
    image = pg.Surface(size)
    rng = random.Random(seed)
    sky, horizon, ridge, ground, foreground = PALETTES[biome]
    skyline = round(height*.34)
    for y in range(height):
        color = (blend(sky, horizon, min(1, y/skyline)) if y < skyline
                 else blend(ground, foreground, (y-skyline)/(height-skyline)))
        pg.draw.line(image, color, (0, y), (width, y))
    # Distant world silhouettes and a soft atmospheric light source.
    if biome not in ("Barren", "Volcanic"):
        glow = pg.Surface(size, pg.SRCALPHA)
        for radius in range(36, 3, -2):
            pg.draw.circle(glow, (*horizon, 4+round(36-radius)), (round(width*.83), 77), radius)
        image.blit(glow, (0, 0))
    else:
        for _ in range(40):
            pg.draw.circle(image, (128, 141, 156), (rng.randrange(width), rng.randrange(18, 90)), 1)
    for layer in range(3):
        points = [(0, skyline+28+layer*13)]
        for x in range(0, width+61, 60):
            points.append((x, skyline+layer*14-rng.randrange(10, 62-layer*13)))
        points.extend([(width, skyline+57), (0, skyline+57)])
        pg.draw.polygon(image, blend(horizon, ridge, .4+layer*.22), points)
    # Fine surface texture stays quiet behind the imported architecture.
    for _ in range(1100):
        x, y = rng.randrange(width), rng.randrange(skyline+28, height)
        shade = blend(ground, foreground, rng.random())
        pg.draw.line(image, shade, (x, y), (x+rng.randrange(1, 5), y))
    if biome == "Ocean":
        for y in range(skyline+33, height, 15):
            for _ in range(8):
                x = rng.randrange(width)
                pg.draw.line(image, (68, 121, 143), (x, y), (x+rng.randrange(8, 48), y))
        if settled:
            pg.draw.polygon(image, (68, 82, 86), [(35, 190), (width-60, 186), (width, height), (0, height)])
            pg.draw.lines(image, (135, 153, 153), False, [(0, height-1), (35, 190), (width-60, 186)], 3)
    if biome == "Volcanic":
        for start in (80, width-180):
            points = [(start+math.sin(i*1.6)*32, skyline+35+i*24) for i in range(13)]
            pg.draw.lines(image, (137, 69, 47), False, points, 4)
            pg.draw.lines(image, (215, 119, 60), False, points, 1)
    elif biome in ("Barren", "Desert"):
        for _ in range(14):
            x, y = rng.randrange(width), rng.randrange(skyline+28, height)
            pg.draw.ellipse(image, blend(ground, foreground, .55), (x, y, rng.randrange(14, 58), 7), 1)
    if biome in ("Terran", "Gaia"):
        for _ in range(36):
            x = rng.choice((rng.randrange(4, 41), rng.randrange(width-38, width-3)))
            y = rng.randrange(skyline+50, height-10)
            pg.draw.line(image, (56, 58, 44), (x, y), (x, y+9), 2)
            pg.draw.polygon(image, (40, 65, 48), [(x-6, y+2), (x, y-13), (x+6, y+2)])
    return image


@lru_cache(maxsize=3)
def _landscape_view(image, size):
    """The native crop stays fixed as clouds move across it."""
    crop = pg.Rect((0, 0), size).fit(image.get_rect())
    return pg.transform.smoothscale(image.subsurface(crop), size)


def draw_colony_scene(app, rect, game, system, planet, *, framed=True, survey_panel=False):
    surface = app.canvas
    rect = pg.Rect(rect)
    old_clip = surface.get_clip()
    surface.set_clip(rect.clip(old_clip))
    seed = f"{game.seed}:{system.id}:{planet.id}"
    terrain = landscape(planet.biome, seed, rect.size, planet.colonized)
    area = surface.rect(rect) if hasattr(surface, "rect") else rect
    if getattr(surface, 'layout', None):
        pg.Surface.blit(surface, _landscape_view(terrain, area.size), area)
    else:
        surface.blit(terrain, rect)
    live = game.system_visible(system.id)
    animated = live and app.settings["animated_background"]
    seconds = max(0., app.time-app.colony_traffic_start) if animated else 0.
    weather = None
    if seconds and app.settings["living_environments"] and not planet.habitat:
        weather = Environment(area, planet.biome, seed, app.time, seconds)
        app.weather_cue = weather.audio
    lamps = weather.lamps if weather else None
    if planet.outpost_owner:
        if weather:
            weather.draw(surface, terrain)
        from .outpost_view import draw_surface_outpost
        draw_surface_outpost(app, rect, game, system, planet)
        surface.set_clip(old_clip)
        return
    items = scene_buildings(game, system.id, planet)
    sites = colony_layout.layout([item.key for item in items], planet.surface_layout)
    status = {}
    operating = set(range(len(planet.buildings))).difference(planet.disabled_buildings)
    if live and planet.buildings:
        bonuses = game.bonuses_for(planet.owner)
        operating = set(energy_report(planet, bonuses).active)
        status = {i: building_status(planet, i, bonuses) for i in range(len(planet.buildings))}
    props = []
    if planet.colonized and not planet.is_gas_giant and not planet.habitat:
        completed = tuple((item.asset_id, tuple(sites[item.key])) for item in items if item.completed)
        reserved = tuple((item.asset_id, tuple(sites[item.key])) for item in items if not item.completed)
        active = tuple(item.slot is None or item.slot in operating for item in items if item.completed)
        factories = sum(on and facility_family(kind) == "factory"
                        for (kind, _), on in zip(completed, active))
        colony_development.draw(surface, area, seed, planet.population, factories, seconds, lamps)
        entrances = road_art.draw_roads(surface, rect, planet.biome, seed, completed)
        props = colony_life_art.prepare(surface, rect, planet.biome, seed, completed, reserved,
                                        planet.population, entrances, active, seconds, lamps=lamps)
    placements = [(item, pg.Rect(colony_layout.sprite_box(rect, sites[item.key])))
                  for item in sorted(items, key=lambda it: sites[it.key][1])]
    # Interleave the vehicles with the foundations they pass. Labels and
    # existing click regions are applied afterwards, above the entire scene.
    for item, target in placements:
        while props and props[-1][0] <= sites[item.key][1]:
            _, sprite, placed = props.pop()
            pg.Surface.blit(surface, sprite, placed)
        placed = draw_building_art(surface, item.asset_id, target, alpha=255 if item.completed else 115)
        if lamps and item.completed and (item.slot is None or item.slot in operating):
            lamps.building(surface, item.asset_id, building_sprite(item.asset_id, target.size), placed)
    for _, sprite, placed in reversed(props):
        pg.Surface.blit(surface, sprite, placed)
    if weather:
        weather.draw(surface, terrain)
    if framed:
        pg.draw.rect(surface, (10, 20, 29), (rect.x, rect.y, rect.w, 35))
        text(surface, "ATMOSPHERE" if planet.is_gas_giant else "PLANET SURFACE", (rect.x+18, rect.y+12), 10, GOLD, "mono", 2)
    summary = (f"{len(planet.buildings)} built · {len(planet.building_projects)} queued / {planet.building_capacity} slots"
               if planet.colonized else "GAS GIANT · NOT COLONIZABLE" if planet.is_gas_giant else f"{planet.biome.upper()} · UNSETTLED")
    if framed:
        text(surface, summary, (rect.right-18, rect.y+11), 11, INK, "mono", right=True)
    sx, sy = rect.w/colony_layout.WIDTH, rect.h/colony_layout.HEIGHT
    for item, target in placements:
        hx, hy, hw, hh = colony_layout.footprint(sites[item.key])
        # Round shared edges identically at every scene size.
        left, top = round(hx*sx), round(hy*sy)
        hit = pg.Rect(rect.x+left, rect.y+top, round((hx+hw)*sx)-left, round((hy+hh)*sy)-top)
        if item.asset_id == "headquarters":
            action = app.open_empire if planet.owner == PLAYER else app.open_rival
            caption = "Empire overview" if planet.owner == PLAYER else "Rival report"
        elif item.asset_id == "shipyard":
            action = lambda: app.open_shipyard(system.id, planet.id)
            caption = f"{item.queued} {'ship' if item.queued == 1 else 'ships'} queued" if item.queued else "Open shipyard"
        else:
            action = lambda slot=item.slot: app.inspect_surface_building(slot)
            caption = f"{item.queued} queued" if item.queued else "Click to inspect"
        if item.slot in status and status[item.slot] != "OPERATIONAL":
            caption = status[item.slot]
        if not live:
            caption = "Last observed"
        button = app.button("surface_"+item.key, "", hit, action, "hotspot", enabled=live)
        active = app.is_active(button)
        color = GOLD if active or not item.completed else app.empire_color(planet.owner)
        if not weather:
            draw_building_art(surface, item.asset_id, target, alpha=255 if item.completed else 115)
        label = item.label
        name_image = text_image(label, 12, INK)
        caption_image = text_image(caption, 10, color)
        label_width = max(name_image.get_width(), caption_image.get_width())+18
        label_box = pg.Rect(0, 0, label_width, 42)
        label_box.midtop = target.centerx, target.bottom+3
        label_box.clamp_ip(rect)
        if framed or active or item.queued:
            panel(surface, label_box, (11, 24, 31), color if active else (48, 64, 69))
            text(surface, label, name_image.get_rect(midtop=(label_box.centerx, label_box.y+2)).topleft, 14, INK)
            text(surface, caption, caption_image.get_rect(midtop=(label_box.centerx, label_box.y+22)).topleft, 14, color)
    if planet.is_gas_giant:
        if framed:
            text(surface, "Atmospheric survey · No colonies or surface outposts", (rect.x+18, rect.bottom-24), 12, INK)
        console_frame(surface, rect, filled=False)
        surface.set_clip(old_clip)
        return
    if not planet.colonized and not survey_panel:
        left, top = rect.centerx-226, rect.y+round(rect.h*.51)
        panel(surface, (left, top, 452, 94), (15, 29, 38))
        text(surface, "No colony established", (left+23, top+16), 25, INK, "title")
        hint = "Watch which civilization settles here first." if game.is_observer else "Bring a colony ship to settle this world." if game.can_settle(planet) else "Research protective habitats to settle this world."
        text(surface, hint, (left+23, top+64), 13, MUTED)
    if framed:
        pg.draw.rect(surface, (10, 20, 29), (rect.x, rect.bottom-35, rect.w, 35))
    footer = "Palace and shipyard use no building slots. Repeated building types show a count."
    if planet.owner in game.opponents:
        footer = "Rival colony · survey only. Click a building to inspect its production."
    elif not planet.colonized:
        footer = "Survey the environment, then use Colonize when a colony ship is ready."
    if not game.system_visible(system.id):
        footer = "Stored survey · Buildings and ownership reflect the last observation. Send a ship to update."
    if framed:
        text(surface, footer, (rect.x+18, rect.bottom-24), 12, INK)
    console_frame(surface, rect, filled=False)
    surface.set_clip(old_clip)
