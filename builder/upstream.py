"""Fetch only reviewed files from a fixed ra2-decomp archive, or verify a local tree."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REVISION = "49cf10356ff4dbb8d022c5a48dd7b313a28b4f94"
URL = "https://codeload.github.com/gibbo101/ra2-decomp/tar.gz/" + REVISION
CACHE = ROOT / ".tools" / ("ra2-decomp-" + REVISION + "-m13")
LOCK = ROOT / "reference/upstream.sha256"


def pins():
    result = {}
    for line in LOCK.read_text().splitlines():
        digest, name = line.split()
        if Path(name).parent.as_posix() not in ("include", "src") or name in result:
            raise ValueError("Invalid ra2-decomp lock path")
        result[name] = digest
    return result


def verify(folder):
    sources = {}
    for name, expected in pins().items():
        path = folder / name
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Missing ra2-decomp source {name} at {folder}")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f"ra2-decomp checksum mismatch for {name}, expected revision {REVISION}")
        sources[name] = raw.decode("utf-8", errors="surrogateescape")
    return sources


def unpack(archive, destination):
    # Never extract arbitrary members, even when the archive comes from GitHub.
    with tarfile.open(archive, "r:gz") as tar:
        for name in pins():
            try:
                member = tar.getmember(f"ra2-decomp-{REVISION}/{name}")
            except KeyError as e:
                raise ValueError(f"Missing upstream member {name}") from e
            if not member.isfile() or member.size > 4 * 1024 * 1024:
                raise ValueError(f"Unexpected upstream member {name}")
            target = destination / name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(tar.extractfile(member).read())
    return verify(destination)


def prepare(local=None, *, check=False, offline=False):
    if local is not None or CACHE.exists():
        sources = verify(local.expanduser().resolve() if local is not None else CACHE)
    else:
        if offline:
            raise ValueError("Offline ra2-decomp cache missing. Supply --decomp-dir or run once online.")
        if check:
            print("  Pending ra2-decomp download at " + REVISION)
            return None
        print("  Fetching ra2-decomp " + REVISION, flush=True)
        CACHE.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=CACHE.parent) as temp:
            archive = Path(temp) / "upstream.tar.gz"
            folder = Path(temp) / "source"
            folder.mkdir()
            subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "120",
                            "--max-filesize", "67108864", URL, "-o", archive], check=True)
            sources = unpack(archive, folder)
            folder.rename(CACHE)
    print(f"  Verified {len(sources)} ra2-decomp files at {REVISION}", flush=True)
    return sources
