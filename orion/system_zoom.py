"""Nonblocking camera move between the chart and the surveyed system view.

The campaign has already navigated. Compose only the space between the two
HUD bars, using the display clock and the same survey as the destination.
"""

from functools import lru_cache
from math import cos, exp, hypot, sin
from random import Random

import pygame as pg

from . import galaxy_light as light, system_art
from .galaxy_background import MAP_COLOR, draw_galaxy_background
from .galaxy_camera import GalaxyCamera
from .galaxy_chrome import STAR_TILES
from .galaxy_star_art import CORONAS
from .galaxy_style import clean_map
from .model import PLAYER
from .system_layout import system_layout
from .system_views import STAR_COLORS, visual_seed

DURATION = .70
_ARC = tuple((cos(i/60), sin(i/60)) for i in range(-95, 96))


def _ease(u, start, end):
    t = min(1., max(0., (u-start)/(end-start)))
    return t*t*(3-2*t)


def page_id(app):
    """Only hand off between two consecutive views of the same campaign."""
    if app.dialog or app.turn_busy or app.screen not in ("galaxy", "system") or not app.game:
        return None
    return (app.screen, id(app.game), app.turn_generation, app.window.get_size(),
            app.settings["ui_scale"], app.game.selected_system if app.screen == "system" else None)


def begin(app, destination):
    if (not app.settings["system_zoom"] or not app.presented_page or
            (app.screen, destination) not in (("galaxy", "system"), ("system", "galaxy")) or
            page_id(app) != app.presented_page):
        return None
    game = app.game
    system = game.known_system(game.selected_system)
    if system is None or system.kind not in STAR_TILES:
        return None
    return SystemZoom(app, system, destination == "system")


@lru_cache(maxsize=1)
def _stars():
    return system_art._image("zoom-stars.jpg").convert()


def _scale(image, size):
    return pg.transform.smoothscale(image, tuple(max(1, round(d)) for d in size))


def _mix(stage, layer, amount):
    layer.set_alpha(None if amount >= 1 else round(255*amount))
    stage.blit(layer, (0, 0))
    layer.set_alpha(None)


class _Stage(pg.Surface):
    """A bounded render target. Centers are already projected in stage pixels."""
    def point(self, center):
        return round(center[0]), round(center[1])


