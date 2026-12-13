"""Colony overview geometry, administration actions and the effective strain gauge."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from orion import administration, campaign_ui, colony_status, specialists
from orion.app import App
from orion.model import new_game
from orion.ui import GOLD


LOCAL = ("planet_strain", "planet_leader", "planet_populations", "planet_specialists")


class ColonyStatusTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(pg.quit)
        self.app = App(Path(folder.name), capture=True)
        self.addCleanup(self.app.audio.close)
        self.game = self.app.game = new_game(seed=12, random_starts=False, with_ai=False, fog_of_war=False)
        self.app.settings.update(autosave=False, animated_background=False)
        self.home = self.game.planet_at(0, 2)
        self.app.open_planet(2)

    def test_fill_tracks_configured_cap_and_zero(self):
        canvas = pg.Surface((200, 60))
        button = pg.Rect(4, 3, 186, 54)

        def filled(total):
            canvas.fill("black")
            colony_status.draw_strain_bar(canvas, button, total)
            return sum(canvas.get_at((x, button.bottom-16))[:3] == GOLD for x in range(canvas.get_width()))

        with patch.object(administration, "MAX_STRAIN", 40):
            full = filled(40)
            self.assertGreater(full, 100)
            self.assertEqual(filled(0), 0)
            self.assertEqual(filled(20), round(full/2))
            self.assertEqual(filled(80), full)
        with patch.object(administration, "MAX_STRAIN", 0):
            self.assertEqual(filled(0), 0)

    def test_survey_and_colony_share_landscape_and_footer_never_covers_it(self):
        app = self.app
        for size, scale in (((1920, 1080), 100), ((1200, 900), 100),
                            ((1280, 800), 175), ((720, 1000), 175)):
            with self.subTest(size=size, scale=scale):
                app.window = pg.display.set_mode(size)
                app.settings["ui_scale"] = scale
                app.open_planet(2)
                app.render()
                self.assertTrue(app.canvas.get_rect().contains(app.surface_scene_rect))
                self.assertGreater(app.surface_scene_rect.height, 200)
                scene = app.canvas.slot(app.surface_scene_rect)
                buttons = {b.key: app.canvas.slot(b.rect) for b in app.buttons}
                keys = (*LOCAL, "galaxy_map", "end_turn")
                for i, key in enumerate(keys):
                    if key == "galaxy_map":
                        self.assertLessEqual(buttons[key].bottom, scene.top)
                    else:
                        self.assertGreaterEqual(buttons[key].top, scene.bottom)
                    for other in keys[i+1:]:
                        self.assertFalse(buttons[key].colliderect(buttons[other]), (key, other))
                self.assertTrue(all(buttons[a].right <= buttons[b].left for a, b in zip(LOCAL, LOCAL[1:])))
                if size[0] == 1920:
                    self.assertLessEqual(buttons["planet_strain"].bottom, buttons["end_turn"].top)
                app.open_planet(3)
                app.render()
                self.assertEqual(app.canvas.slot(app.surface_scene_rect), scene)
                self.assertTrue(set(LOCAL).isdisjoint(b.key for b in app.buttons))

    def test_building_and_ground_values_are_outside_worker_input(self):
        app, home = self.app, self.home
        app.window = pg.display.set_mode((1920, 1080))
        home.buildings = ["barracks", "solar_array"]
        home.garrison = 3
        self.game.queue_building(0, 2, "research_lab")
        with patch.object(campaign_ui, "text", wraps=campaign_ui.text) as draw:
            app.render()
        strings = [str(c.args[1]) for c in draw.call_args_list]
        self.assertIn("2 buildings · 1 reserved / 8 slots", [s for _, s in app.canvas.text_regions])
        self.assertTrue(any("3 garrison + 12 militia · +0% firepower" in label for label in strings))
        self.assertTrue(any("Barracks +" in label for label in strings))
        app.worker_source, app.worker_count = "workers", 1
        pos = app.window_pos((app.surface_scene_rect.centerx, app.surface_scene_rect.bottom+23))
        for event, button in ((pg.MOUSEBUTTONDOWN, 1), (pg.MOUSEBUTTONUP, 1), (pg.MOUSEBUTTONUP, 3)):
            app.handle_event(pg.event.Event(event, button=button, pos=pos))
        self.assertIsNone(app.dialog)
        self.assertEqual((app.worker_source, app.worker_count), ("workers", 1))

    def test_colony_shortcuts_open_the_assigned_leader_population_and_strain(self):
        app = self.app
        leader = specialists.person(self.game, "mara_voss")
        leader.owner, leader.system_id, leader.planet_id = "player", 0, 2
        app.render()
        buttons = {b.key: b for b in app.buttons}
        buttons["planet_leader"].action()
        self.assertEqual((app.screen, app.specialist_tab, app.specialist_selected), ("specialists", "hired", leader.id))
        app.close_specialists()
        self.assertEqual(app.screen, "planet")
        buttons["planet_specialists"].action()
        self.assertEqual(app.screen, "specialists")
        app.close_specialists()
        buttons["planet_populations"].action()
        self.assertEqual(app.dialog["focus"], (0, 2))
        app.dialog = None
        buttons["planet_strain"].action()
        self.assertEqual(app.dialog["strain_info"].total, self.game.strain_report(self.home).total)
