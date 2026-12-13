# Ground battle artwork

These original models are built from procedural geometry in
[render_ground_units.py](../../tools/render_ground_units.py) using Blender 4.3
and Cycles. The game loads the included PNG files directly. The renderer
recolors blue paint to match each empire and mirrors defenders.

The lander has one 1024 × 1024 frame. Each of the four other PNGs is a
4 × 4 grid of 224 × 224 animation frames in row order. The scout and heavy
suits have articulated limbs. The swarm walks on six legs and the orb hovers.

To rebuild one sheet, run this from the repository root with Blender 4.3
available. The last argument can be scout, heavy, swarm, orb or lander.

```sh
blender -b --factory-startup --python-exit-code 1 --python tools/render_ground_units.py -- scout
```
