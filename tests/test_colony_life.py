"""Population, the actual construction sites and live road traffic in the colony overview."""

import os
from math import dist
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame as pg

from orion import colony_housing as housing, colony_layout, colony_life_art, colony_roads, colony_traffic
from orion.app import App
from orion.colony_scene import scene_buildings
from orion.exploration import record_survey
from orion.model import new_game
from orion.population import clamp_workforce
from orion.storage import Storage


def new_campaign():
    return new_game(seed=2408, random_starts=False, with_tombs=False, with_guardians=False,
                    with_black_holes=False, with_encounters=False)


def districts(game, sid=0, pid=2):
    world = game.known_system(sid).worlds[pid]
    items = scene_buildings(game, sid, world)
    sites = colony_layout.layout([it.key for it in items], world.surface_layout)
    built = tuple((it.asset_id, tuple(sites[it.key])) for it in items if it.completed)
    orders = tuple((it.asset_id, tuple(sites[it.key])) for it in items if not it.completed)
    return housing.neighborhood(world.biome, f"{game.seed}:{sid}:{pid}", built, orders, world.population)


def developed_sites():
    game = new_campaign()
    world = game.planet_at(0, 2)
    for building in ("research_lab", "hydroponic_farm", "factory", "mine"):
        game.queue_building(0, 2, building)
    return tuple((name, tuple(world.surface_layout[name])) for name in
                 ("headquarters", "shipyard", "research_lab", "hydroponic_farm", "factory", "mine"))


class NeighborhoodTests(unittest.TestCase):
    def test_population_adds_houses_then_storeys_at_the_same_sites(self):
        built = developed_sites()
        previous = []
        for population, count, tall in ((0, 0, 0), (1, 1, 0), (4, 2, 0), (8, 4, 0),
                                       (10, 5, 0), (12, 6, 0), (16, 6, 2), (24, 6, 6)):
            district = housing.neighborhood("Terran", "2408:0:2", built, (), population)
            sites = [(h.x, h.bottom, h.width) for h in district.homes]
            self.assertEqual(len(sites), count)
            self.assertEqual(sites[:len(previous)], previous)
            self.assertEqual(sum(h.art == 3 for h in district.homes), tall)
            if population == 1:
                self.assertEqual(district.homes[0].art, 0)
            previous = sites
        frontier = (built[1],)
        first = housing.neighborhood("Desert", "frontier", frontier, (), 1)
        self.assertEqual(len(first.homes), 1)
        self.assertIn(colony_roads.gate(frontier[0]), first.paths[0])
        self.assertFalse(colony_traffic.services("Desert", frontier, (), (True,), ()))

    def test_player_site_takes_priority_and_cancelling_restores_the_houses(self):
        game = new_campaign()
        original = districts(game)
        first = original.homes[2]
        game.queue_building(0, 2, "research_lab", surface_site=(first.x, first.bottom))
        reserved = districts(game)
        self.assertNotEqual(reserved.homes[2], first)
        self.assertEqual(reserved.homes[:2], original.homes[:2])
        self.assertEqual(game.planet_at(0, 2).surface_layout["research_lab"][:2], [first.x, first.bottom])
        game.cancel_construction(0, 2, 0)
        self.assertEqual(districts(game), original)

    def test_colony_layout_survives_reload_and_stale_survey_uses_its_own_population(self):
        game = new_campaign()
        sid, pid = game.opponent.home_system, game.opponent.home_planet
        record_survey(game, sid, "player")
        observed = districts(game, sid, pid)
        self.assertFalse(game.system_visible(sid))
        with tempfile.TemporaryDirectory() as tmp:
            store = Storage(Path(tmp))
            restored, _ = store.load(store.save(game))
        housing.neighborhood.cache_clear()
        self.assertEqual(districts(restored), districts(game))
        self.assertEqual(districts(restored, sid, pid), observed)
        world = game.planet_at(sid, pid)
        world.population = 1
        clamp_workforce(world)
        self.assertEqual(districts(game, sid, pid), observed)
        record_survey(game, sid, "player")
        self.assertEqual(len(districts(game, sid, pid).homes), 1)


