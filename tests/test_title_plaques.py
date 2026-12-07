"""Engraved title menu assets and retained mouse and keyboard selection."""
from pathlib import Path
import struct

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


def test_pointer_and_keyboard_move_single_selected_plaque(monkeypatch):
    pg = pytest.importorskip("pygame")
    from orion import title_screen

    pg.init()

    class Art:
        def draw(self, app):
            pass

    class Brand:
        def draw_menu_credit(self, surface):
            pass

    class MenuApp:
        def __init__(self):
            self.canvas = pg.Surface((1440, 900))
            self.title_art = Art()
            self.brand = Brand()
            self.game = None
            self.keyboard_mode = False
            self.mouse = (200, 570)  # The second button: Load Game
            self.focus = None
            self.menu_focus = None
            self.dialog = None
            self.buttons = []
            self.campaign_view = "galaxy"

        def button(self, key, label, rect, action, style="normal"):
            self.buttons.append((key, label, rect, style))

        def go(self, screen):
            pass

        def show_settings(self):
            pass

        def quit_request(self):
            pass

    labels = []
    monkeypatch.setattr(title_screen, "text", lambda _canvas, label, *args, **kwargs: labels.append(label))
    app = MenuApp()
    title_screen.draw_menu(app)
    selected = [key for key, _label, _rect, style in app.buttons
                if style == "title_primary"]
    assert selected == ["load"]
    assert [key for key, *_ in app.buttons][:4] == ["new", "load", "settings", "quit"]
    assert app.buttons[-1][:2] == ("about", "About the game")
    assert not any("MOUSE" in label for label in labels)

    app.buttons.clear()
    app.mouse = (800, 500)
    title_screen.draw_menu(app)
    assert [key for key, _label, _rect, style in app.buttons
            if style == "title_primary"] == ["load"]

    app.buttons.clear()
    app.keyboard_mode = True
    app.focus = "settings"
    title_screen.draw_menu(app)
    assert [key for key, _label, _rect, style in app.buttons
            if style == "title_primary"] == ["settings"]

    app.buttons.clear()
    app.game = object()
    app.focus = "resume"
    title_screen.draw_menu(app)
    assert app.buttons[0][0:2] == ("resume", "Continue")
    assert [key for key, _label, _rect, style in app.buttons
            if style == "title_primary"] == ["resume"]

    app.buttons.clear()
    app.game = None
    title_screen.draw_menu(app)
    assert [key for key, _label, _rect, style in app.buttons
            if style == "title_primary"] == ["new"]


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
        assert app.focus == "settings" and gold() == ["settings"]
        send(key(pg.K_DOWN), move(sky))
        assert app.focus == "quit" and gold() == ["quit"]
        send(key(pg.K_RETURN))
        assert app.dialog and app.focus == "dialog_cancel"
        send(key(pg.K_ESCAPE))
        assert not app.dialog and gold() == ["quit"]
        send(move(button("about").rect.center), move(sky))
        assert app.is_active(button("about")) and gold() == []
        send(key(pg.K_RETURN))
        assert app.screen == "about"
        send(key(pg.K_ESCAPE))
        assert app.screen == "menu" and app.is_active(button("about"))
        send(key(pg.K_DOWN))
        assert app.focus == "new" and gold() == ["new"]
    finally:
        pg.quit()
