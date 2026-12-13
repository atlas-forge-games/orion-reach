"""Presentation clock for an already resolved, immutable ground battle."""

from dataclasses import dataclass

from .victory import InvasionReport

DEPLOY = 2.45
AFTERMATH = 1.65
IMPACT = 0.62


def interval(report):
    """Show every exchange in short battles. Bound the total time for large armies."""
    return min(1.16, 5.8 / max(1, len(report.rounds)))


def ceasefire(report):
    return DEPLOY + len(report.rounds) * interval(report)


def duration(report):
    return ceasefire(report) + AFTERMATH


def survivors(report, completed):
    if completed == 0:
        return report.attack, report.garrison + report.militia
    row = report.rounds[completed - 1]
    return row.attackers, row.defenders


def completed_rounds(report, elapsed):
    position = (elapsed - DEPLOY) / interval(report)
    return min(len(report.rounds), max(0, int(position + 1 - IMPACT + 1e-8)))


def animations_enabled(app):
    return app.settings["cinematic_combat"] and app.settings["animated_background"]


@dataclass
class Playback:
    report: InvasionReport
    last_time: float
    elapsed: float = 0.0
    paused: bool = False
    log_open: bool = False
    idle: float = 0.0

    @property
    def finished(self):
        return self.elapsed >= duration(self.report)

    def skip(self):
        self.elapsed = duration(self.report)
        self.paused = False

    def restart(self, now):
        self.last_time = now
        self.elapsed = 0.0
        self.paused = False
        self.log_open = False
        self.idle = 0.0

    def toggle_pause(self, now):
        self.last_time = now
        self.paused = not self.paused

    def tick(self, app):
        dt = max(0.0, app.time - self.last_time)
        self.last_time = app.time
        if not animations_enabled(app):
            self.skip()
            self.idle = 0.0
            return
        if self.paused or app.dialog or app.screen != "ground":
            return
        if self.finished:
            self.idle += dt
            return
        before = self.elapsed
        self.elapsed = min(duration(self.report), before + dt)
        if not app.settings["sound"]:
            return
        previous = completed_rounds(self.report, before)
        current = completed_rounds(self.report, self.elapsed)
        cue = None
        if current > previous:
            cue = "explosion" if current == len(self.report.rounds) else "impact"
        elif before < 1.05 <= self.elapsed:
            cue = "shield" if self.report.cause == "tomb" else "launch"
        elif before < DEPLOY + current * interval(self.report) <= self.elapsed and current < len(
            self.report.rounds
        ):
            cue = "heavy_beam"
        if cue:
            app.audio.play_effect(cue, True)


def enter(app):
    """Resuming from a menu retains the clock. Each queued report has its own identity."""
    if not app.ground_reports:
        app.ground_replay = None
        return
    report = app.ground_reports[0]
    if app.ground_replay is None or app.ground_replay.report is not report:
        app.ground_replay = Playback(report, app.time)
    app.ground_replay.last_time = app.time
    if not animations_enabled(app):
        app.ground_replay.skip()
