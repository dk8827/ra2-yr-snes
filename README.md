<h1 align="center">Skirmish for SNES</h1>

<p align="center">
  <strong>One 4 MiB cartridge · Two factions · One skirmish map</strong><br>
  <a href="#features">Features</a> ·
  <a href="#build-your-cartridge">Build</a> ·
  <a href="#your-first-skirmish">Play</a> ·
  <a href="docs/PLAYING.md">Field manual</a> ·
  <a href="yr/PORTING.md">Inside the port</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

Your Mobile Construction Vehicle (MCV), two tanks and 10,000 credits are waiting. Do you send the tanks across the crossroads to hunt the enemy miner, or keep them home until your War Factory is ready?

This experimental port runs the simulation, graphics, input and audio on the SNES. A Python tool builds the cartridge on your computer from your own copy of *Command & Conquer: Red Alert 2* and *Yuri’s Revenge*. Once built, the ROM runs on its own.

> **Bring your own game files.** The repository contains source and documentation. Your installation supplies the artwork, music, voices and rules. **EA has not endorsed and does not support this product.**

## Features

**Run a base, command a strike force and fight a complete skirmish on the SNES.** Deploy a GI behind sandbags to hold the junction. Load an Engineer into an IFV to repair tanks on the front line. Or take the Soviets, send a Flak Track full of troops around the flank and launch V3 rockets from behind your armor.

### Choose your side

Both factions share one cartridge. Each has **19 unit and structure types**, including the starting MCV and its deployed Construction Yard.

| Role | Allies | Soviets |
| --- | --- | --- |
| Start a base | MCV → Construction Yard | MCV → Construction Yard |
| Power and income | Power Plant, Ore Refinery, Chrono Miner | Tesla Reactor, Ore Refinery, War Miner |
| Production | Barracks, War Factory | Barracks, War Factory |
| Radar and research | Air Force Command, Battle Lab | Radar Tower, Battle Lab |
| Base defenses | Pillbox, Patriot Missile System | Sentry Gun, Flak Cannon |
| Infantry | GI, Engineer, Rocketeer, Sniper | Conscript, Engineer, Tesla Trooper, Attack Dog |
| Armor and transport | Grizzly Tank, IFV | Rhino Tank, Flak Track |
| Heavy weapons | Mirage Tank, Prism Tank | Apocalypse Tank, V3 Launcher |

### Play it your way

- **162 starting combinations.** Choose your side and face Easy, Medium or Brutal AI. Start with 5,000, 7,500 or 10,000 credits and up to two escort tanks. Set the speed to Slow, Normal or Fast. Both sides start with an MCV.
- **A working enemy economy.** The computer mines ore, pays for units, repairs damage, finds alternative building sites and replaces losses. Higher difficulties can expand toward ore and organize two armored teams. Build radar or air defenses and the enemy can respond with Rocketeers or V3s.
- **A fight to the last base.** Scout through the shroud, hunt miners, knock out power and destroy the last enemy structure and undeployed MCV. Victory and defeat have their own screens and EVA announcements.

<details>
<summary><strong>Build and supply your base</strong> · Economy, production, power and radar</summary>

- **Finite ore fields.** Refineries come with a miner. Chrono Miners teleport home with up to 20 ore. Armed War Miners carry up to 40 and need a clear route back. Miners reserve docks, unload and return to work automatically. You can also direct them to a particular deposit.
- **Four production tabs.** Structures, defenses, infantry and vehicles unlock as you build. Hover for names and prices. Follow the production clock, pick up a READY building and check the green placement grid before committing.
- **Three parallel queues.** Construct a building or defense while training infantry and assembling vehicles. Mix orders, pause, resume, cancel and recover payments. Extra factories speed production. Set rally points and a primary producer. Lose it and another takes over.
- **Power and maintenance.** Watch the power meter, repair damaged buildings for credits or sell them for a refund. A damaged power source loses output. A blackout slows construction and disables radar and powered air defenses. Pillboxes and Sentry Guns keep firing.
- **Live radar.** Explore the map to reveal terrain. Click the radar to send selected troops into action or right-click to jump the camera while keeping your selection.

</details>

<details>
<summary><strong>Command the battle</strong> · Movement, weapons, promotions and special abilities</summary>