class SystemZoom:
    def __init__(self, app, system, inward):
        self.start = app.time
        self.system = system
        self.inward = inward
        self.origin = app.viewport.topleft
        self.source = app.window.copy()
        self.solar = app.solar_layout
        self.campaign = id(app.game), app.turn_generation, app.settings["ui_scale"]
        self.ready = False
        self.channel = None

    def active(self, app):
        return (self.start <= app.time < self.start+DURATION and app.settings["system_zoom"] and
                self.campaign == (id(app.game), app.turn_generation, app.settings["ui_scale"]) and
                self.source.get_size() == app.window.get_size() and not app.dialog and
                not app.turn_busy and app.game and app.game.selected_system == self.system.id and
                app.screen == ("system" if self.inward else "galaxy"))

    def stop(self):
        if self.channel is not None and pg.mixer.get_init():
            self.channel.fadeout(35)

    def prepare(self, app):
        # Both views now have a layout. Offscreen targets have no visible
        # starting point, so preserve the ordinary instant navigation.
        view = app.solar_layout if self.inward else self.solar
        chart = app.map_rect
        focus = app.star_pos(self.system)
        if view is None or not chart.collidepoint(focus):
            return False
        old, new = self.origin, app.viewport.topleft
        galaxy, solar = (old, new) if self.inward else (new, old)
        # On a narrow display the inspector sits below the map. Include it
        # in the moving area so it cannot cut the lower planets in half.
        top = round(chart.top*app.canvas.scale)+min(galaxy[1], solar[1])
        map_bottom = app.galaxy_layout.commands[0].top-1
        bottom = max(round(map_bottom*app.canvas.scale)+galaxy[1],
                     round(view.hud.chart.bottom*app.canvas.scale)+solar[1])
        rect = pg.Rect(0, top, app.window.get_width(), max(0, bottom-top)).clip(app.window.get_rect())
        anchor = pg.Vector2(app.canvas.point(focus))+galaxy
        if rect.height < 32:
            return False
        if not rect.collidepoint(anchor):
            # A stacked inspector may have scrolled the map out of view.
            # Recenter the animation only, leaving the player's camera alone.
            shift = round(rect.centery-anchor.y)
            galaxy = (galaxy[0], galaxy[1]+shift)
            anchor.y += shift
        self.rect = rect
        k = min(1., 1120/rect.w, 660/rect.h)
        self.size = round(rect.w*k), round(rect.h*k)
        self.scale = app.canvas.scale*k
        self.aim = (anchor-rect.topleft)*k
        self.stage = _Stage(self.size)
        self.layer = pg.Surface(self.size)
        self.buffer = pg.Surface(rect.size)
        center, radius = view.star
        self.sun = (pg.Vector2(app.canvas.point(center))+solar-rect.topleft)*k
        self.radius = radius*self.scale
        sheet = _stars()
        side = sheet.get_width()
        tile = STAR_TILES.index(self.system.kind)
        self.disc = sheet.subsurface((0, side*tile, side, side))
        self.flare = CORONAS[STAR_COLORS[self.system.kind]]
        self._background(app, view, galaxy, solar, k)
        self._objects(app, view)
        if app.settings["sound"]:
            self.channel = app.audio.play_zoom(self.inward)
        return True

    def _background(self, app, view, galaxy, solar, k):
        # Sample the current camera without changing its pan or zoom. Extend
        # into the area behind the inspector with a feathered strip of sky.
        self.field = pg.Surface(self.size)
        sky = system_art.sky()
        space = app.canvas.rect(view.space).move(solar)
        crop = space.fit(sky.get_rect())
        crop.y -= round((space.y-self.rect.y)*crop.w/space.w)
        crop.h = round(self.rect.h*crop.w/space.w)
        crop.clamp_ip(sky.get_rect())
        self.sky = _scale(sky.subsurface(crop.clip(sky.get_rect())), self.size)
        chart = app.map_rect
        r = pg.Rect(round(galaxy[0]*k), round((galaxy[1]-self.rect.y)*k+chart.y*self.scale),
                    max(1, round(chart.w*self.scale)), max(1, round(chart.h*self.scale)))
        # Match the native map cache key so the effect never evicts the
        # large nebula textures a player will need again on the return trip.
        native = app.canvas.rect(chart)
        background = pg.Surface(native.size)
        cam = app.map_camera
        camera = GalaxyCamera(cam.zoom, cam.offset_x*native.w/chart.w, cam.offset_y*native.h/chart.h)
        draw_galaxy_background(background, background.get_rect(), app.settings["galaxy_background"], camera,
                               atlas=clean_map(app), time=app.time if app.settings["animated_background"] else 0)
        tile = _scale(background, r.size)
        if app.settings["galaxy_background"]:
            self.field.blit(self.sky, (0, 0))
            tile = tile.convert_alpha()
            fade = min(48, r.w, r.h)
            for i in range(fade):
                tint = (255, 255, 255, i*255//fade)
                if r.right < self.size[0]:
                    tile.fill(tint, (r.w-1-i, 0, 1, r.h), pg.BLEND_RGBA_MULT)
                if r.bottom < self.size[1]:
                    tile.fill(tint, (0, r.h-1-i, r.w, 1), pg.BLEND_RGBA_MULT)
                if r.top > 0:
                    tile.fill(tint, (0, i, r.w, 1), pg.BLEND_RGBA_MULT)
        else:
            self.field.fill(MAP_COLOR)
        self.field.blit(tile, r)

    def _objects(self, app, view):
        rng = Random(444)
        self.stars = []
        focus = app.star_pos(self.system)
        for star in app.map_systems():
            if star.id != self.system.id and star.kind in STAR_COLORS:
                delta = (pg.Vector2(app.star_pos(star))-focus)*self.scale
                self.stars.append((delta, CORONAS[STAR_COLORS[star.kind]], rng.uniform(.84, 1.14)))
        self.dust = [(pg.Vector2(rng.uniform(0, self.size[0]), rng.uniform(0, self.size[1]))-self.aim,
                      rng.uniform(.35, 1.20), rng.choice(((91, 147, 218), (209, 147, 83), (163, 189, 221))),
                      .15+.85*rng.random()**3) for _ in range(700)]
        game, system = app.game, self.system
        tiles = system_layout(system.worlds, area=view.worlds)
        self.living = (app.settings["living_environments"] and app.settings["animated_background"]
                       and game.system_visible(system.id))
        self.worlds = []
        for world, center, diameter, hit in tiles:
            offset = (pg.Vector2(center)-view.star[0])*self.scale
            self.worlds.append((world, offset, diameter, hit.w, visual_seed(game, system, world)))
        self.anchor = next((w for w in system.worlds if w.owner == PLAYER), None)
        if self.anchor is None and system.worlds:
            self.anchor = next((w for w in system.worlds if w.colonized), system.worlds[0])
        self.ships = []
        if game.system_visible(system.id):
            self.ships = [ship for ship in game.visible_ships()
                          if ship.system_id == system.id and not ship.in_transit][:3]

    def _space(self, u, center):
        mix = _ease(u, .20, .67)
        if mix < 1:
            zoom = exp(_ease(u, .095, .71)*1.12)
            src = self.field.get_rect()
            crop = pg.Rect(0, 0, round(src.w/zoom), round(src.h/zoom))
            crop.topleft = self.aim-self.aim.lerp(center, .65)/zoom
            crop.clamp_ip(src)
            pg.transform.smoothscale(self.field.subsurface(crop), self.size, self.stage)
        if mix > 0:
            z = .79+.21*_ease(u, .19, .85)
            src = self.sky.get_rect()
            crop = src.scale_by(z)
            pg.transform.smoothscale(self.sky.subsurface(crop), self.size, self.layer)
            _mix(self.stage, self.layer, mix)

    def _trails(self, u, center):
        # The star field and nearby dust pass at different depths.
        lightness = 1-_ease(u, .25, .48)
        if lightness > 0:
            motion = _ease(u, .11, .62)
            self.layer.fill("black")
            bounds = self.stage.get_rect().inflate(108, 108)
            for delta, tile, depth in self.stars:
                v = delta*exp(3.92*motion*depth)
                p = center+v
                if bounds.collidepoint(p):
                    light.add_light(self.layer, p, tile, (95+74*motion)*self.scale)
                    pg.draw.aaline(self.layer, (152, 181, 222), p, p-v*min(.065, motion*.67))
            self._add(lightness)
        density = _ease(u, .10, .26)*(1-_ease(u, .34, .60))
        if density > 0:
            self.layer.fill("black")
            e = 2.46*_ease(u, .092, .66)
            length = e-2.46*_ease(u-.016, .092, .66)
            bounds = self.stage.get_rect().inflate(60, 60)
            for delta, depth, color, mag in self.dust:
                v = delta*exp(e*depth)
                p = center+v
                if bounds.collidepoint(p):
                    pg.draw.aaline(self.layer, tuple(int(c*mag) for c in color), p, p-v*(length*depth))
            self._add(density)

    def _add(self, gain):
        if gain < 1:
            self.layer.fill((round(255*gain),)*3, special_flags=pg.BLEND_RGB_MULT)
        self.stage.blit(self.layer, (0, 0), special_flags=pg.BLEND_RGB_ADD)

    def _star(self, u, center, growth):
        if u > .11:
            radius = 3+(self.radius-3)*growth
            size = max(3, round(radius*self.disc.get_width()/155))
            image = _scale(self.disc, (size, size))
            self.stage.blit(image, image.get_rect(center=center), special_flags=pg.BLEND_RGB_ADD)
        if u < .53:
            shine = _ease(u, 0, .275)
            self.layer.fill("black")
            width = (110+625*shine**2)*self.scale
            light.add_light(self.layer, center, self.flare, width)
            glint = light._light(self.flare, 86, None, 0)
            if glint and shine:
                streak = _scale(glint, (width*2.35, 14*self.scale))
                self.layer.blit(streak, streak.get_rect(center=center), special_flags=pg.BLEND_RGB_ADD)
            self._add(1-_ease(u, .26, .53))

    def _planets(self, u, center, growth, t, game=None):
        opacity = _ease(u, .32, .62)
        incl = .348+.13*(1-_ease(u, .32, .83))
        orbit = _ease(u, .44, .81)
        color = tuple(int(c*orbit) for c in (38, 58, 72))
        if orbit:
            self.layer.fill("black")
        projected = []
        for index, (world, off, diameter, width, seed) in enumerate(self.worlds):
            factor = growth**(.91-.042*min(index, 3))
            if opacity <= 0 or diameter*factor*self.scale < 4:
                continue
            x, y = off.x*factor, off.y*factor/.348
            a = hypot(x, y)
            tilt = (.19-.027*min(index, 3))*(1-_ease(u, .28, .84))
            px = center.x+x*cos(tilt)-y*sin(tilt)
            py = center.y+(x*sin(tilt)+y*cos(tilt))*incl
            if orbit:
                points = [(center.x+a*cx, center.y+incl*a*cy) for cx, cy in _ARC]
                pg.draw.aalines(self.layer, color, False, points)
            projected.append((world, px, py, factor*self.scale, diameter, width, seed))
        # Orbit curves must stay behind the star as well as behind every planet.
        if orbit:
            self._add(1)
        self._star(u, center, growth)
        if not projected:
            return
        if opacity < 1:
            self.layer.blit(self.stage, (0, 0))
        for world, px, py, scale, diameter, width, seed in projected:
            self.stage.scale = scale
            ships = self.ships[:3 if width >= 200 else 1] if world is self.anchor and diameter*scale > 35 else []
            if ships:
                system_art.orbit(self.stage, (px, py), diameter, width, ships, t, game=game, front=False)
            system_art.world_art(self.stage, world, seed, (px, py), diameter, t,
                                 earth=world.biome == "Terran" and world.name == "Earth",
                                 living=self.living, projection_size=max(8, round(diameter*self.scale)))
            if ships:
                system_art.orbit(self.stage, (px, py), diameter, width, ships, t, game=game, front=True)
        if opacity < 1:
            _mix(self.stage, self.layer, 1-opacity)

    def draw(self, app):
        """Overlay the displayed image only. Never change the destination canvas."""
        if not self.ready:
            try:
                self.ready = self.prepare(app)
            except (pg.error, OSError):
                # An optional sprite may be absent on a partial installation.
                self.ready = False
            if not self.ready:
                app.system_zoom = None
                return
        p = min(1., (app.time-self.start)/DURATION)
        u = p if self.inward else 1-p
        center = self.aim.lerp(self.sun, _ease(u, .119, .848)**1.86)
        growth = _ease(u, .122, .849)**1.89
        self._space(u, center)
        self._trails(u, center)
        self._planets(u, center, growth, app.time if app.settings["animated_background"] else 0, app.game)
        pg.transform.smoothscale(self.stage, self.rect.size, self.buffer)
        if p < .18:
            app.window.blit(self.source, self.rect, self.rect)
        alpha = _ease(p, 0, .18)*(1-_ease(p, .82, 1))
        self.buffer.set_alpha(None if alpha >= 1 else round(255*alpha))
        app.window.blit(self.buffer, self.rect)
