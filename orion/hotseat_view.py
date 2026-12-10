"""Setup and the privacy boundary between local players."""
from dataclasses import dataclass

import pygame as pg

from . import hotseat
from .branding import draw_game_brand
from .empires import PLAYER, RIVAL
from .model import GALAXY_SIZES, RuleError, SaveError
from .race_art import draw_race_portrait
from .races import RACES
from .ui import CYAN, GOLD, INK, MUTED, panel, paragraph, text


@dataclass
class Setup:
    first: str = "terran"
    second: str = "skirr"
    size: str = "Standard"
    computers: int = 0

    def change_race(self, field, direction):
        other = self.second if field == "first" else self.first
        choices = [rid for rid in RACES if rid != other]
        current = choices.index(getattr(self, field))
        setattr(self, field, choices[(current+direction) % len(choices)])


def setup(app):
    app.local_setup = Setup()
    app.go("hotseat_setup")


def draw_setup(app):
    options = app.local_setup
    app.chrome("LOCAL HOT SEAT", lambda: app.go("race_select"))
    text(app.canvas, "Two players, one galaxy", (64, 194), 40, INK, "title")
    text(app.canvas, "Each player gives orders in private. The galaxy advances after both finish.",
         (66, 252), 18, MUTED)
    for index, field in enumerate(("first", "second")):
        x = 64 + 665*index
        race = RACES[getattr(options, field)]
        panel(app.canvas, (x, 310, 646, 264))
        draw_race_portrait(app.canvas, race.id, (x+24, 338, 132, 132))
        text(app.canvas, f"PLAYER {index+1}", (x+180, 341), 14, GOLD, "mono")
        text(app.canvas, race.name, (x+178, 379), 28, INK, "title")
        paragraph(app.canvas, race.focus, (x+180, 428), 428, 17, MUTED, 23)
        for j, (label, step) in enumerate((("← Previous", -1), ("Next →", 1))):
            app.button(f"hs_{field}_{j}", label, (x+24+j*296, 495, 284, 54),
                       lambda f=field, d=step: options.change_race(f, d))
    text(app.canvas, "Galaxy size", (66, 603), 19, INK)
    for i, size in enumerate(GALAXY_SIZES):
        app.button("hs_size_"+size, size, (64+i*183, 642, 173, 52),
                   lambda s=size: setattr(options, "size", s), "tab_active" if size == options.size else "tab")
    text(app.canvas, "Additional computer empires", (745, 603), 19, INK)
    maximum = len(RACES)-2
    for i, step in enumerate((-1, 1)):
        app.button(f"hs_ai_{i}", "−" if step < 0 else "+", (746+i*184, 642, 64, 52),
                   lambda d=step: setattr(options, "computers", options.computers+d),
                   enabled=0 <= options.computers+step <= maximum)
    text(app.canvas, str(options.computers), (851, 656), 20, CYAN, "mono")
    text(app.canvas, "Conquest victory  ·  Fog of war  ·  Automatic fleet battles", (66, 747), 17, MUTED)
    app.button("hs_begin", "Begin hot-seat campaign", (930, 805, 446, 60), lambda: start(app), "primary")


def start(app):
    options = app.local_setup
    try:
        game = hotseat.new_campaign(options.first, options.second, options.size, options.computers)
    except (RuleError, SaveError) as error:
        app.toast(str(error), True)
        return
    app.game = game
    app.reset_empire_view()
    app.reset_fleet_view()
    app.reset_combat_view()
    app.reset_ground_view()
    cover(app)
    app.save_game(autosave=True)


def cover(app):
    """Drop all private hit targets and transient state before handing off."""
    app.game.hotseat.waiting = True
    app.local_commands = None
    app.campaign_view = "hotseat_handoff"
    app.dialog = None
    app.notice, app.notice_error, app.notice_until, app.saved_until = "", False, 0, 0
    app.turn_generation += 1
    app.go("hotseat_handoff")


def reveal(app):
    from .hotseat_commands import Commands
    if app.screen != "hotseat_handoff" or app.game.result:
        return
    hotseat.ready(app.game)
    app.local_commands = Commands(app)
    app.turn_generation += 1
    app.go("hotseat_play")


def draw_handoff(app):
    game = app.game
    panel(app.canvas, (320, 220, 800, 440))
    draw_game_brand(app.canvas, pg.Rect(522, 249, 396, 74), "LOCAL HOT SEAT")
    if game.result:
        winner = game.result.winner
        text(app.canvas, "Campaign complete", (370, 371), 38, INK, "title")
        message = (f"{game.empire_name_for(winner)} wins by conquest." if winner else
                   "Both human civilizations have been eliminated." if game.result.condition == "elimination"
                   else "No civilization survived.")
        paragraph(app.canvas, message, (372, 438), 700, 22, MUTED, 30)
    else:
        owner = game.hotseat.active
        number = 1 if owner == PLAYER else 2
        text(app.canvas, f"TURN {game.turn}   ·   PLAYER {number}", (372, 365), 16, GOLD, "mono")
        text(app.canvas, f"Pass to {game.empire_name_for(owner)}", (370, 411), 34, INK, "title")
        app.button("hs_ready", f"Ready, Player {number}", (372, 514, 696, 60),
                   lambda: reveal(app), "primary")
    app.button("hs_cover_save", "Save game", (371, 592, 335, 46), app.save_game)
    app.button("hs_cover_menu", "Main menu", (730, 592, 338, 46), app.to_menu)


def finish(app):
    if app.screen != "hotseat_play" or app.turn_busy or app.game.hotseat.waiting:
        return
    owner = app.game.hotseat.active
    app.turn_busy = True
    try:
        if owner == RIVAL or RIVAL not in hotseat.living_seats(app.game):
            # A large simulation can take time. Cover the outgoing player's map
            # immediately, before the next person takes the keyboard.
            app.go("hotseat_processing")
            app.notice_error = False
            app.render()
            app.present()
        app.game = hotseat.finish_seat(app.game, owner)
        cover(app)
        app.save_game(autosave=True)
    except RuleError as error:
        app.go("hotseat_play")
        app.toast(str(error), True)
    finally:
        app.turn_busy = False


def handle_key(app, event):
    if app.dialog or app.screen not in ("hotseat_play", "hotseat_handoff") or event.type != pg.KEYDOWN:
        return False
    if getattr(event, "repeat", False) and event.key in (pg.K_e, pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
        return True
    if event.key == pg.K_F5:
        app.save_game()
    elif event.key == pg.K_e and app.screen == "hotseat_play":
        finish(app)
    elif event.key == pg.K_ESCAPE:
        if app.screen == "hotseat_play":
            cover(app)
        else:
            app.to_menu()
    else:
        return False
    return True
