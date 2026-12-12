"""Regression checks for the live galaxy header, system panel and flight summaries."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame as pg

from orion.app import App
from orion.empire import summarize_empire
from orion.galaxy_chrome import STAR_TILES, WORLD_TILES
from orion.galaxy_layout import GalaxyLayout
from orion.model import BIOMES, Ship
from orion.system_views import STAR_COLORS
from orion.ui import text_image
from scenarios import fixed_start_game, use_nearby_system


class GalaxyInterfaceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(pg.quit)
        app = self.app = App(Path(folder.name), capture=True)
        self.addCleanup(app.audio.close)
        app.window = pg.display.set_mode((1920, 1080))
        app.game = fixed_start_game(seed=2408, with_ai=False, with_guardians=False, fog_of_war=False)
        app.go("galaxy")
        app.render()
        app.present()

    def labels(self):
        with patch("orion.ui.text_image", wraps=text_image) as drawn:
            self.app.render()
        return [str(call.args[0]) for call in drawn.call_args_list]

    def button(self, key):
        return next(b for b in self.app.buttons if b.key == key and b.enabled)

    def move(self, point):
        app = self.app
        app.handle_event(pg.event.Event(pg.MOUSEMOTION, pos=app.window_pos(point),
                                        rel=(0, 0), buttons=(False, False, False)))
        app.render()

    def click(self, key):
        app = self.app
        pos = app.window_pos(self.button(key).rect.center)
        for event in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            app.handle_event(pg.event.Event(event, pos=pos, button=1))
            app.render()

    def test_chart_size_layout_and_artwork_coverage(self):
        app = self.app
        self.assertEqual(app.canvas.rect(app.map_rect), pg.Rect(0, 80, 1524, 924))
        self.assertEqual(set(STAR_TILES), set(STAR_COLORS))
        self.assertEqual(set(WORLD_TILES), set(BIOMES))
        for width in (549, 640, 800, 970, 1120, 1150, 1290, 1440, 1600, 2080):
            for system in (False, True):
                layout = GalaxyLayout.fit((width, 900), system_view=system)
                self.assertEqual(len(layout.cards), 6)
                controls = [layout.identity, *layout.cards, layout.chart, layout.inspector, *layout.commands,
                            layout.clock, layout.end_turn]
                if system:
                    controls.append(layout.galaxy_link)
                for i, rect in enumerate(controls):
                    self.assertTrue(pg.Rect((0, 0), layout.size).contains(rect))
                    self.assertEqual(rect.collidelist(controls[i+1:]), -1, rect)
                    self.assertGreaterEqual(rect.h, 36)

    def test_credit_hover_is_live_and_clickable_without_selecting_a_star(self):
        app, game = self.app, self.app.game
        game.credits = -1_000
        before = game.to_dict()
        self.move(self.button("credit_report").rect.center)
        self.assertIsNone(app.resource_popup)
        app.time += .3
        labels = self.labels()
        report = summarize_empire(game)
        self.assertIn("CREDIT BUDGET", labels)
        self.assertIn(f"{report.gross_income:+,} CR", labels)
        self.assertIn(f"{-report.maintenance:,} CR", labels)
        self.assertIn("-100 CR", labels)
        self.assertIn(f"{report.income:+,} CR", labels)
        panel = self.button("details_credit_report").rect
        self.assertFalse(app.map_background_at(panel.center))
        self.move(panel.center)
        app.handle_event(pg.event.Event(pg.MOUSEWHEEL, x=0, y=1))
        self.assertEqual(app.map_camera.zoom, 1)
        self.click("details_credit_report")
        self.assertEqual(app.dialog["title"], "Credit budget")
        self.assertIn("Interest 100 CR", app.dialog["body"])
        self.assertIsNone(app.resource_popup)
        self.assertEqual(game.to_dict(), before)

    def test_population_and_habitability_are_separate_and_open_real_views(self):
        app = self.app
        labels = self.labels()
        self.assertIn("HABITABILITY", labels)
        self.assertIn("100%", labels)
        self.assertGreaterEqual(labels.count("8 B"), 2)
        self.assertEqual(self.button("population_report").rect, app.galaxy_layout.cards[-1])
        self.click("population_report")
        self.assertEqual(app.screen, "empire")
        self.assertEqual(app.empire_filter, "all")

    def test_incoming_scout_and_orbit_pager_use_real_fleet_and_arrival_time(self):
        app, game = self.app, self.app.game
        use_nearby_system(game, 1)
        game.send_ship(1, 1)
        scout = game.ship_at(1)
        scout.departure_pending = False
        scout.turns_remaining = 1
        game.ships.append(Ship(game.next_ship_id, "scout", 1))
        game.next_ship_id += 1
        app.select_star(1)
        before = game.to_dict()
        self.assertIn("IN ORBIT", self.labels())
        self.click("orbit_next")
        labels = self.labels()
        self.assertIn("INBOUND", labels)
        self.assertIn(scout.name, labels)
        self.assertIn("Arrives in 1 turn", labels)
        self.assertEqual(game.to_dict(), before)
        self.click("galaxy_fleet")
        self.assertTrue(app.fleet_popup)
        self.assertEqual(app.fleet_anchor_id, scout.id)
        self.assertFalse(app.map_order_ids)
        self.assertEqual(scout.destination, 1)

    def test_uncharted_destination_only_shows_the_players_inbound_ships(self):
        app = self.app
        game = app.game = fixed_start_game(seed=2408, fog_of_war=True)
        app.go("galaxy")
        sid = game.opponent.home_system
        hidden = Ship(game.next_ship_id, "frigate", 0, owner="rival", destination=sid,
                      turns_remaining=3, travel_total=4)
        game.ships.append(hidden)
        game.next_ship_id += 1
        app.select_star(sid)
        labels = self.labels()
        self.assertIn("UNCHARTED", labels)
        self.assertNotIn(hidden.name, labels)
        self.assertNotIn("Stored survey · Enemy activity unknown", labels)
        self.assertNotIn("galaxy_fleet", [b.key for b in app.buttons])
        own = game.ship_at(1)
        own.destination, own.turns_remaining, own.travel_total = sid, 2, 4
        labels = self.labels()
        self.assertIn("Arrives in 2 turns", labels)
        self.assertNotIn(hidden.name, labels)
        self.assertNotIn(game.systems[sid].name, labels)
        self.assertNotIn("orbit_next", [b.key for b in app.buttons])
        self.assertFalse(any(b.key.startswith("galaxy_world_") for b in app.buttons))


if __name__ == "__main__":
    unittest.main()
