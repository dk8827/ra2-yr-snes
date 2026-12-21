"""Synthetic fixtures for the two independent Westwood map streams."""
from base64 import b64encode
from struct import pack
from unittest import TestCase

from yr.tools.scenario import expand, unpack


class ScenarioTests(TestCase):
    def test_lzo_literals_and_overlap(self):
        # First three bytes are literals. A two-byte match copies from
        # one byte behind the write position, including the previous copy.
        self.assertEqual(expand(b"\x14abc\0\0\x11\0\0", 5, True), b"abccc")
        self.assertEqual(expand(b"\x15road\x11\0\0", 4, True), b"road")

    def test_overlay_runs_absolute_and_relative(self):
        self.assertEqual(expand(b"\x82ab\x00\x02\x80", 5, False), b"ababa")
        self.assertEqual(expand(b"\x82ab\xc1\0\0\x80", 6, False), b"ababab")
        self.assertEqual(expand(b"\xfe\x04\x00x\x80", 4, False), b"xxxx")

    def test_chunks_are_independent(self):
        parts = [pack("<HH", 3, 1)+bytes((129, v, 128)) for v in (27, 102, 255)]
        text = b64encode(b"".join(parts)).decode()
        self.assertEqual(unpack({"2":text[7:], "1":text[:7]}), bytes((27, 102, 255)))

    def test_bad_streams(self):
        for chunk, iso in ((b"\x00\x01\x80", False), (b"\x81", False),
                           (b"\xfe\xff\xffx\x80", False), (b"\x14abc\x40", True),
                           (b"\x15road\x11\0\0", True)):
            with self.subTest(chunk=chunk), self.assertRaises(ValueError):
                expand(chunk, 3, iso)
        for raw in (b"\x01", pack("<HH", 1, 8193)+b"x", pack("<HH", 8, 1)+b"x"):
            with self.assertRaises(ValueError):
                unpack({"1": b64encode(raw).decode()})