class TrafficTests(unittest.TestCase):
    def setUp(self):
        self.buildings = developed_sites()

    def services(self, buildings, inactive=()):
        district = housing.neighborhood("Terran", "roads", buildings, (), 10)
        stops = tuple((h.lot, point) for h, point in zip(district.homes, district.street_stops))
        gates = tuple(colony_roads.gate(b) for b in buildings)
        return colony_traffic.services("Terran", buildings, gates,
                                       tuple(i not in inactive for i in range(len(buildings))), stops)

    def test_jobs_follow_operating_facilities_and_their_upgraded_families(self):
        services = self.services(self.buildings)
        self.assertEqual([s.kind for s in services], ["minibus", "freight"])
        self.assertEqual(services[0].route.track[-1], colony_roads.gate(self.buildings[2]))
        self.assertEqual(services[1].route.track[0], colony_roads.gate(self.buildings[-1]))
        self.assertEqual(services[1].route.track[-1], colony_roads.gate(self.buildings[-2]))
        for remaining in (self.services(self.buildings[:-1]), self.services(self.buildings, inactive=(4,))):
            self.assertEqual([s.kind for s in remaining], ["minibus"])
        upgrades = {"factory": "robotic_factory", "mine": "deep_core_mine", "research_lab": "analysis_lab"}
        upgraded = tuple((upgrades.get(n, n), site) for n, site in self.buildings)
        self.assertEqual([s.kind for s in self.services(upgraded)], ["minibus", "freight"])

    def test_both_services_drive_dwell_return_and_repeat_without_a_jump(self):
        for service in self.services(self.buildings):
            with self.subTest(vehicle=service.kind):
                drive = service.driving_time
                leg = drive+service.layover+3
                first = service.departure
                arrival = first+drive
                self.assertEqual(service.pose(0), service.pose(first/2))
                self.assertNotEqual(service.pose(first+1), service.pose(first+3))
                self.assertEqual(service.pose(arrival+1), service.pose(arrival+service.layover-1))
                self.assertNotEqual(service.pose(first+leg+1), service.pose(first+leg+3))
                self.assertLess(dist(service.pose(first+2*leg-.001)[0], service.pose(first+2*leg+.001)[0]), .02)
                self.assertLess(dist(service.pose(0)[0], service.pose(first+2*leg)[0]), .01)
                for t in (first, arrival, first+leg-3, first+leg, first+leg+drive):
                    self.assertLess(dist(service.pose(t-.01)[0], service.pose(t+.01)[0]), 1.)

    def test_commissioning_and_switching_a_real_factory_changes_the_visible_traffic(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(Path(tmp), capture=True)
            self.addCleanup(pg.quit)
            self.addCleanup(app.audio.close)
            game = app.game = new_campaign()
            app.open_planet(2)
            world = game.planet_at(0, 2)
            normal_services = colony_traffic.services
            seen = []

            def observe(*args):
                result = normal_services(*args)
                seen.append([s.kind for s in result])
                return result

            with patch.object(colony_traffic, "services", side_effect=observe):
                for key in ("mine", "factory"):
                    game.queue_building(0, 2, key)
                    app.render()
                    self.assertNotIn("freight", seen[-1])
                    for _ in range(90):
                        game.advance_turn()
                        if key in world.buildings:
                            break
                    self.assertIn(key, world.buildings)
                app.render()
                self.assertIn("freight", seen[-1])
                for running in (False, True):
                    game.toggle_building(0, 2, world.buildings.index("factory"))
                    app.render()
                    self.assertEqual("freight" in seen[-1], running)

    def test_normal_colony_screen_animates_and_effects_off_parks_the_bus(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(Path(tmp), capture=True)
            self.addCleanup(pg.quit)
            self.addCleanup(app.audio.close)
            app.settings.update(autosave=False, animated_background=True)
            app.window = pg.display.set_mode((1440, 900))
            app.game = new_campaign()
            app.time = 57.
            app.open_planet(2)
            self.assertEqual(app.colony_traffic_start, app.time)
            before = app.game.to_dict()

            def surface_at(seconds):
                app.time = app.colony_traffic_start+seconds
                app.render()
                area = app.canvas.rect(app.surface_scene_rect)
                return pg.image.tobytes(pg.Surface.subsurface(app.canvas, area), "RGB")

            first = surface_at(0.)
            self.assertNotEqual(surface_at(5.), first)
            app.settings["animated_background"] = False
            self.assertEqual(surface_at(5.), surface_at(15.))
            self.assertEqual(surface_at(9.), first)
            self.assertEqual(app.game.to_dict(), before)
            self.assertFalse(any("housing" in b.key or "minibus" in b.key for b in app.buttons))
            app.present()
            scene = app.surface_scene_rect
            home = districts(app.game).homes[2]
            point = (scene.x+home.x*scene.w/colony_layout.WIDTH,
                     scene.y+(home.bottom-5)*scene.h/colony_layout.HEIGHT)
            self.assertFalse(any(b.rect.collidepoint(point) for b in app.buttons))
            for event in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
                app.handle_event(pg.event.Event(event, button=1, pos=app.window_pos(point)))
            self.assertEqual(app.screen, "production")
            app.open_planet(3)
            with patch.object(colony_life_art, "prepare", wraps=colony_life_art.prepare) as life:
                app.render()
                life.assert_not_called()
