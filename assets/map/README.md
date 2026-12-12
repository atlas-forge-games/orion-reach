# Galaxy fleet icon

`fleet-icon-v1.png` is a dedicated, original transparent map icon generated with
the built-in image-generation tool. It uses `assets/ships/frigate-v1.png` as a
design reference: ivory ceramic armor, dark navy machinery and muted bronze.
The generated PNG bytes are preserved unchanged. `fleet-icon-v1-prompt.txt`
contains the exact prompt; `manifest.json` records the source dimensions,
alpha bounds and SHA-256.

`orion/galaxy_fleet_icons.py` crops transparent margins in memory, caches the
image, rotates it toward the destination and scales it to the map's compact
size. A colored rim distinguishes factions without numeric badges. The
mothership variant reuses the existing `assets/ships/mothership-v1.png`.

The master is deliberately much larger than its final map rendering, so it
can also be used at higher display resolutions without enlarging a tiny sprite.

## Star Atlas lights

`atlas-light.png` contains eight procedurally rendered 256-pixel tiles for
additive blending. From left to right they show the yellow, orange, red, blue
and white stellar coronas, a neutral halo tinted by the known owners, a pair
of engine plumes for a northbound ship and a glint for the selection compass.
The game rotates the exhaust with the ship and draws it only on visible
flights. The sprites carry no position or campaign data.
