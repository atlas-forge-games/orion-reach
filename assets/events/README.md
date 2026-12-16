# Age of the Stars 0.99.27

Merge the assets, orion and tests folders into a 0.99.26 source checkout. Keep any local edits when merging. No additional dependencies.

Choose Options → Gameplay → Cinematic events. Major only presents the first colony founded by each human player. All presents every successful landing. Off keeps the ordinary notification. Turning Animated effects off keeps the illustration still. Click Continue or press Enter, Space or Escape to return to the colony.

A successful landing records the human seat before autosaving, including when cinematics are off. Old saves with multiple settlements are assumed to have passed the milestone. Earlier lost colonies cannot be reconstructed. This marker is optional in existing version 70 saves.

The first scene uses two AI-generated layers shared across biomes and civilisations. The window uses the actual planet, year, empire and population. To add another scene, register its painting function in SCENES and pass an Event to show after its campaign action succeeds.

Run python -m unittest discover -s tests -p test_cinematic_events.py from the game root.
