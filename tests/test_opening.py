"""Opening film, studio credit and title menu on SDL's in-memory display."""

import os
from pathlib import Path
import tempfile
import unittest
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
            self.assertEqual((track.frames, track.average_rate), (360, 30))
            self.assertEqual(movie.duration, 12 * av.time_base)
        sound = opening._soundtrack(av, opening.MOVIE, 30)
        self.assertAlmostEqual(sound.get_length(), 12, delta=.025)
        self.assertAlmostEqual(sound.get_volume(), .30, delta=.01)
        self.assertIsNone(opening._soundtrack(av, opening.MOVIE, 0))

    def test_skipping_video_only_advances_to_studio_then_menu(self):
        app = self.app()
        self.assertFalse(app.audio.started)
        phases = []
        show_page = app.present

        def on_frame(window, frame):
            phases.append("film")
            self.assertTrue(pg.mixer.get_busy())
            self.assertFalse(pg.mixer.music.get_busy())
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE))

        def on_page():
            show_page()
            phases.append(app.screen)
            self.assertFalse(pg.mixer.get_busy())
            self.assertTrue(pg.mixer.music.get_busy())
            if app.screen == "splash":
                self.assertEqual(app.time, app.splash_started)
                pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(10, 10)))
            else:
                app.quit_now()

        with patch.object(opening, "_present", on_frame), patch.object(app, "present", on_page):
            app.run()
        self.assertEqual(phases, ["film", "splash", "menu"])
        self.assertTrue(pg.mouse.get_visible())

    def test_silent_film_runs_to_end_and_studio_has_its_own_timer(self):
        app = self.app()
        app.settings["music"] = False
        pts = []

        def shown(window, frame):
            self.assertFalse(pg.mixer.get_busy())
            pts.append(frame.time)

        def after_film():
            self.assertEqual(app.screen, "splash")
            self.assertFalse(pg.mixer.music.get_busy())
            app.time = app.splash_started + SPLASH_SECONDS - .01
            app.update_splash()
            self.assertEqual(app.screen, "splash")
            app.time += .02
            app.update_splash()
            self.assertEqual(app.screen, "menu")
            app.quit_now()

        # Decode the entire real stream without waiting 12 seconds in the suite.
        with patch.object(opening, "_wait_for_frame", return_value=True), \
             patch.object(opening, "time") as clock, patch.object(opening, "_present", shown), \
             patch.object(app, "present", after_film):
            clock.perf_counter.return_value = 0
            app.run()
        self.assertEqual(len(pts), 360)
        self.assertEqual(pts[0], 0)
        self.assertAlmostEqual(pts[-1], 359 / 30)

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
        with patch.object(opening, "_soundtrack", wraps=opening._soundtrack) as sound:
            opening.play(app)
        self.assertEqual(sound.call_args.args[-1], 0)
        self.assertEqual(app.screen, "splash")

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
