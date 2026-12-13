"""Campaign screens use the same visible controls and the same live game state."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from orion import campaign_ui, first_contact
from orion.app import App
from orion.model import new_game


class CampaignInterfaceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(pg.quit)
        self.app = App(Path(folder.name), capture=True)
        self.addCleanup(self.app.audio.close)
        self.app.window = pg.display.set_mode((1440, 900))
        self.app.settings.update(autosave=False, animated_background=False)
        self.game = self.app.game = new_game(seed=2408, random_starts=False, with_guardians=False)
        self.app.go("galaxy")

    def frame(self):
        self.app.render()
        self.app.present()

    def control(self, key):
        return next(b for b in self.app.buttons if b.key == key)

    def click(self, key):
        self.frame()
        control = self.control(key)
        self.assertTrue(control.enabled, key)
        pos = self.app.window_pos(control.rect.center)
        self.assertTrue(self.app.window.get_rect().collidepoint(pos), (key, pos))
        for event in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.app.handle_event(pg.event.Event(event, button=1, pos=pos))
            self.frame()

    def test_colony_preview_reassignment_and_fleet_orders_use_selected_objects(self):
        self.click("open_empire")
        self.click("empire_open_preview")
        planet = self.game.planet_at(0, 2)
        self.assertEqual((self.app.screen, self.game.selected_planet), ("planet", planet.id))
        before = planet.workers, planet.scientists
        self.click("take_workers")
        self.click("take_workers")
        self.assertEqual((planet.workers, planet.scientists), before)
        self.click("give_scientists")
        self.assertEqual((planet.workers, planet.scientists), (before[0] - 2, before[1] + 2))
        scout = self.game.ships_owned_by()[1]
        scout.hull = 1
        self.click("open_fleets")
        self.click("fleet_select_" + str(scout.id))
        self.click("ship_send_" + str(scout.id))
        self.assertEqual((self.app.screen, self.app.route_ship_id), ("galaxy", scout.id))

    def test_research_preview_is_read_only_and_shows_active_profile_outputs(self):
        self.click("open_research")
        before = self.game.to_dict()
        row = self.control("research_choose_automated_factories")
        self.app.handle_event(
            pg.event.Event(
                pg.MOUSEMOTION, pos=self.app.window_pos(row.rect.center), rel=(0, 0), buttons=(0, 0, 0)
            )
        )
        with patch.object(campaign_ui, "text", wraps=campaign_ui.text) as labels:
            self.frame()
        rendered = [str(c.args[1]) for c in labels.call_args_list]
        self.assertIn("Advanced factory", rendered)
        self.assertTrue(any("per worker" in x for x in rendered))
        self.assertEqual(self.game.to_dict(), before)

    def test_research_tabs_stay_in_place_and_dock_works_across_page_layouts(self):
        self.app.window = pg.display.set_mode((1920, 1080))
        self.click("open_research")
        rect = self.app.canvas.rect(self.control("research_mode_improvements").rect)
        self.click("research_mode_improvements")
        self.assertEqual(self.app.research_mode, "improvements")
        target = self.app.canvas.rect(self.control("research_mode_improvements").rect)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(rect, target)), 2)
        self.click("open_fleets")
        self.assertEqual(self.app.screen, "fleets")
        self.click("open_diplomacy")
        self.assertEqual(self.app.screen, "diplomacy")
        self.click("galaxy_map")
        self.assertEqual(self.app.screen, "galaxy")
        self.assertEqual(self.game.turn, 1)

    def test_diplomacy_only_lists_known_contacts_and_pages_through_every_contact(self):
        def visible():
            return [
                b.key.removeprefix("diplomacy_contact_")
                for b in self.app.buttons
                if b.key.startswith("diplomacy_contact_")
            ]

        self.click("open_diplomacy")
        self.assertEqual(visible(), list(first_contact.known_opponents(self.game)))
        game = self.app.game = new_game(seed=2408, random_starts=False, fog_of_war=False, rival_count=7)
        self.frame()
        contacts = list(first_contact.known_opponents(game))
        self.assertEqual(len(contacts), 7)
        self.assertEqual(visible(), contacts[:5])
        self.click("diplomacy_contact_" + contacts[4])
        self.click("contact_next")
        self.assertEqual(visible(), contacts[5:])
        self.assertEqual(self.app.selected_rival_id(), contacts[5])
        self.click("contact_previous")
        self.assertEqual(self.app.selected_rival_id(), contacts[4])

    def test_production_header_opens_research_and_returns_to_the_same_queue(self):
        self.app.open_planet(2)
        self.click("planet_change")
        self.click("production_build_factory")
        before = self.game.to_dict()
        self.click("open_research")
        self.assertEqual(self.app.screen, "research")
        self.click("research_back")
        self.assertEqual(self.app.screen, "production")
        self.assertEqual(self.game.to_dict(), before)
