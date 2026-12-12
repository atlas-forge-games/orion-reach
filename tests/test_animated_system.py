"""Rendering, input, and information boundaries in surveyed star systems."""

from copy import deepcopy
from dataclasses import replace
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame as pg

from orion import exploration, system_art
from orion.app import App
from orion.model import BIOMES, new_game
from orion.system_layout import SystemLayout, system_layout
from orion.system_views import STAR_COLORS
from orion.ui import text_image


class SystemSceneTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(pg.quit)
        app = self.app = App(Path(temp.name), capture=True)
        self.addCleanup(app.audio.close)
        app.window = pg.display.set_mode((1440, 900))
        app.game = new_game(seed=2408, random_starts=False, with_guardians=False,
                            with_encounters=True, with_black_holes=False)
        app.settings["animated_background"] = True
        app.mouse = (-1, -1)
        app.open_system(0)
        app.render()

    def button(self, key):
        return next(b for b in self.app.buttons if b.key == key and b.enabled)

    def image(self, rect):
        canvas = self.app.canvas
        return pg.image.tobytes(pg.Surface.subsurface(canvas, canvas.rect(rect)), "RGB")

    def move(self, point):
        app = self.app
        app.handle_event(pg.event.Event(pg.MOUSEMOTION, pos=app.window_pos(point),
                                        rel=(0, 0), buttons=(False, False, False)))
        app.render()

    def test_motion_changes_surface_and_star_without_moving_targets_or_advancing_state(self):
        app, game = self.app, self.app.game
        before = deepcopy(game.to_dict())
        orbits = system_layout(game.systems[0].worlds, area=app.solar_layout.worlds)
        controls = [(b.key, b.rect.copy()) for b in app.buttons]
        regions = [pg.Rect(30, 350, 120, 110)]
        for world, (x, y), diameter, hit in orbits:
            self.assertEqual(self.button(f"world_{world.id}").rect, hit)
            regions.append(pg.Rect(x-diameter//4, y-diameter//4, diameter//2, diameter//2))
        old = [self.image(r) for r in regions]
        app.time += 2.4
        app.render()
        for region, image in zip(regions, old):
            self.assertNotEqual(image, self.image(region))
        self.assertEqual(controls, [(b.key, b.rect) for b in app.buttons])
        self.assertEqual(before, game.to_dict())

    def test_animated_effects_switch_freezes_the_entire_scene(self):
        app = self.app
        app.settings["animated_background"] = False
        app.time = 2.1
        app.render()
        space = app.solar_layout.space
        before = self.image(space)
        app.time += 4.7
        app.render()
        self.assertEqual(before, self.image(space))
        app.settings["animated_background"] = True
        app.render()
        self.assertNotEqual(before, self.image(space))

    def test_hover_selects_one_preview_and_the_detail_button_follows_it(self):
        app = self.app
        old_planet = app.game.selected_planet
        self.assertEqual(self.button("system_open_planet").label, "Open colony")
        with patch("orion.ui.text_image", wraps=text_image) as drawn:
            self.move(self.button("world_3").rect.center)
        labels = [str(c.args[0]) for c in drawn.call_args_list]
        self.assertTrue({"Desert", "Small", "Solid", "40%", "Unsettled"} <= set(labels))
        self.assertEqual(app.preview_world, 3)
        self.assertEqual(app.game.selected_planet, old_planet)
        self.move(self.button("system_open_planet").rect.center)
        action = self.button("system_open_planet")
        self.assertEqual(action.label, "View planet")
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            app.handle_event(pg.event.Event(kind, pos=app.window_pos(action.rect.center), button=1))
            app.render()
        self.assertEqual((app.screen, app.game.selected_planet), ("planet", 3))
        app.close_planet()
        self.assertEqual(app.screen, "system")

    def test_all_materials_stars_and_zero_to_eight_worlds_at_every_scale(self):
        app = self.app
        system = app.game.systems[0]
        self.assertEqual(set(system_art.STARS), set(STAR_COLORS))
        for index, biome in enumerate(BIOMES):
            world = replace(system.worlds[1], biome=biome)
            system_art.world_art(app.canvas, world, str(index), (220, 280), 128, 57.3)
        for star in STAR_COLORS:
            system_art.sun(app.canvas, star, (-30, 400), 184, 37.2)
        for width, height in ((549, 820), (823, 514), (960, 1200), (1152, 720), (1440, 900), (2133, 900)):
            for count in range(9):
                worlds = [replace(system.worlds[0], id=i, size="Huge", biome="Gas Giant") for i in range(count)]
                layout = SystemLayout.fit((width, height), app.game, replace(system, worlds=worlds))
                tiles = system_layout(worlds, area=layout.worlds)
                self.assertEqual(len(tiles), count)
                for i, (_, center, d, hit) in enumerate(tiles):
                    globe = pg.Rect(0, 0, d, d)
                    globe.center = center
                    self.assertTrue(hit.contains(globe))
                    self.assertTrue(layout.worlds.contains(hit), (width, count, hit))
                    self.assertEqual(hit.collidelist([t[3] for t in tiles[i+1:]]), -1)

    def test_unseen_and_last_observed_systems_do_not_leak_current_worlds_or_ships(self):
        app, game = self.app, self.app.game
        rival = game.opponent.home_system
        self.assertFalse(game.system_explored(rival))
        app.open_system(rival)
        app.render()
        self.assertIsNone(app.solar_layout)
        self.assertFalse(any(b.key.startswith("world_") for b in app.buttons))
        exploration.record_survey(game, rival, "player")
        app.open_system(rival)
        app.render()
        saved_name = game.systems[rival].worlds[0].name
        game.systems[rival].worlds[0].name = "Hidden event"
        with patch("orion.ui.text_image", wraps=text_image) as drawn, patch.object(system_art, "orbit") as orbit:
            app.render()
        values = [str(c.args[0]) for c in drawn.call_args_list]
        self.assertIn(saved_name, values)
        self.assertNotIn("Hidden event", values)
        self.assertTrue(any("Last observed" in s for s in values))
        orbit.assert_not_called()
        self.assertFalse(any(b.key == "system_engage" for b in app.buttons))

    def test_hidden_side_of_orbit_is_occluded_and_lights_require_a_colony(self):
        app = self.app
        target = app.game.systems[0].worlds[2]
        rect = pg.Rect(300, 180, 400, 400)

        def example(time, inhabited, ship):
            app.canvas.fill((5, 6, 8))
            ships = app.game.fleet_at(0)[:1] if ship else []
            system_art.orbit(app.canvas, rect.center, 200, 400, ships, time, front=False)
            system_art.world_art(app.canvas, replace(target, colonized=inhabited), "earth",
                                 rect.center, 200, 0, earth=True)
            system_art.orbit(app.canvas, rect.center, 200, 400, ships, time, front=True)
            return self.image(rect)

        far = (3*math.pi/2+.41)*13.8/math.tau
        self.assertEqual(example(far, True, True), example(far, True, False))
        self.assertNotEqual(example(0, True, True), example(0, True, False))
        self.assertNotEqual(example(0, False, False), example(0, True, False))
