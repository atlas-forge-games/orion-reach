# Age of the Stars

Age of the Stars is a single-player, turn-based 4X space strategy game inspired
by *Master of Orion II*. Lead one of 13 civilizations in a procedurally generated
galaxy. Settle new worlds, negotiate treaties, and command ships of your own
design in tactical fleet battles.

![Galaxy map showing named star systems and fleets in orbit](screenshots/galaxy_compact_factions_map.png)

## Run the game

Install **Python 3.10 or newer**. On GitHub, choose **Code → Download ZIP** and
extract the archive, or clone the repository. Open the folder containing `main.py`.

- On **Windows**, double-click `launch.bat`. The launcher also checks GitHub for game updates at startup.
- On **macOS or Linux**, open a terminal in that folder and run `sh launch.sh`.

Both launchers create a local Python environment and install pygame-ce on first
use. From the main menu, choose **New Game**, pick a civilization, set the galaxy
size and number of rivals, then choose **Begin expedition**.

## Playing a campaign

- Send scouts to investigate star systems and find worlds to settle. On a colony's **Choose production** screen, double-click a building or ship to queue it. Right-click a card to inspect it.
- Choose one of three technologies at each tier across six research fields. In the ship designer, fit weapons, shields, and engines to a hull, then build that design at a colony.
- Choose which victories to enable. You can conquer your rivals, win a Galactic Council election, or pursue your civilization's own objective. The Wanderers live aboard motherships and can win by rediscovering every forgotten hyperlane.

[Ship designer guide](docs/ship-designer.md) · [Civilization objectives](docs/civilization-legacies.md) · [Combat simulator](docs/combat-simulator.md)

## License

[Development license](LICENSE) · [Artwork and audio](ASSET_LICENSE.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)
