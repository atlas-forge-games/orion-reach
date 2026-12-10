"""Campaign rules and the real input, save, and privacy boundaries of local hot seat."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame as pg

from orion import ai, black_holes, combat, encounters, exploration, hotseat, monsters, raiding
from orion.app import App
from orion.empires import PLAYER, RIVAL
from orion.model import GameState, RuleError, SaveError, Ship, new_game
from orion.research import BRANCHES, choices


def campaign(computers=0):
    return hotseat.new_campaign("terran", "skirr", "Compact", computers, seed=327)


def end_orders(game):
    hotseat.ready(game)
    return hotseat.finish_seat(game, game.hotseat.active)


def add_ship(game, sid, owner):
    ship = Ship(game.next_ship_id, "frigate", sid, owner=owner)
    game.ships.append(ship)
    game.next_ship_id += 1
    return ship


class HotseatRulesTests(unittest.TestCase):
    def test_round_clock_and_ai_control(self):
        for computers in (0, 2):
            with self.subTest(computers=computers):
                game = campaign(computers)
                start = {o: game.treasury_for(o) for o in hotseat.HUMANS}
                gains = {o: game.empire_rates_for(o)[0] for o in hotseat.HUMANS}
                with patch.object(ai, "run_ai", wraps=ai.run_ai) as runner:
                    game = end_orders(game)
                    self.assertEqual((game.year, game.turn, game.hotseat.active), (2300, 1, RIVAL))
                    self.assertEqual({o: game.treasury_for(o) for o in hotseat.HUMANS}, start)
                    runner.assert_not_called()
                    game = end_orders(game)
                    self.assertEqual((game.year, game.turn, game.hotseat.active), (2301, 2, PLAYER))
                    self.assertEqual([call.args[1] for call in runner.call_args_list], list(game.computer_owners))
                    for owner in hotseat.HUMANS:
                        self.assertEqual(game.treasury_for(owner), start[owner]+gains[owner])
                        self.assertTrue(any("Treasury" in line for line in game.hotseat.seats[owner].history))

    def test_cannot_replay_handoff_or_advance_from_single_player_entry(self):
        game = campaign()
        with self.assertRaises(RuleError):
            game.advance_turn()
        with self.assertRaises(RuleError):
            hotseat.finish_seat(game, PLAYER)
        game = end_orders(game)
        hotseat.ready(game)
        with self.assertRaises(RuleError):
            hotseat.finish_seat(game, PLAYER)
        with self.assertRaises(RuleError):
            hotseat.ready(game)

    def test_failure_after_tick_can_retry_without_economic_or_order_changes(self):
        game = end_orders(campaign())
        hotseat.ready(game)
        original = game.to_dict()
        def fail(state):
            state.turn += 1
            state.credits += 111
            state.ships.clear()
            raise RuleError("interrupted")
        with patch.object(GameState, "_advance_shared_round", fail), self.assertRaises(RuleError):
            hotseat.finish_seat(game, RIVAL)
        self.assertEqual(game.to_dict(), original)
        self.assertEqual(hotseat.finish_seat(game, RIVAL).turn, 2)

    def test_combat_is_automatic_and_reports_only_to_participants(self):
        for defender in (RIVAL, "rival_2"):
            with self.subTest(defender=defender):
                game = campaign(1)
                sid = next(s.id for s in game.systems if not game.settlements_at(s.id)
                           and all(g.system_id != s.id for g in game.guardians) and s.kind != "Black hole")
                add_ship(game, sid, PLAYER)
                add_ship(game, sid, defender)
                exploration.refresh(game)
                state = game.diplomacy_between(PLAYER, defender)
                state.relations = -100
                self.assertFalse(combat.intercept(game))
                self.assertIsNone(game.combat)
                self.assertTrue(any("Battle at" in line for line in game.hotseat.seats[PLAYER].history))
                self.assertEqual(any("Battle at" in line for line in game.hotseat.seats[RIVAL].history), defender == RIVAL)
                self.assertEqual(GameState.from_dict(game.to_dict()).combat, None)

    def test_guardians_and_pirates_use_auto_combat_for_each_human(self):
        for who in hotseat.HUMANS:
            for kind in ("guardian", "pirates"):
                with self.subTest(who=who, kind=kind):
                    game = campaign()
                    if kind == "guardian":
                        guard = next(g for g in game.guardians if not black_holes.at(game, g.system_id))
                        add_ship(game, guard.system_id, who)
                        intercepted = monsters.intercept(game)
                    else:
                        sid = game.hotseat.seats[who].system
                        encounters.create(game, sid, "ambush")
                        add_ship(game, sid, who)
                        intercepted = encounters.intercept(game)
                    self.assertFalse(intercepted)
                    self.assertIsNone(game.combat)
                    for owner, seat in game.hotseat.seats.items():
                        self.assertEqual(any("Battle at" in line for line in seat.history), owner == who)

    def test_elimination_skips_either_seat_and_survivor_can_still_win(self):
        for gone, surviving in ((PLAYER, RIVAL), (RIVAL, PLAYER)):
            with self.subTest(gone=gone):
                game = campaign(1)
                for _, world in game.settlements(gone):
                    raiding.abandon(world)
                game.eliminate_defeated()
                game.check_victory()
                self.assertIsNone(game.result)
                game.hotseat.active = surviving
                for _ in range(2):
                    game = end_orders(game)
                    self.assertEqual(game.hotseat.active, surviving)
                for _, world in game.settlements("rival_2"):
                    raiding.abandon(world)
                game.eliminate_defeated()
                game.check_victory()
                self.assertEqual((game.result.winner, game.result.condition), (surviving, "conquest"))
                self.assertEqual(GameState.from_dict(game.to_dict()).result, game.result)

    def test_lone_armed_attacker_intercepts_from_either_seat(self):
        for attacker, defender in ((PLAYER, RIVAL), (RIVAL, PLAYER)):
            with self.subTest(attacker=attacker):
                game = campaign()
                sid = game.hotseat.seats[attacker].system
                add_ship(game, sid, attacker)
                ship = game.ships_owned_by(defender)[0]
                ship.system_id = sid
                game.diplomacy_between(PLAYER, RIVAL).relations = -100
                self.assertIn((sid, attacker, defender), list(combat.hostile_pairs(game)))
                combat.intercept(game)
                self.assertIsNone(game.combat)
                self.assertTrue(all(any("Battle at" in line for line in seat.history)
                                    for seat in game.hotseat.seats.values()))

    def test_bankruptcy_leaves_the_other_human_playing_against_ai(self):
        for gone, surviving in ((PLAYER, RIVAL), (RIVAL, PLAYER)):
            with self.subTest(gone=gone):
                game = campaign(1)
                game._empire(gone).credits = -12000
                game.hotseat.active = RIVAL
                game = end_orders(game)
                self.assertIsNone(game.result)
                self.assertFalse(game.settlements(gone))
                self.assertEqual(game.hotseat.active, surviving)
                self.assertEqual(GameState.from_dict(game.to_dict()).hotseat.active, surviving)

    def test_setup_and_legacy_save(self):
        game = hotseat.new_campaign("wanderers", "serevan", "Expansive", 11, 12)
        self.assertEqual(len(game.owners), 13)
        self.assertEqual(len(game.computer_owners), 11)
        self.assertTrue(game.settlements(PLAYER)[0][1].habitat)
        with self.assertRaises(RuleError):
            hotseat.new_campaign("terran", "terran")
        with self.assertRaises(RuleError):
            hotseat.new_campaign("terran", "skirr", computers=12)
        self.assertEqual(GameState.from_dict(game.to_dict()).hotseat, game.hotseat)
        data = game.to_dict()
        data["hotseat"]["active"] = "rival_2"
        with self.assertRaises(SaveError):
            GameState.from_dict(data)
        old = new_game(seed=12, rival_count=0, victory_conditions=()).to_dict()
        old.pop("hotseat", None)
        single = GameState.from_dict(old, version=68)
        self.assertIsNone(single.hotseat)
        single.advance_turn()
        self.assertEqual(single.turn, 2)


class HotseatInterfaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(Path(tmp.name), capture=True)
        self.addCleanup(self.app.audio.close)
        self.app.settings["autosave"] = False

    def click(self, key):
        app = self.app
        app.render()
        button = next(b for b in app.buttons if b.key == key and b.enabled)
        p = app.window_pos(button.rect.center)
        app.process_events([pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=p),
                            pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=p)])
        app.render()

    def key(self, key, repeat=False):
        return pg.event.Event(pg.KEYDOWN, key=key, mod=0, repeat=repeat)

    def start(self):
        self.click("new")
        self.click("local_hotseat")
        self.click("hs_ai_1")
        self.click("hs_size_Compact")
        create = hotseat.new_campaign
        with patch("orion.hotseat_view.hotseat.new_campaign", side_effect=lambda *args: create(*args, seed=327)):
            self.click("hs_begin")
        self.assertEqual(self.app.screen, "hotseat_handoff")

    def test_private_orders_real_clicks_reloads_and_one_round(self):
        self.start()
        self.click("hs_ready")
        app, game = self.app, self.app.game
        self.click("hs_tab_Colonies")
        self.click("hs_build_factory")
        first_home = game.settlements(PLAYER)[0][1]
        second_home = game.settlements(RIVAL)[0][1]
        self.assertEqual([q.item_id for q in first_home.construction_queue], ["factory"])
        self.assertFalse(second_home.construction_queue)
        self.click("hs_job_scientists_1")
        self.click("hs_tab_Research")
        branch = next(iter(BRANCHES))
        first_tech, second_tech = choices(branch, 1)[:2]
        self.click("hs_tech_"+first_tech.id)
        self.click("hs_tab_Fleets")
        scout = game.ships_owned_by(PLAYER)[0]
        self.click(f"hs_ship_{scout.id}")
        self.click("hs_plot")
        target = next(s for s in game.systems if s.id != 0 and s.kind != "Black hole"
                      and game.can_reach(s.id, PLAYER, ships=[scout]))
        self.click(f"hs_star_{target.id}")
        self.click("dialog_ok")
        self.assertTrue(scout.departure_pending)
        app.process_events([self.key(pg.K_e), self.key(pg.K_e), self.key(pg.K_RETURN, repeat=True)])
        app.render()
        self.assertEqual(app.screen, "hotseat_handoff")
        self.assertEqual(set(b.key for b in app.buttons), {"hs_ready", "hs_cover_save", "hs_cover_menu"})
        self.assertIsNone(app.local_commands)
        self.click("hs_cover_save")
        path = app.storage.list_saves()[0]["path"]
        app.load_game(path)
        self.assertEqual((app.screen, app.game.hotseat.active), ("hotseat_handoff", RIVAL))
        self.click("hs_ready")
        game = app.game
        self.assertIsNone(game.known_system(0, RIVAL))
        self.click("hs_star_0")
        self.assertFalse(any(b.key.startswith("hs_world_") for b in app.buttons))
        self.assertFalse(any(b.key == "hs_local_fleet" for b in app.buttons))
        self.click("hs_tab_Fleets")
        keys = {b.key for b in app.buttons}
        self.assertTrue(all(f"hs_ship_{s.id}" not in keys for s in game.ships_owned_by(PLAYER)))
        self.click("hs_tab_Colonies")
        self.click("hs_job_scientists_1")
        self.click("hs_catalog_Ships")
        self.click("hs_build_scout")
        self.click("hs_tab_Research")
        self.click("hs_tech_"+second_tech.id)
        self.assertEqual(game.research_state(RIVAL).active, second_tech.id)
        self.assertEqual(game.research_state(PLAYER).active, first_tech.id)
        self.click("hs_save")
        app.load_game(app.storage.list_saves()[0]["path"])
        self.assertEqual(app.screen, "hotseat_handoff")
        self.click("hs_ready")
        self.click("hs_end")
        game = app.game
        self.assertEqual((game.turn, game.hotseat.active), (2, PLAYER))
        self.assertFalse(game.ship_at(scout.id).departure_pending)
        self.assertEqual(game.settlements(RIVAL)[0][1].construction_queue[0].item_id, "scout")
        self.assertEqual(game.settlements(PLAYER)[0][1].construction_queue[0].item_id, "factory")
        self.assertTrue(all(game.research_state(who).progress for who in hotseat.HUMANS))

    def test_second_player_can_settle_and_see_only_their_own_new_colony(self):
        self.start()
        self.click("hs_ready")
        self.click("hs_end")
        self.click("hs_ready")
        game = self.app.game
        ship = next(s for s in game.ships_owned_by(RIVAL) if s.kind == "colony_ship")
        chosen = None
        for star in game.systems:
            if game.settlements_at(star.id) or any(g.system_id == star.id for g in game.guardians):
                continue
            ship.system_id = star.id
            chosen = next((p for p in star.worlds if not game.colonize_error(star.id, p.id, owner=RIVAL)), None)
            if chosen:
                break
        self.assertIsNotNone(chosen)
        exploration.refresh(game)
        self.click(f"hs_star_{ship.system_id}")
        self.click(f"hs_world_{chosen.id}")
        self.click("hs_world_action_0")
        self.assertEqual(chosen.owner, RIVAL)
        self.assertNotIn(ship, game.ships)
        self.click("hs_tab_Colonies")
        self.assertIn(f"hs_colony_{ship.system_id}_{chosen.id}", {b.key for b in self.app.buttons})

    def test_last_players_map_is_covered_before_slow_processing(self):
        self.start()
        self.click("hs_ready")
        self.click("hs_end")
        self.click("hs_ready")
        app = self.app
        finish = hotseat.finish_seat
        def during_tick(game, owner):
            self.assertEqual(app.screen, "hotseat_processing")
            self.assertFalse(app.buttons)
            return finish(game, owner)
        with patch("orion.hotseat.finish_seat", side_effect=during_tick):
            self.click("hs_end")
        self.assertEqual((app.screen, app.game.turn), ("hotseat_handoff", 2))

    def test_cover_menu_continue_and_shortcuts_never_reveal_previous_seat(self):
        self.start()
        self.click("hs_ready")
        self.click("hs_tab_Colonies")
        self.click("hs_end")
        app = self.app
        app.process_events([self.key(key) for key in (pg.K_g, pg.K_r, pg.K_e, pg.K_F1)])
        self.assertEqual(app.screen, "hotseat_handoff")
        self.click("hs_cover_menu")
        self.click("resume")
        self.assertEqual(app.screen, "hotseat_handoff")
        self.click("hs_ready")
        self.assertEqual(app.local_commands.owner, RIVAL)
        self.assertEqual(app.local_commands.seat.system, app.game.opponent.home_system)
        self.assertEqual(app.local_commands.ships, set())
        self.click("hs_lock")
        self.assertEqual(app.screen, "hotseat_handoff")
        self.assertEqual(app.game.turn, 1)
