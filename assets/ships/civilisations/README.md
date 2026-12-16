# Age of the Stars 0.99.26

Six original AI-generated RGBA sprite sheets supply 72 campaign hulls. Each sheet contains two fleets. The exact source rectangles are in atlas.json. Keep these files together. Terrans retain the modular base art. Civilian ships, drones, motherships, monsters and strategic map markers retain their art.

Styles follow the current owner's race ID. Reassigning ownership changes the displayed style. New sockets are fitted to each silhouette in memory. The equipment inventory, tactical footprint, balance and save format are unchanged. Missing styles use standard artwork.

From the game root run python -m unittest discover -s tests -p test_civilisation_art.py
