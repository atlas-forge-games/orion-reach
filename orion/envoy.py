"""One bounded video decoder and a presentation clock for a diplomatic audience."""

from dataclasses import dataclass, field

import pygame as pg

from . import diplomacy, first_contact
from .personalities import diplomatic_reply
from .ui import ASSETS

FPS = 24
IDLE = 144
GESTURE = 48

# Normal conversation is independent of the one-time greeting in Personalities.
LINES = {
    "terran": (
        "Welcome back. What can we do for each other?",
        "Our people are listening. Choose your words carefully.",
        "We have a deal. I'll send the terms to our ministers.",
        "I can't ask our people to accept those terms.",
    ),
    "kharuun": (
        "Speak, envoy. What shall we build together?",
        "Trust is stone. You have chipped away a great deal of it.",
        "Then let this be the first stone of something lasting.",
        "We will not lay a foundation on uncertain ground.",
    ),
    "aelari": (
        "The currents bring us news of your worlds. Tell us more.",
        "These waters are troubled. What brings you here?",
        "Our currents run together. We accept.",
        "Your proposal runs against the tide.",
    ),
    "lithar": (
        "Our architects have set aside time for you.",
        "Even mountains remember a fracture.",
        "The terms are sound. We will carve them in stone.",
        "We find a fracture in your terms. We decline.",
    ),
    "wanderers": (
        "Our paths cross again. What news travels with you?",
        "We keep our distance for good reason.",
        "Then we travel this stretch of the journey together.",
        "Our paths must remain apart for now.",
    ),
    "nexus": (
        "Channel open. State the purpose of this exchange.",
        "Your record warrants caution. Proceed.",
        "Both populations stand to gain. Agreement recorded.",
        "Projected gains are insufficient. Proposal declined.",
    ),
    "aetheri": (
        "We hear the pattern of your thoughts. Speak freely.",
        "Your signal carries a discordant note.",
        "Our voices are in harmony. We agree.",
        "We cannot join our voices to yours.",
    ),
    "xenonflora": (
        "We have grown a quiet place for this meeting.",
        "The roots between us run shallow.",
        "Your offer has taken root.",
        "The soil is not yet ready for this seed.",
    ),
    "varkesh": (
        "The clans will hear you. Make it worth their time.",
        "Our patience wears thin.",
        "We shall honor our word. Mind that you honor yours.",
        "The clans refuse your terms.",
    ),
    "concord": (
        "Many minds attend you. Speak to us as one.",
        "The collective remembers what you have done.",
        "The voices agree. We accept.",
        "No consensus supports your terms.",
    ),
    "serevan": (
        "Our peoples have gathered to hear your proposal.",
        "Several delegations have raised objections to this meeting.",
        "The delegations have voted in favor. We accept.",
        "We could not bring the delegations to agreement.",
    ),
    "skirr": ("The brood hungers. Your words will not feed it.",) * 4,
    "remnant": (
        "We remember your last visit. What do you seek now?",
        "We remember every slight. Speak.",
        "Let it be inscribed in the archives.",
        "We have seen where this path leads. We decline.",
    ),
}


