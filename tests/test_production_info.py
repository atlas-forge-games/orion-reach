"""Production inspection is read-only, including scaled cards and active modes."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
import pygame as pg

from orion.app import App
from orion.buildings import BUILDINGS
from orion.model import new_game
from orion.production import TRADE_GOODS_PERCENT
from orion.research import TECHNOLOGIES
from scenarios import use_research_layout


class ProductionInfoTests(unittest.TestCase):
    def setUp(self):
        use_research_layout(self)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(Path(tmp.name), capture=True)
        self.addCleanup(pg.quit)
        self.addCleanup(self.app.audio.close)
        self.app.settings['animated_background'] = self.app.settings['autosave'] = False
        self.app.game = new_game(seed=12, random_starts=False, with_ai=False,
                                 with_guardians=False, with_black_holes=False,
                                 with_tombs=False, with_encounters=False, fog_of_war=False)
        self.planet = self.app.game.planet_at(0, 2)
        self.app.open_planet(2)
        self.app.open_production()
        self.frame()

    def frame(self):
        self.app.render()
        self.app.present()

    def click_rect(self, rect, button=3, **event_fields):
        self.app.display_view.ensure_visible(rect)
        self.frame()
        pos = self.app.window_pos(rect.center)
        self.assertTrue(self.app.window.get_rect().collidepoint(pos))
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.app.handle_event(pg.event.Event(kind, button=button, pos=pos, **event_fields))
        self.frame()

    def click_button(self, key, button=1):
        self.frame()
        self.click_rect(next(b.rect for b in self.app.buttons if b.key == key), button)

    def inspect(self, identifier):
        self.frame()
        rect = self.app.production_cards.get(identifier)
        if rect is None:
            rect = next(rect for item, rect in self.app.production_info_regions if item == identifier)
        self.click_rect(rect)

    def dismiss(self, key=pg.K_ESCAPE):
        self.app.handle_event(pg.event.Event(pg.KEYDOWN, key=key, mod=0))
        self.frame()
        self.assertIsNone(self.app.dialog)

    def test_card_and_queue_button_inspection_preserve_orders_at_both_scales(self):
        for size, scale in (((1920, 1080), 100), ((1280, 800), 175)):
            with self.subTest(size=size, scale=scale):
                self.app.window = pg.display.set_mode(size)
                self.app.settings['ui_scale'] = scale
                self.frame()
                self.app.focus = 'production_build_factory'
                before = self.app.game.to_dict()
                with patch.object(self.app, 'save_game', side_effect=AssertionError('Inspection saved')):
                    self.inspect('factory')
                    info = self.app.dialog['building_info']
                    body = ' '.join(text for _, text in info.sections)
                    self.assertEqual(info.title, 'Factory')
                    self.assertIn('+4 IND', body)
                    self.assertIn('+1 IND/worker', body)
                    self.assertIn('3 energy demand', body)
                    self.assertIn('45 Resources', body)
                    self.assertEqual(self.app.game.to_dict(), before)
                    self.assertEqual(self.app.display_view.maximum, [0, 0])
                    self.assertEqual(self.app.display_view.offset, [0, 0])
                    for button in self.app.buttons:
                        physical = self.app.canvas.rect(button.rect).move(self.app.viewport.topleft)
                        self.assertTrue(self.app.window.get_rect().contains(physical))
                    self.dismiss()
                    self.assertEqual(self.app.focus, 'production_build_factory')
                    self.click_button('production_build_factory', button=3)
                    self.assertIn('building_info', self.app.dialog)
                    self.app.handle_event(pg.event.Event(pg.MOUSEBUTTONUP, button=3, pos=(0, 0)))
                    self.frame()
                    self.assertIsNone(self.app.dialog)
                    self.assertEqual(self.app.game.to_dict(), before)

    def test_queued_building_can_be_inspected_without_prioritizing_or_cancelling(self):
        self.click_button('production_build_factory')
        self.click_button('production_build_mine')
        self.assertEqual([p.item_id for p in self.planet.construction_queue], ['factory', 'mine'])
        before = self.app.game.to_dict()
        self.click_button('production_priority_1', button=3)
        self.assertEqual(self.app.dialog['building_info'].identifier, 'mine')
        self.assertEqual(self.app.game.to_dict(), before)
        self.dismiss()
        self.click_button('production_priority_1')
        self.assertEqual(self.planet.construction_queue[0].item_id, 'mine')

    def test_trade_goods_details_are_available_even_when_active_and_keep_progress(self):
        self.click_button('production_build_factory')
        self.planet.construction_queue[0].progress = 7
        for active in (False, True):
            with self.subTest(active=active):
                self.app.window = pg.display.set_mode((1280, 800))
                self.app.settings['ui_scale'] = 175
                before = self.app.game.to_dict()
                self.inspect('trade_goods')
                self.assertEqual(self.app.dialog['title'], 'Trade Goods')
                self.assertIn(f'{TRADE_GOODS_PERCENT}%', self.app.dialog['body'])
                self.assertIn('Queued projects keep their progress', self.app.dialog['body'])
                self.assertEqual(self.app.game.to_dict(), before)
                self.dismiss()
                if not active:
                    self.click_button('production_build_trade_goods')
                    self.assertTrue(self.planet.trade_goods)
                    self.assertEqual(self.planet.construction_queue[0].progress, 7)
                else:
                    self.click_button('production_build_trade_goods', button=3)
                    self.assertEqual(self.app.dialog['production_info'], 'trade_goods')
                    self.app.handle_event(pg.event.Event(pg.MOUSEBUTTONUP, button=3, pos=(0, 0)))
                    self.frame()
                    self.assertIsNone(self.app.dialog)
                    self.assertTrue(self.planet.trade_goods)

    def test_compact_pages_show_ten_cards_and_page_independently(self):
        self.app.game.technology.completed = list(TECHNOLOGIES)
        for i in range(4):
            self.app.game.save_design(f'Patrol {i}', 'frigate', ['laser'])
        self.frame()
        previous = self.app.production_cards.keys() & BUILDINGS.keys()
        ships = self.app.production_cards.keys() - previous
        self.assertEqual((len(previous), len(ships)), (10, 10))
        for column in (previous, ships):
            rows = sorted((self.app.production_cards[item] for item in column), key=lambda rect: rect.y)
            self.assertTrue(all(upper.bottom < lower.top for upper, lower in zip(rows, rows[1:])))
            self.assertLess(rows[-1].bottom, next(b.rect.top for b in self.app.buttons if b.key == 'catalog_next'))
        self.click_button('catalog_next')
        current = self.app.production_cards.keys() & BUILDINGS.keys()
        self.assertTrue(current)
        self.assertFalse(current & previous)
        self.assertEqual(ships, self.app.production_cards.keys() - current)
        item = next(iter(current))
        before = self.app.game.to_dict()
        self.inspect(item)
        self.assertEqual(self.app.dialog['building_info'].identifier, item)
        self.assertEqual(self.app.game.to_dict(), before)

    def test_single_and_double_clicks_on_building_and_ship_cards(self):
        for size, scale, item in (((1920, 1080), 100, 'factory'), ((1280, 800), 175, 'frigate')):
            with self.subTest(item=item):
                self.app.window = pg.display.set_mode(size)
                self.app.settings['ui_scale'] = scale
                self.frame()
                card = self.app.production_cards[item]
                spec = self.app.game.project_spec(item)
                queue = self.planet.construction_queue
                count = len(queue)
                self.click_rect(card, 1, clicks=1)
                self.assertEqual(len(queue), count)
                self.assertIsNone(self.app.dialog)
                self.click_rect(card, 1, clicks=2)
                self.assertEqual([p.spec for p in queue[count:]], [spec])
                button = next(b for b in self.app.buttons if b.key == 'production_build_'+item)
                self.click_rect(button.rect, 1, clicks=1)
                self.click_rect(button.rect, 1, clicks=2)
                self.assertEqual([p.spec for p in queue[count:]], [spec, spec])

    def test_card_pair_requires_the_same_item_and_expires_without_click_metadata(self):
        factory = self.app.production_cards['factory']
        mine = self.app.production_cards['mine']
        with patch('pygame.time.get_ticks') as clock:
            clock.return_value = 100
            self.click_rect(factory, 1)
            self.click_rect(mine, 1)
            clock.return_value = 1100
            self.click_rect(mine, 1)
            self.assertEqual(self.planet.construction_queue, [])
            clock.return_value = 1160
            self.click_rect(mine, 1)
        self.assertEqual([p.item_id for p in self.planet.construction_queue], ['mine'])

    def test_double_click_on_queue_cannot_order_the_next_building_when_cards_move(self):
        rect = next(b.rect for b in self.app.buttons if b.key == 'production_build_barracks')
        self.click_rect(rect, 1, clicks=1)
        self.assertNotIn('barracks', self.app.production_cards)
        self.assertEqual(self.app.production_card_at(rect.center), 'fortifications')
        self.click_rect(rect, 1, clicks=2)
        self.assertEqual([p.item_id for p in self.planet.construction_queue], ['barracks'])

    def test_ship_details_only_appear_on_inspection_including_custom_designs(self):
        from orion.planet_view import text
        design = self.app.game.save_design('Patrol', 'frigate', ['laser'])
        with patch('orion.planet_view.text', wraps=text) as draw_text:
            self.frame()
        labels = [str(call.args[1]) for call in draw_text.call_args_list]
        self.assertIn('Patrol', labels)
        self.assertFalse(any(word in label for label in labels for word in
                             ('hull', 'volley', 'Unarmed', 'refunds unused')))
        before = self.app.game.to_dict()
        for item, description in (('colony_ship', 'Found a colony'), ('outpost_ship', 'refuelling outpost'),
                                  ('frigate', 'volley'), (design.id, f'{design.shields} shields')):
            with self.subTest(item=item):
                if item == design.id:
                    self.click_button('production_build_'+item, button=3)
                else:
                    self.inspect(item)
                self.assertEqual(self.app.dialog['title'], self.app.game.project_spec(item).name)
                self.assertIn(description, self.app.dialog['body'])
                self.assertEqual(self.app.game.to_dict(), before)
                self.dismiss()

    def test_mothership_card_uses_module_name_and_keeps_picker_open(self):
        self.app.game = new_game(seed=12, random_starts=False, race_id='wanderers', with_ai=False,
                                 with_guardians=False, with_black_holes=False,
                                 with_tombs=False, with_encounters=False)
        home = next(ship for ship in self.app.game.ships if ship.habitat)
        home.habitat.buildings = []
        home.habitat.construction_queue = []
        self.app.open_mothership(home.id)
        self.app.open_production()
        self.frame()
        before = self.app.game.to_dict()
        self.inspect('factory')
        info = self.app.dialog['building_info']
        self.assertEqual(info.title, 'Industry module')
        self.assertTrue(info.habitat)
        self.assertEqual(self.app.game.to_dict(), before)
        self.dismiss()
        self.assertEqual(self.app.screen, 'production')
        self.inspect('mothership')
        self.assertIn('Defensive lasers', self.app.dialog['body'])
        self.assertEqual(self.app.game.to_dict(), before)


if __name__ == '__main__':
    unittest.main()
