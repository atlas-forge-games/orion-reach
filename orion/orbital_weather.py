"""Cloud decks, moving vortices and settlement light on the visible hemisphere."""

from functools import lru_cache
import math

import numpy as np
import pygame as pg

WET = ("earth", "terran", "ocean", "gaia")
# Cloud colour, lower deck opacity, upper deck opacity and shadow strength.
DECKS = {
    "earth": ((245, 249, 255), 1.1, .34, .42),
    "terran": ((245, 249, 255), 1.04, .35, .39),
    "gaia": ((242, 255, 248), 1.12, .37, .39),
    "ocean": ((229, 248, 255), 1.27, .57, .41),
    "ice": ((220, 244, 255), .86, .35, .31),
    "desert": ((255, 187, 104), .53, .24, .12),
    "toxic": ((192, 230, 93), .86, .44, .29),
    "volcanic": ((100, 89, 92), .66, .23, .41),
    "giant": ((250, 210, 170), .38, .20, .14),
}


def smooth(a, b, x):
    f = min(1., max(0., (x-a)/(b-a)))
    return f*f*(3-2*f)


def _ramp(scale):
    return np.minimum(255, np.arange(256)*scale).astype("B")


@lru_cache(maxsize=12)
def ramps(key):
    _, low, high, shadow = DECKS[key]
    return _ramp(low), _ramp(high), 255-_ramp(shadow)


@lru_cache(maxsize=1)
def _vortex(width):
    """Build a spiral in longitude/latitude coordinates, with a clear eye."""
    n = round(width*.10)
    y, x = np.mgrid[-1:1:complex(n), -1:1:complex(n)].astype("f")
    r, a = np.hypot(x, y), np.arctan2(y, x)
    noise = np.random.default_rng(692)
    # A few octaves of wispy, winding filaments. No campaign RNG.
    phase = a+5.25*np.log(r+.15)
    for count, amount in ((3, .36), (9, .18), (24, .10)):
        phase += amount*np.sin(x*count+noise.random()*6)*np.cos(y*count+noise.random()*6)
    arms = (.5+.5*np.cos(phase*2+.38*np.sin(phase*5)))**1.5
    puffs = .4+.36*np.cos(phase*19+r*43)+.24*np.sin(phase*31+x*71)
    cloud = np.clip(.11+.78*arms+.37*puffs+1.1*np.exp(-((r-.129)/.12)**2), 0, 1)
    cloud *= .86+.25*noise.random(r.shape)
    cloud *= np.clip((r-.046)*32, 0, 1)*np.clip((1-r)*1.6, 0, 1)
    cloud = np.minimum(cloud, 1)
    return (cloud*255).astype("B"), np.clip((1-r)*2, 0, 1)


def cyclone(cover, uv, width, angle, t, key, phase):
    # Rotate the eye wall independently of the surface. Look up only the part
    # of the vortex actually visible, so the storm narrows at the limb.
    storm, opacity = _vortex(width)
    half = len(storm)//2
    lat = -.32 if key == "earth" else .42*math.sin(phase*3)
    lon = -.43 if key == "earth" else phase*2
    y = uv//(2*width)-round((.5+lat/math.pi)*(width//2-1))
    x = (uv+round((angle-lon)*width/math.tau)) % width-width//2
    mask = (np.abs(x) < half+1) & (np.abs(y) < half+1)
    if not mask.any():
        return
    x, y = x[mask], y[mask]
    s, c = math.sin(.49*t), math.cos(.49*t)
    i = np.clip(np.rint(x*c-y*s).astype(int)+half, 0, len(storm)-1)
    j = np.clip(np.rint(x*s+y*c).astype(int)+half, 0, len(storm)-1)
    cover[mask] = np.maximum(cover[mask]*(1-.93*opacity[j, i]), storm[j, i])


def deck(key, uv, warped, texture, weather, t, phase):
    data, width = texture
    low, high, _ = ramps(key)
    shift = round((weather if key in WET else weather-.034*t)*width/math.tau) % width
    fast = round((weather+.061*t+phase)*width/math.tau) % width
    cover = low[data[(warped if warped is not None else uv)+shift]]
    thin = high[data[uv+fast]]
    if key in WET:
        cyclone(cover, uv, width, weather, t, key, phase)
    return np.maximum(cover, thin)


def shade_clouds(surface, cover, key):
    # The sun is at upper left. Displace the shadow underneath the cloud deck.
    d = len(cover)
    shadow = np.roll(ramps(key)[2][cover], (max(1, d//225), max(1, d//112)), (0, 1))
    rgba = shadow.astype(np.uint32)*0x010101 | 0xff000000
    surface.blit(pg.image.frombuffer(rgba, (d, d), "RGBA"), (0, 0), special_flags=pg.BLEND_RGB_MULT)


def lightning(surface, cover, t, phase):
    """A brief glow within a single night-side cloud bank."""
    cycle, sec = divmod(t+phase*1.7, 7.7)
    if sec > .61:
        return
    power = .87*math.exp(-((sec-.20)/.086)**2)+.43*math.exp(-((sec-.42)/.10)**2)
    d = len(cover)
    cx = int(d*(.79+.052*math.sin(phase+cycle*3)))
    cy = int(d*(.49+.193*math.cos(1.7*cycle+phase)))
    radius = max(4, round(.10*d))
    x, y = cx-radius, cy-radius
    crop = cover[y:y+radius*2, x:x+radius*2]
    v, u = np.ogrid[-1:1:complex(len(crop)), -1:1:complex(crop.shape[1])]
    light = power*np.exp(-5*(u*u+v*v))*(.44+crop*.008)
    rgb = np.clip(light[..., None]*(147, 196, 255), 0, 255).astype("B")
    lamp = pg.image.frombuffer(rgb, (crop.shape[1], len(crop)), "RGB")
    surface.blit(lamp, (x, y), special_flags=pg.BLEND_RGB_ADD)


@lru_cache(maxsize=48)
def settlement_curve(population):
    # Keep bright centres lit as suburbs appear, rather than uniformly
    # increasing the brightness of a planet-wide field.
    density = min(1., math.sqrt(population/16))
    levels = np.arange(256, dtype="f")
    return np.clip((levels-120*(1-density)**2)*(1.08+.67*density), 0, 255).astype("B")
