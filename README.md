# Skirmish for SNES

This is an unofficial port of *Command & Conquer: Red Alert 2 – Yuri’s Revenge* for the SNES.

I wanted to see how much of a Yuri’s Revenge skirmish I could fit on a 4 MiB cartridge. The SNES already had a mouse, so it seemed worth a shot.

You can now play a full game as the Allies or the Soviets against the computer. There’s one map, and both sides are on the same ROM. A gamepad works too.

**You’ll need your own PC copy of Red Alert 2 and Yuri’s Revenge.** The [build script](#build-your-cartridge) gets the graphics, audio and rules from your installation. There’s no ROM to download here.

EA has not endorsed and does not support this product.

## What works so far

I’ve been concentrating on [skirmish](#features). You can build a base, mine ore and train an army. I’ve tried to get the little things right too. Put an Engineer in an IFV and you’ve got a repair vehicle. Leave a Mirage Tank alone and it turns into a tree.

There’s room for 15 buildings and 14 mobile units per side. Big fights slow the game down. If too many units line up across the screen, some sprites can briefly disappear.

There’s no campaign, multiplayer or playable Yuri faction yet. The map is flat. Ships, fixed-wing aircraft and superweapons aren’t in the game.

## Build your cartridge

I’ve tested the English Steam edition on an Apple Silicon Mac with Python 3.11 and Snes9x. The builder also supports Linux and WSL. I haven’t tried other editions or run it on a real SNES.

You need Python 3.11 or newer with pip and `venv`, FFmpeg, curl, Make, `ar`, `gcc` and a C++17 compiler available as `c++`.

<details>
<summary>Installing the tools on macOS</summary>

If you don’t already have the Xcode Command Line Tools, run this and let the installer finish.

```sh
xcode-select --install
```

Then install Python and FFmpeg with [Homebrew](https://brew.sh/). The second line makes `python3` use the Homebrew version in this terminal.

```sh
brew install python@3.11 ffmpeg
export PATH="$(brew --prefix python@3.11)/libexec/bin:$PATH"
python3 --version
```

</details>

<details>
<summary>Installing the tools on Ubuntu 24.04, including WSL</summary>

```sh
sudo apt update
sudo apt install git python3 python3-venv python3-pip build-essential curl ffmpeg
```

</details>

Clone the repo or unzip **Code → Download ZIP**. Run these commands in the directory containing `build.py`.

```sh
python3 build.py --check
python3 build.py
```

The first command checks your installation. It’s fine if it lists pending downloads. The second command downloads the tools into `.tools/` and `.venv/` on the first run and builds **`out/yr-snes.sfc`**.

<details>
<summary>It can’t find my installation</summary>

Point the script at the folder containing `ra2.mix`. In Steam, right-click the game and choose **Manage → Browse local files**. Substitute that path below, keeping the quotes.

```sh
export YR_GAME="/path/to/steamapps/common/Command & Conquer Red Alert II"
python3 build.py --check
python3 build.py
```

Under WSL, the C drive starts at `/mnt/c/`. You can also pass the folder to a single build with `python3 build.py --game "$YR_GAME"`.

Check that `ra2.mix`, `ra2md.mix`, `expandmd01.mix`, `language.mix`, `langmd.mix` and `thememd.mix` are all in that folder. A checksum warning means a file differs from the Steam copy I tested.

</details>

Open **`out/yr-snes.sfc`** in [Snes9x](https://github.com/snes9xgit/snes9x) or another SNES emulator. Set port 1 to **SNES Mouse** or **Gamepad**. I’d start with the mouse if your emulator supports it.

<details>
<summary>Using the included desktop launcher instead</summary>

The launcher keeps the game cursor under your desktop pointer and queues clicks when things slow down. It needs a Snes9x libretro core that matches your Python architecture. After building the ROM, point `SNES9X_CORE` at the library (`.dylib` on macOS or `.so` on Linux).

```sh
export SNES9X_CORE="/absolute/path/to/snes9x_libretro.dylib"
.venv/bin/python -m pip install -r requirements.txt
make play
```

Press **P** to select all combat units and **Esc** to quit. The launcher keeps your save in `out/yr-snes.srm` beside the ROM.

</details>

## Your first skirmish

Pick **Skirmish** on the title screen. I’d start with Easy, 10,000 credits and two tanks.

Your Mobile Construction Vehicle (MCV) is already selected. Click it to deploy, then click the power plant in the sidebar. When it says **READY**, click the icon again and place the building where all the diamonds turn green.

Build a refinery next. It comes with a miner. Then build a barracks and a war factory, leaving room below each for units to get out. If you’re looking for the GI icon, it only appears once you’ve placed the Allied barracks.

You win when the enemy has no buildings or MCVs left. No need to chase down that last Conscript.

| Action | SNES mouse | Gamepad |
| --- | --- | --- |
| Select, move, attack or place a building | Left click | D-pad and A |
| Draw a selection box | Left drag | Hold A and move |
| Cancel or deselect | Right click | B |
| Scroll the map | Right drag | Hold B and move |
| Select all combat units | Both buttons together | X |
| Queue a tank | Click the tank icon | Y |
| Pause, save or load | Click your credits | Start |

Hold the pointer at a screen edge to scroll. For rightward scrolling, move past the sidebar to the far edge of the screen. On the minimap, right-click to move the camera or left-click to send your selected units there.

## Features

### Units and buildings

| | Allies | Soviets |
| --- | --- | --- |
| Starting unit | MCV | MCV |
| Construction | Construction Yard, Power Plant | Construction Yard, Tesla Reactor |
| Ore | Ore Refinery, Chrono Miner | Ore Refinery, War Miner |
| Production | Barracks, War Factory | Barracks, War Factory |
| Tech | Air Force Command, Battle Lab | Radar Tower, Battle Lab |
| Defenses | Pillbox, Patriot Missile System | Sentry Gun, Flak Cannon |
| Infantry | GI, Engineer, Rocketeer, Sniper | Conscript, Engineer, Tesla Trooper, Attack Dog |
| Vehicles | Grizzly Tank, IFV, Mirage Tank, Prism Tank | Rhino Tank, Flak Track, Apocalypse Tank, V3 Launcher |

### Running a base

- Ore runs out. Miners find ore and a free refinery dock on their own, or you can pick the patch. Chrono Miners teleport home with up to 20 ore. War Miners have a gun and carry up to 40, but they have to drive back.
- The four sidebar tabs show what you can build. Hover for names and prices. The clock on each icon shows how far along the order is. Buildings and defenses share a queue. You can build a Pillbox, train a GI and assemble a Grizzly at the same time.
- Queue different units, pause and resume production or cancel for a refund. Extra barracks and factories speed things up. Give each a rally point and pick a primary. If you lose it, another takes over.
- Repair buildings or sell them. Damaged power plants lose output. Low power slows production and shuts down radar and anti-air defenses. Pillboxes and Sentry Guns still fire.

### Fighting

- Double-click a combat unit to select others of its type. Groups spread out, wait for traffic and find their way around obstacles.
- Tanks turn their turrets and fire on the move. Units pick targets, return fire and close to weapon range. Armor, reloads and blast distance matter. A tank can move out of the way before a shell lands.
- GIs dig in, Rocketeers fly over obstacles, and Snipers and Dogs hunt infantry. Tanks can crush infantry, with a few exceptions like Tesla Troopers.
- Engineers repair or capture buildings. An IFV gets a machine gun with a GI aboard, a rifle with a Sniper or a repair tool with an Engineer. A Flak Track carries five infantry. Passengers keep their health and rank.
- Mirage Tanks camouflage themselves, Prism beams split between targets and Apocalypse Tanks fire bursts and heal over time. V3s aim at a fixed spot. You can shoot their rockets down.
- Kills earn veteran and elite chevrons. Veterans move faster, take less damage and hit harder. Elite units can heal and use upgraded weapons.

### Playing against the computer

Pick Easy, Medium or Brutal and set the speed to Slow, Normal or Fast. Each side starts with an MCV, up to two tanks and 5,000, 7,500 or 10,000 credits.

The computer pays for its army too. It mines ore, repairs its base, finds building sites and replaces losses. On Medium and Brutal it can expand toward ore and send two tank groups after you. Building radar or air defenses can prompt it to send a Rocketeer or a V3.

### Graphics, sound and saves

Exploring the map clears the shroud and fills in the minimap once you have power and radar. The map has 862 playable cells. Vehicles turn in eight directions. You can watch buildings go up, cranes work and damaged structures catch fire. Each side has its own sidebar, icons and loading screen. There are 15 mouse cursor modes, including separate ones for moving into range and firing from where you are.

The title screen loops about a minute of *Drok*. The full *Intro* track plays during a match. You’ll hear unit replies, weapons, explosions and EVA, including the victory and defeat announcements. You can turn the music off in the pause menu.

Wait for **Game Saved** before quitting. You can load from the title screen or the pause menu. On emulators that map all 64 KiB of save memory, the game keeps the previous save as a backup.

See the [player’s guide](docs/PLAYING.md) for the finer points of unit abilities, production and saves.

## How the port works

The build checks [23 source files](reference/upstream.sha256) from a [specific revision of ra2-decomp](https://github.com/gibbo101/ra2-decomp/tree/49cf10356ff4dbb8d022c5a48dd7b313a28b4f94). Your computer runs some of the original C++ methods to work out weapon damage and how long each unit takes to build. Others get adapted to C and compiled for the SNES with [cc65](https://github.com/cc65/cc65).

The [converters](yr/tools/) turn the PC game’s terrain, sprites, voxel models and recordings into SNES graphics and sound. The SNES runs the entire match, including the AI. I’ve kept [notes on the port](yr/PORTING.md) for anyone interested in which parts came from the PC game and how they fit.

After the first build, `python3 build.py --offline` reuses the local downloads. With `SNES9X_CORE` set, `python3 build.py --test` plays both sides in Snes9x and checks the results against recorded matches. [Contributing](CONTRIBUTING.md) covers the other tests.

## Credits and license

Westwood Studios and Electronic Arts made the original game. Thanks to the people behind [ra2-decomp](https://github.com/gibbo101/ra2-decomp), [cc65](https://github.com/cc65/cc65), [ra2mix](https://github.com/endless-creation/ra2mix), [Pillow](https://python-pillow.org/), [FFmpeg](https://ffmpeg.org/) and [Snes9x](https://github.com/snes9xgit/snes9x).

The code I wrote is available under [GPL-3.0-or-later](LICENSE). [NOTICE.md](NOTICE.md) covers the upstream code and its additional terms. The game files and the ROM you build from them stay on your machine.
