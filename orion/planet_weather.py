"""Display-only local time, clouds and precipitation for the planet landscape.

The game supplies the clock. All weather fields use deterministic local seeds,
and all draws are clipped to the landscape before any labels are painted.
"""

from functools import lru_cache
import math
from random import Random
from zlib import crc32

import numpy as np
import pygame as pg

from .colony_lighting import Lamps
from .orbital_weather import smooth

# The sky and ground are lit by one small field, independent of window size.
GRID = (288, 80)
RAIN = ("Terran", "Gaia", "Ocean")
NIGHT = {"Desert": (67, 65, 123), "Ice": (50, 93, 154), "Volcanic": (113, 56, 70),
         "Toxic": (57, 91, 73), "Barren": (74, 84, 122), "Ocean": (40, 82, 134)}


@lru_cache(maxsize=1)
def _sky():
    """Seamless wind field of several independently sampled frequencies."""
    w, h = GRID
    rng = np.random.default_rng(411)
    cloud = np.zeros((h, w*2), dtype="f")
    for step, strength in ((32, .51), (16, .30), (8, .19), (4, .12), (2, .08)):
        y, x = np.indices(cloud.shape, dtype="f")/step
        source = rng.random((int(y.max())+2, w*2//step), dtype=np.float32)
        source = np.pad(source, ((0, 0), (0, 1)), mode="wrap")
        u, v = x.astype(int), y.astype(int)
        fx, fy = x-u, y-v
        cloud += strength*((1-fy)*((1-fx)*source[v, u]+fx*source[v, u+1])+
                           fy*((1-fx)*source[v+1, u]+fx*source[v+1, u+1]))
    y, x = np.mgrid[0:1:complex(h), 0:1:complex(w)].astype("f")
    cloud = np.clip((cloud-.33)*2.1, 0, 1)
    return np.tile(cloud, (1, 2)), x, y, np.exp(-((y-.085)/.17)**2)


def _wind(noise, shift):
    w = GRID[0]
    pos = shift % (2*w)
    i = int(pos)
    return noise[:, i:i+w]*(1-(pos-i))+noise[:, i+1:i+w+1]*(pos-i)


@lru_cache(maxsize=1)
def _buffer(size):
    return pg.Surface(size)


@lru_cache(maxsize=2)
def _lava(terrain, size):
    """Match the emissive mask to visible lava in the cropped landscape."""
    bounds = pg.Rect((0, 0), size).fit(terrain.get_rect())
    source = pg.transform.smoothscale(terrain.subsurface(bounds), (600, 174))
    r, g, b = pg.surfarray.array3d(source).astype(np.int16).transpose(2, 0, 1)
    heat = np.clip((r-g-55)*3, 0, 215)*np.clip((r-b-20)*.012, 0, 1)
    heat[:, :14] = 0
    glow = pg.surfarray.make_surface((heat[..., None]*(1, .34, .05)).astype("B"))
    glow.blit(pg.transform.box_blur(glow, 6), (0, 0), special_flags=pg.BLEND_RGB_ADD)
    return pg.transform.smoothscale(glow, size)


def _apply(surface, area, field, mode):
    data = np.clip(field, 0, 255).astype("B")
    small = pg.image.frombuffer(data, GRID, "RGB").convert(32)
    scaled = pg.transform.smoothscale(small, area.size, _buffer(area.size))
    pg.Surface.blit(surface, scaled, area, special_flags=mode)


@lru_cache(maxsize=1)
def _drops():
    rng = Random(134)
    return [(rng.random(), rng.random(), rng.uniform(.53, 1.28), rng.random()*math.tau)
            for _ in range(830)]


@lru_cache(maxsize=128)
def _particle(kind, scale, opacity):
    length = max(2, scale)
    image = pg.Surface((length, 2*length), pg.SRCALPHA)
    if kind == "rain":
        pg.draw.aaline(image, (184, 218, 254, opacity), (length-1, 0), (0, length*2-1))
    else:
        color = {"ash": (255, 143, 46), "snow": (227, 245, 255), "dust": (240, 182, 91)}[kind]
        pg.draw.circle(image, (*color, opacity), (length//2, length), max(1, length//5))
    return image


def _precipitation(surface, area, kind, t, amount):
    if amount < .05:
        return
    rain = kind == "rain"
    count = {"rain": 830, "snow": 357, "ash": 175, "dust": 263}[kind]
    fall = {"rain": 1.08, "snow": .145, "ash": -.095, "dust": .035}[kind]
    wind = {"rain": -.167, "snow": -.042, "ash": .036, "dust": .185}[kind]
    brightness = {"rain": 70, "snow": 196, "ash": 213, "dust": 114}[kind]
    blits = []
    for u, v, speed, phase in _drops()[:count]:
        x = u+wind*t*speed
        if not rain:
            x += .017*math.sin(1.34*t+phase)
        y = v+fall*t*speed
        if kind == "ash":
            y = .37+.63*(y % 1)
        alpha = int(brightness*amount*speed*.78/8)*8
        length = max(2, round(min(11, area.h/82)*speed))
        point = area.x+int((x % 1)*area.w), area.y+int((y % 1)*area.h)
        blits.append((_particle(kind, length, alpha), point))
    pg.Surface.blits(surface, blits, False)


def _meteor(surface, area, t):
    turn, frac = divmod(t, 11.)
    if frac > .95:
        return
    px = area.x+area.w*(.59+.14*math.cos(turn*3)+.19*frac)
    py = area.y+area.h*(.015+.21*frac)
    strength = math.sin(math.pi*frac/.95)
    image = pg.Surface((max(2, round(area.w*.08)), max(2, round(area.h*.09))), pg.SRCALPHA)
    x, y = image.get_size()
    for i in range(16):
        a = i/16
        b = (i+1)/16
        pg.draw.aaline(image, (190, 225, 255, int(strength*231*b*b)), (a*x, a*y), (b*x, b*y))
    pg.Surface.blit(surface, image, (px-x, py-y))


def _bolt(surface, area, focus, event, flash):
    rng = Random(int(event))
    x, y = area.x+focus*area.w, area.y+2
    for _ in range(10):
        end = x+rng.uniform(-.009, .006)*area.w, y+area.h*rng.uniform(.005, .012)
        pg.draw.aaline(surface, tuple(round(v*flash) for v in (203, 226, 255)), (x, y), end)
        x, y = end


@lru_cache(maxsize=16)
def _vent(size, power):
    y, x = np.mgrid[-1:1:50j, -1:1:70j]
    f = power*np.exp(-(x*x+y*y)*3.8)
    image = pg.image.frombuffer((f[..., None]*(11, 3.2, .5)).astype("B"), (70, 50), "RGB")
    return pg.transform.smoothscale(image, (size, size*3//4))


class Environment:
    def __init__(self, area, biome, seed, clock, age):
        self.area, self.biome = area, biome
        self.phase = crc32(seed.encode())/2**32
        self.t = clock+self.phase*51
        # A local 108-second cycle persists across visits. Ease the incoming
        # light over the first second, including when a dark planet is opened.
        self.arrival = smooth(0, 1.15, age)
        solar = math.cos(math.tau*(clock/108+self.phase))
        self.night = smooth(.26, -.35, solar)*self.arrival
        self.dusk = math.exp(-((solar-.22)/.32)**2)*self.arrival
        self.storm = smooth(-.24, .69, math.sin(self.t*.193))*self.arrival
        self.lamps = Lamps(area, self.night) if self.night > .01 else None
        self.event, self.delta = divmod(self.t, 8.77)
        self.rain = (.4*self.arrival+.6*self.storm) if biome == "Ocean" else self.storm
        self.audio = None
        if biome in RAIN:
            # Let the light arrive first. Do not replay a missed strike on entry.
            strike = (seed, self.event) if (age > 1.65 and .91 <= self.delta < 1.13
                                           and self.storm > .70) else None
            self.audio = self.rain, strike

    def _radiance(self, surface, strength):
        for x, y, radius in ((.817, .158, .1), (.072, .394, .075)):
            w = max(4, round(self.area.w*radius))
            glow = _vent(w, round(strength*10))
            center = self.area.x+round(self.area.w*x), self.area.y+round(self.area.h*y)
            pg.Surface.blit(surface, glow, glow.get_rect(center=center), special_flags=pg.BLEND_RGB_ADD)

    def draw(self, surface, terrain):
        area, biome, t = self.area, self.biome, self.t
        night, dusk, storm = self.night, self.dusk, self.storm
        noise, x, y, sky = _sky()
        cloud = _wind(noise, t*6.4)
        lower = _wind(noise, 186+t*11.7)
        shadow = (cloud*.73+lower*.27)*self.arrival
        airless = biome == "Barren"
        if airless:
            shadow *= 0
        # Daylight is directional. Moving low clouds darken the terrain and
        # high clouds catch the sun above the hills at dusk.
        shade = 1-(.24+.19*storm)*shadow*(1-night*.72)
        ambient = np.array(NIGHT.get(biome, (46, 75, 120)), dtype="f")
        tint = 255+(ambient-255)*night-np.array((0, 58, 95), dtype="f")*dusk
        _apply(surface, area, shade[..., None]*tint, pg.BLEND_RGB_MULT)
        light = (sky*.65+.40)[..., None]*np.array((12, 29, 62), dtype="f")*night
        glow = np.exp(-((x-.71)/.38)**2)
        light += (dusk*(.17+sky*glow*(.58+.36*lower)))[..., None]*(121, 51, 14)
        if not airless:
            light += (sky*lower*(.14+.24*storm)*self.arrival)[..., None]*(81, 87, 100)
        event, delta = self.event, self.delta
        flash = storm*(math.exp(-((delta-.32)/.105)**2)+.32*math.exp(-((delta-.54)/.09)**2))
        focus = .76+.16*math.cos(event*3.1)
        wet = biome in RAIN
        if wet or biome in ("Gas Giant", "Toxic"):
            spread = np.exp(-((x-focus)/.096)**2)
            light += (flash*spread*(.1+sky*(.36+1.6*lower)))[..., None]*(104, 149, 222)
        if biome == "Ice":
            waves = .115+.042*np.sin(10*x+t*.38)+.031*np.cos(18*x-t*.32)
            curtains = np.exp(-((y-waves)/.064)**2)*(.54+.46*lower)
            light += (curtains*night)[..., None]*(10, 149, 91)
        elif biome in ("Desert", "Toxic", "Volcanic"):
            color = {"Desert": (132, 72, 26), "Toxic": (53, 91, 23), "Volcanic": (92, 24, 3)}[biome]
            haze = np.exp(-((y-.37)/.26)**2)*(.23+.77*lower)
            light += (haze*(.11*self.arrival+.63*storm))[..., None]*color
        _apply(surface, area, light, pg.BLEND_RGB_ADD)
        if biome == "Volcanic":
            lava = _lava(terrain, area.size)
            glow = .67+.13*math.sin(1.7*t)+.18*night
            pg.Surface.blit(surface, lava, area, special_flags=pg.BLEND_RGB_ADD)
            # A second local radiance pass follows the active vents.
            self._radiance(surface, glow)
        if self.lamps:
            self.lamps.draw(surface)
        if wet and flash > .66:
            _bolt(surface, area, focus, event, flash)
        if wet:
            _precipitation(surface, area, "rain", t, self.rain)
        elif biome in ("Ice", "Desert", "Volcanic"):
            kind = {"Ice": "snow", "Desert": "dust", "Volcanic": "ash"}[biome]
            _precipitation(surface, area, kind, t, .36*self.arrival+.64*storm)
        elif airless:
            _meteor(surface, area, t)
