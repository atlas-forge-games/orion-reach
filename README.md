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

Both launchers create a local Python environment and install pygame-ce, PyAV and NumPy.
For a manual installation or upgrade, run `python -m pip install -r requirements.txt`
in your game environment.

The opening flows from the gold compass through Atlas Forge Games to the
sunrise on the main menu. The full sequence takes 14.5 seconds. The film score
fades into *Distant Stars* at your chosen music volume.

Press a key or left-click to jump to the studio credit. Press again to go
straight to the menu. F11 toggles fullscreen without skipping. Use
`python main.py --skip-intro` to bypass both stages. If video playback is
unavailable, the game shows the standalone studio credit and opens the menu.

Choose **New Game**, pick a civilization, set the galaxy size and number of
rivals, then choose **Begin expedition**. When you return to the menu during
a campaign, **Continue** shows the empire, turn and year. After restarting
the game, use **Load Game** to open a save.

The gold button marks the main action. Move the pointer or use the arrow keys
or Tab to select another option, then press Enter to open it. **Replay intro**
plays the opening again and returns to this menu without leaving the campaign.
The footer also shows the installed version and **About the game**.

## Galaxy map

The default **Star Atlas** shows a gold compass around the selected system.
Brighter names and colored rings mark known holdings. A blue engine trail
appears once a fleet starts travelling. Its position advances on **End turn**.
Scroll to zoom and drag empty space with the right mouse button to pan.

Hover over the resource bar for a breakdown. Click a resource to open its
report, or click population to see your colonies. The system panel shows
population alongside the planet name and habitability in a separate column.
Select a planet to inspect it. Use the fleet row to inspect ships in orbit or
on approach. When several fleets are present, the count cycles through them.
With ships selected, hover over a destination to preview arrival time, fuel
range and survey information below the ship portraits. A saved course keeps
its original arrival time until you redirect the fleet.
The panel icon beside **Sensors** expands the map. The year and turn sit
next to **End turn**.

In **Settings → Graphics**, turn off **Animated effects** to freeze the lighting
and nebula drift, or turn off **Galaxy background** for a plain chart.
Choose **Classic** under **Settings → Interface** for the original map style.

## Campaign interface

The galaxy, system and campaign screens share the resource reports and command
bar. Click the research total to open Research. Press **G** to return to the
galaxy map. **End turn** keeps the usual checks for orders and pending decisions.

- **Research** shows all six fields. Point to a discovery for a preview,
  right-click to inspect it, or select it to begin research.
- **Empire** previews the highlighted colony. On a colony, select workers
  from one row and then choose their new job. You can also use **−** to select
  workers one at a time and **+** to assign them. Right-click a figure for
  its production breakdown.
- **Fleets** shows the location, condition, orders and upkeep of each ship.
  Select a row to inspect that ship, visit its system or plot a course.
- **Diplomacy** shows civilizations you have met. Select a contact to review
  its priorities, treaties and proposals. Choose **Open channel** to meet
  the envoy. Select a proposal to review the benefits and conditions before
  sending it. **More…** opens negotiations. **Contacts** returns to the list.
  In hot-seat games, the other player decides on their own turn.

  On first contact, press **Enter** or **Esc** to continue immediately.
  **Greeting** replays the introduction without changing the campaign.
  Under **Settings → Graphics**, switch off **Animated effects** for still scenes.

At large interface scales the controls wrap or stack to keep text legible.
Use the scroll wheel to reach the rest of a long screen.

## Solar systems

Select a surveyed star and choose **Full system view**. Hover over a world
to see its class, size, minerals, habitability and population. Click the
planet or its name to open it. **Galaxy map** returns to the chart.

Under **Settings → Graphics**, turn **System zoom** off to switch instantly
in both directions. The choice is saved automatically and is independent of
**Animated effects**. With zoom enabled, click or press Esc to skip the current
move. **Settings → Sound → Sound effects** controls the short zoom sound.

