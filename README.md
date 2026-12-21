# Red Alert 2: Yuri’s Revenge for SNES

An unofficial port of *Command & Conquer: Red Alert 2 – Yuri’s Revenge* for the Super Nintendo Entertainment System (SNES).

Both factions fit in a single 4 MiB ROM. Play with the SNES Mouse or a standard controller. The build tools convert the graphics, music, voices and rules from your own PC installation of **Red Alert 2 and Yuri’s Revenge**.

The current build supports **Skirmish** as the Allies or Soviets against one computer opponent.

[Features](#features) · [Build instructions](#build-your-cartridge) · [Controls](#controls) · [Player’s guide](docs/PLAYING.md) · [Development](#development)

EA has not endorsed and does not support this product.

## Features

| Feature | SNES support |
| --- | --- |
| Game modes | Skirmish vs. one AI opponent |
| Factions | Allies and Soviets, 19 unit and structure types each |
| Maps | One flat isometric map, 862 playable cells |
| Match settings | Easy / Medium / Brutal · Slow / Normal / Fast · 5k / 7.5k / 10k credits · 0–2 tanks |
| Army limits | 14 mobile units and 15 structures per side |
| Economy | Finite ore, automatic harvesting, manual ore orders, refinery docking, Chrono Miner teleportation |
| Base management | Tech prerequisites, placement grid, power shortages, repairs, selling, radar and shroud |
| Production | 3 queues, pause/resume, refunds, factory speed bonuses, primary factories and rally points |
| AI | Base building and repairs, unit replacement, expansion toward ore, tank teams and reactive attacks |
| Orders | Box selection, same-type selection, select all combat units, minimap orders, formations and obstacle avoidance |
| Combat | Auto-targeting, retaliation, firing on the move, turret rotation, armor, projectile travel, splash damage and crushing |
| Unit abilities | GI deployment, capture, repairs, IFV variants, transports, camouflage, prism splitting and regeneration |
| Air defense | Anti-air fire against Rocketeers and V3 rockets |
| Veterancy | Veteran and elite ranks, rank bonuses, self-healing and upgraded weapons |
| Interface | Faction sidebars, four build tabs, tooltips, production clocks, 15 cursor modes, edge scrolling and right-drag panning |
| Graphics | Eight vehicle facings, animated infantry, building construction and damage states, smoke, fire and explosions |
| Audio | Unit voices, EVA, weapon effects, *Drok* title loop, full *Intro* track and music toggle |
| Saves | In-game save/load, two alternating slots, automatic recovery, 64 KiB SRAM |
| Not yet supported | Campaigns, multiplayer, Yuri’s faction, naval units, fixed-wing aircraft and superweapons |

Large battles can slow down. Sprites may briefly disappear on crowded scanlines.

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

Rightward scrolling starts at the far edge of the screen, past the sidebar. For radar controls and unit commands, see the [player’s guide](docs/PLAYING.md#orders-and-camera).

## Development

The build verifies [23 source files](reference/upstream.sha256) from a [pinned revision of ra2-decomp](https://github.com/gibbo101/ra2-decomp/tree/49cf10356ff4dbb8d022c5a48dd7b313a28b4f94). Selected C++ methods run on the build machine to calculate values such as weapon damage and production times. The build adapts other methods to C and compiles them for the SNES with [cc65](https://github.com/cc65/cc65).

The [conversion tools](yr/tools/) turn the PC game’s terrain, sprites, voxel models and recordings into SNES graphics and audio. The SNES runs the simulation, AI, rendering and sound. The [porting notes](yr/PORTING.md) document individual methods and the cartridge memory layout.

After the first build, `python3 build.py --offline` reuses the local dependency cache. With `SNES9X_CORE` set, `python3 build.py --test` runs both factions through Snes9x and checks the results against recorded matches. See [Contributing](CONTRIBUTING.md) for the full test procedure.

## Credits and license

Westwood Studios and Electronic Arts developed the original game. The port uses [ra2-decomp](https://github.com/gibbo101/ra2-decomp), [cc65](https://github.com/cc65/cc65), [ra2mix](https://github.com/endless-creation/ra2mix), [Pillow](https://python-pillow.org/), [FFmpeg](https://ffmpeg.org/) and [Snes9x](https://github.com/snes9xgit/snes9x).

Original project code is licensed under [GPL-3.0-or-later](LICENSE). See [NOTICE.md](NOTICE.md) for third-party notices and additional terms. The source license does not cover the original game assets. Keep game files and built ROMs local.
