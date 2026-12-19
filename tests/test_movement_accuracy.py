"""Movement distance, initiative, launcher timing and save compatibility."""
from copy import deepcopy
import unittest

from test_combat_geometry import arena, campaign, unit
from orion import combat
from orion.model import GameState, RuleError, SaveError


class MovementAccuracyTests(unittest.TestCase):
    def setUp(self):
        self.a = unit(1, position=(2, 4))
        self.b = unit(2, owner="rival", position=(7, 4))
        self.game = arena(self.a, self.b)

    def test_distance_and_turn_boundaries(self):
        g, a, b = self.game, self.a, self.b
        combat.move(g, a.id, 4, 6)
        self.assertEqual(a.steps, 2)
        self.assertEqual(combat.movement_modifiers(g, a, b, "laser"), (4, 0))
        combat.end_turn(g)
        self.assertEqual(combat.movement_modifiers(g, b, a, "laser"), (0, 6))
        combat.move(g, b.id, 6, 4, "rival")
        self.assertEqual(combat.movement_modifiers(g, b, a, "laser"), (2, 6))
        combat.end_turn(g, "rival")
        self.assertEqual(g.combat.round, 2)
        self.assertEqual(combat.movement_modifiers(g, a, b, "laser"), (0, 3))
        combat.end_turn(g)
        self.assertEqual((a.steps, b.steps), (0, 0))

    def test_hold_and_rejected_move(self):
        with self.assertRaises(RuleError):
            combat.move(self.game, 1, 23, 4)
        combat.hold(self.game, 1)
        self.assertEqual(self.a.steps, 0)

    def test_forecast_and_toggle(self):
        g, a, b = self.game, self.a, self.b
        a.steps, b.steps = 2, 1
        new = combat.accuracy_breakdown(g, a, b, "laser")
        volley = combat.expected_volley(g, a, b)
        g.movement_accuracy = False
        old = combat.accuracy_breakdown(g, a, b, "laser")
        self.assertEqual(old["chance"] - new["chance"], 7)
        self.assertGreater(combat.expected_volley(g, a, b), volley)
        g.movement_accuracy = True
        g.combat.accuracy = False
        self.assertEqual(combat.accuracy_breakdown(g, a, b, "laser")["chance"], 100)
        self.assertEqual(combat.movement_modifiers(g, a, b, "laser"), (0, 0))

    def test_caps_and_guidance(self):
        self.a.steps = self.b.steps = 6
        self.assertEqual(combat.movement_modifiers(self.game, self.a, self.b, "laser"), (10, 15))
        self.assertEqual(combat.movement_modifiers(self.game, self.a, self.b, "torpedo"), (5, 8))

    def test_fire_before_moving_does_not_change_launch_chance(self):
        a = unit(1, modules=("torpedo",))
        b = self.b
        game = arena(a, b)
        chance = combat.accuracy_breakdown(game, a, b, "torpedo")["chance"]
        combat.fire(game, 1, 2)
        combat.move(game, 1, 2, 4)
        self.assertEqual(game.combat.projectiles[0].chance, chance)
        self.assertEqual(a.steps, 1)

    def test_save_reload_and_migration(self):
        game = campaign()
        ship = game.combat.ship(1)
        cell = next(iter(combat.reachable(game.combat, ship)))
        combat.move(game, 1, *cell)
        combat.end_turn(game)
        raw = game.to_dict()
        self.assertEqual(GameState.from_dict(raw).combat.ship(1).steps, 1)
        old = deepcopy(raw)
        for row in old["combat"]["ships"]:
            row.pop("steps")
        self.assertEqual(GameState.from_dict(old, version=70).combat.ship(1).steps, 0)
        for invalid in (-1, True, 999):
            raw["combat"]["ships"][0]["steps"] = invalid
            with self.assertRaises(SaveError):
                GameState.from_dict(raw)
