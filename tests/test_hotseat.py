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

from orion import ai, black_holes, combat, encounters, exploration, first_contact, hotseat, hyperlanes, monsters, news, raiding
from orion import hotseat_commands as perspective, coalitions, sensors, tribute
from orion.app import App
from orion.empires import PLAYER, RIVAL
from orion.model import GameState, RuleError, SaveError, Ship, new_game
from orion.storage import Storage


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

    def test_perspectives_round_trip_worlds_intelligence_and_faction_names(self):
        game = hotseat.new_campaign("terran", "varkesh", "Expansive", 11, 327,
                                    first_name="rival", second_name="player")
        sid, pid = home = game.home_location(RIVAL)
        pa, pb = game.planet_at(*game.home_location()), game.planet_at(*home)
        first_contact.establish(game, PLAYER, RIVAL)
        game.guardians[0].known_player = "alive"
        game.diplomacy.broken_promises = {PLAYER: 3, RIVAL: 1}
        game.system_integration = {RIVAL: {str(sid): 1}}
        game.sensor_reports = [sensors.SensorReport(1, game.turn, RIVAL, PLAYER, 0, 3)]
        game.next_sensor_report_id = 2
        game.exploration.scanned_player = [0]
        game.exploration.scanned_rival = [sid]
        game.hotseat.seats[RIVAL].system = sid
        game.hotseat.seats[RIVAL].planet = pid
        game.hotseat.other_cursors = {"sensors": 1}
        raw = game.to_dict()
        view = perspective.other_perspective(game)
        self.assertEqual((view.race_id, view.empire_name, view.home_location()), ("varkesh", "player", home))
        self.assertEqual(view.empire_name_for(RIVAL), "rival")
        self.assertEqual(raiding.homeworld(view).name, pb.name)
        self.assertEqual(view.headquarters()[1].name, pb.name)
        self.assertEqual(view.exploration.scanned_player, [sid])
        self.assertEqual(view.known_system(sid).worlds[pid].owner, PLAYER)
        self.assertEqual(view.diplomacy.broken_promises, {RIVAL: 3, PLAYER: 1})
        self.assertEqual(view.sensor_reports[0].observer, PLAYER)
        self.assertEqual(view.sensor_news_read, 1)
        self.assertEqual(view.guardians[0].known_rival, "alive")
        self.assertEqual(view.planet_at(*game.home_location()).name, pa.name)
        self.assertEqual(perspective.other_perspective(view).to_dict(), raw)
        self.assertEqual(game.to_dict(), raw)

    def test_private_reports_and_read_markers_survive_each_handoff(self):
        game = campaign(1)
        stranger = "rival_2"
        first_contact.establish(game, RIVAL, stranger)
        coalitions.notify(game, (RIVAL, stranger), "Second player's channel")
        game.hotseat.record(1, (PLAYER,), "First player's supply order")
        game.hotseat.record(1, (RIVAL,), "Second player's supply order")
        self.assertEqual(game.diplomatic_news, [])
        first = news.entries(game)
        self.assertTrue(any("First player's supply" in n.headline for n in first))
        self.assertFalse(any("Second player" in n.headline+n.detail for n in first))
        p2 = perspective.other_perspective(game)
        rows = news.entries(p2)
        self.assertTrue(any("Second player's channel" in n.detail for n in rows))
        self.assertFalse(any("First player" in n.headline+n.detail for n in rows))
        news.mark_read(p2)
        with tempfile.TemporaryDirectory() as root:
            store = Storage(root)
            restored, _ = store.load(store.save(p2))
        self.assertEqual(restored.hotseat.seats[RIVAL].unread, 0)
        self.assertEqual(restored.hotseat.seats[PLAYER].unread, 1)
        self.assertGreater(news.unread_count(restored), 0)
        self.assertEqual(news.unread_count(perspective.other_perspective(restored)), 0)

    def test_tribute_waits_for_the_recipient_in_either_seat(self):
        for sender, recipient in ((PLAYER, RIVAL), (RIVAL, PLAYER)):
            with self.subTest(sender=sender):
                game = hotseat.new_campaign("terran", "kharuun", "Compact", 1, 15)
                first_contact.establish(game, sender, recipient)
                before = game.treasury_for(recipient)
                tribute.demand(game, sender, recipient)
                self.assertEqual(game.treasury_for(recipient), before)
                self.assertEqual(game.tribute_demands[0].recipient, recipient)
                saved = GameState.from_dict(game.to_dict())
                view = perspective.other_perspective(saved) if recipient == RIVAL else saved
                self.assertEqual(len(view.incoming_tribute()), 1)
                tribute.respond(view, RIVAL, True)
                canonical = GameState.from_dict(view.to_dict())
                self.assertFalse(canonical.tribute_demands)
                self.assertLess(canonical.treasury_for(recipient), before)

    def test_second_player_can_win_with_the_wanderer_race_objective(self):
        game = hotseat.new_campaign("terran", "wanderers", "Compact", 0, 55,
                                    victory_conditions=("conquest", "race"))
        for lane in game.hidden_hyperlanes:
            game.hyperlane_projects.append(hyperlanes.HyperlaneProject(
                RIVAL, lane.first, lane.second, progress=hyperlanes.RESEARCH_COST, completed_turn=game.turn))
        game.check_victory()
        self.assertEqual((game.result.winner, game.result.condition), (RIVAL, "race"))
        view = perspective.other_perspective(game)
        self.assertEqual((view.result.winner, view.race_id), (PLAYER, "wanderers"))

    def test_existing_hotseat_save_resumes_player_two_and_open_game_is_valid(self):
        game = end_orders(campaign())
        legacy = game.to_dict()
        local = legacy["hotseat"]
        for key in ("other_cursors", "other_designs", "other_dispatches"):
            local.pop(key)
        for seat in local["seats"].values():
            for key in ("planet", "unread", "greeted"):
                seat.pop(key)
        migrated = GameState.from_dict(legacy, version=69)
        self.assertEqual(migrated.hotseat.active, RIVAL)
        self.assertEqual(migrated.hotseat.seat.system, game.home_location(RIVAL)[0])
        self.assertEqual(migrated.hotseat.other_designs, [])
        public = hotseat.new_campaign("wanderers", "skirr", "Compact", 0, 55,
                                     fog_of_war=False, victory_conditions=("conquest", "race"))
        restored = GameState.from_dict(public.to_dict())
        self.assertFalse(restored.fog_of_war)
        self.assertIn("race", restored.victory_conditions)


