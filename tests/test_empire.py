"""Empire totals and real UI navigation with multi-colony test fixtures."""

import os
from pathlib import Path
import tempfile
import unittest

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import pygame as pg

from orion.empire import EmpireSummary, colony_rows, summarize_empire
from orion.model import ConstructionProject
from scenarios import fixed_start_game as new_game
from functools import partial

# Keep the original single-empire regression fixtures isolated from AI turns.
new_game = partial(new_game, with_ai=False, fog_of_war=False)


def varied_empire():
    """Synthetic settlements with varied economies for report checks."""
    game = new_game(seed=2408)
    mercury, _, earth, mars = game.systems[0].worlds
    earth.buildings = ["factory", "trade_center"]
    earth.construction_queue = [ConstructionProject("research_lab", 12)]
    mercury.colonized, mercury.population = True, 1
    mercury.owner = "player"
    mercury.buildings = ["research_lab"]*4
    mars.colonized, mars.population, mars.richness = True, 3, "Rich"
    mars.owner = "player"
    mars.buildings = ["mine"]
    remote = next(p for s in game.systems[1:] for p in s.worlds)
    remote.name, remote.size, remote.richness = "Altair Haven", "Large", "Average"
    remote.colonized, remote.population = True, 5
    remote.owner = "player"
    remote.buildings = ["factory", "factory", "mine"]
    return game


class EmpireReportTests(unittest.TestCase):
    def test_totals_cover_all_colonies_and_reserved_slots(self):
        from scenarios import use_research_layout
        use_research_layout(self)
        game = varied_empire()
        self.assertEqual(summarize_empire(game), EmpireSummary(
            colonies=4, population=17, industry=27, income=-4, gross_income=17, maintenance=21, research=11,
            used_slots=11, capacity=28, projects=1, idle=3,
            food_produced=12, food_consumed=17, food_shortages=3,
            resources=13, energy_generated=48, energy_demand=30, energy_shortages=1))
        # Local strain is applied before the report adds the colonies together.
        self.assertEqual([game.planet_yields(p)[0] for _, p in game.settlements()], [1, 15, 2, 9])
        self.assertEqual([game.planet_resources(p) for _, p in game.settlements()], [1, 1, 9, 2])
        self.assertEqual(game.empire_rates, (-4, 11))
        colony_rows(game, "full", "population", True)
        self.assertEqual(summarize_empire(game).colonies, 4)

    def test_filters_and_numerical_sorts_include_only_settlements(self):
        game = varied_empire()
        names = lambda **kwargs: [p.name for _, p in colony_rows(game, **kwargs)]
        self.assertEqual(names(), ["Altair Haven", "Earth", "Mars", "Mercury"])
        self.assertEqual(names(filter_by="building"), ["Earth"])
        self.assertEqual(names(filter_by="idle"), ["Altair Haven", "Mars", "Mercury"])
        self.assertEqual(names(filter_by="full"), ["Mercury"])
        self.assertEqual(names(sort_by="population", descending=True), ["Earth", "Altair Haven", "Mars", "Mercury"])
        self.assertEqual(names(sort_by="industry", descending=True), ["Earth", "Altair Haven", "Mars", "Mercury"])
        self.assertEqual(names(sort_by="income", descending=True), ["Earth", "Mars", "Altair Haven", "Mercury"])
        self.assertEqual(names(sort_by="research", descending=True), ["Mercury", "Altair Haven", "Earth", "Mars"])
        self.assertEqual(names(sort_by="slots", descending=True), ["Mercury", "Altair Haven", "Earth", "Mars"])

    def test_reports_do_not_modify_saves_and_refresh_after_completion(self):
        game = varied_empire()
        before = game.to_dict()
        for sort in ("name", "population", "food", "industry", "income", "research", "slots"):
            for filter_by in ("all", "building", "idle", "full"):
                colony_rows(game, filter_by, sort, True)
                summarize_empire(game)
        self.assertEqual(game.to_dict(), before)
        game.advance_turn()
        self.assertEqual(summarize_empire(game).research, 11)
        game.advance_turn()
        self.assertEqual(summarize_empire(game).research, 14)
        self.assertEqual(summarize_empire(game).projects, 0)
        self.assertEqual(summarize_empire(game).idle, 4)
        self.assertEqual(set(game.to_dict()), set(before))


