# Age of the Stars 0.99.29 — Tactical fleet AI

Extract this incremental update into the 0.99.28 directory that contains
`orion` and `tests`. No new dependencies or save migration are required.

## Watching the comparison

Open the Combat Simulator and select Combined arms. Use the AI button above
each fleet to choose Tactical or Legacy, then click **Watch AI vs AI**.
Return to setup and swap the two AI buttons without changing the preset,
first mover or seed. Try seed 2408. Each button controls automated orders
for its side. These choices persist across rematches in this session and
are independent of saved fleet designs and scenarios.

Campaign AI and automatic player control default to Tactical. Both policies
use the same movement, launch, weapon, shield, point defence and retreat
rules. Human orders are unchanged. The Legacy option retains the previous
target selection and movement routine, including its existing escort logic.

## Decisions

* The planner compares holding with legal destinations, using hull footprints,
  beam obstruction, weapon ranges, likely return fire and command coverage.
  It can fire before repositioning or move first to bring more weapons to bear.
* Carriers and torpedo specialists prefer distance. Skirmishers spread to
  different flanks. Brawlers close in. Flagships try to maintain coverage,
  including when their loadout also gives them another role. Escorts stay near
  eligible allies.
* Below 70%, 40% and 20% hull the AI weights exposure progressively more.
  Critically damaged ships with armed allies can break away locally.
  This does not order the entire fleet to retreat.
* Target selection uses the engine's volley forecast, estimated pending
  ordnance damage, threat, remaining hull and support equipment. Movement
  uses a cheaper range and line-of-fire estimate. The planner does not read
  future dice rolls. Orders are recomputed after every action.

## Reproducing the benchmark

From the project root in the game environment run

```bat
python -m orion.compare_fleet_ai --seeds 10 --start 2408 --workers 4 --mirrors --csv AOTS-AI-v09929.csv
python -m pytest -q tests/test_tactical_ai.py tests/test_combat_simulator.py
```

The runner uses the simulator's preset builder and normal combat actions.
Each scenario and seed gets two games with controllers exchanged, keeping
initiative and fleet composition fixed. The optional mirror runs put the same
controller on both sides. A retreat counts as a win for the opponent. A battle
still active after 300 rounds is reported separately. Use the default balance
and accuracy settings for comparison.

| Preset | Tactical wins | Legacy wins | Mean rounds |
|---|---:|---:|---:|
| Fleet skirmish | 12 | 8 | 10.8 |
| Carrier clash | 10 | 10 | 7.4 |
| Capital duel | 10 | 10 | 7.7 |
| Shield laboratory | 12 | 8 | 9.0 |
| Planetary assault | 10 | 10 | 6.3 |
| Convoy interception | 10 | 10 | 6.2 |
| Combined arms | 15 | 5 | 25.8 |
| **All paired games** | **79** | **61** | **10.4** |

The 140 head-to-head games and 140 same-controller games all resolved.
In each of the four tied presets the same fleet won all 40 games regardless
of controller. In Combined arms the player fleet lost all 10 Legacy mirror
games but won 5 of 10 when Tactical faced Legacy from the player side.
Ten seeds per preset give an initial comparison. The results depend on the
fleet mix and do not establish a general win probability.

| Sample | Moves after contact / opportunities | Ships lost per fleet | Mean rounds |
|---|---:|---:|---:|
| Tactical vs Legacy | 3384 / 4577 (73.9%) | 2.49 | 10.4 |
| Legacy vs Tactical | 1668 / 4280 (39.0%) | 3.01 | 10.4 |
| Both Tactical | 3584 / 4284 (83.7%) | 2.56 | 9.9 |
| Both Legacy | 1133 / 4494 (25.2%) | 2.65 | 10.5 |

Contact starts with the first weapon shot, including torpedo launches.
The denominator counts mobile non-drone ships still allowed to move when
their side first acts after contact in each round. Each move counts once
regardless of path length. Losses exclude drones and planetary batteries
and include destroyed civilian ships. CSV column `tactical` identifies the
side using the new controller, with `both` and `none` for the two controls.