class HotseatInterfaceTests(unittest.TestCase):
    def setUp(self):
        from scenarios import use_research_layout
        use_research_layout(self)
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

    def start(self, second="skirr"):
        self.click("new")
        self.click("local_hotseat")
        self.assertEqual(self.app.screen, "race_select")
        self.assertFalse(next(b for b in self.app.buttons if b.key == "race_terran").enabled)
        self.click("race_"+second)
        self.click("setup_next")
        self.assertEqual(self.app.screen, "setup")
        self.click("size_Compact")
        self.click("rival_count_1")
        self.app.seed = "327"
        self.click("launch")
        self.assertEqual(self.app.screen, "hotseat_handoff")

    def fit_design(self, name):
        self.click("open_fleets")
        self.click("fleets_designer")
        self.assertEqual(self.app.screen, "designer")
        self.click("design_name")
        self.app.process_events([pg.event.Event(pg.TEXTINPUT, text=name), self.key(pg.K_RETURN)])
        self.click("design_auto_fit")
        self.click("design_save")
        self.assertEqual(self.app.game.designs[-1].name, name)
        self.click("design_build")
        self.assertEqual(self.app.design_colony()[1].construction_queue[-1].design.name, name)
        self.click("galaxy_map")

    def test_private_orders_real_clicks_reloads_and_one_round(self):
        self.start()
        self.click("hs_ready")
        app, game = self.app, self.app.game
        self.assertEqual(app.screen, "galaxy")
        self.assertFalse(any(b.key.startswith("hs_") for b in app.buttons))
        second_home = game.home_location(RIVAL)
        self.click("open_system")
        self.click("world_2")
        self.assertEqual(app.screen, "planet")
        self.click("worker_workers")
        self.click("worker_scientists")
        self.click("planet_change")
        self.click("production_build_factory")
        self.assertEqual([q.item_id for q in game.planet_at(0, 2).construction_queue], ["factory"])
        self.assertFalse(game.planet_at(*second_home).construction_queue)
        self.click("galaxy_map")
        self.fit_design("rival")
        self.click("open_research")
        self.click("research_choose_compact_reactors")
        self.click("galaxy_map")
        self.click("open_fleets")
        scout = game.ships_owned_by(PLAYER)[0]
        self.click(f"ship_send_{scout.id}")
        target = next(s for s in game.systems if s.id and s.kind != "Black hole" and game.can_reach(s.id, ships=[scout]))
        self.click(f"star_{target.id}")
        self.click("send_course")
        self.assertTrue(scout.departure_pending)
        app.process_events([self.key(pg.K_e), self.key(pg.K_e), self.key(pg.K_RETURN, repeat=True)])
        app.render()
        self.assertEqual(app.screen, "hotseat_handoff")
        self.assertEqual(set(b.key for b in app.buttons), {"hs_ready", "hs_cover_save", "hs_cover_menu"})
        self.click("hs_cover_save")
        app.load_game(app.storage.list_saves()[0]["path"])
        self.assertEqual((app.screen, app.game.hotseat.active), ("hotseat_handoff", RIVAL))
        self.click("hs_ready")
        game = app.game
        self.assertEqual((app.screen, game.empire_name, game.selected_system), ("galaxy", "Skirr Swarm", second_home[0]))
        self.assertIsNone(game.known_system(0))
        self.assertFalse(game.designs)
        self.click("open_fleets")
        self.assertNotIn(f"ship_send_{scout.id}", {b.key for b in app.buttons})
        self.click("galaxy_map")
        self.click(f"galaxy_world_{second_home[1]}")
        self.click("worker_workers")
        self.click("worker_scientists")
        self.click("planet_change")
        self.click("production_build_scout")
        self.click("galaxy_map")
        self.fit_design("player")
        self.click("open_research")
        self.click("research_choose_fusion_grids")
        self.assertEqual(game.technology.active, "fusion_grids")
        self.click("research_save")
        saved = app.storage.list_saves()[0]
        self.assertEqual(saved["state"].technology.active, "compact_reactors")
        self.assertEqual(saved["state"].research_state(RIVAL).active, "fusion_grids")
        self.assertEqual(saved["state"].designs[0].name, "rival")
        self.assertEqual(saved["state"].hotseat.other_designs[0].name, "player")
        app.load_game(saved["path"])
        self.assertEqual(app.screen, "hotseat_handoff")
        self.click("hs_ready")
        self.assertEqual(app.game.designs[0].name, "player")
        self.click("end_turn")
        game = app.game
        self.assertEqual((game.turn, game.hotseat.active), (2, PLAYER))
        self.assertFalse(game.ship_at(scout.id).departure_pending)
        self.assertEqual(game.planet_at(*second_home).construction_queue[0].item_id, "scout")
        self.assertEqual(game.planet_at(0, 2).construction_queue[0].item_id, "factory")
        self.assertEqual(game.planet_at(*second_home).construction_queue[-1].design.name, "player")
        self.assertEqual(game.planet_at(0, 2).construction_queue[-1].design.name, "rival")
        self.assertTrue(all(game.research_state(who).progress for who in hotseat.HUMANS))

    def test_second_player_can_settle_through_the_planet_screen(self):
        self.start()
        self.click("hs_ready")
        self.click("end_turn")
        self.click("hs_ready")
        game = self.app.game
        ship = next(s for s in game.ships_owned_by() if s.kind == "colony_ship")
        chosen = None
        for star in game.systems:
            if game.settlements_at(star.id) or any(g.system_id == star.id for g in game.guardians):
                continue
            ship.system_id = star.id
            chosen = next((p for p in star.worlds if not game.colonize_error(star.id, p.id)), None)
            if chosen:
                break
        self.assertIsNotNone(chosen)
        exploration.refresh(game)
        self.click(f"star_{ship.system_id}")
        self.click("open_system")
        self.click(f"world_{chosen.id}")
        self.click("colonize_planet")
        self.click("dialog_ok")
        self.assertEqual(chosen.owner, PLAYER)
        self.assertNotIn(ship, game.ships)
        saved = GameState.from_dict(game.to_dict())
        self.assertEqual(saved.planet_at(star.id, chosen.id).owner, RIVAL)

    def test_last_players_map_is_covered_before_slow_processing(self):
        self.start()
        self.click("hs_ready")
        self.click("end_turn")
        self.click("hs_ready")
        app = self.app
        finish = hotseat.finish_seat
        def during_tick(game, owner):
            self.assertEqual(app.screen, "hotseat_processing")
            self.assertFalse(app.buttons)
            self.assertFalse(game.hotseat.reversed)
            return finish(game, owner)
        with patch("orion.hotseat.finish_seat", side_effect=during_tick):
            self.click("end_turn")
        self.assertEqual((app.screen, app.game.turn), ("hotseat_handoff", 2))

    def test_cover_menu_continue_and_shortcuts_never_reveal_previous_seat(self):
        self.start()
        self.click("hs_ready")
        self.click("open_empire")
        self.click("end_turn")
        app = self.app
        app.process_events([self.key(key) for key in (pg.K_g, pg.K_r, pg.K_e, pg.K_F1)])
        self.assertEqual(app.screen, "hotseat_handoff")
        self.click("hs_cover_menu")
        self.click("resume")
        self.assertEqual(app.screen, "hotseat_handoff")
        self.click("hs_ready")
        self.assertEqual(app.game.hotseat.active, RIVAL)
        self.assertEqual(app.game.home_location()[0], app.game.selected_system)
        self.assertFalse(app.fleet_selected_ids)
        self.click("pause")
        self.click("hotseat_cover")
        self.assertEqual(app.screen, "hotseat_handoff")
        self.assertEqual(app.game.turn, 1)
        self.click("hs_ready")
        self.assertEqual(app.game.empire_name, "Skirr Swarm")

    def test_human_treaty_is_answered_by_the_other_player(self):
        self.start(second="kharuun")
        game = self.app.game
        first_contact.establish(game, PLAYER, RIVAL)
        self.click("hs_ready")
        self.assertEqual(self.app.screen, "contact")
        self.click("contact_continue")
        self.click("open_diplomacy")
        self.click("diplomacy_trade")
        self.assertFalse(game.diplomacy.trade_active)
        self.assertEqual(game.diplomacy.proposal.recipient, RIVAL)
        self.assertEqual(GameState.from_dict(game.to_dict()).diplomacy.proposal.recipient, RIVAL)
        self.click("end_turn")
        self.click("hs_ready")
        self.click("contact_continue")
        self.click("open_news")
        self.click("news_proposal")
        self.click("dialog_proposal_accept")
        self.click("dialog_ok")
        self.assertTrue(self.app.game.diplomacy.trade_active)
        self.assertIsNone(self.app.game.diplomacy.proposal)
