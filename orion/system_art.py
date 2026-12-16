"""Rotating spherical material maps and a layered, animated stellar limb.

All geometry is in display pixels. Only the visible hemisphere is sampled.
The time value is supplied by the UI and never comes from campaign turns.
"""

from functools import lru_cache
import math
from random import Random
from zlib import crc32

import numpy as np
import pygame as pg

from .civilisation_art import style

from . import orbital_weather as weather_fx
from .fleet_art import ship_sprite
from .ui import ASSETS

ROOT = ASSETS / "system"
# Spin (radians/s), axial tilt and the atmosphere's scattered light.
SURFACES = {
    "barren": (.106, .05, (165, 181, 207)),
    "volcanic": (-.122, .12, (255, 99, 17)),
    "earth": (.129, -.24, (28, 153, 255)),
    "terran": (.119, -.31, (35, 155, 255)),
    "desert": (.115, .32, (255, 117, 46)),
    "ocean": (.131, .17, (44, 174, 245)),
    "ice": (.077, -.16, (106, 198, 250)),
    "toxic": (-.081, .04, (195, 220, 91)),
    "gaia": (.112, .21, (102, 254, 209)),
    "giant": (.159, -.31, (255, 193, 128)),
}
STARS = {
    "Yellow dwarf": ((240, 56, 6), (255, 165, 39), (255, 255, 237)),
    "Orange dwarf": ((203, 38, 5), (255, 112, 24), (255, 234, 162)),
    "Red dwarf": ((158, 16, 5), (247, 66, 29), (255, 191, 131)),
    "White star": ((131, 146, 188), (220, 225, 238), (255, 255, 255)),
    "Blue star": ((13, 51, 180), (68, 169, 255), (211, 251, 255)),
}


def _image(name):
    return pg.image.load(str(ROOT / name))


@lru_cache(maxsize=1)
def sky():
    return _image("sky.jpg").convert()


@lru_cache(maxsize=1)
def inspect_sky(size):
    source = sky()
    crop = pg.Rect((0, 0), size).fit(source.get_rect())
    return pg.transform.smoothscale(source.subsurface(crop), size)


def _rgb(rgb, alpha=None):
    """Build a surface over an array in top-to-bottom scan order."""
    h, w = rgb.shape[:2]
    data = np.empty((h, w, 4), np.uint8)
    data[:, :, :3] = np.clip(rgb, 0, 255)
    data[:, :, 3] = 255 if alpha is None else alpha
    return pg.image.frombuffer(data, (w, h), "RGBA")


def _gray(name):
    return pg.surfarray.array3d(_image(name))[:, :, 0].T.copy()


def _soft(lo, hi, x):
    s = np.clip((x-lo)/(hi-lo), 0, 1)
    return s*s*(3-2*s)


def _texture(a):
    # Duplicate the wrap so a uniform offset works without a modulo per pixel.
    return np.concatenate((a, a), axis=1).reshape(-1)


@lru_cache(maxsize=10)
def _land(material):
    image = _image(material+".jpg")
    w, h = image.get_size()
    tex = np.frombuffer(pg.image.tobytes(image, "RGBA"), np.uint32).reshape(h, w)
    return _texture(tex), w


@lru_cache(maxsize=3)
def _mask(name):
    a = _gray(name+".png")
    return _texture(a), a.shape[1]


