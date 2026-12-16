"""Artwork coverage for the six-field campaign and equipment improvements."""
from types import SimpleNamespace
import unittest
import hashlib

import pygame as pg

from orion import research_art as art, improvements
from orion.research_fields import TIERS
from orion.buildings import BUILDINGS
from orion.ship_scaling import HULL_TECHNOLOGIES


class ResearchArtworkTests(unittest.TestCase):
    def test_coverage(self):
        projects = {p for tiers in TIERS.values() for row in tiers for p in row}
        self.assertEqual(len(projects),99)
        projects.add("ascension_theory")
        buildings = {item.technology for item in BUILDINGS.values()}
        self.assertFalse(projects - art.INDEX.keys() - buildings - set(HULL_TECHNOLOGIES.values()))
        for module in improvements.targets():
            self.assertIn(art.equipment(module),art.INDEX)

    def test_distinct_illustrations(self):
        hashes=set()
        for key in art.INDEX:
            with self.subTest(key=key):
                src=art.image(key)
                self.assertIsNotNone(src)
                self.assertGreater(min(src.get_size()),110)
                self.assertTrue(src.get_masks()[3])
                digest=hashlib.sha256(pg.image.tobytes(src,"RGBA")).digest()
                self.assertNotIn(digest,hashes)
                hashes.add(digest)

    def test_animation_and_bounds(self):
        surface=pg.Surface((440,270))
        app=SimpleNamespace(canvas=surface,time=0,settings={})
        target=pg.Rect(20,25,400,221)
        def render(key,t,enabled):
            surface.fill((0,0,0))
            app.time=t
            app.settings['animated_background']=enabled
            self.assertTrue(art.draw(app,key,target,animate=True))
            self.assertFalse(pg.surfarray.array3d(surface)[:,:25].any())
            return pg.image.tobytes(surface,"RGB")
        for key in ('ion_drives','medical_centres','radiation_shields','compact_reactors','cultural_exchange'):
            self.assertNotEqual(render(key,0,True),render(key,1,True))
            self.assertEqual(render(key,0,False),render(key,1,False))
        self.assertFalse(art.draw(app,"unknown_mod_project",target))