class Film:
    """Decode only the active scene. All keyframes lie on two-second boundaries."""

    def __init__(self, race):
        self.race = race
        self.container = None
        self.failed = False
        self.image = None
        self.index = -1
        self.scaled = None

    def close(self):
        if self.container is not None:
            self.container.close()
        self.container = self.image = self.scaled = self.frames = self.stream = None
        self.index = -1

    def get(self, index, size):
        if self.failed:
            return None
        try:
            if self.container is None:
                import av

                self.container = av.open(str(ASSETS / "envoys" / f"{self.race}.mp4"))
                self.stream = self.container.streams.video[0]
                self.stream.codec_context.thread_count = 2
                self.frames = iter(self.container.decode(self.stream))
            if self.index != index:
                # A reply can start a few frames ahead but still sit on the
                # next keyframe. Skip the unused tail of the idle loop.
                next_group = index // GESTURE > self.index // GESTURE
                if index < self.index or (next_group and index - self.index > 3):
                    self.container.seek(round(index / FPS / self.stream.time_base), stream=self.stream)
                    self.frames = iter(self.container.decode(self.stream))
                while True:
                    frame = next(self.frames)
                    self.index = round(frame.pts * frame.time_base * FPS)
                    if self.index >= index:
                        break
                self.image = frame
                self.scaled = None
            if self.scaled is None or self.scaled.get_size() != size:
                # Have the video scaler output display-sized pixels directly. A PyAV
                # row may have padding even if the source clip had an even width.
                raw = self.image.reformat(
                    width=size[0], height=size[1], format="bgra", interpolation="BILINEAR"
                )
                plane = raw.planes[0]
                surface = pg.image.frombuffer(plane, (plane.line_size // 4, raw.height), "BGRA")
                surface.set_alpha(None)
                self.scaled = surface.subsurface((0, 0, *size))
            return self.scaled
        except (ImportError, OSError, ValueError, IndexError, StopIteration, pg.error, BufferError):
            # A damaged or absent optional clip must never lock a campaign in first contact.
            self.close()
            self.failed = True
            return None


@dataclass
class Transmission:
    game: object
    owner: str
    mode: str
    last: float
    elapsed: float = 0.0
    response_time: float = -10.0
    reaction: int = 0
    line: str = ""
    status: str = ""
    selection: str = ""
    film: Film = field(init=False)
    backdrop: pg.Surface | None = field(default=None, init=False, repr=False)
    backdrop_key: tuple | None = field(default=None, init=False)

    def __post_init__(self):
        self.film = Film(self.game.opponents[self.owner].race_id)

    @property
    def race(self):
        return self.film.race

    def tick(self, app):
        dt = max(0.0, app.time - self.last)
        self.last = app.time
        if not app.settings["animated_background"]:
            return 0.0, 0
        if app.screen in ("contact", "diplomacy") and not app.dialog:
            self.elapsed += dt
        n = int((self.elapsed - self.response_time) * FPS)
        if self.reaction and 0 <= n < GESTURE:
            index = IDLE + (GESTURE if self.reaction < 0 else 0) + n
        else:
            index = (n - GESTURE) % IDLE if self.reaction else int(self.elapsed * FPS) % IDLE
        return self.elapsed, index

    def opening(self):
        state = self.game.diplomacy_between("player", self.owner)
        if self.game.human_controls(self.owner):
            if state.proposal:
                if state.proposal.sender == "player":
                    return "Your proposal is awaiting their decision."
                return "This player has sent you a proposal."
            return "This player will receive your proposals on their turn."
        if self.race == "skirr":
            return LINES[self.race][0]
        if state.at_war:
            return "We are at war. Have you come to discuss peace?"
        if state.relations < 0:
            return LINES[self.race][1]
        if self.race == "kharuun" and state.trade_active and not state.research_active:
            return "Our ships carry your goods. Shall they carry your scholars as well?"
        return LINES[self.race][0]

    def negotiated(self, proposal, message, decision):
        """Handle a completed negotiation without guessing the result from translated text."""
        state = self.game.diplomacy_between("player", self.owner)
        if decision is not None:
            self.respond(proposal.kind, message, decision)
            if not self.game.human_controls(self.owner):
                self.line = "We welcome your answer." if decision else "We hear your refusal."
        elif proposal.kind == "peace":
            self.respond(proposal.kind, message, not state.at_war)
        elif proposal.kind == "territory":
            accepted = any(
                p.promisor == self.owner and p.beneficiary == "player" and p.system_id == proposal.system_id
                for p in state.territorial_promises
            )
            self.respond(proposal.kind, message, accepted)

    def respond(self, action, message, accepted=None):
        """Read the actual outcome after the rules have committed it, including deferred human offers."""
        state = self.game.diplomacy_between("player", self.owner)
        self.selection = ""
        self.response_time = self.elapsed
        self.status = message
        human = self.game.human_controls(self.owner)
        if human:
            self.reaction = 0
            if state.proposal and state.proposal.sender == "player":
                self.line = "Proposal sent. Awaiting their decision."
                self.status = f"Reply due before turn {state.proposal.expires_turn}."
            else:
                self.line = message
                self.status = ""
        elif accepted is not None or action in diplomacy.TREATIES:
            if accepted is None:
                accepted = getattr(state, action + "_active")
            self.reaction = 1 if accepted else -1
            reply = diplomatic_reply(
                self.game, self.owner, action + ("_accepted" if accepted else "_declined")
            )
            self.line = reply or LINES[self.race][2 if accepted else 3]
        else:
            self.reaction = -1
            self.line = diplomatic_reply(self.game, self.owner, action) or (
                "So it is war. We will remember this day."
                if action == "declare_war"
                else "You have ended our agreement. We will remember."
            )


def live(app):
    channel = getattr(app, "transmission", None)
    return bool(
        channel
        and channel.mode == "live"
        and channel.game is app.game
        and channel.owner == app.rival_id
        and channel.owner in app.game.opponents
        and first_contact.known(app.game, "player", channel.owner)
    )


def disconnect(app):
    if getattr(app, "transmission", None):
        app.transmission.film.close()
        app.transmission.backdrop = None
        app.transmission = None


def connect(app, owner, mode="live"):
    if owner not in first_contact.known_opponents(app.game):
        return
    disconnect(app)
    app.transmission = Transmission(app.game, owner, mode, app.time)
    if mode == "live":
        app.rival_id = owner
        app.rival_page = 0
        app.focus = "audience_contacts"
        app.buttons = []
        app.pressed = None


def back(app):
    channel = app.transmission
    if channel.selection:
        app.focus = "audience_" + channel.selection
        channel.selection = ""
    else:
        disconnect(app)
        app.focus = "diplomacy_audience"
    app.buttons = []
    app.pressed = None
