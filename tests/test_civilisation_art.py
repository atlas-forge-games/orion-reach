"""Renderer checks for campaign styles without a running campaign."""
import unittest
from types import SimpleNamespace
import pygame as pg
from orion import civilisation_art as art, modular_art as modular, fleet_art as fleet


class CivilisationArtTests(unittest.TestCase):
    def test_owner(self):
        game = SimpleNamespace(race_id='skirr', opponents={'rival': SimpleNamespace(race_id='aelari')})
        self.assertEqual(art.style(game, 'player'), 'skirr')
        self.assertEqual(art.style(game, 'rival'), 'aelari')
        self.assertIsNone(art.style(game, 'pirate'))

    def test_all_hulls_and_mounts(self):
        self.assertEqual(len(art._atlas()), 12)
        for race in art._atlas():
            for kind in modular.KINDS:
                with self.subTest(race=race, kind=kind):
                    image = art.hull(race, kind)
                    self.assertIsNotNone(image)
                    rects = modular.mount_rects(kind, image.get_rect(), race=race)
                    self.assertEqual(len(rects), sum(modular.counts(kind))+2)
                    for key, rect in rects.items():
                        self.assertGreater(image.get_at(rect.center).a, 120, key)
                        self.assertEqual(len(rect.collidelistall(list(rects.values()))), 1, key)
                    surface = pg.Surface((420,560), pg.SRCALPHA)
                    bounds = modular.draw(surface, kind, surface.get_rect(), cutaway=True, race=race)
                    self.assertTrue(surface.get_rect().contains(bounds))
                    self.assertTrue(surface.get_bounding_rect().w)

    def test_cached_fleets(self):
        for kind in modular.KINDS:
            def render(race):
                return pg.image.tobytes(fleet.ship_sprite(kind, 150, race=race), "RGBA")
            terran = render(None)
            self.assertEqual(terran, render('terran'))
            self.assertEqual(terran, render('unknown'))
            styles = {render(r) for r in art._atlas()}
            self.assertEqual(len(styles),12)
            self.assertNotIn(terran,styles)

    def test_equipment_and_facing(self):
        for race in art._atlas():
            def fitted(slot):
                return pg.image.tobytes(modular.ship_image('frigate', race=race,
                                         placements=((slot,'laser'),)), 'RGBA')
            self.assertNotEqual(fitted("weapon_1"),fitted("weapon_2"))
            upright = fleet.ship_sprite("cruiser", 169, race=race)
            facing = fleet.ship_sprite("cruiser", 169, 1, race=race)
            self.assertEqual(upright.get_size(), facing.get_size()[::-1])
