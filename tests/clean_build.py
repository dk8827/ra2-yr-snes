"""Local acceptance test. Requires a real install, a Snes9x core and first-run downloads."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from builder.install import discover, inspect_game
from builder.upstream import REVISION

# Use exactly the audited Git tree. Ignore local files, including uncommitted changes.
def export(clean):
    subprocess.run([sys.executable, "-B", "tests/source_audit.py", "--history"],
                   cwd=ROOT, check=True)
    archive = subprocess.check_output(["git", "archive", "--format=tar", "HEAD"], cwd=ROOT)
    subprocess.run(["tar", "-xf", "-"], cwd=clean, input=archive, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path)
    parser.add_argument("--reference", type=Path, help="Compare both builds to a trusted local ROM")
    args = parser.parse_args()
    reference = args.reference.read_bytes() if args.reference else None
    folder = (args.game or discover()).expanduser().resolve()
    before = inspect_game(folder)
    core = Path(os.getenv("SNES9X_CORE", ROOT/".tools/snes9x_libretro.dylib")).resolve()
    if not core.is_file():
        sys.exit("Set SNES9X_CORE to a local libretro library")
    with tempfile.TemporaryDirectory(prefix="SNES source only ") as location:
        clean = Path(location)
        export(clean)
        env = dict(os.environ, SNES9X_CORE=str(core), PIP_NO_CACHE_DIR="1")
        for key in ("YR_SIDE","YR_SCENARIO","YR_AUDIO","YR_ZIP","YR_BUILD","YR_ROM","YR_GAME","NODE_PATH","PYTHONPATH","DECOMP_DIR"):
            env.pop(key, None)

        def run(*options):
            subprocess.run([sys.executable, "-B", "build.py", "--game", folder, *options],
                           cwd=clean, env=env, check=True)

        run("--check")
        assert not any((clean / n).exists() for n in (".venv", "build", "out", ".tools", "node_modules"))
        run("--test")
        if (clean / "node_modules").exists():
            raise ValueError("Unexpected JavaScript dependencies in Python conversion pipeline")
        cache = clean/".tools"/("ra2-decomp-"+REVISION+"-m13")
        # Alter a disposable cache entry. The offline build must refuse to compile it.
        sample = cache/"src/factory.cpp"
        original = sample.read_bytes()
        sample.write_bytes(original+b" ")
        damaged = subprocess.run([sys.executable, "-B", "build.py", "--game", folder, "--offline"],
                                 cwd=clean, env=env, text=True, capture_output=True)
        assert damaged.returncode and "ra2-decomp checksum mismatch" in damaged.stderr
        sample.write_bytes(original)
        print("Altered upstream factory source rejected.")
        first = (clean/"out/yr-snes.sfc").read_bytes()
        if reference is not None:
            if first != reference:
                raise ValueError("Fresh ROM differs from supplied reference")
            print("Fresh ROM identical to local reference byte for byte.")
        shutil.rmtree(clean/"build")
        shutil.rmtree(clean/"out")
        alternate = clean/"out/yr-snes.sfc"
        run("--offline")
        assert list((clean/"out").glob("*.sfc"))==[alternate]
        if alternate.read_bytes() != first:
            raise ValueError("Offline ROM differs")
        assert inspect_game(folder) == before, "Installed assets changed"
        print("Cold and offline builds identical. Installation hashes unchanged.")
        print(sha256(first).hexdigest())


if __name__ == "__main__":
    main()
