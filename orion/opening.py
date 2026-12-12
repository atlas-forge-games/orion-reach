"""One-shot opening movie, played in the existing game window before the studio credit."""

from itertools import chain
import logging
from pathlib import Path
import time

import pygame as pg


MOVIE = Path(__file__).resolve().parents[1] / "assets" / "video" / "intro.mp4"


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
    """Consume skip input here so it can't also dismiss the studio credit."""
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


def _present(window, frame):
    """Fit the movie to the current window independently of UI scale."""
    rect = pg.Rect(0, 0, frame.width, frame.height).fit(window.get_rect())
    if not rect.width or not rect.height:
        return
    scaled = frame.reformat(width=rect.width, height=rect.height, format="bgra")
    plane = scaled.planes[0]
    # FFmpeg may pad rows for odd window sizes. Crop that padding at blit time.
    image = pg.image.frombuffer(plane, (plane.line_size // 4, rect.height), "BGRA")
    window.fill("black")
    window.blit(image, rect.topleft, (0, 0, *rect.size))
    pg.display.flip()


def play(app):
    """Stream video at source cadence, leaving the mixer free for the game afterwards."""
    try:
        import av
    except (ImportError, OSError):
        logging.getLogger(__name__).warning(
            "Opening film skipped. To install PyAV, run python -m pip install -r requirements.txt"
        )
        return

    channel = None
    cursor = pg.mouse.set_visible(False)
    try:
        with av.open(str(MOVIE)) as source:
            if not source.streams.video:
                return
            stream = source.streams.video[0]
            interval = 1 / float(stream.average_rate or 30)
            volume = app.settings["music_volume"] if app.audio.ready and app.settings["music"] else 0
            sound = _soundtrack(av, MOVIE, volume)
            start = None
            for index, frame in enumerate(source.decode(stream)):
                if start is None:
                    start = time.perf_counter()
                    if sound is not None:
                        channel = sound.play()
                # The bundled clip has a constant frame rate. A slow display can
                # skip late pictures without slowing the movie or delaying audio.
                deadline = start + index * interval
                if not _wait_for_frame(app, deadline):
                    return
                if time.perf_counter() < deadline + interval:
                    _present(app.window, frame)
            if start is not None:
                _wait_for_frame(app, deadline + interval)
    except (av.error.FFmpegError, OSError, ValueError, pg.error) as error:
        logging.getLogger(__name__).warning("Opening film skipped: %s", error)
    finally:
        if channel is not None:
            channel.stop()
        pg.mouse.set_visible(cursor)
