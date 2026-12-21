"""Find an installation without modifying it. Order matters for overlay lookup."""
from hashlib import file_digest
from pathlib import Path
import os
import struct

GAME = "Command & Conquer Red Alert II"
MUSIC = {"thememd.mix": "8ac4ca1e48ce8f34cd1d5cf5b3a612dd045c97d320dcfd7d10c0c1e791dc19c5"}
KNOWN = {
    "expandmd01.mix": "0c0a64e741bdecdc3843a0beb6bb1f58aa2df5b86eb3bc4a953821ec98f3d6ec",
    "ra2md.mix": "69d886defad9114dd440a013b364c8c004e369b5221d1889957b49d00058559d",
    "ra2.mix": "896a8b64f9f1bb8ad5e0bc64fc0b8ea8c84112494761ea1a43478d10c5ef9914",
    "langmd.mix": "ea608dca312cd59373f121d164b3bf4cec0472f460f6bf1d1238500959637c88",
    "language.mix": "30345ccc41ab98d225cb87c8ea8629eb8cb1467ce0d7f15de87fb307424801e6",
}


def discover():
    home = Path.home()
    steam = "Program Files (x86)/Steam"
    roots = [
        home / "Library/Application Support/Game Library/Games/red-alert2/prefix/drive_c" / steam,
        home / "Library/Application Support/Steam",
        home / ".wine/drive_c" / steam,
        home / ".local/share/Steam",
        home / ".steam/steam",
        Path("/mnt/c") / steam,
    ]
    if os.environ.get("YR_GAME"):
        return Path(os.environ["YR_GAME"])
    found = {p.resolve() for r in roots if (p := r / "steamapps/common" / GAME).is_dir()}
    if len(found) != 1:
        raise ValueError("Select the installed game directory with --game PATH "
                         "(expected exactly one Steam installation).")
    return found.pop()


def inspect_game(folder):
    expected_files = KNOWN | MUSIC
    if not folder.is_dir():
        raise ValueError("Game directory does not exist. Pass the folder containing ra2.mix to --game.")
    files = {}
    for p in folder.iterdir():
        name = p.name.casefold()
        if name not in expected_files or not p.is_file():
            continue
        if name in files:
            raise ValueError(f"Ambiguous game directory, multiple files named {name}")
        files[name] = p
    missing = [name for name in expected_files if name not in files]
    if missing:
        raise ValueError("Missing game archives: " + ", ".join(missing))
    clean = {}
    for name, expected in expected_files.items():
        path = files[name]
        size = path.stat().st_size
        if not 16 <= size <= 384 * 1024**2:
            raise ValueError(f"Unexpected file size for {name} ({size} bytes)")
        with path.open("rb") as f:
            if name in MUSIC:
                # The soundtrack is a classic MIX with a six-byte header.
                count, total = struct.unpack("<HI", f.read(6))
                if not count or 6 + 12*count + total != size:
                    raise ValueError(f"Unsupported MIX header in {name}. Check the installation.")
            elif f.read(4) not in (b"\x00\x00\x01\x00", b"\x00\x00\x02\x00", b"\x00\x00\x03\x00"):
                raise ValueError(f"Unsupported MIX header in {name}. Check the installation.")
            f.seek(0)
            digest = file_digest(f, "sha256").hexdigest()
        if digest != expected:
            print(f"  Unrecognized {name}. Compatibility will depend on its contents.")
        clean[name] = {"file": str(path), "sha256": digest}
    if all(clean[n]["sha256"] == expected_files[n] for n in expected_files):
        print(f"  Matched all {len(clean)} archives for the tested English Steam profile.")
    return clean
