"""Stream the opening, studio credit and sunrise into the interactive title screen."""

import logging
import time
from itertools import chain
from pathlib import Path

import pygame as pg

from .title_screen import MenuReveal, preload_menu

MOVIE = Path(__file__).resolve().parents[1] / "assets" / "video" / "intro.mp4"
# Seconds on the bundled film's timeline. Atlas begins on a seekable keyframe.
MUSIC_CUE = 10.0
STUDIO_CUE = 11.6
MENU_CUE = 13.3


def _soundtrack(av, path, volume):
    """Buffer just the short soundtrack, in the mixer's actual PCM format."""
    config = pg.mixer.get_init()
    if not volume or not config:
        return None
    rate, sample_format, channels = config
    if sample_format != -16 or channels not in (1, 2):
        return None
    try:
        with av.open(str(path)) as source:
            if not source.streams.audio:
                return None
            layout = "stereo" if channels == 2 else "mono"
            convert = av.AudioResampler(format="s16", layout=layout, rate=rate)
            pcm = bytearray()
            # A final None flushes any buffered samples from the resampler.
            for frame in chain(source.decode(audio=0), [None]):
                for part in convert.resample(frame):
                    # Planes may end with alignment bytes. Only play actual samples.
                    pcm.extend(memoryview(part.planes[0])[:part.samples * channels * 2])
        sound = pg.mixer.Sound(buffer=pcm)
        sound.set_volume(volume / 100)
        return sound
    except (av.error.FFmpegError, OSError, ValueError, pg.error):
        return None  # The picture can still play without audio.


def _wait_for_frame(app, deadline):
    """Consume skip input here so it cannot also activate a menu button."""
    while True:
        skip = False
        for event in pg.event.get():
            if event.type == pg.QUIT:
                app.quit_now()
                return False
            if event.type == pg.KEYDOWN:
                if event.key == pg.K_F11:
                    app.toggle_setting("fullscreen")
                else:
                    skip = True
            if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                skip = True
        if skip:
            return False
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            return True
        time.sleep(min(remaining, .008))


def _image(frame, size):
    """Expose the decoded image without including FFmpeg's row padding."""
    scaled = frame.reformat(width=size[0], height=size[1], format="bgra")
    plane = scaled.planes[0]
    image = pg.image.frombuffer(plane, (plane.line_size // 4, size[1]), "BGRA")
    return image.subsurface((0, 0, *size))


def _present(window, frame):
    """Fit the movie to the current window independently of UI scale."""
    rect = pg.Rect(0, 0, frame.width, frame.height).fit(window.get_rect())
    if not rect.width or not rect.height:
        return
    window.fill("black")
    window.blit(_image(frame, rect.size), rect.topleft)
    pg.display.flip()


def _present_menu(app, frame, elapsed):
    # The last frames contain the planet only. Draw the same foreground, at
    # the same resolution and positions, that will accept the player's input.
    if app.screen != "menu":
        app.go("menu")
    app.menu_reveal = MenuReveal(_image(frame, (frame.width, frame.height)), elapsed)
    app.render()
    app.present()


def _studio_sound(sound):
    """Cut the same PCM at the chapter boundary when the player skips the film."""
    rate, _, channels = pg.mixer.get_init()
    offset = round(rate * STUDIO_CUE) * channels * 2
    tail = sound.get_raw()[offset:]
    if tail:
        clip = pg.mixer.Sound(buffer=tail)
        clip.set_volume(sound.get_volume())
        return clip


def _play_stream(app, source, stream, sound):
    interval = 1 / float(stream.average_rate or 30)
    preload_menu(app)
    channel = None
    music_cued = False
    frames = source.decode(stream)
    start = None
    seek_to = 0.0
    try:
        while (frame := next(frames, None)) is not None:
            stamp = frame.time
            if stamp is None or stamp < seek_to:
                continue
            if start is None:
                start = time.perf_counter() - stamp
                if sound is not None:
                    channel = sound.play(fade_ms=35 if seek_to else 0)
            deadline = start + stamp
            if not _wait_for_frame(app, deadline):
                if not app.running:
                    return
                if stamp >= STUDIO_CUE:
                    if app.screen != "menu":
                        app.go("menu")
                    return
                # One tap skips just the film. Resume on the animated Atlas
                # keyframe with its corresponding sound, without decoding ahead.
                if channel is not None:
                    channel.stop()
                    channel = None
                if sound is not None:
                    sound = _studio_sound(sound)
                seek_to = STUDIO_CUE
                source.seek(round(seek_to / stream.time_base), stream=stream)
                frames = source.decode(stream)
                start = None
                continue
            if not music_cued and stamp >= MUSIC_CUE:
                # The MP4 contains only the score and accents. The normal
                # music stream fades in here and keeps its position in-game.
                app.audio.apply_music(app.settings["music"], app.settings["music_volume"])
                music_cued = True
            if time.perf_counter() < deadline + interval:
                if stamp < MENU_CUE:
                    _present(app.window, frame)
                else:
                    _present_menu(app, frame, stamp - MENU_CUE)
        if start is not None:
            _wait_for_frame(app, deadline + interval)
            if app.running and stamp >= MENU_CUE and app.screen != "menu":
                app.go("menu")
    finally:
        if channel is not None:
            channel.stop()
        app.menu_reveal = None


def play(app):
    """Return whether the movie played or the player skipped it."""
    try:
        import av
    except (ImportError, OSError):
        logging.getLogger(__name__).warning(
            "Opening film skipped. To install PyAV, run python -m pip install -r requirements.txt"
        )
        return False

    cursor = pg.mouse.set_visible(False)
    try:
        with av.open(str(MOVIE)) as source:
            if not source.streams.video:
                return False
            stream = source.streams.video[0]
            volume = app.settings["music_volume"] if app.audio.ready and app.settings["music"] else 0
            sound = _soundtrack(av, MOVIE, volume)
            _play_stream(app, source, stream, sound)
            return True
    except (av.error.FFmpegError, OSError, ValueError, pg.error) as error:
        logging.getLogger(__name__).warning("Opening film skipped: %s", error)
        return False
    finally:
        pg.mouse.set_visible(cursor)


def replay(app):
    """Reuse the opening and its skip controls without leaving the current campaign."""
    volume = app.settings["music_volume"]
    app.audio.apply_music(False, volume)
    try:
        if not play(app):
            app.toast("Intro unavailable. Check the game video and PyAV installation.", error=True)
    finally:
        # The regular cue resumes the track during the movie. Early skips and
        # playback failures may return before the cue was reached.
        if app.running:
            app.audio.apply_music(app.settings["music"], volume)
            app.clock.tick()