- **Squad orders.** Box-select a group, double-click to gather one combat type or select all fighters. Units spread into formation, reserve destinations, wait for traffic and reroute around obstacles.
- **Fire and maneuver.** Tanks rotate their turrets independently and fire on the move. Units acquire targets, retaliate and close to weapon range. Armor, range, reloads, projectile travel and blast distance affect the outcome. A moving vehicle can dodge a shell.
- **Infantry tactics.** Deploy GIs for their second weapon, fly Rocketeers over obstacles or use Snipers and Attack Dogs against infantry. Heavy vehicles can crush vulnerable infantry. Tesla Troopers resist crushing.
- **Capture, repair and transport.** Engineers restore friendly buildings or capture eligible enemy structures. The IFV changes roles with a GI, Sniper or Engineer aboard. The Flak Track carries up to five infantry. Passengers keep their health and rank.
- **Advanced weapons.** Mirage Tanks disguise themselves as trees. Prism fire splits across nearby targets. Apocalypse Tanks fire bursts and regenerate. V3s bombard a fixed location from long range. Powered anti-air batteries can intercept rockets in flight.
- **Veterancy.** Eligible units earn veteran and elite ranks through kills. Veterans move faster, take less damage and hit harder. Elite units can heal and use upgraded weapons. Chevrons show rank on the battlefield.

</details>

<details>
<summary><strong>Play on the SNES</strong> · Mouse, gamepad, graphics, sound and saves</summary>

- **SNES mouse and gamepad.** Use 15 context-sensitive cursor modes, a drag-selection box, right-drag panning and accelerating edge and corner scrolling. The optional desktop launcher tracks the window pointer directly and queues rapid clicks during busy battles.
- **Isometric battlefield.** Scroll in two axes across 862 playable cells. Watch eight-direction vehicles turn, turrets track targets, infantry walk, cranes work, buildings rise and damaged structures smoke and burn. Each faction has its own sidebar, build icons and loading artwork.
- **Original recordings from your installation.** Hear unit acknowledgments, EVA announcements, weapon fire and explosions. A minute of *Drok* loops through the title and setup screens. The full *Intro* track plays during battle. Toggle music in the pause menu.
- **Save and resume.** Pause, save to cartridge memory, load from the title or pause menu, and continue with your faction and speed intact. Two alternating saves provide a fallback on emulators that map the full 64 KiB of save memory.

</details>

**Current limits.** One flat map, one computer opponent, up to 15 buildings and 14 mobile units per side. Large battles can slow down, and crowded scanlines can hide sprites. Campaigns, multiplayer, Yuri’s faction, naval units, fixed-wing aircraft and superweapons are outside this build.

