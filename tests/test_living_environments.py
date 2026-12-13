"""Rendering, preferences, visibility and input for Living environments."""

from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import numpy as np
import pygame as pg

from orion import colony_lighting, exploration, orbital_weather, planet_weather, system_art
from orion.app import App
from orion.audio import Audio
from orion.model import BIOMES, new_game
from orion.storage import Storage


class WeatherTests(unittest.TestCase):
    def setUp(self):
        pg.init()
        pg.display.set_mode((320, 200))
        self.addCleanup(pg.quit)

    def test_graphics_default_and_strict_boolean_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Storage(Path(folder))
            self.assertIs(store.load_settings()["living_environments"], True)
            for value, expected in (("false", True), (0, True), (False, False), (True, True)):
                store.save_settings({"living_environments": value, "system_zoom": False})
                self.assertIs(store.load_settings()["living_environments"], expected)
                self.assertFalse(store.load_settings()["system_zoom"])

    def test_independent_cloud_motion_and_population_dependent_night_lights(self):
        def pixels(pop, colony=True, t=2.):
            # Same longitude and wind offset isolate the independently moving vortex.
            image = system_art._globe("earth", 208, .09, .09, colony, pop, t, 0)
            return pg.surfarray.array3d(image).astype(int)
        empty = pixels(0, False)
        self.assertTrue(np.array_equal(empty, pixels(16, False)))
        self.assertTrue(np.array_equal(empty, pixels(0)))
        self.assertFalse(np.array_equal(empty, pixels(0, t=4.)))
        small, large = pixels(1), pixels(16)
        self.assertGreater((small-empty).sum(), 0)
        self.assertGreater((large-empty).sum(), (small-empty).sum())
        self.assertTrue(np.array_equal(empty[:86], large[:86]))
        for biome in BIOMES:
            key = "giant" if biome == "Gas Giant" else biome.lower()
            with self.subTest(biome=key):
                art = system_art._globe(key, 128, -1.6, -1.9, False, 0, .2, 0.)
                self.assertEqual(art.get_size(), (128, 128))

    def test_biome_effects_move_without_affecting_the_surrounding_ui(self):
        area = pg.Rect(17, 26, 414, 125)
        surface = pg.Surface((450, 180))
        base = pg.Surface((460, 147))
        base.fill((127, 123, 111))

        def weather(biome, when):
            surface.fill((17, 28, 44))
            surface.fill((127, 123, 111), area)
            surface.set_clip(area)
            env = planet_weather.Environment(area, biome, "2408:0:2", when, 14.)
            env.draw(surface, base)
            surface.set_clip(None)
            self.assertEqual(surface.get_at((19, 25))[:3], (17, 28, 44))
            self.assertEqual(surface.get_at((250, area.bottom))[:3], (17, 28, 44))
            return pg.image.tobytes(surface, "RGB")
        for biome in BIOMES:
            with self.subTest(biome=biome):
                self.assertEqual(weather(biome, 25.), weather(biome, 25.))
                self.assertNotEqual(weather(biome, 25.), weather(biome, 62.))
        for t in (0., .2, 2., 6., 10.):
            planet_weather._meteor(surface, area, t)

    def test_rain_has_its_own_loop_and_stops_without_disturbing_music(self):
        audio = Audio()
        self.addCleanup(audio.close)
        self.assertTrue(audio.ready)
        with patch.object(pg.mixer.music, "stop") as stop:
            audio.update_weather(1., ("storm", 1))
            rain = audio.effects["valley-rain"]
            thunder = audio.effects["distant-thunder"]
            audio.update_weather(.5, ("storm", 1))
            self.assertEqual((rain.get_num_channels(), thunder.get_num_channels()), (1, 1))
            audio.update_weather()
            self.assertEqual((rain.get_num_channels(), thunder.get_num_channels()), (0, 0))
            stop.assert_not_called()


class LivingSceneTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(pg.quit)
        self.app = app = App(Path(folder.name), capture=True)
        self.addCleanup(app.audio.close)
        app.game = new_game(seed=2408, random_starts=False, with_guardians=False, with_black_holes=False)
        app.settings.update(autosave=False, system_zoom=False)
        app.mouse = (-1, -1)
        app.go("galaxy")
        app.open_system(0)
        self.frame(0.)

    def frame(self, t):
        self.app.time = t
        self.app.render()
        self.app.present()

    def mouse(self, key, kind, button):
        b = next(b for b in self.app.buttons if b.key == key and b.enabled)
        self.app.handle_event(pg.event.Event(kind, pos=self.app.window_pos(b.rect.center), button=button))

    def click(self, key):
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.mouse(key, kind, 1)
        self.frame(self.app.time+.1)

    def test_settings_toggle_from_pause_and_title(self):
        app = self.app
        app.pause()
        self.frame(1.)
        self.click("settings")
        self.click("settings_category_graphics")
        self.click("living_environments")
        self.assertFalse(app.storage.load_settings()["living_environments"])
        self.assertTrue(app.settings["animated_background"])
        self.assertFalse(app.settings["system_zoom"])
        app.go("menu")
        self.frame(2.)
        self.click("settings")
        self.click("settings_category_graphics")
        self.click("living_environments")
        self.assertTrue(app.storage.load_settings()["living_environments"])

    def test_hold_to_inspect_release_and_normal_left_click(self):
        app = self.app
        before = deepcopy(app.game.to_dict())
        for zoom in (False, True):
            app.settings["system_zoom"] = zoom
            self.mouse("world_2", pg.MOUSEBUTTONDOWN, 3)
            self.assertEqual(app.orbit_inspection[0], 2)
            with patch.object(system_art, "world_art", wraps=system_art.world_art) as draw:
                self.frame(app.time+.6)
                self.assertEqual(draw.call_count, 1)
                self.assertTrue(draw.call_args.kwargs["inspect"])
            self.mouse("world_2", pg.MOUSEBUTTONUP, 3)
            self.assertIsNone(app.orbit_inspection)
            self.frame(app.time+.1)
        self.mouse("world_2", pg.MOUSEBUTTONDOWN, 3)
        app.handle_event(pg.event.Event(pg.WINDOWFOCUSLOST))
        self.assertIsNone(app.orbit_inspection)
        self.assertEqual(before, app.game.to_dict())
        for option in ("living_environments", "animated_background"):
            app.settings[option] = False
            self.mouse("world_2", pg.MOUSEBUTTONDOWN, 3)
            self.assertIsNone(app.orbit_inspection)
            app.settings[option] = True
        self.click("world_2")
        self.assertEqual((app.screen, app.game.selected_planet), ("planet", 2))

    def test_lamps_follow_active_buildings_and_weather_is_visual_only(self):
        app = self.app
        world = app.game.planet_at(0, 2)
        world.buildings.extend(["factory", "mine", "research_lab"])
        world.disabled_buildings.append(1)
        app.open_planet(2)
        self.frame(.1)
        before = deepcopy(app.game.to_dict())
        targets = [(b.key, b.rect.copy()) for b in app.buttons if b.key.startswith("surface_")]
        with patch.object(colony_lighting.Lamps, "building", autospec=True) as lights:
            self.frame(26.)
        names = {call.args[2] for call in lights.call_args_list}
        self.assertTrue({"headquarters", "factory", "research_lab"} <= names)
        self.assertNotIn("mine", names)
        self.assertIsNotNone(app.weather_cue)
        self.assertEqual(targets, [(b.key, b.rect) for b in app.buttons if b.key.startswith("surface_")])
        self.assertEqual(before, app.game.to_dict())
        for key in ("living_environments", "animated_background"):
            app.settings[key] = False
            with patch("orion.colony_scene.Environment") as environment:
                self.frame(27.)
                environment.assert_not_called()
            self.assertIsNone(app.weather_cue)
            app.settings[key] = True

    def test_last_survey_never_gets_live_weather_or_population(self):
        app, game = self.app, self.app.game
        sid = game.opponent.home_system
        exploration.record_survey(game, sid, "player")
        self.assertFalse(game.system_visible(sid))
        app.open_system(sid)
        with patch.object(orbital_weather, "deck") as deck:
            self.frame(2.)
            deck.assert_not_called()
        self.mouse("world_0", pg.MOUSEBUTTONDOWN, 3)
        self.assertIsNone(app.orbit_inspection)
        app.open_planet(0)
        with patch("orion.colony_scene.Environment") as environment:
            self.frame(25.)
            self.assertEqual(app.screen, "planet")
            environment.assert_not_called()
        self.assertIsNone(app.weather_cue)
