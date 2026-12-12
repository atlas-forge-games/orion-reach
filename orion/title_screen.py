"""Layered title artwork and real menu controls for Age of the Stars."""

from functools import lru_cache
from dataclasses import dataclass, replace
import math
import pygame as pg

from . import __version__
from .art import SIZE
from .ui import ASSETS, GOLD, INK, MUTED, arrow, emblem, text, text_image

ART_DIR = ASSETS / "title"
LOGO_RECT = pg.Rect(50, 32, 550, 400)
FLEET_RECT = pg.Rect(1055, 607, 355, 200)


@lru_cache(maxsize=3)
def artwork(name):
    try:
        source = pg.image.load(str(ART_DIR / f"{name}-v1.png"))
        return source.convert() if name == "background" else source.convert_alpha()
    except (OSError, pg.error):
        return None


@lru_cache(maxsize=1)
def menu_background(size):
    # Keep one native-sized crop so resizing does not retain large surfaces.
    source = artwork("background")
    if source is not None:
        crop = pg.Rect((0, 0), size).fit(source.get_rect())
        return pg.transform.smoothscale(source.subsurface(crop), size)


@lru_cache(maxsize=2)
def fitted_artwork(name, size):
    source = artwork(name)
    if source is None:
        return None
    target = source.get_rect().fit(pg.Rect((0, 0), size)).size
    return pg.transform.smoothscale(source, target)


def preload_menu(app):
    """Decode the large PNGs before the film clock starts."""
    if app.title_art is None:
        app.title_art = TitleArt()
    menu_background(app.canvas.pixel_size)
    fitted_artwork("fleet", FLEET_RECT.size)
    fitted_artwork("logo", LOGO_RECT.size)
    _plaque_source("New Game", "gold")
    for label in ("Load Game", "Settings", "Quit"):
        _plaque_source(label, "blue")


def _ease(value):
    t = max(0., min(1., value))
    return t*t*(3-2*t)


@lru_cache(maxsize=1)
def _sheen(height):
    shine = pg.Surface((173, height))
    for i in range(-48, 49):
        light = round(85*math.exp(-(i/23)**2))
        pg.draw.line(shine, (light, round(light*.78), round(light*.42)),
                     (i+48, 0), (i+124, height))
    return shine


@dataclass
class MenuReveal:
    """One film frame behind the live menu, with time in seconds from the sunrise."""

    frame: pg.Surface
    elapsed: float

    def opacity(self, start, duration):
        return round(255*_ease((self.elapsed-start)/duration))

    def backdrop(self, app):
        # Open the letterbox into the menu's centered crop as the star rises.
        # Work in display pixels, even if the player has enlarged the UI.
        zoom = _ease(self.elapsed/.84)

        def interpolate(start, end):
            return tuple(max(1, round(a+(b-a)*zoom)) for a,b in zip(start, end))

        window = app.window.get_size()
        area = pg.Rect((0, 0), interpolate(window, app.canvas.pixel_size))
        source = self.frame.get_rect()
        crop = pg.Rect((0, 0), interpolate(source.size, area.fit(source).size))
        crop.center = source.center
        target = crop.fit(area)
        if not target.width or not target.height:
            return
        image = self.frame.subsurface(crop)
        if crop.size != target.size:
            image = pg.transform.smoothscale(image, target.size)
        opacity = 255-self.opacity(.88, .28)
        if opacity == 255:
            app.canvas.fill("black")
        elif not opacity:
            return
        else:
            image.set_alpha(opacity)
        pg.Surface.blit(app.canvas, image, target.topleft)

    def layer(self, sprite, start, duration):
        # Never change the alpha on an lru-cached sprite.
        alpha = self.opacity(start, duration)
        if alpha < 255:
            sprite = sprite.copy()
            sprite.set_alpha(alpha)
        return sprite

    def crest(self, logo, animated):
        # A narrow gold reflection crosses only the opaque artwork.
        logo = logo.copy()
        logo.set_alpha(self.opacity(.45, .39))
        progress = (self.elapsed-.58)/.57
        if animated and 0 < progress < 1:
            width, height = logo.get_size()
            shine = _sheen(height)
            x = round((width+shine.get_width())*progress)-shine.get_width()
            logo.blit(shine, (x, 0), special_flags=pg.BLEND_RGB_ADD)
        return logo

    def controls(self, app, underlay):
        # Reveal each actual plaque in place. The version and credits follow.
        for index, button in enumerate(app.buttons):
            if button.key == "about":
                continue
            rect = app.canvas.rect(button.rect).inflate(6, 6)
            underlay.set_alpha(255-self.opacity(.73+.052*index, .25))
            pg.Surface.blit(app.canvas, underlay, rect.topleft, rect)
        underlay.set_alpha(255-self.opacity(.81, .36))
        for band in ((0, 0, SIZE[0], 60), (0, 823, SIZE[0], SIZE[1]-823)):
            rect = app.canvas.rect(band)
            pg.Surface.blit(app.canvas, underlay, rect.topleft, rect)


