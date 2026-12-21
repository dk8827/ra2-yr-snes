# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect the fixed scenario's inputs through ra2mix. Never extract arbitrary paths."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import os
import json
from pathlib import Path
import re
import struct
import sys

SOVIET = os.environ.get("YR_SIDE")=="soviet"
VOICE = "csof" if SOVIET else "ceva"
GROUPS = ["sidec02" if SOVIET else "sidec01"] + """cameo cameomd audiomd audio urb urbanmd genermd urban isourb
            localmd local conqmd conquer cache cachemd generic""".split()
CUES = set("igimoa igiata iconmoa iconata vchrsea vwarsea vgraseb vgrsseb vgrasea vgramoa vgraata vgriatta gexp14a igidepa igiat1a igiat2a igisea vgrssea vgrsmoa vgrsata vrhiatta iconsea iconatta vwaratta".split())
FILES = (
    """fvicon.shp rtnkicon.shp sreficon.shp engnicon.shp jjeticon.shp snipicon.shp
    htkicon.shp mtnkicon.shp v3icon.shp shkicon.shp dogicon.shp
    engineer.shp rock.shp snipe.shp shk.shp dog.shp veteran.shp dragon.shp 120mm.shp tstimpct.shp htrkpuff.shp ironfx.shp apocexp.shp piff.shp piffpiff.shp smkpuff.shp
    aimd.ini cons.shp ngcnst.shp ngcnst_a.shp ngcnst_b.shp ngcnst_c.shp ngpowr.shp ngpowr_a.shp
    nghand.shp nghand_a.shp ngrefn.shp ngrefnl1.shp ngrefnl2.shp ngrefnl3.shp ngrefnl4.shp ngweap.shp ngweap_a.shp
    npwricon.shp handicon.shp nreficon.shp nwepicon.shp e2icon.shp htnkicon.shp harvicon.shp
    ggairc.shp ggtech.shp ggpill.shp ngradr.shp ngtech.shp nglasr.shp ngsam.shp ngflak.shp
    guaircmk.shp gutechmk.shp gupillmk.shp nuradrmk.shp nutechmk.shp nulasrmk.shp nusammk.shp nuflakmk.shp
    heliicon.shp nradicon.shp techicon.shp ntchicon.shp pillicon.shp plticon.shp samicon.shp flakicon.shp
    rulesmd.ini artmd.ini evamd.ini mouse.shp mousepal.pal sidebar.pal palette.pal
    cameo.pal grfxtxt.pal uniturb.pal isourb.pal anim.pal game.fnt select.shp
    gucnstmk.shp gupowrmk.shp gupilemk.shp gurefnmk.shp guweapmk.shp
    nucnstmk.shp nupowrmk.shp nuhandmk.shp nurefnmk.shp nuweapmk.shp
    place.shp gclock2.shp fire01.shp durasmoke.shp gunfire.shp s_bang48.shp pipbrd.shp pips.shp side1.shp side2.shp side3.shp
    radar.shp credits.shp top.shp repair.shp sell.shp tab00.shp tab01.shp tab02.shp tab03.shp
    r-up.shp r-dn.shp
    ggcnst.shp ggcnst_a.shp ggcnst_b.shp ggpowr.shp ggpowr_a.shp ggpile.shp ggpile_a.shp
    ggrefn.shp ggrefnl1.shp ggrefnl2.shp ggrefnl3.shp ggweap.shp ggweap_a.shp ggweap_b.shp gi.shp tib01.urb
    powricon.shp brrkicon.shp reficon.shp gwepicon.shp giicon.shp gtnkicon.shp
    ahrvicon.shp clear01.urb green01.urb green01a.urb ruff01.urb
    proad01.urb proad02.urb proad03.urb tree01.urb tree03.urb""".split()
    + [n + ext for n in ("fv", "fvtur", "fvtur1", "fvtur2", "fvtur5", "htk", "htktur", "htkbarl",
    "rtnk", "rtnktur", "rtnkbarl", "mtnk", "mtnktur", "mtnkbarl", "sref", "sreftur",
    "v3", "v3wo", "v3rocket", "laser", "sam", "flaktur", "smcv", "harv", "harvtur", "htnk", "htnktur", "htnkbarl", "mcv", "cmin", "gtnk", "gtnktur", "gtnkbarl") for ext in (".vxl", ".hva")]
    + [f"{VOICE}{i:03}.wav" for i in (13, 23, 48, 50, 51, 52, 53, 54, 55, 56, 57, 58, 62, 63, 64, 72, 79)]
)
FILES.extend(("intro.aud","ra2ts_l.bik","load480a.pcx","load480c.pcx","dbak6440.pcx","obs_alli.pcx","obs_sovi.pcx"))
FILES.extend(("thememd.ini","drok.wav"))
WANTED = set(FILES) | {"audio.idx", "audio.bag"}


