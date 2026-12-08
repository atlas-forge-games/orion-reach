"""Streets grow with completed surface sites and remain part of the landscape."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from orion import colony_layout, colony_roads, exploration, road_art
from orion.app import App
from orion.colony_scene import scene_buildings
from orion.model import GameState, new_game
from orion.planet_surface_art import SURFACE_FILES
from orion.storage import Storage
from scenarios import finish_building_next_turn


def completed_sites(game, sid, world):
    items = scene_buildings(game, sid, world)
    sites = colony_layout.layout([item.key for item in items], world.surface_layout)
    return tuple((item.asset_id, tuple(sites[item.key])) for item in items if item.completed)


class StreetTests(unittest.TestCase):
    def setUp(self):
        self.game = new_game(seed=2408, random_starts=False, with_guardians=False, with_tombs=False,
                             with_black_holes=False, with_encounters=False)
        self.world = self.game.planet_at(0, 2)

    def roads(self, game=None):
        game = game or self.game
        world = game.planet_at(0, 2)
        return colony_roads.plan(world.biome, completed_sites(game, 0, world))

    def test_completion_adds_a_branch_and_reload_restores_the_exact_network(self):
        roads = self.roads()
        self.assertEqual(len(roads), 1)
        for building in ("research_lab", "hydroponic_farm", "factory", "mine"):
            self.game.queue_building(0, 2, building)
            self.assertEqual(self.roads(), roads)
            for _ in range(60):
                self.game.advance_turn()
                if building in self.world.buildings:
                    break
            self.assertIn(building, self.world.buildings)
            expanded = self.roads()
            self.assertEqual(expanded[:-1], roads)
            self.assertIn(expanded[-1][-1], {p for street in roads for p in street})
            added = completed_sites(self.game, 0, self.world)[-1]
            self.assertEqual(expanded[-1][0], colony_roads.gate(added))
            roads = expanded
        self.game.queue_building(0, 2, "factory")
        self.game.cancel_construction(0, 2, 0)
        self.assertEqual(self.roads(), roads)
        with tempfile.TemporaryDirectory() as folder:
            store = Storage(Path(folder))
            restored, _ = store.load(store.save(self.game))
        colony_roads.plan.cache_clear()
        self.assertEqual(self.roads(restored), roads)
        self.assertEqual(self.roads(GameState.from_dict(self.game.to_dict(), version=68)), roads)
        self.game.demolish_building(0, 2, 3)
        self.assertEqual(self.roads(), roads[:-1])

    def test_building_on_a_street_only_diverts_the_affected_section(self):
        original, = self.roads()
        self.game.queue_building(0, 2, "research_lab", surface_site=(730, 327))
        self.assertEqual(self.roads(), (original,))
        finish_building_next_turn(self.game)
        diverted, branch = self.roads()
        x, base, w, h = self.world.surface_layout["research_lab"]

        def through_foundation(road):
            return any(abs(px-x) < w*.36 and base-h*.23 < py <= base for px, py in road)

        self.assertTrue(through_foundation(original))
        self.assertFalse(through_foundation(diverted))
        self.assertEqual(diverted[:5], original[:5])
        self.assertEqual(diverted[-5:], original[-5:])
        self.assertIn(branch[-1], diverted)

    def test_colony_predating_saved_sites_keeps_its_original_building_positions(self):
        self.world.buildings.append("research_lab")
        legacy = self.game.to_dict()
        record = legacy["systems"][0]["worlds"][2]
        record.pop("surface_layout")
        restored = GameState.from_dict(legacy, version=57)
        world = restored.planet_at(0, 2)
        original_lab = list(colony_layout.preferred("research_lab"))
        self.assertEqual(world.surface_layout["research_lab"], original_lab)
        restored.queue_building(0, 2, "factory")
        self.assertEqual(world.surface_layout["research_lab"], original_lab)
        self.assertEqual(world.surface_layout["factory"], list(colony_layout.DISTRICT_SITES["factory"]))
        record["surface_layout"] = {"research_lab": list(colony_layout.at_point("research_lab", (120, 330)))}
        restored = GameState.from_dict(legacy, version=57)
        self.assertEqual(restored.planet_at(0, 2).surface_layout["research_lab"],
                         record["surface_layout"]["research_lab"])

    def test_branches_work_on_frontiers_and_each_terrestrial_landscape(self):
        names = ("shipyard", "factory", "research_lab", "mine")
        sites = colony_layout.layout(names, {})
        built = tuple((n, tuple(sites[n])) for n in names)
        self.assertEqual(colony_roads.plan("Terran", ()), ())
        self.assertEqual(colony_roads.plan("Terran", built[:1]), ())
        for biome in set(SURFACE_FILES)-{"Gas Giant"}:
            with self.subTest(biome=biome):
                connected = {colony_roads.gate(built[0])}
                streets = colony_roads.plan(biome, built)
                self.assertEqual(len(streets), len(built)-1)
                for building, street in zip(built[1:], streets):
                    self.assertEqual(street[0], colony_roads.gate(building))
                    self.assertIn(street[-1], connected)
                    self.assertTrue(all(0 <= x < colony_layout.WIDTH and
                                        colony_roads.TOP <= y < colony_layout.HEIGHT for x, y in street))
                    connected.update(street)

    def test_stored_survey_keeps_its_observed_roads(self):
        sid, pid = self.game.opponent.home_system, self.game.opponent.home_planet
        exploration.record_survey(self.game, sid, "player")
        self.assertFalse(self.game.system_visible(sid))

        def surveyed_sites():
            return completed_sites(self.game, sid, self.game.known_system(sid).worlds[pid])

        observed = surveyed_sites()
        self.assertIn("headquarters", dict(observed))
        actual = self.game.planet_at(sid, pid)
        actual.buildings.append("research_lab")
        self.assertEqual(surveyed_sites(), observed)
        exploration.record_survey(self.game, sid, "player")
        refreshed = surveyed_sites()
        self.assertEqual(refreshed[:-1], observed)
        self.assertEqual(refreshed[-1][0], "research_lab")

    def test_rendered_road_accepts_normal_ground_clicks_and_unsettled_world_has_none(self):
        with tempfile.TemporaryDirectory() as folder:
            app = App(Path(folder), capture=True)
            self.addCleanup(pg.quit)
            self.addCleanup(app.audio.close)
            app.settings.update(autosave=False, animated_background=False)
            app.game = self.game
            app.open_planet(2)
            app.window = pg.display.set_mode((1440, 900))
            journal = app.game.to_dict()
            with patch.object(road_art, "street_layer", wraps=road_art.street_layer) as layer:
                app.render()
                self.assertTrue(layer.called)
                app.present()
                scene = app.surface_scene_rect
                street, = self.roads()
                x, y = street[len(street)//2]
                point = (scene.x+x*scene.w/colony_layout.WIDTH, scene.y+y*scene.h/colony_layout.HEIGHT)
                self.assertFalse(any(b.rect.collidepoint(point) for b in app.buttons))
                self.assertEqual(app.game.to_dict(), journal)
                for event in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
                    app.handle_event(pg.event.Event(event, button=1, pos=app.window_pos(point)))
                self.assertEqual(app.screen, "production")
                app.open_planet(3)
                layer.reset_mock()
                app.render()
                layer.assert_not_called()
