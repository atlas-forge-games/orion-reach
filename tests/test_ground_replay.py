"""Ground playback must observe completed battles without advancing a campaign."""

import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame as pg
from test_ground_combat import add_transports, fortified_target, scenario

from orion import ground_art, ground_scene, ground_view
from orion import ground_replay as clock
from orion.app import App
from orion.ground_combat import GroundForces, resolve
from orion.races import RACES
from orion.victory import InvasionReport


def report(attack, defenders):
    forces = GroundForces(0, defenders, 0)
    outcome = resolve(attack, forces)
    return InvasionReport(
        "player",
        0,
        1,
        attack,
        forces.strength,
        (attack + 7) // 8,
        outcome.captured,
        "rival",
        0,
        defenders,
        0,
        outcome.attackers,
        outcome.defenders,
        outcome.rounds,
    )


class TimingTests(unittest.TestCase):
    def test_exact_simultaneous_losses_at_each_exchange(self):
        for battle in (report(35, 21), report(5, 9), report(100000, 100000), report(9, 0)):
            with self.subTest(battle=battle.attack):
                self.assertLess(clock.duration(battle), 10)
                self.assertEqual(clock.survivors(battle, 0), (battle.attack, battle.defence))
                for i, row in enumerate(battle.rounds):
                    impact = clock.DEPLOY + (i + clock.IMPACT) * clock.interval(battle)
                    self.assertEqual(clock.completed_rounds(battle, impact - 0.001), i)
                    self.assertEqual(clock.completed_rounds(battle, impact), i + 1)
                    self.assertEqual(clock.survivors(battle, i + 1), (row.attackers, row.defenders))
                completed = clock.completed_rounds(battle, clock.duration(battle))
                self.assertEqual(
                    clock.survivors(battle, completed), (battle.attacker_survivors, battle.defender_survivors)
                )

    def test_art_for_all_civilizations(self):
        self.assertEqual({ground_art.chassis(race) for race in RACES}, {"heavy", "scout", "swarm", "orb"})
        for model in ("scout", "orb", "heavy", "swarm"):
            image = pg.image.load(str(ground_art.ASSETS / "ground" / (model + ".png")))
            size = image.get_width() // 4
            self.assertEqual(image.get_size(), (size * 4, size * 4))
            frames = {
                pg.image.tobytes(image.subsurface((i % 4 * size, i // 4 * size, size, size)), "RGBA")
                for i in range(16)
            }
            self.assertEqual(len(frames), 16)


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(pg.quit)
        a = self.app = App(Path(folder.name), capture=True, skip_intro=True)
        a.settings.update(autosave=False, animated_background=True, cinematic_combat=True)
        a.window = pg.display.set_mode((1280, 720))
        game = a.game = scenario()
        sid, pid, _ = fortified_target(game)
        add_transports(game, sid, 4)
        a.open_system(sid)
        a.open_planet(pid)
        a.invade_request()
        a.render()

    def click(self, key):
        a = self.app
        button = next(b for b in a.buttons if b.key == key)
        self.assertTrue(button.enabled)
        position = a.window_pos(button.rect.center)
        self.assertTrue(a.window.get_rect().collidepoint(position))
        for event in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            a.handle_event(pg.event.Event(event, pos=position, button=1))
            a.render()

    def key(self, key):
        self.app.handle_event(pg.event.Event(pg.KEYDOWN, key=key, mod=0))
        self.app.render()

    def test_live_rounds_pause_skip_and_replay_never_repeat_the_assault(self):
        a = self.app
        forecast = ground_view.theatre(a).report
        self.click("ground_launch")
        original = a.game.to_dict()
        player = a.ground_replay
        self.assertEqual(player.report.rounds, forecast.rounds)
        with patch("orion.ground_view.resolve", side_effect=AssertionError("recomputed a resolved battle")):
            a.time += 1.17
            a.render()
            self.click("ground_pause")
            frame = pg.image.tobytes(a.canvas, "RGB")
            a.time += 40
            a.render()
            self.assertEqual(frame, pg.image.tobytes(a.canvas, "RGB"))
            self.click("ground_pause")
            a.time += 1.73
            a.render()
            self.assertAlmostEqual(player.elapsed, 2.9)
            self.key(pg.K_SPACE)
            self.assertTrue(player.finished)
            self.click("ground_log")
            self.assertTrue(player.log_open)
            self.key(pg.K_ESCAPE)
            self.assertFalse(player.log_open)
            self.click("ground_replay")
            self.assertFalse(player.finished)
            self.assertEqual(player.elapsed, 0)
            self.key(pg.K_ESCAPE)
            self.assertTrue(player.finished)
            self.assertEqual(a.ground_reports, [player.report])
            self.assertEqual(a.game.to_dict(), original)

    def test_disabled_motion_goes_directly_to_a_silent_static_result(self):
        a = self.app
        self.click("ground_launch")
        for key in ("animated_background", "cinematic_combat"):
            a.settings[key] = False
            with patch.object(a.audio, "play_effect") as sound:
                a.ground_replay.restart(a.time)
                a.time += 2
                a.render()
                self.assertTrue(a.ground_replay.finished)
                self.assertNotIn("ground_replay", [b.key for b in a.buttons])
                frame = pg.image.tobytes(a.canvas, "RGB")
                a.time += 5
                a.render()
                self.assertEqual(frame, pg.image.tobytes(a.canvas, "RGB"))
                sound.assert_not_called()
            a.settings[key] = True

    def test_queued_equal_reports_start_at_zero_and_menu_time_is_ignored(self):
        a = self.app
        self.click("ground_launch")
        first = a.ground_replay
        second = replace(first.report)
        a.ground_reports.append(second)
        a.time += 1
        a.render()
        a.go("info")
        a.time += 20
        a.go("ground")
        a.render()
        self.assertAlmostEqual(first.elapsed, 1)
        self.click("ground_continue")
        self.assertIs(a.ground_replay.report, second)
        self.assertEqual(a.ground_replay.elapsed, 0)
        self.assertEqual(a.ground_reports, [second])
        self.assertFalse(a.ground_replay.paused)
        self.click("ground_skip")
        self.assertTrue(a.ground_replay.finished)

    def test_high_scale_controls_and_casualty_log_pages(self):
        a = self.app
        a.settings["ui_scale"] = 175
        for size in ((1280, 800), (800, 1100), (1440, 900)):
            a.window = pg.display.set_mode(size)
            a.render()
            self.assertEqual(a.canvas.pixel_size, size)
            for button in a.buttons:
                self.assertTrue(a.window.get_rect().contains(a.canvas.rect(button.rect)), button.key)
                self.assertFalse(any(button.rect.colliderect(b.rect) for b in a.buttons if b is not button))
        self.click("ground_rules")
        self.assertIsNotNone(a.dialog)
        self.key(pg.K_ESCAPE)
        self.click("ground_launch")
        a.ground_reports = [
            replace(
                report(10000, 10000),
                system_id=a.ground_replay.report.system_id,
                planet_id=a.ground_replay.report.planet_id,
            )
        ]
        a.go("ground")
        a.render()
        self.click("ground_skip")
        self.click("ground_log")
        self.click("ground_next")
        self.assertEqual(a.ground_page, 1)
        self.click("ground_previous")
        self.assertEqual(a.ground_page, 0)

    def test_timing_of_sound_cues_and_disabled_sound(self):
        a = self.app
        self.click("ground_launch")
        a.settings["sound"] = True
        with patch.object(a.audio, "play_effect") as sound:
            a.time += 1.3
            a.render()
            a.render()
            sound.assert_called_once_with("launch", True)
            a.settings["sound"] = False
            a.time += 2.1
            a.render()
            self.assertEqual(sound.call_count, 1)

    def test_only_occupation_changes_the_flag_including_unopposed_landings(self):
        a = self.app
        sides = ground_view.faction(a, "player"), ground_view.faction(a, "rival")
        for cause, winner in (
            ("tomb", 0),
            ("invasion", 0),
            ("raid", 1),
            ("mothership_raid", 1),
            ("boarding", 0),
        ):
            battle = replace(report(16, 0), cause=cause)
            with self.subTest(cause=cause), patch.object(ground_scene, "flag") as flag:
                ground_scene.draw(
                    pg.Surface((840, 292)), battle, sides, "Ice", "test", clock.duration(battle)
                )
                self.assertIs(flag.call_args.args[1], sides[winner])
        battle = replace(report(16, 0), cause="raid", colony_razed=True)
        with patch.object(ground_scene, "flag") as flag:
            ground_scene.draw(pg.Surface((840, 292)), battle, sides, "Desert", "test", clock.duration(battle))
            flag.assert_not_called()
