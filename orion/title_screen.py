"""Layered title artwork and real menu controls for Age of the Stars."""

import math
from dataclasses import dataclass
from functools import lru_cache

import pygame as pg

from . import galaxy_chrome as chart
from .art import SIZE
from .title_icons import draw_icon
from .ui import (
    ASSETS,
    CYAN,
    INK,
    ShortenedText,
    emblem,
    font,
    shorten,
    text,
    text_image,
)

ART_DIR = ASSETS / "title"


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
    window = app.window.get_size()
    menu_background(window)
    scale = app.canvas.scale
    layout = MenuLayout.fit(tuple(round(n/scale) for n in window), app.game is not None)
    for name, rect in (("fleet", layout.fleet), ("logo", layout.logo)):
        fitted_artwork(name, tuple(round(n*scale) for n in rect.size))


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

    def controls(self, app, underlay, footer):
        # The main actions appear in sequence. Both links fade with the footer.
        for index, button in enumerate(app.buttons):
            if button.style == "title_link":
                continue
            rect = app.canvas.rect(button.rect).inflate(4, 4)
            underlay.set_alpha(255-self.opacity(.73+.045*index, .25))
            pg.Surface.blit(app.canvas, underlay, rect.topleft, rect)
        rect = app.canvas.rect(footer)
        underlay.set_alpha(255-self.opacity(.81, .35))
        pg.Surface.blit(app.canvas, underlay, rect.topleft, rect)


@lru_cache(maxsize=1)
def _logo_shadow(size):
    # The center crop brings the bright horizon behind the lettering in
    # narrow windows. Darken only the area behind the crest.
    mask = pg.Surface((72, 48), pg.SRCALPHA)
    for y in range(48):
        for x in range(72):
            radius = math.hypot((x-36)/36, (y-24)/24)
            mask.set_at((x, y), (0, 7, 17, round(185*_ease((1-radius)*3))))
    return pg.transform.smoothscale(mask, size)


class TitleArt:
    def __init__(self):
        self.sparkle = None

    def draw(self, app, layout):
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
        width, height = surface.pixel_size
        radius = max(1, round(surface.scale))
        if self.sparkle is None or self.sparkle.get_width() != radius*2+1:
            self.sparkle = pg.Surface((radius*2+1, radius*2+1), pg.SRCALPHA)
            pg.draw.circle(self.sparkle, (176, 207, 244), (radius, radius), radius)
        for index, (x, y) in enumerate(((44, 114), (540, 95), (645, 174), (586, 372),
                                       (35, 682), (644, 559), (561, 814))):
            alpha = round(70+45*math.sin(t*.45+index*1.7))
            drift = math.sin(t*.07+index)*1.5 if animated else 0
            self.sparkle.set_alpha(alpha)
            point = (round((x+drift)*width/SIZE[0]), round(y*height/SIZE[1]))
            pg.Surface.blit(surface, self.sparkle, self.sparkle.get_rect(center=point))

        # Render the two layers directly at display resolution, including on
        # high-DPI screens. Ordinary animation only moves cached sprites.
        area = surface.rect(layout.fleet)
        fleet = fitted_artwork("fleet", area.size)
        if fleet is not None:
            position = fleet.get_rect(center=area.center)
            if animated:
                position.move_ip(round(-8*surface.scale*math.sin(t*.09)),
                                 round(-4*surface.scale*math.sin(t*.11)))
            if reveal:
                if animated:
                    dx = round(198*surface.scale*(1-_ease((reveal.elapsed-.35)/.78))**2)
                    position.move_ip(dx, round(dx*.38))
                fleet = reveal.layer(fleet, .46, .48)
            pg.Surface.blit(surface, fleet, position)
        area = surface.rect(layout.logo)
        if area.right > width*.48:
            shadow = _logo_shadow((round(area.w*1.65), round(area.h*1.75)))
            if reveal:
                shadow = reveal.layer(shadow, .45, .39)
            pg.Surface.blit(surface, shadow, shadow.get_rect(center=area.center))
        logo = fitted_artwork("logo", area.size)
        if logo is not None:
            if reveal:
                logo = reveal.crest(logo, animated)
            pg.Surface.blit(surface, logo, logo.get_rect(center=area.center))
        else:
            box = layout.logo
            scale = min(box.w/550, box.h/366)
            emblem(surface, box.centerx, box.y+round(111*scale), 2.5*scale)
            for label, y, size, spacing in (("AGE OF THE", 220, 25, 6), ("STARS", 263, 64, 7)):
                title = text_image(label, round(size*scale), INK, "title", round(spacing*scale))
                surface.blit(title, title.get_rect(midtop=(box.centerx, box.y+round(y*scale))))


