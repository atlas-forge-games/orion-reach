# Age of the Stars

Age of the Stars is a turn-based 4X space strategy game inspired by *Master of
Orion II*. Play solo or share a computer in two-player hot-seat mode. Lead one
of 13 civilizations in a procedurally generated galaxy. Settle new worlds,
negotiate treaties, and command ships of your own design in tactical fleet battles.

![Galaxy map showing named star systems and fleets in orbit](screenshots/galaxy_compact_factions_map.png)

## Run the game

Install **Python 3.10 or newer**. On GitHub, choose **Code → Download ZIP** and
extract the archive, or clone the repository. Open the folder containing `main.py`.

- On **Windows**, double-click `launch.bat`. The launcher also checks GitHub for game updates at startup.
- On **macOS or Linux**, open a terminal in that folder and run `sh launch.sh`.

Both launchers create a local Python environment and install pygame-ce on first
use. From the main menu, choose **New Game**, pick a civilization, set the galaxy
size and number of rivals, then choose **Begin expedition**.

## Local hot seat

Choose **New Game → Local hot seat · 2 players**. Pick a different civilization
for each player, a galaxy size, and up to 11 additional computer empires. This
mode uses fog of war, conquest victory, and automatic fleet battles.
The Wanderers live on motherships and cannot occupy enemy planets. Their
victory for discovering every forgotten hyperlane is available in solo campaigns.

Each player selects **Ready** to reveal their own map. Use **Fleets** to select
ships and plot a course, **Colonies** to assign workers or queue production,
and **Research** to choose a project. New warships are automatically fitted with
equipment their empire has researched. The selected system also has controls for
scout searches and fleet engagements. Select a world to settle it or land troops.

**End turn** covers the screen for the next player. After both players finish,
the computer empires act and the galaxy advances one turn. **Turn reports** are
private to each seat. You can save during either player's orders or at the handoff.
Loading a save always opens the cover screen for the correct player.

## Playing a solo campaign

- Send scouts to investigate star systems and find worlds to settle. On a colony's **Choose production** screen, double-click a building or ship to queue it. Right-click a card to inspect it.
- Choose one of three technologies at each tier across six research fields. In the ship designer, fit weapons, shields, and engines to a hull, then build that design at a colony.
- Choose which victories to enable. You can conquer your rivals, win a Galactic Council election, or pursue your civilization's own objective. The Wanderers live aboard motherships and can win by rediscovering every forgotten hyperlane.

[Ship designer guide](docs/ship-designer.md) · [Civilization objectives](docs/civilization-legacies.md) · [Combat simulator](docs/combat-simulator.md)

## License

[Development license](LICENSE) · [Artwork and audio](ASSET_LICENSE.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)
