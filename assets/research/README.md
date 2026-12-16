# Age of the Stars 0.99.28

Merge the assets, orion and tests folders into version 0.99.27. The update uses the existing Pygame and NumPy dependencies and leaves saves and research rules unchanged.

The six original AI-generated RGBA sprite sheets contain 86 illustrations. Their crops and stable technology IDs are defined in orion/research_art.py. The regular tree uses 82 new sprites, 12 existing buildings and five faction-specific ship previews. Ascension Theory has its own illustration. Three starter equipment illustrations cover laser, torpedo and armour. Other upgrade targets reuse their corresponding research illustration.

The large inspector, right-click details and upgrade view respect Animated effects. Tier thumbnails stay still. The empty inspector, modded projects without art and missing resources retain the game's existing fallbacks.

Run python -m unittest discover -s tests -p test_research_art.py from the repository root.
