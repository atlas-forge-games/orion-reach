"""Navigation, visibility and saved options for the galaxy/system camera."""

from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame as pg

from orion import exploration, system_zoom
from orion.app import App
from orion.model import new_game


class SystemZoomTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(pg.quit)
        self.app = App(Path(folder.name), capture=True)
        self.addCleanup(self.app.audio.close)
        self.app.game = new_game(seed=2408, random_starts=False, with_guardians=False,
                                 with_black_holes=False)
        self.app.settings["autosave"] = False
        self.app.go("galaxy")
        self.frame()

    def frame(self, elapsed=0):
        self.app.time += elapsed
        self.app.render()
        self.app.present()

    def click(self, key):
        app = self.app
        button = next(b for b in app.buttons if b.key == key and b.enabled)
        pos = app.window_pos(button.rect.center)
        app.process_events([pg.event.Event(kind, button=1, pos=pos)
                            for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP)])
        self.frame()

    def test_graphics_option_from_pause_and_title_persists_independently(self):
        app = self.app
        app.pause()
        self.frame()
        self.click("settings")
        self.click("settings_category_graphics")
        self.assertTrue(app.settings["system_zoom"])
        self.click("system_zoom")
        self.assertFalse(app.storage.load_settings()["system_zoom"])
        self.assertTrue(app.settings["animated_background"])
        self.click("settings_done")
        app.resume()
        self.frame()
        with patch.object(app.audio, "play_zoom") as cue, patch.object(system_zoom, "_stars") as art:
            self.click("open_system")
            self.assertEqual(app.screen, "system")
            self.assertIsNone(app.system_zoom)
            self.click("galaxy_map")
            self.assertEqual(app.screen, "galaxy")
            self.assertIsNone(app.system_zoom)
            cue.assert_not_called()
            art.assert_not_called()
        app.go("menu")
        self.frame()
        self.click("settings")
        self.click("settings_category_graphics")
        self.click("system_zoom")
        self.assertTrue(app.storage.load_settings()["system_zoom"])

    def test_existing_reduced_motion_settings_and_invalid_values(self):
        storage = self.app.storage
        path = storage.root/"settings.json"
        for options, expected in (({}, True), ({"system_zoom": "false"}, True),
                                  ({"animated_background": False}, False),
                                  ({"system_zoom": False, "animated_background": True}, False),
                                  ({"system_zoom": True, "animated_background": False}, True)):
            with self.subTest(options=options):
                data = json.dumps(options)
                path.write_text(data, encoding="utf-8")
                self.assertIs(storage.load_settings()["system_zoom"], expected)
                self.assertEqual(path.read_text(encoding="utf-8"), data)

    def test_both_directions_move_but_preserve_hud_camera_and_campaign(self):
        app = self.app
        app.zoom_map(2, app.star_pos(app.game.systems[0]))
        app.map_camera.pan(-19, 13, app.map_rect)
        self.frame()
        camera = deepcopy(app.map_camera)
        state = deepcopy(app.game.to_dict())
        def region(r):
            return pg.image.tobytes(app.window.subsurface(r), "RGB")
        bar = pg.Rect(0, 0, app.window.get_width(), app.canvas.rect(app.map_rect).top)
        chart = app.canvas.rect(app.map_rect)
        header = region(bar)
        with patch.object(app.audio, "play_zoom", return_value=None) as cue:
            for key, destination in (("open_system", "system"), ("galaxy_map", "galaxy")):
                self.click(key)
                self.assertEqual(app.screen, destination)
                self.assertTrue(app.system_zoom.ready)
                cue.assert_called_with(destination == "system")
                first = region(chart)
                self.frame(.24)
                middle = region(chart)
                self.assertNotEqual(first, middle)
                self.frame(.23)
                self.assertNotEqual(region(chart), middle)
                self.assertEqual(region(bar), header)
                self.frame(.24)
                self.assertIsNone(app.system_zoom)
                self.assertEqual(camera, app.map_camera)
                self.assertEqual(state, app.game.to_dict())
            self.assertEqual(cue.call_count, 2)

    def test_click_to_skip_is_consumed_and_resize_cancels(self):
        app = self.app
        turn = app.game.turn
        app.settings.update(sound=False, galaxy_style="classic", galaxy_background=False)
        with patch.object(app.audio, "play_zoom") as cue:
            self.click("open_system")
            self.frame(.15)
            self.click("end_turn")
            self.assertEqual(app.screen, "system")
            self.assertIsNone(app.system_zoom)
            self.assertEqual(app.game.turn, turn)
            self.click("galaxy_map")
            self.assertTrue(app.system_zoom.ready)
            app.window = pg.display.set_mode((1160, 710))
            self.frame(.18)
            self.assertIsNone(app.system_zoom)
            self.assertEqual(app.screen, "galaxy")
            cue.assert_not_called()

    def test_stacked_inspector_does_not_clip_planets_and_escape_only_skips(self):
        app = self.app
        app.window = pg.display.set_mode((880, 1024))
        app.settings["ui_scale"] = 125
        self.frame()
        self.assertEqual(app.galaxy_layout.inspector.top, app.map_rect.bottom)
        app.open_system(0)
        self.frame()
        self.frame(.44)
        area = app.canvas.rect(app.solar_layout.worlds).move(app.viewport.topleft)
        self.assertTrue(app.system_zoom.rect.contains(area.clip(app.window.get_rect())))
        app.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0))
        self.frame()
        self.assertIsNone(app.system_zoom)
        self.assertEqual(app.screen, "system")

    def test_redirect_without_a_rendered_galaxy_has_no_flight(self):
        app = self.app
        app.pause()
        self.frame()
        app.resume()
        app.present()  # The last rendered surface is still the pause menu.
        app.open_system(0)
        self.frame()
        self.assertIsNone(app.system_zoom)

    def test_unknown_stars_skip_and_old_surveys_cannot_show_live_information(self):
        app, game = self.app, self.app.game
        sid = game.opponent.home_system
        self.assertFalse(game.system_explored(sid))
        app.open_system(sid)
        self.frame()
        self.assertIsNone(app.system_zoom)
        app.go("galaxy")
        self.frame()
        self.assertIsNone(app.system_zoom)
        exploration.record_survey(game, sid, "player")
        name = game.systems[sid].worlds[0].name
        game.systems[sid].worlds[0].name = "Hidden update"
        app.open_system(sid)
        self.frame()
        self.assertTrue(app.system_zoom.ready)
        self.assertEqual(app.system_zoom.system.worlds[0].name, name)
        self.assertEqual(app.system_zoom.ships, [])
        self.frame(.47)
        app.pause()
        self.frame()
        self.assertIsNone(app.system_zoom)
