"""Policy regressions using the same fixtures as the simulator."""
from copy import deepcopy
import os
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from orion import combat, tactical_ai
from orion.combat_projectiles import Projectile
from orion.combat_sandbox import build_game, preset
from orion.compare_fleet_ai import battle


class FleetPolicyTests(unittest.TestCase):
    def duel(self):
        scenario = preset(0)
        scenario.player.ships = scenario.rival.ships = {"frigate": 1}
        game = build_game(scenario)
        ship, enemy = game.combat.ships
        ship.x, ship.y = 5, 4
        enemy.x, enemy.y = 7, 4
        return game, ship, enemy

    def test_planning_is_pure_and_repeatable(self):
        game, ship, enemy = self.duel()
        before = deepcopy(game.combat)
        first = tactical_ai.plan(game, ship, [enemy])
        self.assertEqual(first, tactical_ai.plan(game, ship, [enemy]))
        self.assertEqual(game.combat, before)

    def test_after_firing_skirmisher_opens_distance_legacy_holds(self):
        for policy, order in (("tactical", "move"), ("legacy", "hold")):
            game, ship, enemy = self.duel()
            self.assertEqual(combat.ai_action(game, "player", policy=policy)["kind"], "fire")
            self.assertEqual(combat.ai_action(game, "player", policy=policy)["kind"], order)
            if order == "move":
                self.assertGreater(combat.geometry.distance(ship, enemy), 2)

    def test_projectile_commitment_prevents_duplicate_salvo(self):
        game, ship, enemy = self.duel()
        other = deepcopy(enemy)
        other.id, other.y = 99, 5
        game.combat.ships.append(other)
        targets = [enemy, other]
        self.assertIs(tactical_ai.choose_target(game, ship, targets), enemy)
        game.combat.projectiles.append(Projectile(1, ship.id, enemy.id, ship.owner,
                                                  "torpedo", 100, 100, 0, 5, 4))
        self.assertIs(tactical_ai.choose_target(game, ship, targets), other)

    def test_swaps_reproduce_and_do_not_change_initiative(self):
        row = battle((0, 2408, "player"))
        self.assertEqual(row, battle((0, 2408, "player")))
        other = battle((0, 2408, "rival"))
        self.assertEqual(row["first"], other["first"])
        for r in (row, other):
            self.assertIn(r["winner"], ("player", "rival"))
            for side in ("player", "rival"):
                self.assertLessEqual(r[side+"_moves"], r[side+"_opportunities"])

    def test_simulator_toggles_are_independent_and_survive_rematch(self):
        import pygame as pg
        from orion.combat_simulator import CombatSimulator
        with tempfile.TemporaryDirectory() as folder:
            app = CombatSimulator(folder, capture=True)
            try:
                app.render()
                self.assertTrue({"sim_policy_player", "sim_policy_rival"} <= {b.key for b in app.buttons})
                app.toggle_policy("rival")
                self.assertTrue(app.launch(True))
                self.assertTrue(app.rematch())
                self.assertEqual(app.game.combat_policies, {"player": "tactical", "rival": "legacy"})
            finally:
                app.audio.close()
                pg.quit()
