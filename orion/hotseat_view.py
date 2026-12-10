"""Setup and the privacy boundary between local players."""
from dataclasses import dataclass

import pygame as pg

from . import hotseat, hotseat_commands as commands
from .branding import draw_game_brand
from .empires import PLAYER, RIVAL
from .model import RuleError, SaveError
from .races import RACES
from .ui import GOLD, INK, MUTED, panel, paragraph, text


@dataclass
class Setup:
    first: str
    second: str
    picking_second: bool = True
    conditions: tuple = ("conquest",)
    fog_of_war: bool = True


def setup(app):
    first = app.race_id
    second = "skirr" if first != "skirr" else "terran"
    app.local_setup = Setup(first, second)
    app.second_empire = RACES[second].default_empire
    app.rival_count = 0
    app.choose_race(second)
    app.go("race_select")


def previous(app):
    options = app.local_setup
    if options.picking_second:
        app.local_setup = None
        app.choose_race(options.first)
    else:
        options.picking_second = True
        app.choose_race(options.second)
    app.go("race_select")


def galaxy_options(app):
    options = app.local_setup
    if options:
        if app.second_empire == RACES[options.second].default_empire:
            app.second_empire = RACES[app.race_id].default_empire
        options.second = app.race_id
        options.picking_second = False
        app.choose_race(options.first)
    app.go("setup")


def start(app):
    options = app.local_setup
    try:
        count = len(RACES)-2 if app.rival_count == "all" else app.rival_count
        game = hotseat.new_campaign(options.first, options.second, app.size, count,
                                    int(app.seed) if app.seed else None, first_name=app.empire,
                                    second_name=app.second_empire, with_encounters=app.with_encounters,
                                    victory_conditions=options.conditions, fog_of_war=options.fog_of_war)
    except (ValueError, SaveError) as error:
        app.toast(str(error), True)
        return
    app.local_setup = None
    app.game = game
    cover(app)
    app.save_game(autosave=True)


def clear_private_controls(app):
    app.reset_empire_view()
    app.reset_fleet_view()
    app.reset_ground_view()
    app.reset_combat_view()
    app.design_campaign = None
    app.new_design()
    app.colony_slot = None
    app.colony_build_page = app.colony_catalog_page = app.production_page = 0
    app.catalog_page = app.ship_catalog_page = app.news_page = 0
    app.rival_id = RIVAL
    app.info_category, app.info_article = "basics", "welcome"
    app.info_page = app.info_scroll = 0
    app.dialog = None
    app.notice, app.notice_error, app.notice_until, app.saved_until = "", False, 0, 0
    app.technology_regions.clear()
    app.module_regions.clear()
    app.production_info_regions.clear()
    app.turn_generation += 1


def lock(app):
    app.game = commands.canonical(app.game)
    app.game.hotseat.waiting = True
    clear_private_controls(app)
    app.campaign_view = "hotseat_handoff"


def cover(app):
    lock(app)
    app.go("hotseat_handoff")


def reveal(app):
    if app.screen != "hotseat_handoff" or app.game.result or not app.game.hotseat.waiting:
        return
    hotseat.ready(app.game)
    if app.game.hotseat.active == RIVAL:
        app.game = commands.other_perspective(app.game)
    commands.select_saved_location(app.game)
    app.turn_generation += 1
    app.go("galaxy")
    app.show_first_contact()


def draw_handoff(app):
    game = app.game
    panel(app.canvas, (320, 220, 800, 440))
    draw_game_brand(app.canvas, pg.Rect(522, 249, 396, 74), "LOCAL HOT SEAT")
    if game.result:
        winner = game.result.winner
        text(app.canvas, "Campaign complete", (370, 371), 38, INK, "title")
        from .victory import CONDITION_NAMES
        reason = CONDITION_NAMES.get(game.result.condition, game.result.condition)
        message = (f"{game.empire_name_for(winner)} wins · {reason}." if winner else
                   "Both human civilizations have been eliminated." if game.result.condition == "elimination"
                   else "The campaign ended in a draw.")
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
    if app.turn_busy or app.game.hotseat.waiting:
        return
    owner = app.game.hotseat.active
    app.turn_busy = True
    try:
        if owner == RIVAL or RIVAL not in hotseat.living_seats(app.game):
            # Present a fresh neutral frame before doing any work on a large galaxy.
            app.go("hotseat_processing")
            app.notice_error = False
            app.render()
            app.present()
        state = commands.canonical(app.game)
        app.game = hotseat.finish_seat(state, owner)
        cover(app)
        app.save_game(autosave=True)
    except RuleError as error:
        app.go("galaxy")
        app.toast(str(error), True)
    finally:
        app.turn_busy = False
        app.pressed = None
        app.render()
        app.present()
        pg.event.clear((pg.KEYDOWN, pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP, pg.MOUSEWHEEL))


def handle_key(app, event):
    if app.dialog or app.screen != "hotseat_handoff" or event.type != pg.KEYDOWN:
        return False
    if getattr(event, "repeat", False) and event.key in (pg.K_e, pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
        return True
    if event.key == pg.K_F5:
        app.save_game()
    elif event.key == pg.K_ESCAPE:
        app.to_menu()
    else:
        return False
    return True
