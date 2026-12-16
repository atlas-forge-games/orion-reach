"""Campaign event cards. The dialogue holds presentation state only."""
from dataclasses import dataclass
from functools import lru_cache
from math import sin, pi
from random import Random

import pygame as pg

from .ui import ASSETS, font

GOLD = (246, 198, 129)
MODES = {"major": "Major only", "all": "All", "off": "Off"}


@dataclass(frozen=True)
class Event:
    art: str
    location: str
    year: int
    title: str
    story: str
    outcome: str
    major: bool = True


def colony(game, planet, first):
    title = "A New Beginning" if first else "A New Colony"
    story = (f"The first settlers have landed on {planet.name}. "
             f"{game.empire_name} has established a new home among the stars.")
    return Event("landing", planet.name, game.year, title, story,
                 f"Colony established    ·    Population {planet.population} billion", first)


def cycle_mode(app):
    modes = tuple(MODES)
    key = app.settings.get("cinematic_events", "major")
    app.settings["cinematic_events"] = modes[(modes.index(key)+1) % len(modes)]
    app.save_preferences()


def show(app, event):
    mode = app.settings.get("cinematic_events", "major")
    if mode == "off" or (mode == "major" and not event.major) or app.dialog:
        return False
    app.dialog = {"cinematic": event, "started": app.time, "return_focus": app.focus}
    app.focus, app.pressed, app.buttons = "dialog_continue", None, []
    return True


def dismiss(app):
    if app.settings["animated_background"]:
        app.dialog.setdefault("closing", app.time)
    else:
        app.cancel_dialog()


def smooth(t):
    t = max(0., min(1., t))
    return t*t*(3-2*t)


@lru_cache(maxsize=3)
def source(name):
    try:
        return pg.image.load(str(ASSETS / "events" / (name+".png")))
    except (OSError, pg.error):
        return None


@lru_cache(maxsize=3)
def valley(size):
    w,h = size
    image = source("valley")
    if image is None:
        blank = pg.Surface(size)
        blank.fill((24,46,68))
        return blank
    crop = pg.Rect(0,0,w,h).fit(image.get_rect())
    crop.center = image.get_rect().center
    return pg.transform.smoothscale(image.subsurface(crop), size)


@lru_cache(maxsize=8)
def ship(width):
    raw = source("lander")
    if raw is not None:
        return pg.transform.smoothscale(raw,(width, max(1,round(width*raw.get_height()/raw.get_width()))))