@dataclass
class MenuLayout:
    """Artwork and actual hit regions, all in the window's current UI units."""

    logo: pg.Rect
    fleet: pg.Rect
    footer: pg.Rect
    credit: pg.Rect
    buttons: dict[str, pg.Rect]

    @classmethod
    def fit(cls, size, campaign):
        width, height = size
        # A narrow, enlarged interface gets two footer rows. Keep both links
        # and every main action on the screen without scrolling the artwork.
        stacked = width < 752
        link_height = min(59, max(44, round(height*.066)))
        footer = pg.Rect(0, 0, width, link_height*(2 if stacked else 1))
        footer.bottom = height
        link_x = (width-370)//2 if stacked else width-390
        credit = pg.Rect((width-330)//2 if stacked else 27, footer.top,
                         330 if stacked else link_x-27, link_height)
        buttons = {}
        x = round(width*.064)
        w = min(width-2*x, max(396, min(round(width*.309), round(height*.61))))
        factor = min(1., height/900)
        primary = max(60 if campaign else 46, round((86 if campaign else 75)*factor))
        secondary = max(38, round((58 if campaign else 66)*factor))
        gap = round(10*factor)
        keys = ["new", "load", "settings", "quit"]
        if campaign:
            keys.insert(0, "resume")
        block = primary + (secondary+gap)*(len(keys)-1) + round(5*factor)
        top = footer.top - block - round((52 if campaign else 82)*factor) - max(0, height-900)//2
        y = top
        for index, key in enumerate(keys):
            h = secondary if index else primary
            buttons[key] = pg.Rect(x, y, w, h)
            y += h + gap + (0 if index else round(5*factor))
        buttons["replay"] = pg.Rect(link_x, height-link_height+1, 169, link_height-2)
        buttons["about"] = pg.Rect(link_x+169, height-link_height+1, 201, link_height-2)

        # The crest shrinks before it can touch Continue. The fleet stays
        # clear of the controls in tall windows and drifts above the footer.
        logo = pg.Rect(0, 0, min(550, w+56), min(366, top-24))
        logo.center = (x+w//2+8, top-round((194 if campaign else 219)*factor))
        logo.y = max(10, min(logo.y, top-logo.h-10))
        fleet_right = width-round(width*.035)
        fleet = pg.Rect(0, 0, min(355, fleet_right-(x+w)-20), round(200*factor))
        fleet.midright = (fleet_right, round(footer.top*.84))
        return cls(logo, fleet, footer, credit, buttons)


def _label(surface, value, x, y, size, color, family="sans_bold"):
    top = y-font(size, family).get_height()//2
    text(surface, value, (x, top), size, color, family)


def _caption(game, width, size):
    """Shorten only the empire so the turn and year are always readable."""
    name = game.empire_name_for(game.hotseat.active) if game.hotseat else game.empire_name
    date = f"  ·  Turn {game.turn}  ·  Year {game.year}"
    short = shorten(name, width-font(size).size(date)[0], size)
    return ShortenedText(short+date, name+date)


def draw_title_button(button, surface, active=False, pressed=False):
    """Use the same plates, focus colors and chevrons as the galaxy map."""
    r = button.rect
    y = r.centery+int(pressed)
    if button.style == "title_link":
        if active:
            chart.gradient(surface, r, chart.BAR if pressed else chart.LIGHT)
            surface.fill(CYAN, (r.left+6, r.bottom-3, r.w-12, 2))
        if button.key == "about":
            surface.fill(chart.RULE, (r.left, y-12, 1, 24))
        x = r.centerx-(font(16, "sans_bold").size(button.label)[0]+35)//2
        draw_icon(surface, button.key, (x+11, y), 24 if button.key == "replay" else 22,
                  CYAN if active else chart.BLUE)
        _label(surface, button.label, x+35, y, 16, CYAN if active else INK)
        return

    primary = button.style == "title_primary"
    compact = r.w < 425
    ink = (30, 27, 23) if primary else CYAN if active else INK
    accent = (53, 40, 25) if primary else CYAN if active else chart.BLUE
    chart.plate(surface, r, "primary" if primary else "action", active, pressed)
    if active and not primary:
        surface.fill(CYAN, (r.left+1, r.y+8, 3, r.h-16))
    icon_size = min(r.h-10, 37 if primary else 30)
    draw_icon(surface, button.key, (r.x+(32 if compact else 42), y), icon_size, accent)
    x = r.left+(60 if compact else 81)
    if button.subtitle:
        small = r.h < 76
        _label(surface, button.label, x, y-(10 if small else 13), 22 if small else 26, ink)
        _label(surface, button.subtitle, x+1, y+(13 if small else 17),
               15 if compact else 16, (68, 46, 22), "sans")
    else:
        _label(surface, button.label, x, y, 25 if primary else 22, ink)
    chart.icon(surface, "dchev" if primary else "chev", (r.right-(25 if compact else 35), y),
               24 if primary else 19, accent)


def draw_menu(app):
    from . import opening

    layout = MenuLayout.fit(app.canvas.get_size(), app.game is not None)
    if app.title_art is None:
        app.title_art = TitleArt()
    app.title_art.draw(app, layout)
    reveal = app.menu_reveal
    if reveal:
        if reveal.elapsed <= .73:
            return
        underlay = app.canvas.copy()

    bounds = layout.buttons
    # Gold identifies the main action. Keyboard and pointer focus are independent
    # of that role and stay visible when the pointer leaves the button column.
    if app.menu_focus not in bounds:
        app.menu_focus = None
    if not app.dialog:
        if app.focus in bounds:
            app.menu_focus = app.focus
        if not app.keyboard_mode:
            app.menu_focus = next((key for key, rect in bounds.items() if rect.collidepoint(app.mouse)),
                                  app.menu_focus)
        app.focus = app.menu_focus

    if app.game is not None:
        r = bounds["resume"]
        compact = r.w < 425
        caption = _caption(app.game, r.w-(104 if compact else 134), 15 if compact else 16)
        app.button("resume", "Continue", r, lambda: app.go(app.campaign_view), "title_primary", caption)
    app.button("new", "New Game", bounds["new"], lambda: app.go("race_select"),
               "title_primary" if app.game is None else "title_menu")
    app.button("load", "Load Game", bounds["load"], lambda: app.go("load"), "title_menu")
    app.button("settings", "Settings", bounds["settings"], app.show_settings, "title_menu")
    app.button("quit", "Quit", bounds["quit"], app.quit_request, "title_menu")

    chart.gradient(app.canvas, layout.footer, chart.BAR)
    app.canvas.fill(chart.RULE, (0, layout.footer.y, layout.footer.w, 1))
    app.brand.draw_menu_credit(app.canvas, layout.credit)
    app.button("replay", "Replay intro", bounds["replay"], lambda: opening.replay(app), "title_link")
    app.button("about", "About the game", bounds["about"], lambda: app.go("about"), "title_link")
    if reveal:
        reveal.controls(app, underlay, layout.footer)
