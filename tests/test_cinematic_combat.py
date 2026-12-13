"""Rendering follows resolved actions, including when effects are switched off."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame as pg

from orion import combat_art, combat_camera, combat_flashes, combat_layout, combat_sky
from orion.app import App
from orion.combat_effects import CombatAnimation
from orion.combat_sandbox import FleetSetup, Scenario, build_game
from orion.ship_fitting import build_design


class TacticalPresentationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(pg.quit)
        app = self.app = App(Path(folder.name), capture=True, skip_intro=True)
        self.addCleanup(app.audio.close)
        app.window = pg.display.set_mode((1440, 900))
        app.settings.update(autosave=False, sound=False)
        design = build_design("design_1", "Escort", "frigate", ["laser", "shield"])
        app.game = build_game(
            Scenario(
                accuracy=False,
                player=FleetSetup(ships={"frigate": 1}),
                rival=FleetSetup(race="kharuun", ships={"design_1": 1}),
                designs=[design],
            )
        )
        self.ship, self.target = app.game.combat.ships
        self.ship.x, self.ship.y = 7, 6
        self.target.x, self.target.y = 11, 6
        app.reset_combat_view()
        app.go("combat")
        app.mouse = (-1, -1)
        app.time = 0
        app.render()

    def control(self, key):
        return next(b for b in self.app.buttons if b.key == key)

    def click(self, key):
        app = self.app
        button = self.control(key)
        self.assertTrue(button.enabled)
        p = app.window_pos(button.rect.center)
        for event in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            app.handle_event(pg.event.Event(event, pos=p, button=1))
        app.render()

    def test_graphics_option_from_pause_persists_without_altering_other_motion(self):
        app = self.app
        app.pause()
        app.render()
        self.click("settings")
        self.click("settings_category_graphics")
        self.assertTrue(app.settings["cinematic_combat"])
        self.click("cinematic_combat")
        self.assertFalse(app.storage.load_settings()["cinematic_combat"])
        self.assertTrue(app.settings["animated_background"])
        self.click("cinematic_combat")
        self.assertTrue(app.storage.load_settings()["cinematic_combat"])

    def test_real_button_targets_square_cells_and_inspector_in_wide_and_tall_windows(self):
        app = self.app
        before = app.game.to_dict()
        for size, scale in [
            ((1920, 1080), 100),
            ((2560, 1080), 100),
            ((1280, 800), 175),
            ((900, 1200), 100),
            ((720, 1280), 175),
        ]:
            with self.subTest(size=size, scale=scale):
                app.window = pg.display.set_mode(size)
                app.settings["ui_scale"] = scale
                app.render()
                canvas = app.canvas
                board = canvas.rect(combat_camera.BOARD)
                self.assertAlmostEqual(board.w / 24, board.h / 13, delta=0.2)
                self.assertEqual(canvas.pixel_size, size)
                if size == (1920, 1080):
                    field = combat_layout.regions(*canvas.layout.size).field
                    self.assertGreater(field.w * field.h * canvas.scale**2 / (size[0] * size[1]), 0.65)
                for key in (
                    "combat_end_turn",
                    "combat_fire",
                    "combat_pause",
                    "combat_hold",
                    "combat_zoom_reset",
                    "combat_log",
                ):
                    b = self.control(key)
                    self.assertTrue(app.window.get_rect().contains(canvas.rect(b.rect)), key)
                    self.assertFalse(canvas.rect(b.rect).colliderect(board), key)
                self.click("combat_info_target")
                self.assertEqual(app.dialog["combat_ship_info"], self.target.id)
                app.cancel_dialog()
                app.render()
        self.assertEqual(app.game.to_dict(), before)

    def test_campaign_right_click_freezes_action_and_resumes_at_same_time(self):
        app = self.app
        self.click("combat_fire")
        effect = app.combat_animation
        self.assertEqual(effect.kind, "fire")
        app.time = 0.12
        app.update_combat()
        pos = app.window_pos(combat_camera.view(app).project(self.target.position))
        app.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=3, pos=pos))
        app.render()
        self.assertEqual(app.dialog["combat_ship_info"], self.target.id)
        app.time = 25
        app.update_combat()
        self.click("dialog_inspect_ordnance")
        self.assertEqual(app.dialog["inspection_tab"], "ordnance")
        self.click("dialog_close")
        app.update_combat()
        self.assertAlmostEqual(effect.elapsed, 0.12)
        app.time += 0.1
        app.update_combat()
        self.assertAlmostEqual(effect.elapsed, 0.22)

    def test_resolved_hit_has_one_impact_and_never_reapplies_damage(self):
        app = self.app
        before = self.target.hull, self.target.shields
        self.click("combat_fire")
        effect = app.combat_animation
        self.assertGreater(effect.absorbed, 0)
        self.assertEqual(combat_art.condition(self.target, effect), before)
        state = app.game.to_dict()
        with patch.object(combat_flashes, "_ripple", wraps=combat_flashes._ripple) as ripple:
            app.render()
            ripple.assert_not_called()
            app.time = 0.27
            app.update_combat()
            app.render()
            ripple.assert_called_once()
            self.assertEqual(
                combat_art.condition(self.target, effect), (self.target.hull, self.target.shields)
            )
            app.settings["cinematic_combat"] = False
            with patch.object(combat_art, "tail") as engines:
                app.render()
                engines.assert_not_called()
            ripple.assert_called_once()
        self.assertEqual(app.game.to_dict(), state)

    def test_no_ripple_on_miss_or_unshielded_target(self):
        app = self.app
        with patch.object(combat_flashes, "_ripple", wraps=combat_flashes._ripple) as ripple:
            for missed in (True, False):
                app.combat_animation = CombatAnimation(
                    "fire",
                    1,
                    (self.ship.position, self.target.position),
                    self.target.id,
                    "laser",
                    damage=0 if missed else 4,
                    elapsed=0.28,
                    missed=missed,
                )
                app.render()
            ripple.assert_not_called()

    def test_ordnance_restores_only_pending_shields_and_hull_until_arrival(self):
        target = self.target
        before = target.hull, target.shields
        target.shields -= 5
        target.hull -= 3
        effect = CombatAnimation(
            "ordnance",
            0,
            (),
            flights=(
                {"impact": True, "target_id": target.id, "absorbed": 5, "damage": 3},
                {"impact": False, "target_id": target.id, "absorbed": 3, "damage": 1},
            ),
        )
        self.assertEqual(combat_art.condition(target, effect), before)
        effect.elapsed = 0.4
        self.assertEqual(combat_art.condition(target, effect), (target.hull, target.shields))

    def test_horizon_uses_local_world_and_motion_settings(self):
        app = self.app
        star = app.game.systems[app.game.combat.system_id]
        star.name = "Sol"
        star.worlds[0].name = "Earth"
        self.assertEqual(combat_sky.scenery(app.game), ("earth", False))
        star.name = "Another system"
        for world in star.worlds:
            world.biome = "Ice"
        self.assertEqual(combat_sky.scenery(app.game), ("ice", False))
        for setting in ("cinematic_combat", "animated_background"):
            app.settings[setting] = False
            with patch.object(combat_sky, "horizon", wraps=combat_sky.horizon) as world:
                for t in (2, 9):
                    app.time = t
                    app.render()
                self.assertEqual([call.args[-1] for call in world.call_args_list], [0, 0])
            app.settings[setting] = True

    def test_log_keeps_turn_and_selection(self):
        app = self.app
        before = app.game.to_dict(), app.combat_ship_id, app.combat_target_id
        self.click("combat_log")
        self.assertEqual(app.dialog["title"], "Combat log")
        self.click("dialog_cancel")
        self.assertEqual((app.game.to_dict(), app.combat_ship_id, app.combat_target_id), before)