def _uv(longitude, latitude, width):
    """One linear index per screen pixel. Half-texel rounding avoids angular bands."""
    u = np.rint((longitude/math.tau+.5)*width).astype(np.int32) % width
    v = np.rint((latitude/math.pi+.5)*(width//2-1)).astype(np.int32)
    return v*(width*2)+u


def _sample(texture, uv, offset):
    data, width = texture
    return data[uv + round(offset*width/math.tau) % width]


@lru_cache(maxsize=20)
def _sphere(key, d):
    # Projection, terminator and atmospheric scattering remain fixed as terrain turns.
    _, tilt, rim = SURFACES[key]
    y, x = np.mgrid[:d, :d].astype(np.float32)
    x = (x+.5)*(2/d)-1
    y = (y+.5)*(2/d)-1
    r = np.hypot(x, y)
    z = np.sqrt(np.maximum(0, 1-r*r))
    u = x*math.cos(tilt)-y*math.sin(tilt)
    v = y*math.cos(tilt)+x*math.sin(tilt)
    depth = z
    if key == "earth":
        v, depth = v*.99-z*.141, z*.99+v*.141
    lon, lat = np.arctan2(u, depth), np.arcsin(v.clip(-1, 1))
    main = _uv(lon, lat, _land(key)[1])
    wet = key in ("earth", "terran", "ocean", "gaia")
    cloud = _uv(lon+.034*np.sin(v*9.63), lat, _mask("cloud")[1]) if wet else None
    lights = main if key == "earth" else _uv(lon, lat, _mask("lights")[1])
    light = -.852*x-.152*y+.49*z
    day = np.clip(light+.031, 0, 1)**.73
    edge = 1-z
    shade = _rgb(day[..., None]*[292, 281, 269]+[13, 19, 26])
    glow = (.08+.97*light.clip(0, 1))*(edge*edge*.84+.143*edge)
    add = glow[..., None]*rim + [3, 6, 12]
    add += (np.exp(-(z/.188)**2)*(.09+.77*light.clip(0, 1)))[..., None]*[213, 203, 183]
    if wet:
        shine = np.clip(-.495*x-.088*y+.865*z, 0, 1)**78
        add += shine[..., None]*[72, 81, 88]
        add += (_soft(-.05, .14, light)*np.exp(-(z/.89)**2))[..., None]*[5, 33, 75]
    night = _soft(.04, -.19, light)
    return main, cloud, lights, shade, _rgb(add), night


@lru_cache(maxsize=20)
def _halo(key, d):
    strength = .93 if key in ("earth", "terran", "ocean", "gaia") else .48
    y, x = np.mgrid[:d, :d].astype(np.float32)
    x, y = (x+.5-d*.5)*2.5/d, (y+.5-d*.5)*2.5/d
    gap = np.hypot(x, y)-1
    halo = .22*np.exp(-(gap/.091)**2)+.55*np.exp(-(gap/.025)**2)+.36*np.exp(-(gap/.011)**2)
    halo *= strength*(.07+np.clip(.31-.87*x-.17*y, 0, 1))
    return _rgb(halo[..., None]*SURFACES[key][2])


@lru_cache(maxsize=2)
def _emission(lava):
    hue = (1.37, .30, .047) if lava else (1.29, .75, .21)
    rgb = np.clip(np.arange(256)[:, None]*hue, 0, 255)
    return np.column_stack((rgb, np.full(256, 255))).astype('B').view(np.uint32).ravel()


@lru_cache(maxsize=5)
def _districts(key):
    """Warm urban clusters follow continents, with their own diffuse glow."""
    light = _image("lights.png").convert(32)
    width, height = light.get_size()
    # Broad patches of settlements with dark country between them. Only
    # Earth uses the continental light map. Other worlds have their own towns.
    rng = np.random.default_rng(crc32(key.encode()))
    density = np.zeros((height, width), dtype="f")
    for w, strength in ((48, .55), (132, .30), (328, .15)):
        grid = rng.integers(0, 256, (w//2, w), dtype="B")
        field = pg.image.frombuffer(np.repeat(grid[..., None], 3, axis=2), (w, w//2), "RGB")
        broad = pg.transform.smoothscale(field, (width, height))
        density += pg.surfarray.array3d(broad)[:, :, 0].T*strength
    if key == "earth":
        level = pg.surfarray.array3d(light)[:, :, 0].T.astype("f")
        level *= np.clip((density-46)/89, .04, 1.11)
    else:
        level = np.clip((density-131)*4.7, 0, 255)
        level *= rng.random(level.shape, dtype=np.float32)**4
    glow = pg.surfarray.make_surface(np.repeat(level.T[..., None].clip(0, 255).astype("B"), 3, axis=2))
    haze = pg.transform.smoothscale(glow, (width//9, height//9))
    haze = pg.transform.smoothscale(haze, (width, height))
    level += pg.surfarray.array3d(haze)[:, :, 0].T*.91
    if key in weather_fx.WET and key != "earth":
        world = pg.transform.smoothscale(_image(key+".jpg"), (width, height))
        rgb = pg.surfarray.array3d(world).astype(np.int16)
        # Exclude open water. Ocean colonies use the brighter shallow shelves.
        if key == "ocean":
            level *= np.clip((rgb[:, :, 1].T.astype("f")-67)/56, 0, 1)
        else:
            level *= np.clip((rgb[:, :, 0].T-rgb[:, :, 2].T+39)/54, 0, 1)
    return _texture(np.clip(level, 0, 255).astype("B")), width


@lru_cache(maxsize=10)
def _sunset(d):
    y, x = np.mgrid[-1:1:complex(d), -1:1:complex(d)].astype("f")
    z = np.sqrt(np.maximum(0, 1-x*x-y*y))
    sun = -.852*x-.152*y+.49*z
    twilight = np.exp(-((sun-.04)/.142)**2)
    return _rgb(twilight[..., None]*(41, 15, 6))


def _globe(key, d, angle, weather, inhabited, population=None, t=0., phase=0.):
    uv, cloud, lights, shade, glow, night = _sphere(key, d)
    data = _sample(_land(key), uv, angle)
    surface = pg.image.frombuffer(data, (d, d), "RGBA")
    living = population is not None
    cover = None
    if living and key in weather_fx.DECKS:
        cover = weather_fx.deck(key, lights, cloud, _mask("cloud"), weather, t, phase)
        weather_fx.shade_clouds(surface, cover, key)
    elif cloud is not None:
        cover = _sample(_mask("cloud"), cloud, weather)
    if cover is not None:
        layer = pg.Surface((d, d), pg.SRCALPHA)
        layer.fill(weather_fx.DECKS[key][0] if living else (238, 245, 253))
        pg.surfarray.pixels_alpha(layer)[:] = cover.T
        surface.blit(layer, (0, 0))
    surface.blit(shade, (0, 0), special_flags=pg.BLEND_RGB_MULT)
    surface.blit(glow, (0, 0), special_flags=pg.BLEND_RGB_ADD)

    if living and key in weather_fx.WET:
        surface.blit(_sunset(d), (0, 0), special_flags=pg.BLEND_RGB_ADD)

    def emit(intensity, lava):
        emission = _emission(lava)[intensity]
        surface.blit(pg.image.frombuffer(emission, (d, d), "RGBA"), (0, 0), special_flags=pg.BLEND_RGB_ADD)

    if key == "volcanic":
        emit(_sample(_mask("lava"), uv, angle), True)
    show_cities = population > 0 if living else key != "volcanic"
    if inhabited and show_cities:
        if living:
            intensity = _sample(_districts(key), lights, angle)
            intensity = weather_fx.settlement_curve(min(16, population))[intensity]
        else:
            intensity = _sample(_mask("lights"), lights, angle)
        amount = night*intensity
        if cover is not None:
            amount *= 1-.002*cover
        emit(amount.astype("B"), False)
    if living and (key in weather_fx.WET or key in ("giant", "toxic")):
        weather_fx.lightning(surface, cover, t, phase)
    return surface


_still_globe = lru_cache(maxsize=10)(_globe)


@lru_cache(maxsize=24)
def _limb(d):
    # Apply coverage after resampling. SDL smoothscale can reduce fully opaque
    # pixels to alpha 251, leaving a faint ship silhouette on the far side.
    axis = np.arange(d, dtype=np.float32)+.5-d*.5
    gap = d*.5+.5-np.hypot(axis, axis[:, None])
    return (np.clip(gap, 0, 1)*255).astype("B")


def _put(canvas, image, center, size, mode=0):
    if image.get_size() != size:
        image = pg.transform.smoothscale(image, size)
    pg.Surface.blit(canvas, image, image.get_rect(center=center), special_flags=mode)


def world_art(canvas, world, seed, center, diameter, t, *, earth=False, projection_size=None, living=False, inspect=False):
    key = "earth" if earth else "giant" if world.is_gas_giant else world.biome.lower()
    spin = SURFACES[key][0]
    start = .591 if earth else math.tau*crc32(seed.encode())/2**32
    angle = start-t*spin
    px = canvas.point(center)
    size = max(8, round(diameter*canvas.scale))
    # Bound shading work at UHD. Quantization also bounds projection-cache churn on resizing.
    # During a zoom, keep one projection per planet rather than evicting
    # the live scene's cached geometry at each intermediate diameter.
    d = min(480 if inspect else 304, (((projection_size or size)+15)//16)*16)
    halo = _halo(key, round(d*1.25))
    _put(canvas, halo, px, (round(size*1.25),)*2, pg.BLEND_RGB_ADD)
    draw = _globe if t else _still_globe
    options = (world.population, t, 0. if earth else start) if living else ()
    globe = draw(key, d, angle, angle-.024*t, world.colonized, *options)
    if size != d:
        globe = pg.transform.smoothscale(globe, (size, size))
    pg.surfarray.pixels_alpha(globe)[:] = _limb(size)
    pg.Surface.blit(canvas, globe, globe.get_rect(center=px))


@lru_cache(maxsize=1)
def _plasma():
    heat = _gray("plasma.jpg")
    return _texture(heat), heat.shape[1]


@lru_cache(maxsize=1)
def _sun_projection():
    # The visible crop extends from x=58 to x=310 on a 310 px stellar radius.
    y, x = np.mgrid[-310:310, 58:310].astype(np.float32)
    x, y = (x+.5)/310, (y+.5)/310
    r = np.hypot(x, y)
    z = np.sqrt(np.maximum(0, 1-r*r))
    uv = _uv(np.arctan2(x, z), np.arcsin(y), _plasma()[1])
    base = 41+z*28-41*r*r+91*np.exp(-((r-1)*25)**2)
    alpha = np.clip((1-r)*310+.5, 0, 1)
    return uv, base.astype(np.int16), (alpha*255).astype('B')


@lru_cache(maxsize=5)
def _palette(kind):
    colors = STARS[kind]
    rgb = np.array([np.interp(np.arange(256), (0, 134, 253), row) for row in zip(*colors)]).T
    return np.column_stack((rgb, np.full(256, 255))).astype('B', order='C').view(np.uint32).ravel()


@lru_cache(maxsize=1)
def _solar_disc(kind, phase):
    uv, base, alpha = _sun_projection()
    heat, _ = _plasma()
    # Two frequencies of rotating granulation. The visible limb is hotter.
    step, fraction = divmod(phase, 8)
    a = heat[uv+step % 2048].astype(np.int16)
    b = heat[uv+(step+1) % 2048].astype(np.int16)
    v = ((8-fraction)*a+fraction*b)*3+heat[uv+(step*2+548) % 2048].astype(np.int16)*8
    colors = _palette(kind)[np.clip((v >> 5)+base, 0, 255)]
    art = pg.image.frombuffer(colors, (252, 620), "RGBA")
    pg.surfarray.pixels_alpha(art)[:] = alpha.T
    return art


def _tint(image, kind):
    if kind == "Yellow dwarf":
        return image
    rgb = pg.surfarray.array3d(image).transpose(1, 0, 2).astype('f')
    hot = STARS[kind][1]
    brightness = rgb[..., 0]*.78+rgb[..., 1]*.22
    return _rgb(brightness[..., None]*np.array(hot, dtype=np.float32)/255+rgb[..., 2, None]*.45)


@lru_cache(maxsize=1)
def _flares(kind):
    return _tint(_image("flares.png"), kind)


def sun(canvas, kind, center, radius, t):
    x, y = canvas.point(center)
    scale = radius*canvas.scale/310
    # Cross-fade neighbouring flare samples and reverse at the endpoints.
    phase = 19-abs((t*3.1) % 38-19)
    i = min(18, int(phase))
    sheet = _flares(kind)

    def frame(k):
        return sheet.subsurface((k%4*288, k//4*316, 288, 316))

    loop = frame(i).copy()
    blend = frame(i+1).copy()
    blend.set_alpha(round(255*(phase-i)))
    loop.blit(blend, (0, 0))
    _put(canvas, loop, (x+round(298*scale), y), (round(480*scale), round(528*scale)), pg.BLEND_RGB_ADD)
    disc = _solar_disc(kind, -round(t*6.8*8))
    # Align both edges at the same integer coordinates as the corona.
    left = x+round(58*scale)
    size = (x+round(310*scale)-left, 2*round(310*scale))
    pg.Surface.blit(canvas, pg.transform.smoothscale(disc, size), (left, y-size[1]//2))


@lru_cache(maxsize=1)
def _background(size, center, radius, kind, orbits):
    w, h = size
    field = pg.Surface(size)
    source = sky()
    field.blit(pg.transform.smoothscale(source.subsurface(pg.Rect(0, 0, w, h).fit(source.get_rect())), size), (0, 0))
    sx, sy = center
    for px, py in orbits:
        axis = math.hypot(px-sx, (py-sy)/.348)
        points = [(sx+math.cos(a/100)*axis, sy+math.sin(a/100)*axis*.348) for a in range(-158, 159)]
        pg.draw.aalines(field, (44, 66, 87), False, points)
    factor = radius/310
    rays = pg.transform.smoothscale(_tint(_image("corona.jpg"), kind), (round(1040*factor), round(940*factor)))
    field.blit(rays, (sx+round(58*factor), sy-rays.get_height()//2), special_flags=pg.BLEND_RGB_ADD)
    return field


@lru_cache(maxsize=4)
def _title_shade(width, height):
    # A two-column strip expanded once into a soft, dark header scrim.
    strip = pg.Surface((2, height), pg.SRCALPHA)
    for y in range(height):
        alpha = round(218*min(1, (height-y)/max(1, min(height*.50, 88))))
        strip.fill((3, 10, 21, alpha), (0, y, 2, 1))
    return pg.transform.smoothscale(strip, (width, height))


@lru_cache(maxsize=24)
def _shade(size):
    w, h = size
    y, x = np.mgrid[-1:1:complex(h), -1:1:complex(w)]
    alpha = 226*np.exp(-(x*x*3+y*y*3))
    image = pg.Surface(size, pg.SRCALPHA)
    image.fill((1, 6, 14))
    pg.surfarray.pixels_alpha(image)[:] = alpha.astype('B').T
    return image


def caption_shadow(canvas, center, width, height):
    size = round(width*canvas.scale), round(height*canvas.scale)
    _put(canvas, _shade(size), canvas.point(center), size)


def backdrop(canvas, area, center, radius, kind, layout, t, title_height):
    pixels = canvas.rect(area)

    def local(point):
        x, y = canvas.point(point)
        return x-pixels.x, y-pixels.y

    orbits = tuple(local(pos) for _, pos, _, _ in layout)
    bg = _background(pixels.size, local(center), round(radius*canvas.scale), kind, orbits)
    pg.Surface.blit(canvas, bg, pixels)
    rng = Random(444)
    for _ in range(82):
        x, y = rng.randrange(area.w), rng.randrange(area.h)+area.y
        mag = .51+.41*math.sin(rng.uniform(0, math.tau)+t*rng.uniform(.52, 2.1))
        if x > radius:
            canvas.set_at((x, y), (int(141*mag), int(188*mag), int(250*mag)))
    sun(canvas, kind, center, radius, t)
    height = round((title_height+40)*canvas.scale)
    pg.Surface.blit(canvas, _title_shade(pixels.w, height), pixels.topleft)


def _orbit_point(angle, a, b):
    # A tilted, foreshortened circular path. Positive depth faces the viewer.
    x, y = a*math.cos(angle), b*math.sin(angle)
    return (x*.978+y*.208, y*.978-x*.208)


@lru_cache(maxsize=32)
def _track(a, b, front):
    line = pg.Surface((2*a+4, 2*a+4), pg.SRCALPHA)
    offset = 0 if front else math.pi
    points = [_orbit_point(offset+math.pi*i/160, a, b) for i in range(161)]
    pg.draw.aalines(line, (129, 210, 253, 127), False, [(a+2+x, a+2+y) for x, y in points])
    return line


def orbit(canvas, center, diameter, width, ships, t, *, front, track_visible=True, game=None):
    """Draw the far half before the world, so the globe occludes passing ships."""
    scale = canvas.scale
    radius = diameter*scale/2
    a = round(max(radius+10*scale, min(radius*1.77, width*scale*.49)))
    b = round(radius*.61)
    origin = canvas.point(center)
    if track_visible:
        track = _track(a, b, front)
        pg.Surface.blit(canvas, track, track.get_rect(center=origin))
    for index, ship in enumerate(ships):
        angle = -.41+math.tau*(t/13.8+index/len(ships))
        depth = math.sin(angle)
        if (depth >= 0) != front:
            continue
        x, y = _orbit_point(angle, a, b)
        dx, dy = _orbit_point(angle+math.pi/2, a, b)
        height = max(10, round(min(scale*45, max(scale*21, radius*.35))*(1+.21*depth)))
        sprite = ship_sprite(ship.kind, 96, design=ship.design, race=style(game, ship.owner))
        if sprite is None:
            continue
        local = pg.Surface((height*3, height*3), pg.SRCALPHA)
        center_x, center_y = local.get_rect().center
        length = math.hypot(dx, dy)
        for side in (-1, 1):
            for j in range(18):
                f = 1-j/18
                along = height*(.43+.4*f)/length
                across = height*.128*side/length
                pos = (round(center_x-dx*along+dy*across), round(center_y-dy*along-dx*across))
                pg.draw.circle(local, (79+j*7, 182+j*4, 255, 12+j*14), pos, max(1, round(height*(1-f)*.065)))
        craft = pg.transform.rotozoom(sprite, -90-math.degrees(math.atan2(dy, dx)), height/96)
        local.blit(craft, craft.get_rect(center=local.get_rect().center))
        pixel = round(origin[0]+x), round(origin[1]+y)
        pg.Surface.blit(canvas, local, local.get_rect(center=pixel))


@lru_cache(maxsize=16)
def _ring(r):
    # Supersampling keeps fine arcs and the pointer legible at low UI scales.
    resolution = 3
    radius = r*resolution
    half = radius+16*resolution
    ring = pg.Surface((half*2, half*2), pg.SRCALPHA)
    rect = pg.Rect(half-radius, half-radius, 2*radius, 2*radius)
    pg.draw.ellipse(ring, (249, 191, 95, 119), rect, resolution)
    for k in range(4):
        angle = k*math.pi/2
        pg.draw.arc(ring, (254, 211, 142), rect, angle-.165, angle+.165, resolution*2)
    pg.draw.polygon(ring, (254, 211, 142), [(half-18, 11), (half+18, 11), (half, 32)])
    return pg.transform.smoothscale(ring, (2*(r+16),)*2)


def selection(canvas, center, diameter, t):
    image = _ring(round((diameter/2+min(16, diameter*.067))*canvas.scale))
    image.set_alpha(round(225+28*math.sin(2.3*t)))
    pg.Surface.blit(canvas, image, image.get_rect(center=canvas.point(center)))
