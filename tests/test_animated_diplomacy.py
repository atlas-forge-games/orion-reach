"""Integration tests for the active campaign view and the shipped scenes."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame as pg

from orion import diplomacy, envoy, first_contact, hotseat, negotiations
from orion.app import App
from orion.model import new_game
from orion.races import RACES


class SceneTests(unittest.TestCase):
    def test_idle_accept_and_reject_ranges_decode_for_every_race(self):
        self.assertEqual(set(envoy.LINES), set(RACES))
        for race in RACES:
            with self.subTest(race=race):
                film = envoy.Film(race)
                try:
                    signatures = []
                    for index in (0, 145, 205, 239, 0):
                        frame = film.get(index, (237, 151))
                        self.assertIsNotNone(frame)
                        self.assertEqual(film.index, index)
                        signatures.append(pg.image.tobytes(frame, "RGB"))
                    self.assertEqual(film.stream.frames, 240)
                    self.assertEqual(film.stream.average_rate, envoy.FPS)
                    self.assertEqual(signatures[0], signatures[-1])
                    self.assertNotEqual(signatures[0], signatures[2])
                    self.assertNotEqual(signatures[1], signatures[2])
                finally:
                    film.close()
                self.assertIsNone(film.container)


class AudienceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(pg.quit)
        self.app = App(Path(folder.name), capture=True, skip_intro=True)
        self.addCleanup(self.app.audio.close)
        self.addCleanup(envoy.disconnect, self.app)
        self.app.window = pg.display.set_mode((1280, 720))
        self.app.settings.update(animated_background=True, autosave=False)

    def start(self, race="kharuun", *, count=1, fog=False, greeting=False, local=False):
        a = self.app
        if local:
            g = hotseat.new_campaign("terran", race, "Compact", 0, seed=327, fog_of_war=False)
            hotseat.ready(g)
        else:
            g = new_game(
                seed=2408,
                random_starts=False,
                with_guardians=False,
                with_tombs=False,
                rival_race_id=race,
                rival_count=count,
                fog_of_war=fog,
            )
        a.game = g
        if not greeting:
            for owner in first_contact.pending(g):
                first_contact.acknowledge(g, owner)
        a.go("galaxy")
        if greeting:
            self.assertTrue(a.show_first_contact())
        else:
            a.open_diplomacy()
        self.frame()
        return g

    def frame(self):
        self.app.render()
        self.app.present()

    def control(self, key):
        return next(b for b in self.app.buttons if b.key == key)

    def click(self, key):
        b = self.control(key)
        self.assertTrue(b.enabled, key)
        p = self.app.window_pos(b.rect.center)
        self.assertTrue(self.app.window.get_rect().collidepoint(p), (key, p))
        for event in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.app.handle_event(pg.event.Event(event, button=1, pos=p))
            self.frame()

    def key(self, key):
        self.app.handle_event(pg.event.Event(pg.KEYDOWN, key=key, mod=0))
        self.frame()

    def test_refusal_rules_and_reaction_match_without_extra_actions(self):
        a = self.app
        game = self.start()
        game.diplomacy.trade_active = True
        game.diplomacy.relations = 18
        self.click("diplomacy_audience")
        ch = a.transmission
        self.assertIn("scholars", ch.opening())
        before = game.to_dict()
        self.click("audience_research")
        self.assertEqual(before, game.to_dict())
        self.click("audience_submit")
        self.assertFalse(game.diplomacy.research_active)
        self.assertEqual(ch.reaction, -1)
        self.assertIn("declined", ch.status)
        self.assertGreaterEqual(ch.film.index, 192)
        a.time += 2.1
        self.frame()
        self.assertLess(ch.film.index, 144)
        self.assertEqual(game.diplomacy.offer_ready_turn, game.turn + diplomacy.OFFER_COOLDOWN)
        self.click("audience_research")
        self.assertFalse(self.control("audience_submit").enabled)
        self.key(pg.K_ESCAPE)
        self.assertTrue(envoy.live(a))
        self.key(pg.K_ESCAPE)
        self.assertIsNone(a.transmission)
        self.assertIsNone(ch.film.container)
        self.assertEqual(a.screen, "diplomacy")
        self.key(pg.K_ESCAPE)
        self.assertEqual(a.screen, "galaxy")

    def test_other_rival_accepts_cancel_and_confirm_end_pact(self):
        a = self.app
        game = self.start(count=3)
        target = next(k for k in game.opponents if k != "rival" and game.opponents[k].race_id != "skirr")
        state = game.diplomacy_between("player", target)
        state.relations = 77
        self.click("diplomacy_contact_" + target)
        self.click("diplomacy_audience")
        self.assertEqual(a.transmission.owner, target)
        self.click("audience_trade")
        self.click("audience_submit")
        self.assertTrue(state.trade_active)
        self.assertFalse(game.diplomacy.trade_active)
        self.assertEqual(a.transmission.reaction, 1)
        self.assertIn(a.transmission.film.index, range(144, 192))
        self.click("audience_trade")
        self.click("audience_submit")
        self.assertTrue(a.dialog)
        self.click("dialog_cancel")
        self.assertTrue(state.trade_active)
        self.click("audience_submit")
        self.click("dialog_ok")
        self.assertFalse(state.trade_active)
        self.assertEqual(a.transmission.reaction, -1)
        self.click("audience_end")
        self.assertEqual(a.selected_rival_id(), target)

    def test_fog_hides_foreign_channel_and_missing_movies_leave_controls_usable(self):
        a = self.app
        game = self.start(fog=True)
        self.assertNotIn("diplomacy_audience", [b.key for b in a.buttons])
        envoy.connect(a, "rival")
        self.assertFalse(envoy.live(a))
        first_contact.establish(game, "player", "rival")
        self.frame()
        with patch("orion.envoy.ASSETS", Path("no_such_directory")):
            self.click("diplomacy_audience")
            self.assertTrue(a.transmission.film.failed)
            self.click("audience_contacts")
        self.assertIsNone(a.transmission)

    def test_hotseat_sends_a_real_proposal_and_does_not_invent_a_reply(self):
        a = self.app
        g = self.start(local=True)
        g.diplomacy.relations = 90
        self.click("diplomacy_audience")
        self.click("audience_research")
        self.click("audience_submit")
        self.assertFalse(g.diplomacy.research_active)
        self.assertEqual(g.diplomacy.proposal.recipient, "rival")
        self.assertEqual(a.transmission.reaction, 0)
        self.assertIn("Awaiting", a.transmission.line)
        self.key(pg.K_g)
        self.assertIsNone(a.transmission)

    def test_war_peace_dialog_uses_model_result(self):
        a = self.app
        game = self.start("aelari")
        diplomacy.start_war(game, "player", "rival")
        game.turn += 15
        game.year += 15
        self.click("diplomacy_audience")
        self.assertNotIn("audience_trade", [b.key for b in a.buttons])
        accepted = negotiations.peace_assessment(game, "rival", "player", 0)[1]
        self.click("audience_diplomacy")
        self.click("dialog_peace_0")
        self.click("dialog_ok")
        self.assertIsNone(a.dialog)
        self.assertEqual(game.diplomacy.at_war, not accepted)
        self.assertEqual(a.transmission.reaction, 1 if accepted else -1)

    def test_static_greeting_replay_and_scaled_hit_targets(self):
        a = self.app
        a.settings.update(animated_background=False, ui_scale=175)
        a.window = pg.display.set_mode((800, 1050))
        game = self.start("varkesh", greeting=True)
        before = pg.image.tobytes(a.window, "RGB")
        a.time += 1.75
        self.frame()
        self.assertEqual(pg.image.tobytes(a.window, "RGB"), before)
        self.key(pg.K_RETURN)
        self.assertEqual(a.screen, "galaxy")
        self.assertFalse(first_contact.pending(game))
        a.settings["ui_scale"] = 100
        a.window = pg.display.set_mode((1440, 900))
        a.open_diplomacy()
        self.frame()
        before = game.to_dict()
        self.click("diplomacy_greeting")
        self.assertEqual(a.transmission.mode, "archive")
        self.click("contact_continue")
        self.assertEqual(game.to_dict(), before)
        self.click("diplomacy_audience")
        a.settings.update(ui_scale=175, animated_background=True)
        for size in ((800, 1050), (1280, 720), (1366, 768), (1000, 800)):
            a.window = pg.display.set_mode(size)
            self.frame()
            self.click("audience_non_aggression")
            self.click("audience_back")
        self.click("audience_contacts")
        self.assertIsNone(a.transmission)
