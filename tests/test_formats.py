"""Small synthetic inputs. No retail game, downloads or third-party modules required."""
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from yr.tools import archives, formats


class Archives(TestCase):
    def test_priority_and_change_detection(self):
        tree = {b"top": {"LOCAL.MIX": b"nested"}, b"nested": {"rulesmd.ini": b"new"},
                b"later": {"rulesmd.ini": b"old", "../unexpected": b"skip"}}
        with TemporaryDirectory() as tmp, mock.patch.object(archives, "members", tree.__getitem__):
            sources = {}
            for name in ("top", "later"):
                path = Path(tmp) / name
                path.write_bytes(name.encode())
                sources[name] = dict(file=path, sha256=sha256(name.encode()).hexdigest())
            self.assertEqual(archives.collect(sources), {"rulesmd.ini": ("top/local.mix", b"new")})
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Installation changed"):
                archives.collect(sources)

    def test_tileset_paths(self):
        ini = b"[TileSet01]\r\nFileName = Stub\r\nTilesInSet=2\r\n"
        self.assertEqual(archives.tilesets(ini), ["stub01.urb", "stub02.urb"])
        for bad in (b"../name", b"..", b"/tmp/name", b"sub/name", b"foo\\bar"):
            with self.assertRaises(ValueError):
                archives.tilesets(ini.replace(b"Stub", bad))

    def test_sample_boundaries(self):
        header = pack("<4sII", b"GABA", 2, 1)
        item = pack("<16s5I", b"test", 1, 2, 22050, 12, 512)
        with mock.patch.object(archives, "CUES", {"test"}):
            self.assertEqual(list(archives.samples(header + item, b"abcd"))[0][1], b"bc")
            with self.assertRaises(ValueError):
                list(archives.samples(header + item, b"ab"))
            with self.assertRaises(ValueError):
                list(archives.samples(header + item[:-1], b"abcd"))


class Graphics(TestCase):
    def test_font_keeps_outer_strokes_and_baseline(self):
        header = pack("<4s6I", b"fonT", 20, 1, 5, 0, 1, 6)
        table = bytearray(2 * 65536)
        table[2 * ord("C")] = 1
        font = header + table + bytes([3, 0, 0x60, 0x80, 0x80, 0x60])
        rows = formats.font_rows(font, "C")
        curve, stem = bytes([0, 255, 255]), bytes([255, 0, 0])
        self.assertEqual(rows, [bytes(3), curve, stem, stem, curve])
        self.assertEqual(formats.fit_strokes(rows[1:], 3), [curve, stem, curve])
        with self.assertRaises(ValueError):
            formats.font_rows(font, "X")
        with self.assertRaises(ValueError):
            formats.font_rows(font[:-1], "C")

    def test_shp_padding_and_malformed_rows(self):
        # A final transparent pixel can lie just outside the rectangle.
        row = bytes([5, 0, 9, 0, 3])
        self.assertEqual(formats.transparent_rows(row, 0, 3, 1), bytes([9, 0, 0]))
        for bad in (row[:-1], bytes([3, 0, 0]), bytes([4, 0, 0, 5]), bytes([1, 0])):
            with self.assertRaises(ValueError):
                formats.transparent_rows(bad, 0, 3, 1)

    def test_sprites_before_null_frame(self):
        # A missing successor must not erase valid compressed or raw pixels.
        for mode, raw in [(3, bytes([3, 0, 7])), (1, b"\7")]:
            header = pack("<4H", 0, 1, 1, 2)
            frame = pack("<4HI8xI", 0, 0, 1, 1, mode, 56)
            data = header + frame + bytes(24) + raw
            result = list(formats.sprite_frames(data, "ggstub.shp"))
            self.assertEqual(len(result), 1)
            self.assertEqual(b64decode(result[0][1][-1]), b"\7")

    def test_shp_encoding_ignores_reserved_bytes(self):
        data=pack("<4H4HB11sI",0,1,1,1,0,0,1,1,1,b"\xcc"*11,32)+b"\x08"
        frame,=formats.sprite_frames(data,"stub.shp")
        self.assertEqual(b64decode(frame[1][-1]),b"\x08")

    def test_diamond_and_missing_slot(self):
        data = pack("<6I", 2, 1, 60, 30, 24, 0) + bytes(52) + b"\1" * 900
        frames = [b64decode(frame[-1]) for _, frame in formats.tile_frames(data)]
        self.assertEqual(len(frames), 2)
        self.assertEqual(sum(frames[0]), 900)
        self.assertEqual(frames[0][28:32], b"\1" * 4)
        self.assertEqual(frames[0][840:900], b"\1" * 60)
        self.assertEqual(frames[1], bytes(1800))
        with self.assertRaises(ValueError):
            list(formats.tile_frames(data[:-1]))

    def test_one_limb_and_invalid_spans(self):
        column = bytes([1, 1, 5, 27, 1])
        body = pack("<2I", 0, 4) + column
        vxl = (pack("<16s4I", b"Voxel Animation", 1, 1, 1, len(body)) + bytes(798) + body
               + pack("<3I52x6f4B", 0, 4, 8, 0, 0, 0, 1, 1, 2, 1, 1, 2, 2))
        hva = pack("<16x2I16x12f", 1, 1, 1, 0, 0, 2, 0, 1, 0, 0, 0, 0, 1, 0)
        model = formats.model(vxl, hva)[0]
        self.assertEqual(model[4], [[0, 0, 1, 5, 27]])
        self.assertEqual(model[5], 2)
        with self.assertRaisesRegex(ValueError, "Invalid voxel normal"):
            formats.model(vxl[:-1]+b"\1", hva)
        self.assertEqual(model[3][3], 2.0)
        for bad in (column[:-1], column[:-1] + b"\2", b"\3\0\0"):
            with self.assertRaises(ValueError):
                list(formats.column(bad, 2))
        with self.assertRaises(ValueError):
            formats.model(vxl, hva[:-1])
