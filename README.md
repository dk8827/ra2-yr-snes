# Red Alert 2: Yuri’s Revenge for SNES

An unofficial port of *Command & Conquer: Red Alert 2 – Yuri’s Revenge* for the Super Nintendo Entertainment System (SNES).

Both factions fit in a single 4 MiB ROM. Play with the SNES Mouse or a standard controller. The build tools convert the graphics, music, voices and rules from your own PC installation of **Red Alert 2 and Yuri’s Revenge**.

The current build supports **Skirmish** on one map. Play as the Allies or Soviets against a computer opponent. Campaigns, multiplayer and Yuri’s faction aren’t available yet.

[Build instructions](#build-your-cartridge) · [Controls](#controls) · [Features](#features) · [Player’s guide](docs/PLAYING.md) · [Development](#development)

EA has not endorsed and does not support this product.

## Build your cartridge

The repository contains the source and build tools. You’ll need the original PC game files to produce `out/yr-snes.sfc`.

The tested setup uses the English Steam edition, macOS on Apple Silicon, Python 3.11 and [Snes9x](https://github.com/snes9xgit/snes9x). The builder also supports Linux and WSL. Other game editions and physical SNES hardware are untested.

### Requirements

- Python 3.11 or later with pip and `venv`
- FFmpeg, curl, Make, `ar`, `gcc` and a C++17 compiler available as `c++`
- An internet connection for the first build

<details>
<summary>macOS setup</summary>

Install the Xcode Command Line Tools if needed. Wait for the installer to finish before continuing.

```sh
xcode-select --install
```

Install Python and FFmpeg with [Homebrew](https://brew.sh/). The PATH setting selects Homebrew’s Python for the current terminal session.

```sh
brew install python@3.11 ffmpeg
export PATH="$(brew --prefix python@3.11)/libexec/bin:$PATH"
python3 --version
```

</details>

<details>
<summary>Ubuntu 24.04 setup, including WSL</summary>

```sh
sudo apt update
sudo apt install git python3 python3-venv python3-pip build-essential curl ffmpeg
```

</details>

### Build the ROM

Clone the repository or extract the ZIP from **Code → Download ZIP**. Open a terminal in the directory containing `build.py` and run the following commands.

```sh
python3 build.py --check
python3 build.py
```

The first command looks for the game and checks the tools on your system. The second downloads any missing build dependencies into `.tools/` and `.venv/`, converts the game data and writes **`out/yr-snes.sfc`**.

<details>
<summary>Game installation not found?</summary>

Set `YR_GAME` to the folder containing `ra2.mix`. In Steam, right-click the game and choose **Manage → Browse local files**. Replace the example path below with yours and keep the quotes.

```sh
export YR_GAME="/path/to/steamapps/common/Command & Conquer Red Alert II"
python3 build.py --check
python3 build.py
```

Under WSL, use the Linux path to the Windows folder. For example, the C drive starts at `/mnt/c/`. You can also pass the directory to a single build with `python3 build.py --game "$YR_GAME"`.

Check that all six archives are in that directory. A checksum warning means a file differs from the tested Steam edition.

```text
ra2.mix        ra2md.mix       expandmd01.mix
language.mix   langmd.mix      thememd.mix
```

</details>

## Playing the game

Open `out/yr-snes.sfc` in an SNES emulator and set port 1 to **SNES Mouse** or **Gamepad**. Select **Skirmish** on the title screen, choose a side and click **Start Game**.

Your Mobile Construction Vehicle (MCV) starts selected. Click it to deploy the Construction Yard. Order a power plant from the sidebar. When the icon reads **READY**, click it again and place the building where all the diamonds turn green. A refinery comes with a miner that starts collecting ore automatically.

To win, destroy all enemy buildings and any remaining MCVs.

<details>
<summary>Optional desktop launcher</summary>

The included launcher keeps the in-game pointer aligned with the desktop mouse and queues rapid clicks during slow frames. It requires a Snes9x libretro core built for the same architecture as Python.

After building the ROM, set `SNES9X_CORE` to the library file (`.dylib` on macOS or `.so` on Linux).

```sh
export SNES9X_CORE="/absolute/path/to/snes9x_libretro.dylib"
.venv/bin/python -m pip install -r requirements.txt
make play
```

Press **P** to select all combat units or **Esc** to quit. The launcher stores saves in `out/yr-snes.srm`.

</details>

### Controls

| Action | SNES Mouse | Gamepad |
| --- | --- | --- |
| Select, move, attack or build | Left click | D-pad and A |
| Select a group | Left drag | Hold A and move |
| Deselect or cancel | Right click | B |
| Pan the camera | Right drag | Hold B and move |
| Select all combat units | Both buttons together | X |
| Queue a tank | Click the tank icon | Y |
| Open the pause menu | Click the credit balance | Start |

Hold the pointer at a screen edge to scroll. To scroll right, move past the sidebar to the far edge of the screen. With radar online, right-click the minimap to move the camera or left-click to send selected units there.

## Features

### Units and structures

| | Allies | Soviets |
| --- | --- | --- |
| Base construction | MCV, Construction Yard, Power Plant | MCV, Construction Yard, Tesla Reactor |
| Resources | Ore Refinery, Chrono Miner | Ore Refinery, War Miner |
| Production | Barracks, War Factory | Barracks, War Factory |
| Technology | Air Force Command, Battle Lab | Radar Tower, Battle Lab |
| Defenses | Pillbox, Patriot Missile System | Sentry Gun, Flak Cannon |
| Infantry | GI, Engineer, Rocketeer, Sniper | Conscript, Engineer, Tesla Trooper, Attack Dog |
| Vehicles | Grizzly Tank, IFV, Mirage Tank, Prism Tank | Rhino Tank, Flak Track, Apocalypse Tank, V3 Launcher |

### Base building and economy

- The four sidebar tabs update as buildings unlock new units and structures. Hover over an icon for its name and price. A clock shows production progress.
- Construction, infantry training and vehicle production run in parallel. Buildings and defenses share the construction queue. Orders can be paused, resumed or canceled for a refund.
- Additional barracks and war factories speed up production. Each has its own rally point. If the primary factory is lost, another takes over.
- Miners make repeated trips between the ore field and the refinery until the ore runs out. They reserve a dock and unload automatically. They can also be directed to a specific deposit. Chrono Miners teleport home with up to 20 ore. Armed War Miners carry up to 40 and drive back.
- Buildings can be repaired or sold. Damaged power plants produce less power. A shortage slows production and disables radar and anti-air defenses. Pillboxes and Sentry Guns keep firing.

### Combat

- Double-click a combat unit to select others of its type. Groups move in formation, wait for traffic and find routes around obstacles.
- Units acquire targets, return fire and close to weapon range. Tanks turn their turrets independently and fire on the move. Armor, reload times, shell travel and distance from an explosion affect combat.
- GIs deploy behind sandbags. Rocketeers fly over obstacles. Snipers and Attack Dogs target infantry. Heavy vehicles can crush infantry, though Tesla Troopers resist crushing.
- Engineers repair friendly buildings or capture enemy structures. An IFV changes weapons with a GI or Sniper aboard and becomes a repair vehicle with an Engineer. Flak Tracks carry five infantry. Passengers retain their health and rank.
- Idle Mirage Tanks disguise themselves as trees. Prism beams split between targets. Apocalypse Tanks fire bursts and regenerate health. V3 rockets strike a fixed location and can be intercepted in flight.
- Eligible units earn veteran and elite ranks through kills. Veterans move faster, hit harder and take less damage. Elite units can heal and use upgraded weapons.

### Computer opponent

Choose an Easy, Medium or Brutal opponent and set the game speed to Slow, Normal or Fast. Each side starts with an MCV, zero to two tanks and 5,000, 7,500 or 10,000 credits.

The computer mines ore, pays for production, repairs its base and replaces losses. It looks for alternative building sites when space is tight. On Medium and Brutal it can expand toward ore and coordinate two tank groups. Building radar or air defenses can trigger a Rocketeer or V3 attack.

### Graphics, audio and saves

- The isometric map has 862 playable cells. Exploring clears the shroud and reveals terrain on the minimap. Vehicles turn in eight directions. Buildings have construction, operating and damage animations.
- Each faction has its own sidebar, build icons and loading screen. The mouse uses 15 cursor modes, including separate indicators for attacking in range and moving into range.
- The title screen loops about a minute of *Drok*. The full *Intro* track plays during battle alongside unit responses, weapon effects and EVA announcements. Music can be toggled in the pause menu.
- Save from the pause menu and wait for **Game Saved** before quitting. Load from the title screen or the pause menu. The cartridge alternates between two saves for recovery on emulators that map all 64 KiB of save memory.

### Current limits

Each side can field up to 15 buildings and 14 mobile units. Large battles can slow down, and sprites may briefly disappear on crowded scanlines. The map is flat. Naval units, fixed-wing aircraft and superweapons aren’t implemented.

The [player’s guide](docs/PLAYING.md) covers build prerequisites, production queues, unit abilities and save recovery.

## Development

The build verifies [23 source files](reference/upstream.sha256) from a [pinned revision of ra2-decomp](https://github.com/gibbo101/ra2-decomp/tree/49cf10356ff4dbb8d022c5a48dd7b313a28b4f94). Selected C++ methods run on the build machine to calculate values such as weapon damage and production times. The build adapts other methods to C and compiles them for the SNES with [cc65](https://github.com/cc65/cc65).

The [conversion tools](yr/tools/) turn the PC game’s terrain, sprites, voxel models and recordings into SNES graphics and audio. The SNES runs the simulation, AI, rendering and sound. The [porting notes](yr/PORTING.md) document individual methods and the cartridge memory layout.

After the first build, `python3 build.py --offline` reuses the local dependency cache. With `SNES9X_CORE` set, `python3 build.py --test` runs both factions through Snes9x and checks the results against recorded matches. See [Contributing](CONTRIBUTING.md) for the full test procedure.

## Credits and license

Westwood Studios and Electronic Arts developed the original game. The port uses [ra2-decomp](https://github.com/gibbo101/ra2-decomp), [cc65](https://github.com/cc65/cc65), [ra2mix](https://github.com/endless-creation/ra2mix), [Pillow](https://python-pillow.org/), [FFmpeg](https://ffmpeg.org/) and [Snes9x](https://github.com/snes9xgit/snes9x).

Original project code is licensed under [GPL-3.0-or-later](LICENSE). See [NOTICE.md](NOTICE.md) for third-party notices and additional terms. The source license does not cover the original game assets. Keep game files and built ROMs local.
