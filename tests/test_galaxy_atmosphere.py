"""The Star Atlas is display-only, including during an actual scout flight."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame as pg

from orion import galaxy_background as sky, galaxy_light
from orion.app import App
from orion.display import Canvas
from orion.galaxy_camera import GalaxyCamera
from orion.galaxy_fleet_view import (compact_fleet_markers, draw_fleet_exhaust,
                                     marker_layout, star_label_rects)
from orion.galaxy_labels import ATLAS_NEUTRAL, ATLAS_SELECTED, label_bands
from orion.model import new_game
from orion.ui import INK


class AtmosphereTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(pg.quit)
        self.app = App(Path(directory.name), capture=True)
        self.addCleanup(self.app.audio.close)
        self.game = self.app.game = new_game(
            seed=17, galaxy_size="Expansive", race_id="terran", rival_count=8,
            fog_of_war=False, with_ai=False, with_guardians=False,
            with_encounters=False, with_tombs=False, with_black_holes=False)
        self.app.go("galaxy")
        self.app.render()

    def chart(self, time):
        app = self.app
        app.time = time
        app.render()
        pixels = app.canvas.rect(app.map_rect)
        return pg.image.tobytes(pg.Surface.subsurface(app.canvas, pixels), "RGB")

    def test_motion_switch_freezes_the_chart_without_changing_save_or_targets(self):
        game, app = self.game, self.app
        game.send_ships([1], 9)
        game.advance_turn()
        self.assertTrue(game.ships[0].in_transit)
        before = game.to_dict()
        path = app.storage.save(game)
        app.settings["animated_background"] = False
        still = self.chart(0)
        targets = [(b.key, tuple(b.rect)) for b in app.buttons]
        self.assertEqual(still, self.chart(7.5))
        app.settings["animated_background"] = True
        self.assertNotEqual(self.chart(0), self.chart(7.5))
        self.assertEqual(targets, [(b.key, tuple(b.rect)) for b in app.buttons])
        self.assertEqual(game.to_dict(), before)
        restored, _ = app.storage.load(path)
        self.assertEqual(restored.to_dict(), before)

    def test_exhaust_is_behind_a_visible_moving_group_only(self):
        app, game = self.app, self.game
        game.send_ships([1, 2], 9)
        with patch.object(galaxy_light, "add_light") as light:
            draw_fleet_exhaust(app, app.map_rect)
            light.assert_not_called()
        game.advance_turn()
        self.assertTrue(galaxy_light._sheet())
        canvas = app.canvas
        canvas.fill("black")
        draw_fleet_exhaust(app, app.map_rect)
        moving = next(r for group, r, _ in compact_fleet_markers(app, app.map_rect)
                      if group[0].id == 1)
        center = pg.Vector2(canvas.point(moving.center))
        dest = pg.Vector2(canvas.point(app.star_pos(game.systems[9])))
        step = (dest-center).normalize()*15*canvas.scale
        behind, ahead = (tuple(map(round, point)) for point in (center-step, center+step))
        self.assertGreater(pg.Surface.get_at(canvas, behind).b, 10)
        self.assertEqual(pg.Surface.get_at(canvas, ahead).b, 0)
        game.fog_of_war = True
        for ship in game.ships[:2]:
            ship.owner = "rival"
        with patch.object(galaxy_light, "add_light") as light:
            draw_fleet_exhaust(app, app.map_rect)
            light.assert_not_called()

    def test_label_hierarchy_keeps_selection_geometry_and_hides_unknown_names(self):
        app, game = self.app, self.game
        home, neutral = game.systems[0], game.systems[9]
        def color(star, selected=False):
            return label_bands(game, star, selected, style="clean")[1][0][2]
        self.assertEqual(color(home), INK)
        self.assertEqual(color(neutral), ATLAS_NEUTRAL)
        self.assertEqual(color(neutral, True), ATLAS_SELECTED)
        labels = star_label_rects(app, app.map_rect)
        app.select_star(neutral.id)
        self.assertEqual(labels, star_label_rects(app, app.map_rect))
        game.fog_of_war = True
        unknown = next(s for s in game.systems if not game.system_explored(s.id))
        self.assertNotIn(unknown.id, star_label_rects(app, app.map_rect))

    def test_name_can_move_clear_of_a_route_without_crossing_another_marker(self):
        line = ((100, 60), (220, 60))
        star = (53, 42, 36, 36)
        preferred = (95, 51, 56, 18)
        self.assertTrue(pg.Rect(preferred).clipline(line))
        (placed,) = marker_layout((0, 0, 240, 150), (star,), (preferred,),
                                  anchors=((71, 60),), routes=(line,))
        self.assertFalse(pg.Rect(placed).clipline(line))
        self.assertFalse(pg.Rect(placed).colliderect(star))

    def test_hover_preserves_compass_and_keyboard_focus_uses_the_same_target(self):
        app = self.app
        app.keyboard_mode = False
        app.mouse = (-1, -1)
        base = self.chart(0)
        app.mouse = app.star_pos(self.game.systems[0])
        self.assertEqual(self.chart(0), base)
        app.mouse = app.star_pos(self.game.systems[9])
        hover = self.chart(0)
        self.assertNotEqual(hover, base)
        app.mouse = (-1, -1)
        app.keyboard_mode, app.focus = True, "star_9"
        self.assertEqual(self.chart(0), hover)
        next(b for b in app.buttons if b.key == "star_9").action()
        self.assertEqual(self.game.selected_system, 9)

    def test_background_toggles_native_clip_drift_and_cache(self):
        canvas = Canvas((420, 270), 1.25)
        bounds = pg.Rect(13, 14, 392, 241)
        camera = GalaxyCamera(zoom=1.5)
        self.assertTrue(all(sky._texture(name) for name, _, _ in sky.ATLAS_LAYERS))
        def frame(time, enabled=True, atlas=True):
            canvas.fill("magenta")
            sky.draw_galaxy_background(canvas, bounds, enabled, camera, atlas=atlas, time=time)
            self.assertEqual(canvas.get_at((8, 8)), pg.Color("magenta"))
            return pg.image.tobytes(canvas, "RGB")
        start = frame(0)
        hits = sky._atlas_view.cache_info().hits
        self.assertEqual(start, frame(.01))
        self.assertGreater(sky._atlas_view.cache_info().hits, hits)
        self.assertNotEqual(start, frame(23))
        self.assertEqual(start, frame(96))
        self.assertEqual(frame(0, atlas=False), frame(23, atlas=False))
        self.assertEqual(frame(0, enabled=False), frame(23, enabled=False))
        camera.pan(90, -44, bounds)
        self.assertNotEqual(start, frame(0))
        camera.zoom = 4
        camera.pan(10000, 10000, bounds)
        self.assertNotEqual(frame(14), frame(14, enabled=False))

    def test_absent_optional_layer_falls_back_to_the_classic_sky(self):
        sky._atlas_view.cache_clear()
        sky._scaled_layers.cache_clear()
        self.addCleanup(sky._scaled_layers.cache_clear)
        self.addCleanup(sky._atlas_view.cache_clear)
        with patch.object(sky, "_texture", return_value=None):
            canvas = Canvas((400, 250))
            def view(atlas):
                sky.draw_galaxy_background(canvas, canvas.get_rect(), atlas=atlas)
                return pg.image.tobytes(canvas, "RGB")
            self.assertEqual(view(True), view(False))
            self.assertIsNotNone(sky.map_artwork((396, 246)))
