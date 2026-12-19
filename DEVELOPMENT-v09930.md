# Age of the Stars 0.99.30 — Movement and accuracy

Extract over 0.99.29 in the directory containing orion and tests. Campaign
combat uses the new rules by default. Save format 71 records distance for
each combatant. Earlier saves load with zero movement modifiers until ships
move again. Keep a backup before saving if you plan to return to 0.99.29.

## Combat rules

Each legal path step, including a diagonal, counts once. Holding grants no
evasion. Each step costs the mover 2 percentage points of accuracy on shots
fired after moving, capped at 10. It also costs opponents 3 percentage points
of accuracy against that ship, capped at 15. Both expire at the beginning
of the mover's next turn, including across round boundaries.

Guided projectiles halve each modifier separately, rounding up. A torpedo's
chance stays locked at launch. A ship can fire before moving to avoid its own
penalty. The existing hit chance floors and ceiling still apply. The simulator's
Every shot hits setting bypasses both modifiers. Hover over the hit chance
for weapon-specific deductions. AI volley forecasts use the same calculation.
The tactical positioning algorithm is unchanged for this comparison.

## Comparison

Set both fleets to Tactical in Combat Simulator. Select Normal accuracy.
Use Movement modifiers ON or OFF in setup, then Watch AI vs AI.
The switch persists during rematches in this session. It does not change
campaign settings or the saved scenario. Try Fleet skirmish at seed 2408
to see a changed outcome.

Run from the project root using the game environment

```bat
python -m orion.compare_movement --seeds 10 --start 2408 --workers 4
python -m pytest -q tests/test_movement_accuracy.py tests/test_combat_simulator.py
```

The runner produces AOTS-movement-v09930.csv. Each pair uses one preset,
one seed and the same initiative and controllers. Both sides use the same
rules. Ten seeds per preset give 70 pairs. All 70 controls matched the
0.99.29 Tactical mirror CSV on every shared field. No game reached the
300-round limit. A retreat counts as a win for the opposing fleet.

| Preset | Rounds off | Rounds on | Mean chance off | Mean chance on |
|---|---:|---:|---:|---:|
| Fleet skirmish | 11.2 | 13.4 | 59.64% | 50.71% |
| Carrier clash | 7.6 | 8.2 | 57.81% | 49.10% |
| Capital duel | 7.6 | 7.7 | 68.26% | 65.30% |
| Shield laboratory | 9.7 | 11.3 | 72.40% | 65.06% |
| Planetary assault | 5.5 | 6.0 | 61.57% | 53.89% |
| Convoy interception | 6.3 | 5.9 | 60.66% | 52.11% |
| Combined arms | 21.5 | 26.4 | 57.14% | 49.29% |
| **Overall** | **9.91** | **11.27** | **59.42%** | **51.45%** |

Mean chance is the sum of forecast percentages at firing time divided by
the number of shots, including individual warheads. It measures forecast
accuracy. The runner does not count actual impacts. The new rules changed
9 of 70 winners. Mean shots rose from 111.1 to 126.7. Mean ship losses
per battle rose from 5.13 to 5.23, excluding drones and bases.

After contact, non-drone ships used 3584 of 4284 movement opportunities
with modifiers off and 4118 of 4981 with them on. Longer games account
for more movement opportunities. The movement rate fell slightly.
These results compare the combined rules under the current AI. They cannot
separate the effects of evasion and firing penalties.

Six new tests passed. The wider combat suite had 111 passes and the same
10 failures on the reconstructed 0.99.29 and 0.99.30 builds. The simulator
setup toggle and rematch were also checked using a scaled display.