Planets rotate in fixed positions. The local orbit shows up to three
representative ships and the full ship count for that system. Fleet orders
still advance on **End turn**. If you lose sight of a system, the view
shows the last survey and hides current fleet activity. **Animated effects**
in **Settings → Graphics** also controls the solar system animation.

![The Sol system with Earth selected and a colony ship in orbit](screenshots/sol_system.png)

### Living environments

Hold the right mouse button over a visible planet or its name for a close-up.
Release it or press Esc to return. Left-click still opens the planet. With
**System zoom** off, the close-up appears immediately.

Planetary skies and settlements follow a local 108-second daylight cycle.
Look for cloud shadows, rain and lightning on temperate and ocean worlds,
dust on deserts, snow and auroras on ice planets, glowing lava and ash
on volcanic worlds, mist on toxic planets and meteors over barren terrain.
On populated worlds, lights spread as populations grow. Operating buildings,
homes, streetlights and passing traffic light up at dusk. These effects use
the display clock. They never advance a turn or affect production, travel,
visibility or saved campaign data.

**Settings → Graphics → Living environments** is on by default. Switch it off
for the previous visuals. Switching off **Animated effects** pauses the feature
while keeping its saved preference. **Settings → Sound → Sound effects**
also controls rain and distant thunder. Stored surveys receive no live weather.

## Tactical combat

Campaign and simulator battles share a tactical display. Select a ship and hover
over a highlighted cell to preview its path and landing position. Click an
enemy to target it. The two readouts show hull and shields. Hover over the
hit chance for individual weapon groups. Right-click either side’s ships or
use the details icon to inspect the design, status and incoming ordnance.

- Zoom with the wheel or **+** and **−**. Press **0** to reset the camera.
- Pan with the middle mouse button or **Shift** and the arrow keys.
- Use **N** for the next ship, **A** to toggle automatic control and **E** to end
  the combat turn. Select the lower-left log to review recent battle events.
- **Settings → Graphics → Cinematic combat** controls the moving backdrop,
  engine trails, shield ripples and extra impact effects. Turning it off keeps
  movement, shots and results visible. Turning off **Animated effects** also
  freezes idle motion. Neither option changes the combat rules.

## Local hot seat

Choose **New Game**, select the first civilization, and click **Local hot seat ·
2 players**. Choose the second civilization on the same selection screen. In
**Galaxy options**, name both empires and choose up to 11 additional computer
empires. Fog of war and conquest are on by default. You can also enable
civilization-specific victories. Fleet battles resolve automatically.

Each player uses the standard galaxy map, planet and colony screens, research
tree, fleet controls, diplomacy, and ship designer. Each empire has its own
blueprints, reports, and surveyed systems. A treaty offer to the other player
appears in their **Diplomacy** screen and **Turn news**, where they can reply.

Player 1 presses **End turn** and passes the computer. Player 2 presses
**Ready**, gives orders for the same year, and presses **End turn**. The computer
empires then act and the galaxy advances one year. To step away mid-turn, use
**Menu → Cover screen**. **F5** saves during play or at a handoff. Loading a
campaign opens the handoff for the player whose turn it is.

## Playing a solo campaign

- Send scouts to investigate star systems and find worlds to settle. On a colony's **Choose production** screen, double-click a building or ship to queue it. Right-click a card to inspect it.
- Choose one of three technologies at each tier across six research fields. In the ship designer, fit weapons, shields, and engines to a hull, then build that design at a colony.
- Choose which victories to enable. You can conquer your rivals, win a Galactic Council election, or pursue your civilization's own objective. The Wanderers live aboard motherships and can win by rediscovering every forgotten hyperlane.

[Ship designer guide](docs/ship-designer.md) · [Civilization objectives](docs/civilization-legacies.md) · [Combat simulator](docs/combat-simulator.md)

## License

[Development license](LICENSE) · [Artwork and audio](ASSET_LICENSE.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)
