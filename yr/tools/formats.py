# SPDX-License-Identifier: GPL-3.0-or-later
"""Indexed graphics and geometry for the skirmish asset profile."""
from base64 import b64encode
import json
import math
from pathlib import Path
from struct import Struct, unpack_from


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def take(data, offset, size):
    check(0 <= offset <= offset + size <= len(data), "Truncated data")
    return data[offset:offset + size]


def fields(fmt, data, offset):
    layout = Struct("<" + fmt)
    return layout.unpack(take(data, offset, layout.size))


def font_rows(font, char):
    """Decode a GAME.FNT character at its original baseline and ink width."""
    magic, _, stride, height, _, count, size = fields("4s6I", font, 0)
    check(magic == b"fonT" and 0 < stride <= 8 and 0 < height <= 64 and
          size == 1 + stride * height, "Invalid game font")
    check(ord(char) < 65536, "Missing game character")
    index, = fields("H", font, 28 + 2*ord(char))
    check(0 < index <= count, "Missing game character")
    glyph = take(font, 28 + 2*65536 + (index-1)*size, size)
    width = glyph[0]
    check(0 < width <= 8*stride, "Invalid glyph width")
    return [bytes(255 if glyph[1+y*stride+x//8] & (128 >> (x%8)) else 0
                  for x in range(width)) for y in range(height)]


def fit_strokes(rows, limit):
    """Reduce one glyph only. Prefer duplicate rows and protect thin strokes."""
    rows = list(rows)
    check(limit >= 2, "No space for character")
    def delta(a,b):
        return sum(x!=y for x,y in zip(a,b))
    while len(rows)>limit:
        def loss(i):
            a,b,c=rows[i-1:i+2]
            return (delta(a,b)+delta(b,c)-delta(a,c),delta(a,b)+delta(b,c),
                    abs(i*2-len(rows)))
        del rows[min(range(1,len(rows)-1),key=loss)]
    return rows


def transparent_rows(data, offset, width, height):
    """SHP type 3 stores a byte count and transparent runs on each row."""
    pixels = bytearray(width * height)
    for y in range(height):
        length, = fields("H", data, offset)
        check(length >= 2, "Invalid row size")
        row = take(data, offset + 2, length - 2)
        offset += length
        x = 0
        codes = iter(row)
        for value in codes:
            if value:
                check(x < width, "SHP row overflow")
                pixels[y * width + x] = value
                x += 1
            else:
                skip = next(codes, 0)
                # Retail frames can end with a single transparent padding pixel.
                check(0 < skip <= width + 1 - x, "Invalid SHP run")
                x += skip
    return pixels


def sprite_frames(data, name):
    flag, width, height, count = fields("4H", data, 0)
    check(flag == 0 and 0 < width <= 1024 and 0 < height <= 1024 and
          0 < count <= 1024 and len(data) >= 8 + count * 24, "Invalid SHP header")
    if name == "cons.shp":
        indices = [*range(56), *range(134,212)]
    elif name == "gi.shp":
        indices = [*range(56), *range(134,212), *range(292,300), *range(315,363)]
    elif name in ("mouse.shp", "engineer.shp", "rock.shp", "snipe.shp", "shk.shp", "dog.shp", "veteran.shp", "dragon.shp", "tstimpct.shp", "htrkpuff.shp", "ironfx.shp", "apocexp.shp", "piff.shp", "piffpiff.shp", "smkpuff.shp"):
        indices = range(count)
    elif name.startswith(("tib", "s_bang", "gu", "nu", "fire", "durasmoke", "place", "gg", "ng", "yg", "gunfire", "select", "pip", "gclock", "tab", "r-up.", "r-dn.", "powerp")):
        indices = range(count)
    else:
        indices = [0]
    total = 0
    for i in indices:
        check(i < count, "Missing SHP frame")
        x, y, w, h, kind, start = fields("4HB11xI", data, 8 + 24 * i)
        if not w or not h:
            continue
        total += w * h
        check(x + w <= width and y + h <= height and start >= 8 + count * 24
              and total <= 16 * 1024**2, "Invalid SHP frame")
        # The next record may be empty. Decode the current record from
        # its own row lengths even when the following offset is zero.
        if kind in (0, 1):
            pixels = take(data, start, w * h)
        elif kind == 3:
            pixels = transparent_rows(data, start, w, h)
        else:
            raise ValueError(f"Unsupported SHP encoding {kind}")
        yield i, [width, height, x, y, w, h, b64encode(pixels).decode("ascii")]


def tile_frames(data):
    """Unpack the base diamond. The map renderer does not use elevation or extra layers."""
    cols, rows, width, height = fields("4I", data, 0)
    check((width, height) == (60, 30) and 0 < cols * rows <= 1024, "Invalid Urban TMP grid")
    offsets = fields(f"{cols * rows}I", data, 16)
    for i, entry in enumerate(offsets):
        if not entry:
            # Keep a transparent slot so map subtile numbers remain stable.
            yield i, [width, height, 0, 0, width, height, b64encode(bytes(width * height)).decode("ascii")]
            continue
        check(entry >= 16 + 4 * len(offsets), "Invalid TMP offset")
        tile = take(data, entry + 52, 900)
        pixels = bytearray(width * height)
        pos = 0
        for y in range(height - 1):
            span = 4 * min(y + 1, height - 1 - y)
            start = y * width + (width - span) // 2
            pixels[start:start + span] = tile[pos:pos + span]
            pos += span
        yield i, [width, height, 0, 0, width, height, b64encode(pixels).decode("ascii")]


def column(encoded, height):
    """Read solid color/normal pairs in one vertical VXL column."""
    z = pos = 0
    while pos < len(encoded):
        gap, count = fields("BB", encoded, pos)
        pos += 2
        z += gap
        check(gap + count > 0 and z + count <= height, "Invalid voxel height")
        pairs = take(encoded, pos, 2 * count)
        pos += 2 * count
        check(fields("B", encoded, pos)[0] == count, "Mismatched voxel run")
        pos += 1
        for color, normal in zip(pairs[::2], pairs[1::2]):
            yield z, color, normal
            z += 1
    check(z == height, "Incomplete voxel column")


def model(vxl, hva):
    # Each chassis, turret and barrel in this profile has one limb and a static transform.
    signature, palettes, parts, tails, size = fields("16s4I", vxl, 0)
    check(signature == b"Voxel Animation\0" and (palettes, parts, tails) == (1, 1, 1)
          and len(vxl) == 830 + size + 92, "Expected a single VXL limb")
    check(fields("2I", hva, 16) == (1, 1) and len(hva) == 88, "Expected a static HVA")
    matrix = fields("12f", hva, 40)
    body = memoryview(vxl)[830:830 + size]
    starts, ends, spans = fields("3I", vxl, 830 + size)
    bounds = fields("6f", vxl, len(vxl) - 28)
    shape = fields("3B", vxl, len(vxl) - 4)
    w, h, depth = shape
    check(all(math.isfinite(x) for x in bounds + matrix) and min(shape) > 0
          and w * h * depth <= 1024**2, "Invalid model geometry")
    check(starts + w*h*4 <= ends and ends + w*h*4 <= spans <= size, "Invalid VXL tables")
    normal_type = vxl[-1]
    check(normal_type in (1, 2, 3, 4), "Unsupported voxel normals")
    points = []
    for i in range(w * h):
        first, = fields("i", body, starts + 4*i)
        last, = fields("i", body, ends + 4*i)
        if first == last == -1:
            continue
        check(0 <= first <= last < size - spans, "Invalid voxel range")
        encoded = body[spans + first:spans + last + 1]
        for z, color, normal in column(encoded, depth):
            check(normal < (0,16,36,64,245)[normal_type] or normal >= 253, "Invalid voxel normal")
            points.append([i % w, i // w, z, color, normal])
    return [[dict(zip("xyz", bounds[:3])), dict(zip("xyz", bounds[3:])), shape, matrix, points, normal_type]]


def decode(folder):
    images, models = {}, {}
    for name in json.loads((folder / "manifest.json").read_text()):
        try:
            path = folder / name
            if name.endswith(".vxl"):
                models[name] = model(path.read_bytes(), path.with_suffix(".hva").read_bytes())
            elif name.endswith((".shp", ".urb")):
                data = path.read_bytes()
                frames = (sprite_frames(data, name) if name.endswith(".shp") or name.startswith(("tree","tib"))
                          else tile_frames(data))
                for i, image in frames:
                    images[f"{name}_{i}"] = image
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from error
    for name, content in (("images", images), ("models", models)):
        (folder / (name + ".json")).write_text(json.dumps(content, separators=(",", ":")))


if __name__ == "__main__":
    decode(Path("build/assets"))
