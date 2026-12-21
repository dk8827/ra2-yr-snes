#!/usr/bin/env python3
"""Build a local SNES cartridge from an installed copy of RA2 and Yuri's Revenge."""
import sys
if sys.version_info < (3, 11):
    sys.exit("Run this script with Python 3.11 or newer.")

sys.dont_write_bytecode = True

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from builder import install, banking, cartridge, upstream, port
from builder.setup import ROOT, PY, CC65, prepare

ENGINE = ROOT / "engine"
TOOLS = ROOT / "yr/tools"
PROFILE = "yr-snes"
SIDES = ("allied", "soviet")


def say(message):
    print(message, flush=True)


def output_path(path, game):
    # Never replace a link target, an installation file or one of our source files.
    game = game.resolve()
    path = path.expanduser().absolute()
    if path.suffix.lower() != ".sfc" or path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("--out must name a regular .sfc file")
    if path.resolve().is_relative_to(game) or ROOT.is_relative_to(game):
        raise ValueError("Keep the source tree and output outside the game installation")
    if path.resolve().is_relative_to(ROOT / "build"):
        raise ValueError("Choose an output outside the intermediate build directory")
    return path


def compile_rom(stage, inputs, test, sources):
    work = stage / "build"
    red = work / "soviet"
    src = ROOT / "platform/snes"
    bin_dir = CC65 / "bin"
    env = os.environ.copy()
    for name in ("PYTHONOPTIMIZE","PYTHONPATH","YR_SCENARIO","YR_SCORE","YR_COMPACT_MUSIC"):
        env.pop(name,None)
    env.update(YR_BUILD=str(work), YR_ROM=str(stage / "cart.sfc"),
               PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")

    def run(*args, stdin=None, cwd=stage):
        subprocess.run(args, check=True, cwd=cwd, env=env, text=True, input=stdin)

    say("[3/6] Converting both factions from the installed archives")
    for side in SIDES:
        env["YR_SIDE"]=side
        base=stage if side=="allied" else stage/"second"
        folder=base/"build"
        folder.mkdir(parents=True)
        say("  Converting "+side+" UI, rules, artwork and speech")
        run(PY, TOOLS/"archives.py", stdin=json.dumps(inputs), cwd=base)
        run(PY, TOOLS/"formats.py", cwd=base)
        methods = port.generate(sources, folder)
        (folder/"normals.json").write_text(json.dumps(port.normal_tables(sources["src/voxlib.cpp"])))
        run("c++", "-std=c++17", "-I", folder, ROOT/"reference/rules.cpp", "-o", folder/"compile-rules")
        for script in (ROOT/"builder/profile.py",TOOLS/"skirmish.py",TOOLS/"bank.py"):
            run(PY, script, cwd=base)
        if side=="soviet":
            folder.rename(red)
    say("[4/6] Packing shared terrain, animation and soundtrack")
    banking.pair_rules(work,red)
    banking.combine_views(work,red)
    (work/"red.inc").write_text("".join("RED_"+line+"\n" for line in (red/"audio.inc").read_text().splitlines()))
    run(PY, TOOLS/"score.py")

    say("[5/6] Linking one simulation and two sets of faction tables")
    for folder in (work,red):
        run(bin_dir/"cc65", "-Oirs", "--cpu", "65c02", "-t", "none", "-I", folder, "-I", ENGINE,
            "-o", folder/"core.s", src/"main.c")
    edges=banking.link(work,src/"lorom.cfg",4)
    run(bin_dir/"ca65", "-I", CC65/"asminc", "-o", "build/core.o", "build/banks.s")
    run(bin_dir/"ca65", "--cpu", "65816", "-I", "build", "-I", src, "-g", "-o", "build/hw.o", src/"console.s")
    run(bin_dir/"ld65", "-C", work/"lorom.cfg", "-m", "build/game.map", "-Ln", "build/game.sym",
        "-o", "cart.sfc", "build/hw.o", "build/core.o", CC65/"lib/none.lib")
    cart=stage/"cart.sfc"
    cart.write_bytes(banking.mirror(cart.read_bytes()))
    run(PY, TOOLS/"checksum.py", "cart.sfc")

    say("[6/6] Verifying cartridge" + (" and running Snes9x tests" if test else ""))
    rom = (stage/"cart.sfc").read_bytes()
    budget=cartridge.verify(rom, work, 4, edges)
    if test:
        for side,folder in zip(SIDES,(work,red)):
            say("  Testing "+side+" on the same cartridge")
            env.update(YR_SIDE=side,YR_MEDIA=str(work/"media"/side))
            host=work/("factory-reference" if side=="allied" else "factory-soviet")
            run("c++", "-std=c++17", "-DCHECK_SIM", "-I", ENGINE, "-I", folder,
                ROOT/"reference/factory.cpp", "-o", host)
            run(host)
            run(PY, TOOLS/"match.py")
            run(PY, ROOT/"tests/replay.py", "--check")
    manifest = {"memory": budget, "ra2_decomp": upstream.REVISION, "methods": methods,
                "scenario":"skirmish", "sides":SIDES, "inputs": {k:v["sha256"] for k,v in inputs.items()},
                "rom_sha256": hashlib.sha256(rom).hexdigest(), "tested": test,
                "music":json.loads((work/"score.json").read_text())}
    (work/"cartridge.json").write_text(json.dumps(manifest, indent=2)+"\n")
    return rom


def collect_results(stage, tested):
    """Keep debugger and replay outputs. TemporaryDirectory removes conversion inputs."""
    results = stage / "results"
    results.mkdir()
    names = ["cartridge.json", "game.map", "game.sym"]
    if tested:
        names.extend(["factory-reference", "factory-soviet", "media"])
    for name in names:
        (stage / "build" / name).rename(results / name)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, help="Directory containing ra2.mix (default: detect Steam)")
    parser.add_argument("--decomp-dir", type=Path, help="Use a local ra2-decomp checkout matching the pinned files")
    parser.add_argument("--offline", action="store_true", help="Never download build dependencies")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Inspect files and tools without building")
    mode.add_argument("--test", action="store_true", help="Test the new ROM in Snes9x before saving")
    args = parser.parse_args()
    game = (args.game or install.discover()).expanduser().resolve()
    output = output_path(ROOT/"out"/(PROFILE+".sfc"),game)
    say(f"[1/6] Inspecting {game}")
    inputs = install.inspect_game(game)
    say("[2/6] Checking local build tools")
    if args.test:
        core = Path(os.getenv("SNES9X_CORE", ROOT/".tools/snes9x_libretro.dylib")).expanduser().resolve()
        if not core.is_file():
            raise ValueError("Set SNES9X_CORE to a Snes9x libretro library for --test")
        os.environ["SNES9X_CORE"] = str(core)
    sources = upstream.prepare(args.decomp_dir, check=args.check, offline=args.offline)
    prepare(args.check, args.offline, args.test)
    if args.check:
        return
    parent = ROOT/"build"
    parent.mkdir(exist_ok=True)
    cache = parent / PROFILE
    if cache.exists() and not (cache/"cartridge.json").is_file():
        raise ValueError(f"Unrecognized directory at {cache}. Move it aside first.")
    with tempfile.TemporaryDirectory(prefix="cartridge-", dir=parent) as directory:
        stage = Path(directory)
        rom = compile_rom(stage, inputs, args.test, sources)
        results = collect_results(stage, args.test)
        if cache.exists():
            cache.rename(stage / "previous")
        try:
            results.rename(cache)
            cartridge.save_atomic(output, rom)
        except BaseException:
            if cache.exists():
                cache.rename(stage / "failed")
            if (stage/"previous").exists():
                (stage/"previous").rename(cache)
            raise
    say(f"Saved {output}\nSHA-256 {hashlib.sha256(rom).hexdigest()}")
    say("Load in an SNES emulator with mouse or controller in port 1.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f"Build stopped: {Path(e.cmd[0]).name} exited with code {e.returncode}.")
    except (ValueError, OSError) as e:
        sys.exit(f"Build stopped: {e}")
    except KeyboardInterrupt:
        sys.exit("Build cancelled.")
