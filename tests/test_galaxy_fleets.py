"""Fleet splitting, complete movement orders, and real galaxy-map input flows."""

import os
from pathlib import Path
import tempfile
import unittest

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import pygame as pg

from orion.fleets import fleet_containing, group_fleets
from orion.model import PLAYER, RIVAL, GameState, RuleError, Ship
from scenarios import fixed_start_game as new_game, use_nearby_system
from functools import partial

# Preserve these pre-exploration scenarios; fog-on rules have their own tests.
new_game = partial(new_game, fog_of_war=False)
from orion.research import TECHNOLOGIES
from orion.storage import Storage


def fixture(*, ai=False):
    game = new_game(seed=2408, with_ai=ai, with_guardians=False)
    use_nearby_system(game, 1)
    use_nearby_system(game, 11, excluding=(1,))
    game.ships = [Ship(1, "frigate", 0, hull=15), Ship(2, "frigate", 0),
                  Ship(3, "colony_ship", 0), Ship(4, "troop_transport", 0)]
    game.next_ship_id = 5
    return game


class FleetOrderTests(unittest.TestCase):
    def test_subset_departs_together_and_arrival_merges_with_destination_fleet(self):
        game = fixture()
        game.ships.append(Ship(5, "frigate", 1))
        game.next_ship_id = 6
        duration = game.send_ships([1, 3], 1)
        self.assertEqual([(s.id, s.destination) for s in game.ships], [(1, 1), (2, None), (3, 1), (4, None), (5, None)])
        self.assertEqual(game.ship_at(1).turns_remaining, duration)
        self.assertEqual(game.ship_at(3).travel_total, duration)
        self.assertEqual(game.ship_at(1).hull, 15)
        self.assertEqual([s.id for s in fleet_containing(game.ships, 1)], [1, 3])
        for _ in range(duration):
            game.advance_turn()
        self.assertEqual([s.id for s in fleet_containing(game.ships, 1)], [1, 3, 5])
        self.assertEqual([s.id for s in game.fleet_at(0)], [2, 4])

    def test_invalid_member_never_sends_part_of_the_selection(self):
        game = fixture(ai=True)
        game.ships += [Ship(5, "frigate", 0, owner=RIVAL), Ship(6, "frigate", 1)]
        game.next_ship_id = 7
        game.send_ship(4, 1)
        game.ship_at(4).departure_pending = False  # An already committed flight.
        for identifiers, destination in (([], 1), ([1, 99], 1), ([1, 5], 1), ([1, 4], 1),
                                         ([1, 6], 2), ([1, 1], 1), ([1, True], 1),
                                         ([1, "2"], 1), ([1, 2], 0), ([1, 2], -1),
                                         ([1, 2], True), ([1, 2], 900)):
            with self.subTest(ids=identifiers, destination=destination):
                before = game.to_dict()
                with self.assertRaises(RuleError):
                    game.send_ships(identifiers, destination)
                self.assertEqual(game.to_dict(), before)

    def test_rival_orders_and_combat_lock_apply_to_the_whole_group(self):
        game = fixture(ai=True)
        game.ships += [Ship(5, "frigate", 0, owner=RIVAL), Ship(6, "colony_ship", 0, owner=RIVAL)]
        game.next_ship_id = 7
        before = game.to_dict()
        with self.assertRaises(RuleError):
            game.send_ships([5, 6], 1)
        self.assertEqual(before, game.to_dict())
        game.start_combat(0)
        before = game.to_dict()
        with self.assertRaisesRegex(RuleError, "battle"):
            game.send_ships([1, 2], 1)
        self.assertEqual(before, game.to_dict())
        game = fixture(ai=True)
        game.ships = [Ship(1, "frigate", 0, owner=RIVAL), Ship(2, "colony_ship", 0, owner=RIVAL)]
        from scenarios import place_near
        place_near(game, game.opponent.home_system, anchor=1)
        game.send_ships([1, 2], 1, owner=RIVAL)
        self.assertTrue(all(s.destination == 1 for s in game.ships))

    def test_separate_voyages_do_not_merge_until_arrival(self):
        game = fixture()
        destination = max((s for s in game.systems[1:] if game.within_fuel_range(s.id)), key=lambda s: game.travel_turns(game.systems[0], s))
        game.send_ships([1, 2], destination.id)
        game.advance_turn()
        game.send_ships([3, 4], destination.id)
        self.assertEqual([[s.id for s in group] for group in group_fleets(game.ships)], [[1, 2], [3, 4]])
        self.assertEqual(fleet_containing(game.ships, 999), [])

    def test_group_orders_keep_speed_snapshot_damage_and_save_compatibility(self):
        game = fixture()
        speed_tech = next(t for t in TECHNOLOGIES.values() if t.tier == 1 and dict(t.effects).get("ship_speed"))
        game.research = speed_tech.cost
        game.choose_research(speed_tech.id)
        destination = max((s for s in game.systems[1:] if game.within_fuel_range(s.id)), key=lambda s: game.travel_turns(game.systems[0], s))
        duration = game.send_ships([1, 2, 3], destination.id)
        self.assertTrue(all(s.speed_bonus == dict(speed_tech.effects)["ship_speed"] for s in game.ships[:3]))
        game.advance_turn()
        with tempfile.TemporaryDirectory() as folder:
            store = Storage(folder)
            restored, _ = store.load(store.save(game))
        self.assertEqual(restored, game)
        self.assertEqual(restored.ship_at(1).hull, 15)
        self.assertEqual(restored.ship_at(1).turns_remaining, duration-1)
        self.assertEqual([s.id for s in fleet_containing(restored.ships, 2)], [1, 2, 3])
        self.assertEqual(GameState.from_dict(restored.to_dict()), restored)