class EmpireInterfaceTests(unittest.TestCase):
    def setUp(self):
        from orion.app import App
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(pg.quit)
        self.app = App(Path(self.tmp.name), capture=True)
        self.app.game = new_game(seed=2408)
        self.app.go("galaxy")
        self.app.render()
        self.app.present()

    def click(self, key):
        self.app.render()
        button = next(b for b in self.app.buttons if b.key == key)
        self.app.present()
        pos = self.app.window_pos(button.rect.center)
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.app.handle_event(pg.event.Event(kind, button=1, pos=pos))
            self.app.render()

    def key(self, key):
        self.app.handle_event(pg.event.Event(pg.KEYDOWN, key=key, mod=0))
        self.app.render()

    def row_keys(self):
        return [b.key for b in self.app.buttons if b.key.startswith("empire_colony_")]

    def test_empire_button_and_shortcut_return_to_each_origin(self):
        self.app.game.selected_planet = 2
        for origin in ("galaxy", "system", "planet", "colony"):
            with self.subTest(origin=origin):
                self.app.go(origin)
                self.app.render()
                before = self.app.game.to_dict()
                if origin == "planet":
                    self.key(pg.K_i)
                else:
                    self.click("open_empire")
                self.assertEqual(self.app.screen, "empire")
                self.key(pg.K_i)
                self.assertEqual(self.app.screen, origin)
                self.key(pg.K_i)
                self.key(pg.K_ESCAPE)
                self.assertEqual(self.app.screen, origin)
                self.assertEqual(self.app.game.to_dict(), before)
        self.key(pg.K_i)
        self.key(pg.K_RETURN)
        self.assertEqual(self.app.screen, "planet")
        self.assertEqual(self.app.game.selected_planet, 2)
        self.key(pg.K_i)
        self.assertEqual(self.app.screen, "empire")

    def test_sorted_scrolling_opens_correct_ids_with_letterboxing(self):
        colonies = [(s, p) for s in self.app.game.systems for p in s.worlds][:30]
        for index, (_, planet) in enumerate(colonies):
            planet.colonized = True
            planet.owner = "player"
            planet.population = index+1
            planet.name = f"Colony {index:02}"
        self.app.window = pg.display.set_mode((980, 900), pg.RESIZABLE)
        self.app.present()
        self.click("open_empire")
        self.assertGreater(len(self.row_keys()), 1)
        self.click("empire_sort_population")
        view = self.app.empire_scroll
        expected = [f"empire_colony_{s.id}_{p.id}" for s, p in reversed(colonies)]
        self.assertEqual(list(view.keys), expected)
        self.assertEqual(self.row_keys()[0], expected[0])
        fixed = {b.key: b.rect.copy() for b in self.app.buttons if not b.key.startswith("empire_colony_")}
        before = self.app.game.to_dict()
        self.key(pg.K_PAGEDOWN)
        previous = view.offset
        self.app.handle_event(pg.event.Event(pg.MOUSEWHEEL, y=-1, x=0))
        self.app.render()
        self.assertGreater(view.offset, previous)
        self.key(pg.K_END)
        self.assertEqual(view.offset, view.maximum)
        self.assertEqual(self.row_keys()[-1], expected[-1])
        self.assertEqual(self.app.focus, expected[-1])
        for button in self.app.buttons:
            if button.key in fixed:
                self.assertEqual(button.rect, fixed[button.key])
            else:
                self.assertTrue(view.rect.contains(button.rect))
        self.assertEqual(self.app.game.to_dict(), before)
        self.click(expected[-1])
        self.assertEqual(self.app.screen, "planet")
        self.assertEqual((self.app.game.selected_system, self.app.game.selected_planet),
                         (colonies[0][0].id, colonies[0][1].id))
        self.key(pg.K_i)
        self.assertEqual(view.offset, view.maximum)
        self.assertEqual(self.app.focus, expected[-1])
        self.key(pg.K_HOME)
        self.assertEqual(view.offset, 0)
        self.key(pg.K_RIGHT)
        self.assertGreater(view.offset, 0)
        self.click("empire_sort_population")
        self.assertEqual(view.offset, 0)
        self.assertEqual(self.row_keys()[0], expected[-1])
        self.key(pg.K_END)
        self.click("empire_filter_building")
        self.assertEqual((view.offset, view.maximum), (0, 0))
        self.assertEqual(self.row_keys(), [])

    def test_modal_blocks_colony_scroll_and_cancel_keeps_position(self):
        for system in self.app.game.systems[:8]:
            for planet in system.worlds:
                planet.owner, planet.colonized, planet.population = "player", True, 1
        self.click("open_empire")
        self.key(pg.K_END)
        previous = self.app.empire_scroll.offset
        self.assertGreater(previous, 0)
        self.app.quit_request()
        self.app.render()
        self.app.handle_event(pg.event.Event(pg.MOUSEWHEEL, x=0, y=1))
        self.key(pg.K_HOME)
        self.assertEqual(self.app.empire_scroll.offset, previous)
        self.app.cancel_dialog()
        self.app.render()
        self.assertEqual(self.app.empire_scroll.offset, previous)

    def test_turn_completion_refreshes_filters_and_autosaves(self):
        earth = self.app.game.systems[0].worlds[2]
        self.app.game.queue_building(0, 2, "factory")
        for _ in range(3):
            self.app.game.advance_turn()
        self.click("open_empire")
        self.click("empire_filter_building")
        self.assertEqual(self.row_keys(), ["empire_colony_0_2"])
        self.click("end_turn")
        self.click("research_back")
        self.assertEqual(earth.buildings, ["factory"])
        self.assertEqual(self.app.screen, "planet")
        self.click("galaxy_map")
        self.click("open_empire")
        self.assertEqual(self.row_keys(), [])
        self.assertTrue(any(b.key == "empire_clear_filter" for b in self.app.buttons))
        self.click("empire_clear_filter")
        self.assertEqual(self.row_keys(), ["empire_colony_0_2"])
        self.click("empire_filter_idle")
        self.assertEqual(len(self.row_keys()), 0)
        self.assertTrue(earth.trade_goods)
        self.click("empire_filter_full")
        self.assertEqual(self.row_keys(), [])
        restored, _ = self.app.storage.load(self.app.storage.saves_dir/"autosave.json")
        self.assertEqual(restored, self.app.game)

    def test_pause_settings_continue_and_save_load_keep_campaign(self):
        self.app.game.queue_building(0, 2, "mine")
        self.click("open_empire")
        self.click("empire_filter_building")
        self.key(pg.K_e)
        self.click("research_back")
        expected = self.app.game.to_dict()
        self.key(pg.K_p)
        self.click("settings")
        self.click("settings_done")
        self.click("resume")
        self.assertEqual(self.app.screen, "empire")
        self.assertEqual(self.app.empire_filter, "building")
        self.key(pg.K_p)
        self.click("main_menu")
        self.click("resume")
        self.assertEqual(self.app.screen, "empire")
        self.key(pg.K_F5)
        path = next(p for p in self.app.storage.saves_dir.glob("*.json") if p.name != "autosave.json")
        self.app.load_game(path)
        self.key(pg.K_i)
        self.assertEqual(self.app.game.to_dict(), expected)
        self.assertEqual(self.app.empire_filter, "all")
        self.assertEqual(self.row_keys(), ["empire_colony_0_2"])

    def test_empty_empire_and_colony_list_clamping(self):
        earth = self.app.game.systems[0].worlds[2]
        earth.colonized = False
        earth.owner = None
        earth.population = 0
        self.click("open_empire")
        self.assertEqual(summarize_empire(self.app.game), EmpireSummary(income=-4, maintenance=4))
        self.assertEqual(self.row_keys(), [])
        self.key(pg.K_PAGEDOWN)
        self.key(pg.K_LEFT)
        self.assertEqual(self.app.empire_scroll.offset, 0)
        self.assertEqual(self.app.empire_scroll.maximum, 0)
        earth.colonized, earth.population = True, 8
        earth.owner = "player"
        self.app.empire_scroll.offset = 50000
        self.app.render()
        self.assertEqual(self.app.empire_scroll.offset, 0)
        self.assertEqual(self.row_keys(), ["empire_colony_0_2"])


if __name__ == "__main__":
    unittest.main()