@lru_cache(maxsize=64)
def puff(width, color):
    height = max(3, width//2)
    s = pg.Surface((width,height), pg.SRCALPHA)
    for i in range(24,0,-1):
        r = pg.Rect(0,0,max(1,width*i//24),max(1,height*i//24))
        r.center = s.get_rect().center
        pg.draw.ellipse(s, (*color,round(150*(1-i/25)**2)), r)
    return s


def mist(surface, x, y, width, color, alpha):
    cloud = puff(max(4,4*round(width/4)), color)
    cloud.set_alpha(round(alpha))
    surface.blit(cloud, cloud.get_rect(center=(round(x),round(y))))


@lru_cache(maxsize=8)
def jet(width, height):
    glow = pg.Surface((width,height), pg.SRCALPHA)
    for y in range(height):
        v = y/height
        radius = width*(.22+.25*v)
        for x in range(width):
            u = abs(x-width/2)/radius
            gain = max(0, 1-u*u)*(1-v)**1.35
            glow.set_at((x,y),(round(70+185*gain),round(151+104*gain),255,round(255*gain)))
    return glow


def landing(s, seconds):
    w,h = s.get_size()
    s.blit(valley((w,h)),(0,0))
    t = seconds
    # The ridge and settlement stay fixed. Wind and traffic move independently.
    for i in range(9):
        x = (.30+.083*i+.025*sin(t*.17+i))*w
        mist(s,x,h*(.52+.045*sin(i*3)),w*.18,(246,228,209),95)
    distant = ship(max(6,round(w*.017)))
    if distant:
        for i in range(2):
            u = (t/32+.48-i*.065)%1
            x,y = round(u*w),round(h*(.23-.15*u+.037*i))
            pg.draw.aaline(s,(214,213,216),(x-w*.032,y+h*.01),(x,y))
            s.blit(distant,distant.get_rect(center=(x,y)))
    craft = ship(max(12,round(min(.245*w,.595*h/.69))))
    if craft is None:
        return
    approach = smooth(t/6.5)
    box = craft.get_rect(midbottom=(round(w*(.836+.007*approach)),
                                   round(h*(.434+.183*approach+.004*sin(t*2)))))
    # Attachment points on the five illuminated nozzles, in sprite coordinates.
    for i,(u,v) in enumerate(((.128,.924),(.242,.871),(.492,.945),(.75,.805),(.889,.918))):
        x,y = box.x+round(box.w*u),box.y+round(box.h*v)
        length = max(5,round(h*(.29-.094*approach)*(1+.045*sin(t*18+i)))//4*4)
        beam = jet(max(6,round(box.w*.15)),length)
        s.blit(beam,beam.get_rect(midtop=(x,y)))
    s.blit(craft,box)
    rng = Random(158)
    for i in range(68):
        age = (rng.random()+t*.39)%1
        direction = 1 if i%2 else -1
        x = box.centerx+direction*box.w*(rng.uniform(.02,.31)+.46*age)
        y = h*(.695-age*rng.uniform(.015,.13)+rng.uniform(-.028,.028))
        mist(s,x,y,box.w*(.14+.30*age),(255,202,137),
             (50+176*approach)*sin(pi*age))


SCENES = {"landing": landing}


def line(s, value, x, y, width, size, color, family="sans"):
    face = font(max(1,round(size)),family)
    while len(value)>1 and face.size(value)[0]>width:
        value = value[:-2]+"…"
    s.blit(face.render(value,True,color),(round(x),round(y)))


def continue_rect(size):
    w,h = size
    bottom = h-min(round(w*.407),round(h*.70))
    rect = pg.Rect(0,0,round(w*.168),round(bottom*.223))
    rect.midright = w-round(w*.038),h-round(bottom*.19)
    return rect


def panel(size, event, seconds, active):
    w,h = size
    card = pg.Surface(size)
    card.fill((9,22,34))
    art_h = min(round(w*.407),round(h*.70))
    scene = card.subsurface((0,0,w,art_h))
    SCENES[event.art](scene,seconds)
    footer = h-art_h
    unit = min(w/1400,footer/230)
    pad = round(w*.038)
    def row(fraction):
        return art_h+round(footer*fraction)
    pg.draw.line(card,GOLD,(0,art_h),(w,art_h))
    pg.draw.rect(card,GOLD,card.get_rect(),max(1,round(2*unit)))
    for x,dx in ((0,1),(w-1,-1)):
        for y,dy in ((0,1),(h-1,-1)):
            a=max(3,round(9*unit))
            pg.draw.lines(card,GOLD,False,[(x,y+dy*2*a),(x+dx*a,y+dy*2*a),
                          (x+dx*a,y+dy*a),(x+dx*2*a,y+dy*a),(x+dx*2*a,y)])
    width = w-2*pad
    line(card,f"{event.location.upper()}     ·     YEAR {event.year}",pad,row(.075),width,21*unit,GOLD,"mono")
    line(card,event.title,pad,row(.195),width,51*unit,(249,247,241),"title")
    size = max(1,21*unit)
    while size>14*unit and font(max(1,round(size))).size(event.story)[0]>width:
        size -= .5
    line(card,event.story,pad,row(.505),width,size,(236,241,247))
    button = continue_rect(size=(w,h))
    blue = (117,232,246)
    radius = max(3,round(15*unit))
    cx,cy = pad+radius,button.centery
    for rw in (radius,round(radius*.5)):
        pg.draw.arc(card,blue,(cx-rw,cy-radius,2*rw,2*radius),0,pi,max(1,round(2*unit)))
    pg.draw.line(card,blue,(cx-radius,cy),(cx+radius,cy))
    pg.draw.line(card,blue,(cx,cy),(cx,cy-radius-3))
    line(card,event.outcome,pad+3*radius,cy-round(15*unit),button.left-pad-4*radius,21*unit,blue)
    cut = max(2,round(9*unit))
    l,t,r,b = button.left,button.top,button.right,button.bottom
    corners = [(l+cut,t),(r,t),(r,b-cut),(r-cut,b),(l,b),(l,t+cut)]
    pg.draw.polygon(card,(255,220,149) if active else (237,184,100),corners)
    pg.draw.lines(card,(255,231,173),True,corners,max(1,round(2*unit)))
    caption = font(max(1,round(19*unit)),"sans_bold").render("CONTINUE   ›",True,(32,24,16))
    card.blit(caption,caption.get_rect(center=button.center))
    return card,button


def layout(size):
    w,h = size
    width = max(1,min(round((.95 if w<1150 else .86)*w),round(1.63*h)))
    height = max(1,round(width*.567))
    return pg.Rect((w-width)//2,(h-height)//2,width,height)


def draw(app):
    d = app.dialog
    elapsed = max(0,app.time-d["started"])
    motion = app.settings["animated_background"]
    fade = smooth(elapsed/.4) if motion else 1
    if "closing" in d:
        fade *= 1-smooth((app.time-d["closing"])/.22)
        if app.time-d["closing"]>=.22:
            app.cancel_dialog()
            return
    canvas = app.canvas
    frame = layout(canvas.get_size())
    mask = pg.Surface(canvas.get_size())
    mask.set_alpha(round(fade*193))
    pg.Surface.blit(canvas,mask,(0,0))
    active = app.pressed=="dialog_continue" or continue_rect(frame.size).move(frame.topleft).collidepoint(app.mouse)
    card,button = panel(frame.size,d["cinematic"],elapsed if motion else 4,active)
    card.set_alpha(round(fade*255))
    pg.Surface.blit(canvas,card,frame)
    app.button("dialog_continue","Continue",button.move(frame.topleft),lambda:dismiss(app),"hotspot")
