"""Project-local build dependencies. No package manager is run in offline mode."""
from pathlib import Path
from hashlib import sha256
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import venv

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / ".tools"
CC65 = TOOLS / "cc65-2.19"
VENV = ROOT / ".venv"
PY = VENV / "bin/python"
CC_URL = "https://codeload.github.com/cc65/cc65/tar.gz/refs/tags/V2.19"
CC_HASH = "157b8051aed7f534e5093471e734e7a95e509c577324099c3c81324ed9d0de77"


def has_pillow():
    if not PY.is_file():
        return False
    return subprocess.run([PY, "-I", "-c",
        "import PIL, PIL.Image, sys;sys.exit(PIL.__version__ != '13.0.0')"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def has_reader():
    if not PY.is_file():
        return False
    return subprocess.run([PY, "-I", "-c",
        "from importlib.metadata import version; import ra2mix, sys;"
        "sys.exit((version('ra2mix'), version('blowfish')) != ('1.0.4', '0.6.1'))"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def has_cc65():
    return all((CC65 / name).is_file() for name in
               ("bin/ca65", "bin/cc65", "bin/ld65", "lib/none.lib", "asminc/zeropage.inc"))


def build_cc65():
    TOOLS.mkdir(exist_ok=True)
    if CC65.exists():
        raise ValueError(f"Incomplete local cc65. Move {CC65} aside and retry.")
    # Build outside the checkout so upstream makefiles also work with spaces in paths.
    with tempfile.TemporaryDirectory(prefix="cc65-") as directory:
        archive = Path(directory) / "src.tar.gz"
        subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "120",
                        CC_URL, "-o", archive], check=True)
        if sha256(archive.read_bytes()).hexdigest() != CC_HASH:
            raise ValueError("cc65 source checksum mismatch")
        with tarfile.open(archive) as t:
            # Contents are pinned above, including on Python 3.11 before data_filter.
            t.extractall(directory, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
        src = Path(directory) / CC65.name
        for part, targets in [("src", ["cc65", "ca65", "ld65", "ar65"]), ("libsrc", ["none"])]:
            result = subprocess.run(["make", "-s", "-j4", "BUILD_ID=V2.19", *targets],
                                    cwd=src / part, capture_output=True, text=True)
            if result.returncode:
                raise ValueError("cc65 build failed:\n" + (result.stdout + result.stderr)[-1500:])
        with tempfile.TemporaryDirectory(dir=TOOLS) as dest:
            for name in ("bin", "asminc", "lib"):
                shutil.copytree(src / name, Path(dest) / name)
            shutil.copy2(src / "LICENSE", dest)
            Path(dest).rename(CC65)


def prepare(check, offline, test=False):
    if os.name != "posix":
        raise ValueError("This first build supports macOS and Linux hosts. On Windows use WSL.")
    pending = []
    if not has_cc65():
        pending.append("cc65")
    if not has_pillow():
        pending.append("Pillow")
    if not has_reader():
        pending.append("ra2mix")
    required = ["ffmpeg", "c++"]
    if "cc65" in pending:
        required.extend(["curl", "make", "gcc", "ar"])
    missing = [name for name in required if not shutil.which(name)]
    if missing:
        raise ValueError("Missing host dependencies: " + ", ".join(missing) +
                         ". See README.md for setup instructions.")
    if pending:
        print("  Dependencies to prepare: " + ", ".join(pending), flush=True)
    if offline and pending:
        raise ValueError("Offline setup incomplete. Run the build once without --offline.")
    if check:
        if not pending:
            print("  Build tools are ready for offline use.")
        return
    if "Pillow" in pending or "ra2mix" in pending:
        if not PY.is_file():
            venv.create(VENV, with_pip=True)
        # The reader's pure Python dependency is published only as source.
        subprocess.run([PY, "-m", "pip", "--disable-pip-version-check", "install",
                        "--only-binary=:all:", "--no-binary=blowfish", "--require-hashes",
                        "-r", ROOT / "builder/requirements.txt"], cwd=ROOT, check=True)
    if "cc65" in pending:
        print("  Building pinned cc65 2.19 from source…", flush=True)
        build_cc65()
    if not (has_cc65() and has_pillow() and has_reader()):
        raise ValueError("Local dependency verification failed")
    return