def members(data):
    import ra2mix
    # The reader prints diagnostics for unknown IDs unrelated to this scenario.
    # Report missing required names below, without printing arbitrary archive data.
    with redirect_stdout(io.StringIO()):
        return ra2mix.read(mix_data=data)


def collect(sources):
    chosen = {}

    def visit(path, data, depth):
        entries = {key.lower(): value for key, value in members(data).items()}
        for key, value in entries.items():
            if key in WANTED:
                chosen.setdefault(key, (path, value))
        if depth < 2:
            for group in GROUPS:
                name = group + ".mix"
                if name in entries:
                    visit(f"{path}/{name}", entries.pop(name), depth + 1)

    # First match wins, including nested containers in each overlay.
    for name, info in sources.items():
        raw = Path(info["file"]).read_bytes()
        if sha256(raw).hexdigest() != info["sha256"]:
            raise ValueError(f"Installation changed during build: {name}")
        visit(name, raw, 0)
        del raw
    return chosen


def tilesets(ini):
    names = []
    for match in re.finditer(r"^\[TileSet\d+\]([^\[]*)", ini.decode("latin1"), re.I | re.M):
        body = match[1]
        # Preserve the original build profile’s leading word for hyphenated sets.
        base = re.search(r"^FileName\s*=\s*([a-z0-9_]{1,64})(?:-[a-z0-9_-]*)?[ \t]*[;\r\n]", body + "\n", re.I | re.M)
        size = re.search(r"^TilesInSet\s*=\s*(\d+)", body, re.I | re.M)
        if not base or not size or int(size[1]) > 4096 or len(names) + int(size[1]) > 65536:
            raise ValueError("Invalid Urban tile set")
        names.extend(f"{base[1].lower()}{i:02}.urb" for i in range(1, int(size[1]) + 1))
    if not names:
        raise ValueError("No Urban tile sets")
    return names


def samples(index, bank):
    if (len(index) < 12 or index[:4] != b"GABA" or
            struct.unpack_from("<I", index, 4)[0] != 2 or
            len(index) != 12 + struct.unpack_from("<I", index, 8)[0] * 36):
        raise ValueError("Unsupported audio.idx")
    seen = set()
    for raw, off, size, hz, flags, chunk in struct.iter_unpack("<16s5I", index[12:]):
        name = raw.split(b"\0")[0].decode("ascii", "replace")
        if name not in CUES:
            continue
        if (name in seen or (hz, flags, chunk) != (22050, 12, 512)
                or size == 0 or off + size > len(bank)):
            raise ValueError(f"Invalid audio record: {name}")
        seen.add(name)
        yield name + ".ima", bank[off:off+size], dict(off=off, size=size, hz=hz, flags=flags, chunk=chunk)
    if seen != CUES:
        raise ValueError("Incomplete English audio bank")


def extract(sources, out):
    files = collect(sources)
    manifest = {}

    def required(name):
        if name not in files:
            raise ValueError(f"Missing required game member: {name}")
        path, data = files[name]
        manifest[name] = dict(path=path, bytes=len(data))
        return data

    out.mkdir(parents=True)
    for name, data, fields in samples(required("audio.idx"), required("audio.bag")):
        (out / name).write_bytes(data)
        manifest[name] = dict(path=manifest["audio.bag"]["path"] + "/audio.bag", **fields)
    selected = set(FILES)
    for name in sorted(selected):
        (out / name).write_bytes(required(name))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(len(manifest), "archive entries")


if __name__ == "__main__":
    extract(json.load(sys.stdin), Path("build/assets"))
