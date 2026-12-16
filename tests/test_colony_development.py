import random
import unittest
from types import SimpleNamespace

import pygame as pg

from orion import colony_development as city


class DevelopmentTests(unittest.TestCase):
    def test_growth_retains_sites_and_rng(self):
        state = random.getstate()
        prev = set()
        for pop in range(1, 17):
            new = set(city.districts("42:1:0", pop, 0))
            self.assertLess(prev, new)
            prev = new
        self.assertEqual(state, random.getstate())
        self.assertNotEqual(city.districts("other", 8, 0), city.districts("42:1:0", 8, 0))

    def test_factory_count(self):
        for factories in range(4):
            sites = city.districts("42", 8, factories)
            self.assertEqual(sum(site[-1] == 2 for site in sites), min(2, factories))

    def test_frames(self):
        self.assertEqual(len(city._tiles()), 6)
        for size in [(640, 310), (1392, 406), (1920, 480)]:
            surface = pg.Surface(size, pg.SRCALPHA)
            area = surface.get_rect().inflate(-30, -30)
            def frame(seconds):
                surface.fill((0,0,0,0))
                city.draw(surface, area, "seed", 12, 1, seconds, None)
                self.assertTrue(area.contains(surface.get_bounding_rect()))
                self.assertLess(surface.get_bounding_rect().bottom, area.centery)
                return pg.image.tobytes(surface, "RGBA")
            still = frame(0)
            self.assertNotEqual(frame(1), frame(3))
            self.assertEqual(still, frame(0))

    def test_lamps_and_no_population(self):
        lamps = SimpleNamespace(lights=[])
        surface = pg.Surface((800, 360), pg.SRCALPHA)
        city.draw(surface, surface.get_rect(), 'test', 0, 0, 0, lamps)
        self.assertFalse(lamps.lights)
        city.draw(surface, surface.get_rect(), 'test', 10, 1, 1, lamps)
        self.assertTrue(pg.surfarray.array3d(lamps.lights[0][0]).any())
