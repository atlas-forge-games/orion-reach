"""Landing presentation, modes, reduced motion and responsive controls."""
from types import SimpleNamespace as Record
import unittest
from unittest.mock import Mock

import pygame as pg
from orion import cinematic_events as events


class LandingTests(unittest.TestCase):
    def setUp(self):
        pg.font.init()
        self.event = events.colony(Record(year=2348, empire_name="Serevan Union"),
                                   Record(name="Lyra II", population=3), True)

    def test_campaign_values(self):
        self.assertIn("Lyra II", self.event.story)
        self.assertIn("Serevan Union", self.event.story)
        self.assertEqual(self.event.year,2348)
        self.assertIn("3 billion", self.event.outcome)

    def test_modes(self):
        for key,allowed in (("major",[True,False]),("all",[True,True]),("off",[False,False])):
            for first,expected in zip((True,False),allowed):
                app = Record(dialog=None,settings={"cinematic_events":key},focus="planet",time=1)
                event = events.colony(Record(year=2324,empire_name="Aelari"),
                                      Record(name="Test",population=1),first)
                self.assertEqual(events.show(app,event),expected)
                if expected:
                    self.assertFalse(events.show(app,event))
                    self.assertEqual(app.dialog["return_focus"],"planet")

    def test_assets_and_frames(self):
        for name in ("lander","valley"):
            self.assertIsNotNone(events.source(name))
        def frame(t):
            return pg.image.tobytes(events.panel((840,476),self.event,t,False)[0],"RGB")
        self.assertNotEqual(frame(1),frame(5))
        self.assertEqual(frame(3),frame(3))

    def test_fit(self):
        for size in ((800,600),(1280,720),(1920,1080),(2560,1080),(720,1070)):
            card = events.layout(size)
            self.assertTrue(pg.Rect((0,0),size).contains(card))
            image,button = events.panel(card.size,self.event,1.,False)
            self.assertTrue(image.get_rect().contains(button))
            self.assertGreater(button.h,15)

    def test_reduced_motion_and_exit(self):
        app = Record(canvas=pg.Surface((960,540)),time=0,focus=None,dialog=None,mouse=(-1,-1),
                     settings={"animated_background":False},cancel_dialog=Mock(),button=Mock())
        events.show(app,self.event)
        def draw(t):
            app.time=t
            app.canvas.fill((20,30,40))
            events.draw(app)
            return pg.image.tobytes(app.canvas,"RGB")
        self.assertEqual(draw(0),draw(8))
        events.dismiss(app)
        app.cancel_dialog.assert_called_once()
        app.cancel_dialog.reset_mock()
        app.settings["animated_background"]=True
        events.dismiss(app)
        draw(8.1)
        app.cancel_dialog.assert_not_called()
        draw(8.3)
        app.cancel_dialog.assert_called_once()
