"""The game's compass wordmark and the Atlas Forge Games studio artwork."""

from functools import lru_cache

import pygame as pg

from . import GAME_TITLE, __version__
from .art import SIZE
from .display import Canvas
from .title_screen import artwork
from .ui import ASSETS, GOLD, INK, MUTED, emblem, font, shorten, text, text_image

STUDIO_NAME = "Atlas Forge Games"
SPLASH_SECONDS = 2.5
FADE_SECONDS = .25


@lru_cache(maxsize=32)
def game_crest(size):
    source = artwork("logo")
    if source is None:
        return None
    # The compass sits above the lettering in the title artwork.
    region = pg.Rect(435, 9, 650, 568).clip(source.get_rect())
    if not region:
        return None
    target = region.fit(pg.Rect((0, 0), size))
    return pg.transform.smoothscale(source.subsurface(region), target.size)


def _draw_compass(surface, mark):
    pixels = surface.rect(mark) if isinstance(surface, Canvas) else mark
    if not pixels:
        return
    crest = game_crest(pixels.size)
    if crest is None:
        emblem(surface, *mark.center, min(mark.size)/58)
    else:
        pg.Surface.blit(surface, crest, crest.get_rect(center=pixels.center))


def draw_atlas_brand(surface, r, caption):
    """The compact wordmark shared by the galaxy and surveyed star views."""
    side = min(r.h-10, max(30, r.w-180))
    mark = pg.Rect(r.x+10, r.centery-side//2, side, side)
    _draw_compass(surface, mark)
    x = mark.right+7
    width = r.right-x-6
    name = GAME_TITLE.upper()
    size = 17 if width >= 205 else 14
    spacing = int(font(size, "title").size(name)[0]+len(name) <= width-4)
    text(surface, shorten(name, width, size, "title"), (x, r.centery-22), size, GOLD, "title", spacing)
    text(surface, shorten(caption, width, 14), (x, r.centery+2), 14, (206, 221, 236), "sans")


def draw_battle_brand(surface, rect):
    """Leave the upper line of the tactical header free for the system name."""
    size = rect.h-14
    if rect.w >= 240:
        _draw_compass(surface, pg.Rect(11, rect.centery-size//2, size, size))
        x = size+20
    else:
        x = 10
    text(surface, GAME_TITLE.upper(), (x, rect.centery+6), 14, GOLD, "title")
    return x


def draw_game_brand(surface, rect, section=None):
    """Fit the title-screen compass, game name and optional section into a header."""
    rect = pg.Rect(rect)
    if getattr(surface, "layout", None):
        slot = surface.slot(rect)
        with surface.native_space():
            return draw_game_brand(surface, slot, section)

    name = GAME_TITLE.upper()
    lines = [name]
    minimum_width = font(14, "title").size(name)[0]
    if section and rect.w >= 240:
        mark = pg.Rect(rect.x+9, rect.y+5, min(64, rect.w//5), rect.h-10)
        left, right, middle = mark.right+7, rect.right-9, rect.centery-12
        caption_x, caption_y = left+1, rect.centery+4
        size = 23
    else:
        band = rect.copy()
        if section:
            # Use the full plaque width for the section below the wordmark.
            band = pg.Rect(rect.x+5, rect.y+3, rect.w-10, rect.h-27)
            caption_x, caption_y = band.x, band.bottom+2
            if band.w < minimum_width+20:
                lines = name.rsplit(" ", 1)
                minimum_width = max(font(14, "title").size(line)[0] for line in lines)
        mark_width = max(1, min(band.h, band.w-minimum_width-5))
        mark = pg.Rect(band.x, band.y, mark_width, band.h)
        left, right, middle = mark.right+5, band.right, band.centery
        size = min(23, max(14, band.h//len(lines)-4))

    _draw_compass(surface, mark)
    room = right-left
    while size > 14 and any(font(size, "title").size(line)[0] > room for line in lines):
        size -= 1
    height = font(size, "title").get_height()
    top = middle-height*len(lines)//2
    for line in lines:
        text(surface, line, (left, top), size, GOLD, "title")
        top += height
    if section:
        caption_width = right-caption_x
        caption_size = 15 if font(15, "sans_bold").size(section)[0] <= caption_width else 14
        text(surface, shorten(section, caption_width, caption_size, "sans_bold"), (caption_x, caption_y),
             caption_size, GOLD, "sans_bold")


def centered(surface, value, y, size, color=INK, family="sans", spacing=0):
    label = text_image(value, size, color, family, spacing)
    text(surface, value, label.get_rect(midtop=(surface.get_width()//2, y)).topleft,
         size, color, family, spacing)


class StudioBrand:
    def __init__(self):
        try:
            self.logo = pg.image.load(str(ASSETS / "branding" / "atlas-forge-logo.jpg")).convert()
        except (OSError, pg.error):
            self.logo = None
        self.scaled = {}
        self.make_splash(1)

    def make_splash(self, scale, layout=None):
        self.splash = Canvas(SIZE, scale, layout)
        self.splash.fill((0, 0, 0))
        centered(self.splash, "A GAME BY", 55, 12, GOLD, "mono", 3)
        logo = self.fitted_logo((660, 660))
        if logo is not None:
            self.splash.blit(logo, (390, 98))
        else:
            centered(self.splash, "ATLAS FORGE", 379, 52, INK, "title", 3)
            centered(self.splash, "GAMES", 462, 21, GOLD, "sans", 6)
        centered(self.splash, STUDIO_NAME.upper(), 782, 19, INK, "sans", 3)
        centered(self.splash, "Click or press any key to continue", 846, 12, MUTED)

    def fitted_logo(self, size):
        if self.logo is None:
            return None
        if size not in self.scaled:
            frame = pg.Surface(size).convert()
            frame.fill((0, 0, 0))
            fitted = self.logo.get_rect().fit(frame.get_rect())
            frame.blit(pg.transform.smoothscale(self.logo, fitted.size), fitted)
            self.scaled[size] = frame
        return self.scaled[size]

    def draw_splash(self, surface, elapsed, animated=True):
        scale = getattr(surface, 'scale', 1)
        layout = getattr(surface, 'layout', None)
        if self.splash.scale != scale or self.splash.layout != layout:
            self.make_splash(scale, layout)
        surface.fill((0, 0, 0))
        opacity = min(1, max(0, elapsed/FADE_SECONDS), max(0, (SPLASH_SECONDS-elapsed)/FADE_SECONDS))
        self.splash.set_alpha(round(255*opacity) if animated else 255)
        surface.blit(self.splash, (0, 0))

    def draw_menu_credit(self, surface, area):
        """Keep the studio credit and installed version together in the footer."""
        from .galaxy_chrome import MIST, RULE

        size = min(37, area.h-8)
        pixels = round(size*surface.scale)
        logo = self.fitted_logo((pixels, pixels))
        x, y = area.left, area.centery
        if logo is not None:
            pg.Surface.blit(surface, logo, logo.get_rect(center=surface.point((x+size//2, y))))
            x += size+12
        name = text(surface, STUDIO_NAME, (x, y-font(17, "title").get_height()//2), 17, INK, "title", 1)
        surface.fill(RULE, (name.right+21, y-11, 1, 22))
        text(surface, "v"+__version__, (name.right+41, y-font(15, "mono").get_height()//2), 15, MIST, "mono")
