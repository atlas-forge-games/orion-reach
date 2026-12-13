"""Resolution-independent line icons for the title screen."""

import math
from functools import lru_cache

import pygame as pg


@lru_cache(maxsize=54)
def _glyph(name, size, tint):
    # Thin technical icons rendered at the same physical size as the map.
    k = 5
    scale = size * k / 40
    icon = pg.Surface((size * k, size * k), pg.SRCALPHA)

    def pt(x, y):
        return round(scale * x), round(scale * y)

    def stroke(points, w=1.8, loop=False):
        points = [pt(*p) for p in points]
        pg.draw.lines(icon, tint, loop, points, round(scale * w))
        if not loop:
            for p in (points[0], points[-1]):
                pg.draw.circle(icon, tint, p, round(scale * w / 2))

    def ring(x, y, r, w=1.8):
        pg.draw.circle(icon, tint, pt(x, y), round(scale * r), round(w * scale))

    def arc(x, y, r, first, last, w=1.8):
        stroke(
            [
                (x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)))
                for a in range(first, last + 1, 2)
            ],
            w,
        )

    def poly(points):
        pg.draw.polygon(icon, tint, [pt(*p) for p in points])

    if name == "new":

        def nova(x, y, r):
            pts = []
            for n in range(8):
                t = n * math.pi / 4
                a = r if n % 2 == 0 else 0.30 * r
                pts.append((x + a * math.cos(t), y + a * math.sin(t)))
            return pts

        stroke(nova(17, 22, 14.4), 1.85, True)
        poly(nova(30.4, 8.6, 6.6))
        poly(nova(32, 31.8, 4.2))
    elif name == "resume":
        arc(20, 20, 16, 30, 330, 1.8)
        poly([(16, 11), (16, 29), (29, 20)])
    elif name == "load":
        stroke([(5, 28), (5, 8), (15, 8), (19, 12), (34, 12), (34, 15)])
        stroke([(4.8, 32), (9, 17.5), (37.8, 17.5), (33.5, 32)], 1.9, True)
    elif name == "quit":
        arc(20, 21, 14.4, -59, 239, 2.1)
        stroke([(20, 3.8), (20, 21)], 2.3)
    elif name == "settings":
        pts = []
        for i in range(8):
            for d, rad in [(-22.5, 13), (-14, 13), (-9.1, 17), (9.1, 17), (14, 13)]:
                t = math.radians(45 * i + d)
                pts.append((20 + rad * math.cos(t), 20 + rad * math.sin(t)))
        stroke(pts, 1.9, True)
        ring(20, 20, 6.5, 2)
    elif name == "about":
        ring(20, 20, 16, 2)
        ring(20, 12, 1.8, 0)
        stroke([(17, 18), (20, 18), (20, 28)], 2.4)
        stroke([(17, 28), (23, 28)], 2)
    elif name == "replay":
        arc(20, 20, 15, 162, 502, 2.2)
        stroke([(2.8, 15.2), (5.4, 24.5), (12.3, 18.3)], 2.3)
        poly([(17, 12.7), (17, 27.3), (28, 20)])
    return pg.transform.smoothscale(icon, (size, size))


def draw_icon(surface, key, center, size, color):
    image = _glyph(key, max(1, round(surface.scale * size)), tuple(color))
    pg.Surface.blit(surface, image, image.get_rect(center=surface.point(center)))