[Build your cartridge](#build-your-cartridge) · [Your first skirmish](#your-first-skirmish) · [Full field manual](docs/PLAYING.md)

## Build your cartridge

The tested setup is **macOS on Apple Silicon**, Python 3.11 and the **English Steam edition** with Yuri’s Revenge installed. The builder also targets Linux and WSL. Other editions and physical SNES hardware are unverified.

**1. Get the tools.** You need Git, Python 3.11 or newer with `venv` and pip, FFmpeg, curl, Make, `ar`, `gcc` and a C++17 compiler available as `c++`. Allow internet access for the first build.

<details>
<summary>macOS and Linux setup commands</summary>

On macOS, install the Xcode Command Line Tools if needed. Once installation finishes, use [Homebrew](https://brew.sh/) for Python and FFmpeg.

```sh
xcode-select --install
```

```sh
brew install python@3.11 ffmpeg
export PATH="$(brew --prefix python@3.11)/libexec/bin:$PATH"
python3 --version
```

On Ubuntu 24.04 or Ubuntu 24.04 under WSL, run the following in a Linux terminal.

```sh
sudo apt update
sudo apt install git python3 python3-venv python3-pip build-essential curl ffmpeg
```

</details>

**2. Get the source and build.** Choose **Code → Download ZIP** on GitHub and extract it, or use **Code → HTTPS** to clone the repository. Open a terminal in the folder containing `build.py` and run both commands.

```sh
python3 build.py --check
python3 build.py
```

The check looks for your installation and lists tools still to download. The build sets up `.venv/` and `.tools/`, converts your installed game data, then verifies and saves **`out/yr-snes.sfc`**. Both factions are in this one file. You can leave the PC game closed.

<details>
<summary>Game not found, multiple installations or missing archives?</summary>

Point the builder at the folder containing `ra2.mix`. Replace the example path with your own. Keep the quotes around paths with spaces or an ampersand.

```sh
export YR_GAME="/path/to/steamapps/common/Command & Conquer Red Alert II"
python3 build.py --check
python3 build.py
```

For a single command, use `python3 build.py --game "$YR_GAME"`. Under WSL a Windows drive such as `C:` appears at `/mnt/c`.

The [installation check](builder/install.py) looks for `ra2.mix`, `ra2md.mix`, `expandmd01.mix`, `language.mix`, `langmd.mix` and `thememd.mix` together. If any are missing, check the expansion installation. An unrecognized checksum means the file differs from the tested edition.

</details>

**3. Open `out/yr-snes.sfc`** in an SNES emulator such as [Snes9x](https://github.com/snes9xgit/snes9x). Choose an **SNES mouse** or a **gamepad** on port 1. The title screen plays *Drok*. Choose **Skirmish** to start.

<details>
<summary>Optional desktop launcher with direct mouse positioning</summary>

After building, supply a Snes9x **libretro core** matching your Python architecture. Set the path to the shared library (`.dylib` on macOS or `.so` on Linux). The standalone emulator application cannot serve as the core.

```sh
export SNES9X_CORE="/absolute/path/to/snes9x_libretro.dylib"
.venv/bin/python -m pip install -r requirements.txt
make play
```

Press **P** to select your combat units or **Esc** to exit. The launcher writes saves beside the ROM. Other emulators manage their own saves.

</details>

## Your first skirmish

1. Try **Easy**, **10,000 credits** and **2 tanks**. Choose your side and click **Start Game**.
2. Click your selected MCV to deploy it. Order a power plant on the sidebar. When it reads **READY**, click the icon again and place the building on green diamonds.
3. Build a refinery for an automatic miner, then a barracks and war factory. Leave room below each factory for units to exit.
4. Gather your tanks and infantry. Protect the miner while your army grows. Destroy the enemy buildings and any undeployed enemy MCV to win.

| Action | SNES mouse | Gamepad |
| --- | --- | --- |
| Select, move, attack or build | Left click | D-pad and A |
| Select a group | Drag with the left button | Hold A and move |
| Cancel or clear selection | Right click | B |
| Pan the camera | Right drag or touch a screen edge | Hold B and move |
| Select all combat units | Both buttons together | X |
| Pause and save | Click your credits | Start |

For the right edge, move past the sidebar to the very edge of the screen. Wait for **Game Saved** before exiting. The [field manual](docs/PLAYING.md) covers radar orders, queues, rally points, specialist units and save recovery.

## How the port works

- **Game logic.** The builder verifies [23 source files](reference/upstream.sha256) from a pinned [ra2-decomp revision](https://github.com/gibbo101/ra2-decomp/tree/49cf10356ff4dbb8d022c5a48dd7b313a28b4f94). It adapts selected methods to C for the console and runs original C++ methods on the host to compute rule tables and check behavior.
- **Graphics and sound.** The [converters](yr/tools/) turn the installed terrain, voxel models, sprites, speech and music into SNES data. The [renderer](platform/snes/) streams terrain as you scroll. The cartridge plays a 60-second title loop and the full *Intro* track during a match.
- **Verification.** With `SNES9X_CORE` set, `python3 build.py --test` runs both factions through setup, controls, saves and deterministic replays before replacing the ROM. After a successful online build, `python3 build.py --offline` rebuilds from the local dependency cache.

See the [porting record](yr/PORTING.md) for the method list and memory layout, or [contributing](CONTRIBUTING.md) to run checks without a game installation.

## Credits and licensing

Built with [ra2-decomp](https://github.com/gibbo101/ra2-decomp), [cc65](https://github.com/cc65/cc65), [ra2mix](https://github.com/endless-creation/ra2mix), [Pillow](https://python-pillow.org/), [FFmpeg](https://ffmpeg.org/) and [Snes9x](https://github.com/snes9xgit/snes9x). The original game is by Westwood Studios and Electronic Arts.

The original project code is licensed under [GPL-3.0-or-later](LICENSE). See the [attribution and license notices](NOTICE.md) for upstream terms and the scope of the license. Keep game files and built cartridges local.