class TitleArt:
    def __init__(self):
        self.sparkles = pg.Surface(SIZE, pg.SRCALPHA)

    def draw(self, app):
        surface = app.canvas
        reveal = app.menu_reveal
        if not reveal or reveal.elapsed > .88:
            background = menu_background(surface.pixel_size)
            if background is None:
                app.backdrop.draw(surface, app.time, app.settings["animated_background"], True)
            else:
                pg.Surface.blit(surface, background, (0, 0))
        if reveal:
            reveal.backdrop(app)
            if reveal.elapsed <= .45:
                return
        animated = app.settings["animated_background"]
        t = app.time if animated else 0.0
        self.sparkles.fill((0, 0, 0, 0))
        for index, (x, y) in enumerate(((44, 114), (540, 95), (645, 174), (586, 372),
                                       (35, 682), (644, 559), (561, 814))):
            alpha = round(70+45*math.sin(t*.45+index*1.7))
            drift = math.sin(t*.07+index)*1.5 if animated else 0
            pg.draw.circle(self.sparkles, (176, 207, 244, alpha), (round(x+drift), y), 1)
        surface.blit(self.sparkles, (0, 0))
        fleet = fitted_artwork("fleet", FLEET_RECT.size)
        if fleet is not None:
            position = fleet.get_rect(center=FLEET_RECT.center)
            if animated:
                position.move_ip(round(-8*math.sin(t*.09)), round(-4*math.sin(t*.11)))
            if reveal:
                if animated:
                    dx = round(198*(1-_ease((reveal.elapsed-.35)/.78))**2)
                    position.move_ip(dx, round(dx*.38))
                fleet = reveal.layer(fleet, .46, .48)
            surface.blit(fleet, position)
        logo = fitted_artwork("logo", LOGO_RECT.size)
        if logo is not None:
            if reveal:
                logo = reveal.crest(logo, animated)
            surface.blit(logo, logo.get_rect(center=LOGO_RECT.center))
        else:
            emblem(surface, LOGO_RECT.centerx, 160, 2.5)
            for label, y, size, spacing in (("AGE OF THE", 269, 25, 6), ("STARS", 312, 64, 7)):
                title = text_image(label, size, INK, "title", spacing)
                surface.blit(title, title.get_rect(midtop=(LOGO_RECT.centerx, y)))


@lru_cache(maxsize=12)
def button_fill(size, primary, active, pressed):
    fill = pg.Surface(size, pg.SRCALPHA)
    if primary:
        for y in range(size[1]):
            highlight = max(0, 1-abs(y/(size[1]-1)-.30))
            strength = 12 if pressed else 26 if active else 19
            fill.fill((round(42+highlight*strength), round(32+highlight*strength*.7),
                       round(20+highlight*strength*.3), 225), (0, y, size[0], 1))
    elif active:
        fill.fill((32, 39, 48, 208 if not pressed else 245))
    return fill


@lru_cache(maxsize=10)
def _plaque_source(label, variant):
    slug = "-".join(label.lower().split())
    filename = ART_DIR / f"plaque-{slug}-{variant}-v1.png"
    try:
        return pg.image.load(str(filename)).convert_alpha()
    except (OSError, pg.error):
        return None


