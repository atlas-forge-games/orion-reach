"""Illustrated fleets keep stable docks and follow their true flight geometry."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import pygame as pg
from orion import navigation
from orion.galaxy_fleet_icons import OUTLINE, accented_master, flight_heading, icon_master, icon_sprite
from orion.galaxy_fleet_view import draw_map_fleets, fleet_markers, star_label_rects
from orion.model import Ship
from scenarios import fixed_start_game as new_game


class FleetIconTests(unittest.TestCase):
    def setUp(self):
        from orion.app import App
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(pg.quit)
        self.app = App(Path(self.directory.name), capture=True)
        self.addCleanup(self.app.audio.close)
        self.app.game = new_game(seed=804, with_ai=False, with_guardians=False, fog_of_war=False)
        self.game = self.app.game
        self.game.systems[0].x = self.game.systems[0].y = .5
        self.game.ships = [Ship(10, "frigate", 0), Ship(11, "frigate", 0)]
        self.game.next_ship_id = 12
        self.app.go("galaxy")
        self.app.present()

    def markers(self):
        return {ships[0].id: (rect, anchor) for ships, rect, anchor in fleet_markers(self.app, self.app.map_rect)}

    def test_art_is_transparent_detailed_and_bounded(self):
        for habitat in (False, True):
            self.assertIsNotNone(icon_master(habitat))
            for heading in range(0, 360, 45):
                sprite = icon_sprite((44, 164, 255), habitat, heading)
                self.assertEqual(sprite.get_size(), (28, 28))
                self.assertEqual(sprite.get_at((0, 0)).a, 0)
                self.assertTrue(pg.Rect(0, 0, 28, 28).contains(sprite.get_bounding_rect()))
                pixels = {tuple(sprite.get_at((x, y))) for x in range(28) for y in range(28)
                          if sprite.get_at((x, y)).a > 100}
                self.assertGreater(len(pixels), 20)

    def test_missing_art_keeps_both_fleet_types_visible(self):
        for cached in (icon_master, accented_master, icon_sprite):
            cached.cache_clear()
            self.addCleanup(cached.cache_clear)
        with patch("orion.galaxy_fleet_icons.ASSETS", Path(self.directory.name)):
            ordinary, habitat = [icon_sprite((250, 168, 111), is_habitat, 90) for is_habitat in (False, True)]
            self.assertGreater(pg.mask.from_surface(ordinary).count(), 40)
            self.assertGreater(pg.mask.from_surface(habitat).count(), 40)
            self.assertNotEqual(pg.image.tobytes(ordinary, "RGBA"), pg.image.tobytes(habitat, "RGBA"))

    def test_silver_spine_faction_wings_and_outline_survive_at_map_size(self):
        for habitat in (False, True):
            blue = icon_sprite((44, 164, 255), habitat)
            orange = icon_sprite((250, 168, 111), habitat)
            bounds = blue.get_bounding_rect(min_alpha=128)
            self.assertGreaterEqual(bounds.width, 20 if habitat else 16)
            self.assertGreaterEqual(bounds.height, 21)
            east = icon_sprite((44, 164, 255), habitat, 90).get_bounding_rect(min_alpha=128)
            self.assertLessEqual(abs(east.width - bounds.height), 1)
            self.assertLessEqual(abs(east.height - bounds.width), 1)
            spine = outline = 0
            wings = [0, 0]
            for x in range(bounds.left, bounds.right):
                for y in range(bounds.top, bounds.bottom):
                    cool = blue.get_at((x, y))
                    warm = orange.get_at((x, y))
                    if min(cool.a, warm.a) < 180:
                        continue
                    if cool == warm and min(cool[:3]) >= 160 and max(cool[:3]) - min(cool[:3]) < 30:
                        spine += 1
                    if cool == warm and cool[:3] == OUTLINE:
                        outline += 1
                    if cool.b - cool.r > 80 and warm.r - warm.b > 45:
                        wings[int(x >= blue.get_width()//2)] += 1
            self.assertGreaterEqual(spine, 12)
            self.assertGreaterEqual(outline, 10)
            self.assertGreaterEqual(min(wings), 4)

    def test_group_marker_ignores_lead_hull_and_recognizes_an_escorted_mothership(self):
        game = self.app.game = new_game(seed=804, race_id="wanderers", with_ai=False,
                                        with_guardians=False, fog_of_war=False)
        scout = next(s for s in game.ships if s.kind == "scout")
        home = next(s for s in game.ships if s.habitat is not None)
        self.assertLess(scout.id, home.id)
        origin = game.systems[scout.system_id]
        self.app.map_camera.center_on(origin.x, origin.y, self.app.map_rect)

        def render_group(lead, escort):
            game.ships = [lead, escort]
            self.app.canvas.fill((9, 12, 16))
            draw_map_fleets(self.app, self.app.map_rect)
            [(_, rect, _)] = fleet_markers(self.app, self.app.map_rect)
            area = pg.Surface.subsurface(self.app.canvas, self.app.canvas.rect(rect))
            return pg.image.tobytes(area, "RGBA")

        frigate = Ship(scout.id, "frigate", origin.id)
        escort = Ship(home.id, "frigate", origin.id)
        for style in ("clean", "classic"):
            with self.subTest(style=style):
                self.app.settings["galaxy_style"] = style
                ordinary = render_group(scout, escort)
                self.assertEqual(render_group(frigate, escort), ordinary)
                self.assertNotEqual(render_group(scout, home), ordinary)

    def test_dock_offset_survives_labels_zoom_and_pan(self):
        home = self.game.systems[0]
        for zoom, offset in ((1, 22), (2.25, 33), (4, 44)):
            self.app.map_camera.zoom = zoom
            self.app.map_camera.center_on(home.x, home.y, self.app.map_rect)
            self.app.map_camera.pan(13, -7, self.app.map_rect)
            before, anchor = self.markers()[10]
            self.assertEqual(before.center, (round(anchor[0]+offset), round(anchor[1]+offset)))
            self.assertEqual(before.size, (28, 28))
            home.name = "The Long Named Docking System"
            labels = star_label_rects(self.app, self.app.map_rect)
            self.assertEqual(self.markers()[10][0], before)
            self.assertEqual(before.collidelist(list(labels.values())), -1)
            self.assertEqual(flight_heading(self.app, self.game.ships[0]), 0)

    def test_existing_slots_stay_put_when_other_fleets_arrive_split_or_depart(self):
        original = self.markers()[10][0]
        self.game.ships.append(Ship(1, "scout", 0, owner="rival"))
        added = self.markers()
        self.assertEqual(added[10][0], original)
        self.assertFalse(added[1][0].colliderect(original))
        self.game.ships.pop()
        self.assertEqual(self.markers()[10][0], original)
        second = self.game.ships[1]
        second.destination, second.departure_pending = 1, True
        second.travel_total = second.turns_remaining = 4
        split = self.markers()
        self.assertEqual(split[10][0], original)
        # Departure markers stay near the star even if generous hit boxes touch;
        # the input handler selects the nearest icon instead of advancing a ship.
        self.assertNotEqual(split[11][0].center, original.center)
        self.game.cancel_departures([second.id])
        self.assertEqual(self.markers()[10][0], original)
        self.game.ships.pop(0)
        self.assertEqual(self.markers()[11][0], original)

    def test_flight_headings_use_screen_geometry_in_all_eight_directions(self):
        ship = self.game.ships[0]
        self.game.ships = [ship]
        ship.destination, ship.departure_pending = 1, False
        ship.travel_total, ship.turns_remaining = 4, 2
        home, destination = self.game.systems[:2]
        scale = self.app.map_camera.fit_scale(self.app.map_rect)
        for dx, dy, expected in ((0, -80, 0), (80, -80, 45), (80, 0, 90), (80, 80, 135),
                                 (0, 80, 180), (-80, 80, 225), (-80, 0, 270), (-80, -80, 315)):
            destination.x = home.x+dx/(882*scale)
            destination.y = home.y+dy/(509*scale)
            for zoom in (1, 2):
                self.app.map_camera.zoom = zoom
                self.app.map_camera.center_on(home.x, home.y, self.app.map_rect)
                self.assertAlmostEqual(flight_heading(self.app, ship), expected)
                before = self.game.to_dict()
                rect, anchor = self.markers()[ship.id]
                expected_position = self.app.map_pos(*navigation.position(self.game, ship))
                self.assertEqual(rect.center, tuple(round(v) for v in expected_position))
                with patch("orion.galaxy_fleet_view.draw_map_ship") as draw:
                    draw_map_fleets(self.app, self.app.map_rect)
                self.assertAlmostEqual(draw.call_args.args[4], expected)
                self.assertEqual(self.game.to_dict(), before)

    def test_arrival_returns_icon_to_the_destination_dock(self):
        ship = self.game.ships[0]
        self.game.ships = [ship]
        destination = self.game.systems[1]
        destination.x, destination.y = .6, .5
        ship.destination, ship.departure_pending = 1, False
        ship.travel_total, ship.turns_remaining = 4, 2
        moving = self.markers()[10][0]
        ship.system_id, ship.destination, ship.turns_remaining = 1, None, 0
        docked, anchor = self.markers()[10]
        self.assertNotEqual(docked, moving)
        self.assertEqual(docked.center, (round(anchor[0]+22), round(anchor[1]+22)))
        self.assertEqual(flight_heading(self.app, ship), 0)

    def test_viewport_clips_the_hit_target_without_sliding_the_dock(self):
        self.app.map_camera.zoom = 4
        home = self.game.systems[0]
        self.app.map_camera.center_on(home.x, home.y, self.app.map_rect)
        self.app.map_camera.pan(self.app.map_rect.right-49-self.app.star_pos(home)[0], 0, self.app.map_rect)
        self.app.render()
        rect, anchor = self.markers()[10]
        self.assertEqual(rect.center, (round(anchor[0]+44), round(anchor[1]+44)))
        self.assertGreater(rect.right, self.app.map_rect.right)
        button = next(b for b in self.app.buttons if b.key == "map_fleet_10")
        self.assertEqual(button.rect, rect.clip(self.app.map_rect))
        button.action()
        self.assertTrue(self.app.fleet_popup)


if __name__ == "__main__":
    unittest.main()
