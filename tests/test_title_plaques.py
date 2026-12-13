"""Original title assets and the live main menu, including retained focus."""
import struct
from pathlib import Path

import pytest

TITLE = Path(__file__).resolve().parents[1] / "assets" / "title"
LABELS = ("continue", "new-game", "load-game", "settings", "quit")


@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("variant", ("gold", "blue"))
def test_engravings_are_supplied_for_each_real_menu_label(label, variant):
    path = TITLE / f"plaque-{label}-{variant}-v1.png"
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    assert width >= 442 and height >= 66
    assert data[25] == 6  # RGBA; transparent outside the physical button


def test_blank_skins_are_available_for_future_labels():
    assert (TITLE / "plaque-gold-v1.png").is_file()
    assert (TITLE / "plaque-blue-v1.png").is_file()


@pytest.fixture
def menu(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pg = pytest.importorskip("pygame")
    from orion.app import App

    app = App(tmp_path, capture=True)
    app.settings["autosave"] = False
    try:
        yield app
    finally:
        app.audio.close()
        pg.quit()


def test_primary_action_and_focused_action_are_independent(menu):
    from orion.model import new_game

    app = menu
    assert [b.key for b in app.buttons] == ["new", "load", "settings", "quit", "replay", "about"]
    assert app.buttons[-1].label == "About the game"
    app.mouse = app.buttons[1].rect.center
    app.render()
    assert [b.key for b in app.buttons if b.style == "title_primary"] == ["new"]
    assert [b.key for b in app.buttons if app.is_active(b)] == ["load"]
    app.mouse = (850, 430)
    app.render()
    assert app.focus == "load"
    app.keyboard_mode = True
    app.focus = "settings"
    app.render()
    assert [b.key for b in app.buttons if app.is_active(b)] == ["settings"]
    app.game = new_game(seed=14)
    app.focus = "resume"
    app.render()
    assert [b.key for b in app.buttons if b.style == "title_primary"] == ["resume"]
    resume = app.buttons[0]
    assert app.is_active(resume) and resume.label == "Continue"
    assert resume.subtitle == f"{app.game.empire_name}  ·  Turn 1  ·  Year 2300"
    app.game = None
    app.render()
    assert [b.key for b in app.buttons if b.style == "title_primary"] == ["new"]
    assert app.menu_focus is None


def test_controls_and_long_campaign_names_fit_resized_windows(menu):
    import pygame as pg

    from orion import title_screen
    from orion.model import new_game
    from orion.ui import font

    app = menu
    game = new_game("W"*28, seed=2)
    for size, scale in [((1440, 900), 100), ((1920, 1080), 100), ((1013, 571), 125),
                        ((1280, 800), 175), ((900, 1200), 175), ((2560, 1080), 150)]:
        app.window = pg.display.set_mode(size)
        app.settings["ui_scale"] = scale
        for app.game in (None, game):
            app.render()
            app.present()
            assert app.viewport == app.window.get_rect()
            layout = title_screen.MenuLayout.fit(app.canvas.get_size(), app.game is not None)
            assert layout.logo.bottom < app.buttons[0].rect.top
            assert not layout.credit.colliderect(layout.buttons["replay"])
            for index, b in enumerate(app.buttons):
                assert app.window.get_rect().contains(app.canvas.rect(b.rect))
                assert b.rect.collidepoint(app.logical_pos(app.window_pos(b.rect.center)))
                assert not any(b.rect.colliderect(c.rect) for c in app.buttons[:index])
            if app.game:
                resume = app.buttons[0]
                assert resume.subtitle.full_text.startswith(game.empire_name)
                assert resume.subtitle.endswith("Turn 1  ·  Year 2300")
                assert font(15 if resume.rect.w < 425 else 16).size(resume.subtitle)[0] < resume.rect.w-90


def test_continue_uses_the_current_view_and_protects_the_hotseat_handoff(menu):
    import pygame as pg

    from orion import hotseat
    from orion.model import new_game

    def resume():
        menu.go("menu")
        menu.render()
        b = menu.buttons[0]
        assert b.key == "resume"
        pos = menu.window_pos(b.rect.center)
        menu.process_events([pg.event.Event(k, pos=pos, button=1)
                             for k in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP)])
        return b.subtitle

    menu.game = game = new_game(seed=24)
    menu.go("system")
    assert game.empire_name in resume()
    assert menu.screen == "system" and menu.game is game
    menu.game = game = hotseat.new_campaign("terran", "skirr", "Compact", seed=327)
    hotseat.ready(game)
    hotseat.finish_seat(game, game.hotseat.active)
    expected = game.empire_name_for(game.hotseat.active)
    assert expected in resume()
    assert menu.screen == "hotseat_handoff"
    assert menu.game.hotseat.waiting


def test_menu_remembers_mouse_keyboard_and_about_through_real_events(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pg = pytest.importorskip("pygame")
    from orion.app import App

    app = App(tmp_path, capture=True)

    def button(key):
        return next(b for b in app.buttons if b.key == key)

    def move(point):
        return pg.event.Event(pg.MOUSEMOTION, pos=app.window_pos(point))

    def key(code):
        return pg.event.Event(pg.KEYDOWN, key=code, mod=0)

    def send(*events):
        app.process_events(events)
        app.render()

    def gold():
        return [b.key for b in app.buttons if b.style == "title_primary"]

    try:
        app.render()
        assert gold() == ["new"]
        sky = (800, 400)
        send(move(button("settings").rect.center), move(sky))
        assert app.is_active(button("settings")) and gold() == ["new"]
        send(key(pg.K_DOWN), move(sky))
        assert app.is_active(button("quit")) and gold() == ["new"]
        send(key(pg.K_RETURN))
        assert app.dialog and app.focus == "dialog_cancel"
        send(key(pg.K_ESCAPE))
        assert not app.dialog and app.is_active(button("quit")) and gold() == ["new"]
        send(move(button("about").rect.center), move(sky))
        assert app.is_active(button("about")) and gold() == ["new"]
        send(key(pg.K_RETURN))
        assert app.screen == "about"
        send(key(pg.K_ESCAPE))
        assert app.screen == "menu" and app.is_active(button("about"))
        send(key(pg.K_DOWN))
        assert app.focus == "new" and gold() == ["new"]
    finally:
        pg.quit()
