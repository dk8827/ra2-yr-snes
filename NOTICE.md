# Skirmish for SNES

This independent, modified SNES port uses data from an installed copy of *Command & Conquer: Red Alert 2* and *Yuri’s Revenge*. EA has not endorsed and does not support this product. This project is not endorsed by or affiliated with EA or its licensors.

## Project code

Copyright © 2026 dk8827. The original code contributed by dk8827 is free software under the [GNU General Public License](LICENSE), version 3 or, at your option, any later version (SPDX `GPL-3.0-or-later`). It is provided without warranty, including any implied warranty of merchantability or fitness for a particular purpose. Other authors’ contributions retain their applicable notices and terms.

## Source adaptations

The [porting record](yr/PORTING.md) describes changes made on 20–21 December 2026 to selected methods from [ra2-decomp revision 49cf1035](https://github.com/gibbo101/ra2-decomp/tree/49cf10356ff4dbb8d022c5a48dd7b313a28b4f94). These include console adaptations in `engine/`, build-time method translation and rule compilation in `builder/` and `reference/`, and voxel lighting in `yr/tools/skirmish.py`.

Copyright © 2026 ra2-decomp contributors, © 2025 Electronic Arts Inc. and © 2026 OpenTS contributors, as indicated in the source files. The upstream game code carries GPL-3.0-or-later. The [upstream license and additional terms under section 7](licenses/ra2-decomp/COPYING.md) apply to the material they cover. Preserve those terms, including the restrictions on trademarks, notices about modifications and warranty disclaimers.

The [upstream MIT notice](licenses/ra2-decomp/LICENSE) concerns tooling and data in the upstream repository. Its directory names refer to that repository. The build verifies the [pinned source files](reference/upstream.sha256) locally.

## Tools and game data

The build uses [cc65](yr/CC65-LICENSE), ra2mix, blowfish, Pillow and FFmpeg. The optional desktop frontend uses pygame-ce and a separately supplied Snes9x core. See the [libretro interface notice](licenses/libretro.txt). These tools retain their own licenses.

Game data, including graphics, text, voices and music, belongs to its respective rights holders. The source license grants no rights to those assets or trademarks. The repository includes no retail files, game recordings, screenshots or prebuilt cartridges.