class GalaxyFleetInterfaceTests(unittest.TestCase):
    def setUp(self):
        from orion.app import App
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(pg.quit)
        self.app = App(Path(self.tmp.name), capture=True)
        self.app.game = fixture()
        self.app.go("galaxy")
        self.app.window = pg.display.set_mode((980, 900), pg.RESIZABLE)
        self.app.render()
        self.app.present()

    def click(self, key, button=1):
        self.app.render()
        control = next(b for b in self.app.buttons if b.key == key)
        self.click_position(control.rect.center, button)

    def click_position(self, point, button=1):
        x, y = point
        pos = self.app.window_pos((x, y))
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.app.handle_event(pg.event.Event(kind, button=button, pos=pos))
            self.app.render()

    def key(self, key, mod=0):
        self.app.handle_event(pg.event.Event(pg.KEYDOWN, key=key, mod=mod))
        self.app.render()

    def test_portrait_grid_shows_hull_separately_from_selection(self):
        from orion.galaxy_fleet_view import HULL_BLUE, HULL_TRACK, SELECTED_BORDER
        app = self.app
        app.window = pg.display.set_mode((1440, 900))
        damaged = app.game.ship_at(1)
        damaged.hull = damaged.max_hull//2
        self.click("map_fleet_1")
        controls = {b.key: b.rect for b in app.buttons}
        row = [controls[f"fleet_select_{i}"] for i in (1, 2, 3, 4)]
        first = row[0]
        self.assertTrue(all(tile.top == first.top for tile in row))
        self.assertTrue(all(a.right < b.left for a, b in zip(row, row[1:])))
        self.assertFalse({"fleet_page_next", "fleet_page_previous", "fleet_select_all", "fleet_select_none"} & controls.keys())
        app.handle_event(pg.event.Event(pg.MOUSEMOTION, pos=app.window_pos(first.center), rel=(0, 0), buttons=(0, 0, 0)))
        app.render()
        app.time += 1
        app.render()
        self.assertIsNone(app.text_tooltip_rect)
        self.assertFalse(any(rect.collidepoint(first.center) for rect, _ in app.canvas.text_regions))
        border = (first.left+1, first.centery)
        left = (first.left+first.w//4, first.bottom-9)
        right = (first.right-first.w//4, first.bottom-9)
        self.assertEqual(app.canvas.get_at(border)[:3], SELECTED_BORDER)
        self.assertEqual(app.canvas.get_at(left)[:3], HULL_BLUE)
        self.assertEqual(app.canvas.get_at(right)[:3], HULL_TRACK)
        self.click("fleet_select_1")
        self.assertNotEqual(app.canvas.get_at(border)[:3], SELECTED_BORDER)
        self.assertEqual(app.canvas.get_at(left)[:3], HULL_BLUE)
        damaged.hull = 0
        app.render()
        self.assertEqual(app.canvas.get_at(left)[:3], HULL_TRACK)
        damaged.hull = damaged.max_hull
        app.render()
        self.assertEqual(app.canvas.get_at(right)[:3], HULL_BLUE)

    def test_four_columns_and_fixed_page_controls_across_window_sizes(self):
        app = self.app
        app.game.ships = [Ship(i, "scout", 0) for i in range(1, 15)]
        app.game.next_ship_id = 15
        app.open_map_fleet(1)
        for size, scale in (((1440, 900), 100), ((1280, 800), 175), ((720, 1000), 175)):
            with self.subTest(window=size, scale=scale):
                app.window = pg.display.set_mode(size)
                app.settings['ui_scale'] = scale
                app.change_manifest_page(-1)
                app.render()
                app.present()
                tiles = [b.rect for b in app.buttons if b.key.startswith("fleet_select_")]
                self.assertEqual(len(tiles), 12)
                self.assertEqual(len({r.x for r in tiles}), 4)
                self.assertEqual(len({r.y for r in tiles}), 3)
                self.assertTrue(all(app.fleet_popup_rect.contains(r) for r in tiles))
                self.assertTrue(app.galaxy_layout.inspector.contains(app.fleet_popup_rect))
                next_page = next(b.rect for b in app.buttons if b.key == "fleet_page_next")
                app.display_view.ensure_visible(next_page)
                app.present()
                self.click("fleet_page_next")
                self.assertEqual(app.manifest_page, 1)
                self.assertEqual([b.key for b in app.buttons if b.key.startswith("fleet_select_")],
                                 ["fleet_select_13", "fleet_select_14"])
                last = next(b for b in app.buttons if b.key == "fleet_page_next")
                self.assertFalse(last.enabled)
                self.assertEqual(last.rect, next_page)

    def test_route_preview_fits_below_a_full_page_without_issuing_orders(self):
        from orion.ui import text
        from unittest.mock import patch
        app, game = self.app, self.app.game
        game.ships = [Ship(i, "scout", 0) for i in range(1, 15)]
        game.next_ship_id = 15
        app.open_map_fleet(1)
        app.keyboard_mode = True
        game.selected_system = next(s.id for s in game.systems
                                    if not game.can_reach(s.id, ships=game.ships))
        before = game.to_dict()
        for size, scale in (((1440, 900), 100), ((1280, 800), 175), ((720, 1000), 175)):
            with self.subTest(window=size, scale=scale):
                app.window = pg.display.set_mode(size)
                app.settings["ui_scale"] = scale
                rows = []

                def record(*args, **kwargs):
                    box = text(*args, **kwargs)
                    if box.top >= app.fleet_popup_rect.bottom:
                        rows.append((args[1], box))
                    return box

                with patch("orion.galaxy_fleet_view.text", side_effect=record):
                    app.render()
                self.assertIn("Out of range", [label for label, _ in rows])
                self.assertTrue(all(app.galaxy_layout.inspector.contains(box) for _, box in rows))
                self.assertTrue(all(a.bottom <= b.top for (_, a), (_, b) in zip(rows, rows[1:])))
                self.assertEqual(game.to_dict(), before)

    def test_click_fleet_select_subset_and_send_with_one_destination_click(self):
        self.click("map_fleet_1")
        self.assertEqual(self.app.screen, "galaxy")
        self.assertTrue(self.app.fleet_popup)
        self.assertEqual(self.app.fleet_selected_ids, {1, 2, 3, 4})
        self.click("fleet_select_2")
        self.click("fleet_select_4")
        self.assertEqual(self.app.screen, "galaxy")
        self.assertEqual(self.app.map_order_ids, (1, 3))
        self.assertTrue(all(not s.in_transit for s in self.app.game.ships))
        self.click("star_1")
        self.assertEqual(self.app.screen, "galaxy")
        self.assertEqual(self.app.map_order_ids, (1, 3))
        self.assertEqual([s.id for s in self.app.game.ships if s.departure_pending], [1, 3])
        restored, _ = self.app.storage.load(self.app.storage.saves_dir/"autosave.json")
        self.assertEqual(restored, self.app.game)
        self.assertTrue(any(b.key == "map_fleet_2" for b in self.app.buttons))
        self.click("fleet_popup_close")
        self.click("star_1")
        self.assertEqual(self.app.screen, "galaxy")
        self.assertEqual(self.app.game.selected_system, 1)

    def test_right_click_reads_the_built_ship_without_changing_the_fleet_order(self):
        from orion.improvements import improve_design
        from orion.ship_fitting import build_design
        app = self.app
        app.window = pg.display.set_mode((1440, 900))
        built = improve_design(build_design("design_1", "Wayfarer", "frigate", ("laser", "shield")),
                               {"laser:power": 2})
        app.game.ships[0] = Ship(1, "frigate", 0, hull=13, design=built)
        app.game.designs = [build_design("design_1", "Revised blueprint", "frigate", ("torpedo",))]
        self.click("map_fleet_1")
        self.click("fleet_select_1")
        order = app.map_order_ids
        before = app.game.to_dict()
        self.click("fleet_select_1", button=3)
        report = app.dialog["ship_info"]
        self.assertEqual(report.ship.name, "Wayfarer 001")
        self.assertEqual(dict(report.stats)["Hull"], f"13 / {built.hull}")
        self.assertEqual(dict(report.stats)["Shields"], str(built.shields))
        self.assertEqual(dict(report.stats)["Volley damage"], str(built.damage))
        self.assertEqual(dict(report.stats)["Build cost"], f"{app.game.project_price('frigate', spec=built):,} RES")
        laser = built.specs[0]
        self.assertIn(f"{laser.damage} damage", dict(report.overview)["Armament"])
        self.assertIn("Weapon mount 1", dict(report.equipment)[f"1× {laser.name}"])
        self.assertIn("Power 2", dict(report.equipment)[f"1× {laser.name}"])
        self.assertNotIn("torpedo", dict(report.overview)["Installed equipment"].lower())
        self.click("ship_tab_equipment")
        self.assertEqual(app.dialog["info_tab"], "equipment")
        self.click("ship_info_next")
        self.assertEqual(app.dialog["info_page"], 1)
        self.click("ship_tab_overview")
        self.assertEqual(app.dialog["info_page"], 0)
        self.key(pg.K_ESCAPE)
        self.assertIsNone(app.dialog)
        self.assertTrue(app.fleet_popup)
        self.assertEqual(app.map_order_ids, order)
        self.assertNotIn(1, app.fleet_selected_ids)
        self.assertEqual(app.game.to_dict(), before)
        self.click("star_1")
        self.assertEqual(tuple(s.id for s in app.game.ships if s.departure_pending), order)

    def test_right_click_on_later_page_returns_to_same_portraits(self):
        app = self.app
        app.game.ships = [Ship(i, "scout", 0) for i in range(1, 13)] + [Ship(13, "colony_ship", 0)]
        app.game.next_ship_id = 14
        self.click("map_fleet_1")
        self.click("fleet_page_next")
        self.click("fleet_select_13", button=3)
        report = app.dialog["ship_info"]
        self.assertEqual(report.ship.id, 13)
        self.assertIn("settlers", dict(report.overview)["Colony mission"])
        self.assertFalse(report.equipment)
        self.click_position((30, 30), button=3)
        self.assertIsNone(app.dialog)
        self.assertEqual(app.manifest_page, 1)
        self.assertIn("fleet_select_13", [b.key for b in app.buttons])

    def test_right_click_on_a_mothership_home_icon_inspects_its_habitat(self):
        from orion import motherships
        app = self.app
        app.game = new_game(seed=2408, race_id="wanderers", with_ai=False, with_guardians=False)
        ship = motherships.homes(app.game)[0]
        app.open_map_fleet(ship.id)
        self.click(f"mothership_open_{ship.id}", button=3)
        report = app.dialog["ship_info"]
        self.assertEqual(report.ship, ship)
        self.assertIn(f"{ship.habitat.population} / {motherships.CAPACITY}", dict(report.overview)["Mobile colony"])
        self.assertEqual(dict(report.stats)["Shields"], str(motherships.BASIC_SHIELDS))
        self.assertEqual(app.screen, "galaxy")

    def test_compact_ship_report_pages_and_closes_at_high_ui_scale(self):
        from orion.ship_fitting import build_design
        app = self.app
        app.window = pg.display.set_mode((720, 840))
        app.settings["ui_scale"] = 175
        design = build_design("design_1", "Escort", "frigate", ("laser", "torpedo", "shield", "engine"))
        app.game.ships[0] = Ship(1, "frigate", 0, design=design)
        app.open_map_fleet(1)
        app.render()
        tile = next(b.rect for b in app.buttons if b.key == "fleet_select_1")
        app.display_view.ensure_visible(tile)
        app.present()
        self.click("fleet_select_1", button=3)
        self.click("ship_tab_equipment")
        self.click("ship_info_next")
        self.assertEqual(app.dialog["info_page"], 1)
        close = next(b.rect for b in app.buttons if b.key == "dialog_close")
        self.assertTrue(app.window.get_rect().collidepoint(app.window_pos(close.center)))
        self.click("dialog_close")
        self.assertIsNone(app.dialog)
        self.assertTrue(app.fleet_popup)

    def test_inspecting_a_visible_rival_keeps_its_queued_destination_hidden(self):
        app = self.app
        app.game = fixture(ai=True)
        app.game.fog_of_war = True
        enemy = Ship(5, "frigate", 0, owner=RIVAL, destination=1, turns_remaining=3,
                     travel_total=3, departure_pending=True)
        app.game.ships.append(enemy)
        app.game.next_ship_id = 6
        app.open_map_fleet(enemy.id)
        self.click("fleet_select_5", button=3)
        report = app.dialog["ship_info"]
        self.assertEqual(report.subtitle, f"Frigate · {app.game.empire_name_for(RIVAL)} · At {app.game.system_name(0)}")
        self.assertFalse(app.fleet_selected_ids)

    def test_hover_and_close_never_issue_orders(self):
        self.click("map_fleet_1")
        self.click("fleet_select_4")
        before = [s.__dict__.copy() for s in self.app.game.ships]
        x, y = self.app.star_pos(self.app.game.systems[1])
        self.app.handle_event(pg.event.Event(pg.MOUSEMOTION, pos=self.app.window_pos((x, y)), rel=(0, 0), buttons=(0, 0, 0)))
        self.app.render()
        self.assertEqual(self.app.fleet_route_target(), 1)
        self.assertEqual(before, [s.__dict__ for s in self.app.game.ships])
        self.key(pg.K_ESCAPE)
        self.assertEqual(self.app.screen, "galaxy")
        self.assertFalse(self.app.fleet_popup)
        self.assertEqual(self.app.map_order_ids, ())
        self.click("map_fleet_1")
        self.click("fleet_popup_close")
        self.assertEqual(self.app.screen, "galaxy")
        self.assertEqual(before, [s.__dict__ for s in self.app.game.ships])

    def test_origin_click_and_empty_space_do_not_issue_order(self):
        self.click("map_fleet_1")
        self.click("star_0")
        self.assertTrue(self.app.map_order_ids)
        self.assertFalse(self.app.notice_error)
        # Look for empty chart space at this window size. A fixed coordinate
        # can become a real destination when the map viewport changes.
        chart = self.app.map_rect.inflate(-20, -20)
        blank = next((x, chart.centery) for x in range(chart.left, chart.right, 10)
                     if not any(b.rect.collidepoint(x, chart.centery) for b in self.app.buttons))
        self.click_position(blank)
        self.assertFalse(self.app.fleet_popup)
        self.assertTrue(all(not s.in_transit for s in self.app.game.ships))
        self.click("map_fleet_1")
        self.click("star_1")
        self.assertTrue(all(s.departure_pending for s in self.app.game.ships))

    def test_all_none_and_selection_across_manifest_pages(self):
        self.app.game.ships = [Ship(i, "frigate", 0) for i in range(1, 27)]
        self.app.game.next_ship_id = 27
        self.click("map_fleet_1")
        self.key(pg.K_d, pg.KMOD_CTRL)
        self.assertFalse(self.app.map_order_ids)
        self.click("star_1")
        self.assertEqual(self.app.screen, "galaxy")
        self.assertTrue(all(not s.has_course for s in self.app.game.ships))
        self.click("fleet_select_2")
        self.key(pg.K_PAGEDOWN)
        self.key(pg.K_RETURN)
        self.assertEqual(self.app.fleet_selected_ids, {2, 13})
        self.app.handle_event(pg.event.Event(pg.MOUSEWHEEL, y=-1, x=0))
        self.app.render()
        self.click("fleet_select_26")
        self.assertEqual(self.app.fleet_selected_ids, {2, 13, 26})
        self.key(pg.K_RIGHT)
        self.key(pg.K_RETURN)
        self.assertEqual([s.id for s in self.app.game.ships if s.departure_pending], [2, 13, 26])
        self.click("map_fleet_1")
        self.key(pg.K_a, pg.KMOD_CTRL)
        self.assertEqual(len(self.app.fleet_selected_ids), 23)

    def test_rival_and_transit_fleets_are_inspection_only(self):
        self.app.game = fixture(ai=True)
        self.app.game.ships += [Ship(5, "frigate", 0, owner=RIVAL)]
        self.app.game.next_ship_id = 6
        self.click("map_fleet_5")
        self.assertEqual(self.app.screen, "galaxy")
        self.assertFalse(self.app.fleet_selected_ids)
        self.assertFalse(any(b.key == "fleet_choose_destination" for b in self.app.buttons))
        self.assertFalse(any(b.key == "fleet_select_all" for b in self.app.buttons))
        self.click("fleet_select_5", button=3)
        self.assertEqual(self.app.dialog["ship_info"].ship.owner, RIVAL)
        self.click("dialog_close")
        self.assertFalse(self.app.fleet_selected_ids)
        self.key(pg.K_ESCAPE)
        self.app.game.send_ships([1, 2], 1)
        self.app.game.advance_turn()
        self.click("map_fleet_1")
        self.assertFalse(self.app.fleet_selected_ids)
        self.assertFalse(any(b.key.startswith("fleet_select_") and b.enabled for b in self.app.buttons))
        self.click("fleet_select_2", button=3)
        self.assertIn("En route to", self.app.dialog["ship_info"].subtitle)
        self.key(pg.K_ESCAPE)
        self.assertFalse(self.app.map_order_ids)

    def test_unissued_order_is_not_saved_or_replayed_after_navigation_or_end_turn(self):
        self.click("map_fleet_1")
        self.key(pg.K_F5)
        path = next(self.app.storage.saves_dir.glob("*.json"))
        self.app.load_game(path)
        self.app.render()
        self.assertFalse(self.app.map_order_ids)
        self.assertTrue(all(not s.in_transit for s in self.app.game.ships))
        self.click("map_fleet_1")
        self.key(pg.K_r)
        self.assertFalse(self.app.map_order_ids)
        self.key(pg.K_ESCAPE)
        self.click("star_1")
        self.assertEqual(self.app.screen, "galaxy")
        self.assertEqual(self.app.game.selected_system, 1)
        self.click("map_fleet_1")
        self.key(pg.K_e)
        self.assertFalse(self.app.map_order_ids)
        self.assertTrue(all(not s.in_transit for s in self.app.game.ships))

    def test_transit_manifest_tracks_arrival_and_requires_fresh_selection(self):
        self.app.game.set_trade_goods(0, 2)
        duration = self.app.game.send_ships([1, 2], 1)
        self.app.game.advance_turn()
        self.click("map_fleet_1")
        self.assertFalse(self.app.fleet_selected_ids)
        for _ in range(duration-1):
            self.key(pg.K_e)
        self.click("research_back")
        self.assertEqual(self.app.screen, "galaxy")
        self.assertFalse(self.app.fleet_popup)
        self.click("map_fleet_1")
        self.assertEqual([s.id for s in self.app.viewed_fleet()], [1, 2])
        self.assertEqual(self.app.fleet_selected_ids, {1, 2})
        self.click("star_0")
        self.assertEqual(self.app.game.ship_at(1).destination, 0)

    def test_dense_map_badges_remain_inside_map_and_clear_of_stars_and_other_badges(self):
        # Collision-driven badge placement belongs to Classic. Clean's fixed
        # dock slots and true travel positions have their own regression tests.
        self.app.settings["galaxy_style"] = "classic"
        from orion.galaxy_fleet_view import fleet_markers, star_label_rects
        for seed in (0, 2408, 100):
            game = new_game(seed=seed, galaxy_size="Expansive")
            game.ships = [Ship(i+1, "frigate", system.id, owner=owner)
                          for i, (system, owner) in enumerate((s, o) for s in game.systems for o in (PLAYER, RIVAL))]
            self.app.game = game
            markers = fleet_markers(self.app, self.app.map_rect)
            self.assertEqual(len(markers), 144)
            rects = [rect for _, rect, _ in markers]
            labels = list(star_label_rects(self.app, self.app.map_rect).values())
            stars = [pg.Rect(int(x)-18, int(y)-18, 36, 36)
                     for x, y in (self.app.star_pos(s) for s in game.systems)]
            for index, rect in enumerate(rects):
                self.assertTrue(self.app.map_rect.contains(rect))
                self.assertEqual(rect.collidelist(stars), -1)
                self.assertEqual(rect.collidelist(labels), -1)
                self.assertEqual(rect.collidelist(rects[:index]), -1)

    def test_clicking_origin_cancels_selected_departures_and_preserves_unselected_ships(self):
        self.app.game.set_trade_goods(0, 2)
        self.click("map_fleet_1")
        self.assertFalse(self.app.fleet_popup_rect.colliderect(self.app.map_rect))
        self.click("fleet_select_2")
        self.click("fleet_select_4")
        self.click("star_1")
        self.assertEqual([s.id for s in self.app.game.ships if s.departure_pending], [1, 3])
        self.click("star_0")
        self.assertTrue(all(not s.has_course for s in self.app.game.ships))
        self.assertEqual(self.app.fleet_selected_ids, {1, 3})
        self.assertEqual([s.id for s in self.app.viewed_fleet()], [1, 2, 3, 4])
        self.key(pg.K_e)
        self.click("research_back")
        self.assertTrue(all(s.system_id == 0 for s in self.app.game.ships))
        self.assertEqual(self.app.screen, "galaxy")
        self.assertFalse(self.app.fleet_popup)

    def test_closing_or_switching_popups_keeps_orders_and_reload_allows_cancellation(self):
        self.click("map_fleet_1")
        self.key(pg.K_d, pg.KMOD_CTRL)
        self.click("fleet_select_1")
        self.click("star_1")
        self.click("map_fleet_2")
        self.click("star_11")
        self.key(pg.K_ESCAPE)
        self.assertTrue(all(s.departure_pending for s in self.app.game.ships))
        save = self.app.storage.saves_dir/"autosave.json"
        self.app.load_game(save)
        self.app.render()
        self.assertFalse(self.app.fleet_popup)
        self.click("map_fleet_1")
        self.click("star_0")
        self.assertFalse(self.app.game.ship_at(1).has_course)
        self.assertTrue(all(self.app.game.ship_at(i).destination == 11 for i in (2, 3, 4)))


if __name__ == "__main__":
    unittest.main()