@lru_cache(maxsize=48)
def plaque_artwork(label, variant, size):
    """Menu plaques are actual transparent UI sprites, not a flattened screenshot.

    Labels are baked into each sprite to give them a convincing engraved bevel.
    The blank skin is also packaged as a fallback for any future menu label.
    """
    source = _plaque_source(label, variant)
    if source is not None:
        return pg.transform.smoothscale(source, size)


def draw_title_button(button, surface, active=False, pressed=False):
    """Render the actual clickable menu button using the engraved plaque art.

    The underlying Button remains a real game control, so mouse, keyboard focus,
    navigation, activation, disabled state and hit testing are unchanged.
    """
    if getattr(surface, "layout", None):
        target = surface.slot(button.rect)
        with surface.native_space():
            draw_title_button(replace(button, rect=target), surface, active, pressed)
        return

    r = button.rect
    selected = button.style == "title_primary" and button.enabled
    variant = "gold" if selected else "blue"
    sprite = plaque_artwork(button.label, variant, r.size)
    offset = 1 if pressed else 0
    if sprite is not None:
        surface.blit(sprite, (r.x, r.y+offset))
    else:
        # Older installations without the new assets still retain usable menus.
        surface.blit(button_fill(r.size, selected, active, pressed), r)
        pg.draw.rect(surface, GOLD if selected else (94, 117, 128), r, 2, border_radius=5)
        caption = text_image(button.label.upper(), max(16, round(r.h*.42)),
                             (80, 45, 20) if selected else GOLD, "title")
        surface.blit(caption, caption.get_rect(center=(r.centerx-12, r.centery+offset)))
        arrow(surface, (r.right-28, r.centery+offset), GOLD)

    if active and button.enabled:
        # A restrained focus edge shows pointer/keyboard selection without
        # covering any of the artwork's original engraved highlights.
        pg.draw.rect(surface, (255, 228, 172), r.inflate(1, 1), 1, border_radius=6)
    if not button.enabled:
        shade = pg.Surface(r.size, pg.SRCALPHA)
        shade.fill((4, 10, 16, 110))
        surface.blit(shade, r.topleft)


def draw_menu(app):
    if app.title_art is None:
        app.title_art = TitleArt()
    app.title_art.draw(app)
    reveal = getattr(app, "menu_reveal", None)
    if reveal:
        if reveal.elapsed <= .73:
            return
        underlay = app.canvas.copy()
    actions = [("new", "New Game", lambda: app.go("race_select")),
               ("load", "Load Game", lambda: app.go("load")),
               ("settings", "Settings", lambda: app.show_settings()),
               ("quit", "Quit", app.quit_request)]
    if app.game:
        actions.insert(0, ("resume", "Continue", lambda: app.go(app.campaign_view)))
    top, height, step = (446, 58, 67) if app.game else (462, 66, 80)
    bounds = {key: pg.Rect(94, top+index*step, 442, height)
              for index, (key, _label, _action) in enumerate(actions)}
    bounds["about"] = pg.Rect(1174, 844, 234, 42)
    if app.menu_focus not in bounds:
        app.menu_focus = None
    if not app.dialog:
        if app.focus in bounds:
            app.menu_focus = app.focus
        if not app.keyboard_mode:
            app.menu_focus = next((key for key, rect in bounds.items() if rect.collidepoint(app.mouse)),
                                  app.menu_focus)
        app.focus = app.menu_focus
    selected_key = app.menu_focus or actions[0][0]
    for key, label, action in actions:
        app.button(key, label, bounds[key], action,
                   "title_primary" if key == selected_key else "title_menu")
    text(app.canvas, f"PROTOTYPE  /  {__version__}", (1398, 24), 10, MUTED, "mono", 1, right=True)
    pg.draw.line(app.canvas, (101, 109, 115), (32, 837), (1408, 837))
    app.brand.draw_menu_credit(app.canvas)
    app.button("about", "About the game", bounds["about"], lambda: app.go("about"), "ghost")
    if reveal:
        reveal.controls(app, underlay)
