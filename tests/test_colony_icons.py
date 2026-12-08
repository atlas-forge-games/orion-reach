"""The colony pictograms stay distinct and transparent at actual HUD sizes."""

import unittest

import pygame as pg

from orion.colony_icons import ICON_ORDER, scaled_resource_art
from orion.planet_view import ROLE_COLORS
from orion.ui import ASSETS, INK


class ColonyIconTests(unittest.TestCase):
    def test_all_eight_shapes_survive_hud_sizing_without_a_background(self):
        sheet = pg.image.load(str(ASSETS / "resources" / "colony-icons.png"))
        self.assertEqual(sheet.get_width(), 2 * sheet.get_height())
        for size in (16, 22):
            shapes = set()
            for kind in ICON_ORDER:
                with self.subTest(kind=kind, size=size):
                    image = scaled_resource_art(kind, size)
                    mask = pg.mask.from_surface(image, 96)
                    self.assertGreater(mask.count(), size * size // 6)
                    self.assertLess(mask.count(), 3 * size * size // 4)
                    for x, y in ((0, 0), (0, size-1), (size-1, 0), (size-1, size-1)):
                        self.assertEqual(image.get_at((x, y)).a, 0)
                    shapes.add(pg.image.tobytes(mask.to_surface(), "RGB"))
            self.assertEqual(len(shapes), 8)

    def test_four_jobs_and_selected_workers_keep_the_same_countable_figure(self):
        master = scaled_resource_art("worker", 24)
        samples = []
        for tint in (*ROLE_COLORS.values(), INK):
            image = scaled_resource_art("worker", 24, tint)
            self.assertEqual(pg.image.tobytes(master, "RGBA")[3::4], pg.image.tobytes(image, "RGBA")[3::4])
            self.assertLessEqual(image.get_bounding_rect(min_alpha=96).w, 15)  # Densest group spacing.
            samples.append(image.get_at((12, 12))[:3])
        self.assertEqual(len(set(samples)), 5)
        self.assertGreater(sum(samples[-1]), max(sum(color) for color in samples[:-1]))
