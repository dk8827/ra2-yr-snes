"""Synthetic coverage for terrain residency and the pinned voxel table reader."""
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory
from unittest import TestCase

from builder.port import normal_tables
from builder.profile import PLAYABLE_ROWS
from yr.tools import terrain


class Terrain(TestCase):
    def test_map_mask_and_diamond_ties(self):
        mask=terrain.outside_mask(PLAYABLE_ROWS)
        self.assertEqual(len(mask),1024*512)
        self.assertEqual(mask.count(0),862*256)
        # Same camera and pointer as the northwest grass regression.
        self.assertEqual(mask[(74+57)*1024+72+33],255)
        self.assertEqual(mask[(74+105)*1024+72+80],255)
        self.assertEqual(mask[(74+106)*1024+72+80],0)
        for y,(left,right) in enumerate(PLAYABLE_ROWS):
            for x in range(left,right+1):
                self.assertEqual(mask[8*(x+y)*1024+16*(31+x-y)],0,(x,y))

    def test_windows_never_alias(self):
        # Even the least compressible board must have an allocation.
        for patterns in (list(range(2048)), [i % 397 for i in range(2048)]):
            slots, pinned = terrain.assign(patterns)
            self.assertLessEqual(max(slots), 188)
            self.assertGreaterEqual(min(slots), 1)
            for y in range(18):
                for x in range(53):
                    resident = {}
                    for j in range(y,y+15):
                        for i in range(j*64+x,j*64+x+12):
                            self.assertEqual(resident.setdefault(slots[i],patterns[i]),patterns[i])
            self.assertTrue(all(slots[i]==pinned[b] for i,b in enumerate(patterns) if b in pinned))

    def test_cross_bank_directory(self):
        patterns = [i % 611 for i in range(2048)]
        encode = lambda i: i.to_bytes(2,'little') * 64
        with TemporaryDirectory() as tmp:
            out=Path(tmp)
            slots,pinned=terrain.stream({i:(b,0) for i,b in enumerate(patterns)},encode,out)
            directory=(out/'terrain.dir').read_bytes()
            blob=(out/'terrain.bin').read_bytes()
            banks=set()
            for i,b in enumerate(patterns):
                dest,src,bank=[unpack_from('<H',directory,4096*k+2*i)[0] for k in range(3)]
                if b in pinned:
                    self.assertEqual(dest,0)
                    continue
                self.assertEqual(dest,16*terrain.character(slots[i]))
                banks.add(bank)
                pos=(bank-0xf6)*32768+src-0x8000 if bank!=0xf5 else 65536+src-0xc000
                self.assertEqual(blob[pos:pos+128],encode(b))
            self.assertEqual(banks,{0xf5,0xf6,0xf7})
            with self.assertRaisesRegex(ValueError,"exceeds"):
                terrain.stream({i:(i,0) for i in range(2048)},encode,out)

    def test_unsupported_data(self):
        with self.assertRaisesRegex(ValueError,"Incomplete"):
            terrain.assign([0])
        with self.assertRaisesRegex(ValueError,"normal table"):
            normal_tables("float VoxelNormals1[][3] = {{0,0,0}};")
