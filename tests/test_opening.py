"""Opening film, studio credit and title menu on SDL's in-memory display."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import av
import pygame as pg

from orion import opening
from orion.app import App
from orion.branding import SPLASH_SECONDS


class OpeningTests(unittest.TestCase):
    def setUp(self):
        pg.quit()
        self.addCleanup(pg.quit)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def app(self, **kw):
        app = App(self.root, **kw)
        self.addCleanup(app.audio.close)
        pg.event.clear()
        return app

    def test_bundled_film_and_mix(self):
        self.app()
        with av.open(str(opening.MOVIE)) as movie:
            track = movie.streams.video[0]
            self.assertEqual((track.codec_context.width, track.codec_context.height), (1920, 1080))
            self.assertEqual((track.frames, track.average_rate), (435, 30))
            self.assertEqual(movie.duration, 14.5 * av.time_base)
        sound = opening._soundtrack(av, opening.MOVIE, 30)
        self.assertAlmostEqual(sound.get_length(), 14.5, delta=.025)
        self.assertAlmostEqual(sound.get_volume(), .30, delta=.01)
        self.assertIsNone(opening._soundtrack(av, opening.MOVIE, 0))
        studio = opening._studio_sound(sound)
        self.assertAlmostEqual(studio.get_length(), 14.5 - opening.STUDIO_CUE, delta=.025)
        self.assertEqual(studio.get_volume(), sound.get_volume())

    def test_skip_jumps_to_animated_atlas_then_menu_without_click_through(self):
        app = self.app()
        self.assertFalse(app.audio.started)
        phases = []

        def shown(window, frame):
            self.assertTrue(pg.mixer.get_busy())
            phases.append(frame.time)
            if frame.time == 0:
                self.assertFalse(pg.mixer.music.get_busy())
                pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE))
            else:
                self.assertTrue(pg.mixer.music.get_busy())
                pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(250, 435)))

        def on_page():
            self.assertEqual(app.screen, "menu")
            self.assertFalse(pg.mixer.get_busy())
            self.assertTrue(pg.mixer.music.get_busy())
            self.assertIsNone(app.pressed)
            self.assertIsNone(app.menu_reveal)
            self.assertEqual(app.buttons[0].key, "new")
            self.assertTrue(pg.mouse.get_visible())
            app.quit_now()

        with patch.object(opening, "_present", shown), patch.object(app, "present", on_page), \
             patch.object(pg.mixer.music, "play", wraps=pg.mixer.music.play) as music:
            app.run()
        self.assertEqual(phases, [0, opening.STUDIO_CUE])
        music.assert_called_once()

    def test_full_playback_has_one_music_cue_and_no_second_splash(self):
        app = self.app()
        stamps = []
        last_frame = []
        present = app.present

        def shown(window, frame):
            stamps.append(frame.time)
            self.assertEqual(app.audio.started, frame.time >= opening.MUSIC_CUE)

        def on_page():
            self.assertEqual(app.screen, "menu")
            present()
            if app.menu_reveal:
                stamps.append(app.menu_reveal.elapsed + opening.MENU_CUE)
                if app.menu_reveal.elapsed > 1.15:
                    last_frame.append(pg.image.tobytes(app.window, "RGB"))
                return
            self.assertTrue(pg.mixer.music.get_busy())
            self.assertFalse(pg.mixer.get_busy())
            self.assertEqual(last_frame, [pg.image.tobytes(app.window, "RGB")])
            self.assertEqual([b.key for b in app.buttons], ["new", "load", "settings", "quit", "replay", "about"])
            target = app.window_pos(app.buttons[0].rect.center)
            app.process_events([pg.event.Event(k, pos=target, button=1)
                                for k in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP)])
            self.assertEqual(app.screen, "race_select")
            app.quit_now()

        # Decode the entire stream and render its native menu without wall-clock waits.
        with patch.object(opening, "_wait_for_frame", return_value=True), \
             patch.object(opening, "time") as clock, patch.object(opening, "_present", shown), \
             patch.object(app, "present", on_page), \
             patch.object(pg.mixer.music, "play", wraps=pg.mixer.music.play) as music:
            clock.perf_counter.return_value = 0
            app.run()
        self.assertEqual([round(s*30) for s in stamps], list(range(435)))
        music.assert_called_once()

    def test_reveal_resizes_and_leaves_no_overlay_with_music_disabled(self):
        app = self.app()
        app.settings["music"] = False
        app.settings["animated_background"] = False
        original = app.present
        steps = []

        def resize():
            original()
            self.assertFalse(pg.mixer.get_busy())
            self.assertFalse(pg.mixer.music.get_busy())
            if app.menu_reveal is not None:
                steps.append(app.menu_reveal.elapsed)
                if len(steps) == 1:
                    app.window = pg.display.set_mode((1013, 571), pg.RESIZABLE)
                elif len(steps) == 2:
                    self.assertEqual(app.canvas.pixel_size, (1013, 571))
                    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN))
            else:
                self.assertEqual(app.screen, "menu")
                self.assertTrue(pg.mouse.get_visible())
                self.assertEqual(app.buttons[0].key, "new")
                app.quit_now()

        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE))
        with patch.object(opening, "time") as clock, patch.object(app, "present", resize):
            clock.perf_counter.return_value = 100
            # Keep event processing, but remove the presentation deadline.
            wait = opening._wait_for_frame
            with patch.object(opening, "_wait_for_frame", lambda a, _: wait(a, 0)):
                app.run()
        self.assertEqual(len(steps), 2)

    def test_missing_film_preserves_the_timed_fallback_and_fullscreen(self):
        app = self.app()

        def fallback():
            self.assertEqual(app.screen, "splash")
            with patch.object(app, "toggle_setting") as toggle:
                app.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_F11))
                toggle.assert_called_once_with("fullscreen")
            app.time = app.splash_started + SPLASH_SECONDS - .01
            app.update_splash()
            self.assertEqual(app.screen, "splash")
            app.time += .02
            app.update_splash()
            self.assertEqual(app.screen, "menu")
            app.quit_now()

        with patch.object(opening, "MOVIE", self.root / "missing.mp4"), \
             patch.object(app, "present", fallback), self.assertLogs("orion.opening"):
            app.run()

    def test_skip_flag_and_capture_bypass_both_stages(self):
        for args in ({"skip_intro": True}, {"capture": True}):
            with self.subTest(args=args):
                app = self.app(**args)
                self.assertEqual(app.screen, "menu")
                with patch.object(opening, "play") as play, patch.object(app, "present", app.quit_now):
                    app.run()
                play.assert_not_called()

    def test_missing_decoder_and_no_sound_device_are_safe(self):
        with patch.object(pg.mixer, "init", side_effect=pg.error("No device")):
            app = self.app()
        with patch.dict("sys.modules", {"av": None}), self.assertLogs("orion.opening"):
            opening.play(app)
        self.assertTrue(app.running)
        self.assertFalse(app.audio.ready)
        pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1))
        with patch.object(opening, "_soundtrack", wraps=opening._soundtrack) as sound, \
             patch.object(opening, "_present", lambda *_: pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE))):
            opening.play(app)
        self.assertEqual(sound.call_args.args[-1], 0)
        self.assertEqual(app.screen, "menu")

    def test_menu_still_works_if_the_mixer_was_closed(self):
        app = self.app(skip_intro=True)
        app.audio.close()
        pg.mixer.quit()
        with patch.object(app.audio, "click") as stale:
            app.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0))
            stale.play.assert_not_called()
        self.assertEqual(app.screen, "race_select")

    def test_missing_and_broken_movies_do_not_block_the_studio(self):
        app = self.app()
        bad = self.root / "bad.mp4"
        bad.write_bytes(b"partial download")
        for path in (self.root / "missing.mp4", bad):
            with self.subTest(path=path), patch.object(opening, "MOVIE", path):
                opening.play(app)
                self.assertEqual(app.screen, "splash")
                self.assertTrue(pg.mouse.get_visible())
                self.assertFalse(pg.mixer.get_busy())

    def test_click_f11_and_quit_work_during_playback(self):
        app = self.app()
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_F11))
        with patch.object(app, "toggle_setting") as toggle:
            self.assertTrue(opening._wait_for_frame(app, 0))
            toggle.assert_called_once_with("fullscreen")
        pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1))
        self.assertFalse(opening._wait_for_frame(app, 0))
        self.assertTrue(app.running)
        pg.event.post(pg.event.Event(pg.QUIT))
        with patch.object(app, "present") as present:
            app.run()
        present.assert_not_called()
        self.assertFalse(app.running)
        self.assertFalse(pg.mixer.get_busy())

    def test_replay_skips_to_studio_and_returns_to_the_same_campaign_and_music(self):
        from orion.model import new_game

        app = self.app(skip_intro=True)
        app.game = game = new_game(seed=12)
        app.go("system")
        app.go("menu")
        app.render()
        before = game.to_dict()
        target = next(b for b in app.buttons if b.key == "replay")
        position = app.window_pos(target.rect.center)
        frames = []

        def shown(window, frame):
            frames.append(frame.time)
            self.assertEqual(app.audio.paused, frame.time < opening.MUSIC_CUE)
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE))

        with patch.object(opening, "_present", shown), patch.object(opening, "time") as clock, \
                patch.object(pg.mixer.music, "play", wraps=pg.mixer.music.play) as music:
            clock.perf_counter.return_value = 0
            app.process_events([pg.event.Event(k, pos=position, button=1)
                                for k in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP)])
            music.assert_not_called()
        app.render()
        self.assertEqual(frames, [0, opening.STUDIO_CUE])
        self.assertIs(app.game, game)
        self.assertEqual(game.to_dict(), before)
        self.assertEqual((app.screen, app.campaign_view), ("menu", "system"))
        self.assertIsNone(app.pressed)
        self.assertIsNone(app.menu_reveal)
        self.assertTrue(pg.mouse.get_visible())
        self.assertTrue(pg.mixer.music.get_busy())
        self.assertFalse(pg.mixer.get_busy())
        self.assertEqual(app.buttons[0].key, "resume")

    def test_unavailable_replay_keeps_the_menu_and_honors_music_settings(self):
        app = self.app(skip_intro=True)
        with patch.object(opening, "MOVIE", self.root / "missing.mp4"):
            for enabled in (True, False):
                app.settings["music"] = enabled
                app.audio.apply_music(enabled, 30)
                app.focus = "replay"
                app.keyboard_mode = True
                app.render()
                app.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0))
                self.assertEqual(app.screen, "menu")
                self.assertTrue(app.notice_error)
                self.assertIn("Intro unavailable", app.notice)
                self.assertTrue(pg.mouse.get_visible())
                self.assertEqual(pg.mixer.music.get_busy(), enabled)

    def test_native_letterboxing_with_odd_width_and_resizing(self):
        app = self.app()
        frame = av.VideoFrame(160, 90, "rgb24")
        frame.planes[0].update(bytes([255]) * frame.planes[0].buffer_size)
        for size in [(803, 602), (1199, 435), (640, 360)]:
            window = app.window = pg.display.set_mode(size, pg.RESIZABLE)
            opening._present(window, frame)
            fit = pg.Rect(0, 0, 160, 90).fit(window.get_rect())
            self.assertGreater(window.get_at(fit.center).r, 240)
            self.assertGreater(window.get_at((fit.right-1, fit.bottom-1)).r, 240)
            if fit.top:
                self.assertEqual(window.get_at((fit.centerx, fit.top-1)).r, 0)
            if fit.left:
                self.assertEqual(window.get_at((fit.left-1, fit.centery)).r, 0)
