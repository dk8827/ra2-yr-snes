"""Fast CLI checks using temporary non-game inputs and no downloads."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
import subprocess
import sys

import build
from builder.profile import team_script
from builder import banking, cartridge, install, setup


class BuilderTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.game = self.path / "Game & Data"
        self.game.mkdir()

    def test_only_publish_profile_outputs(self):
        for tested in (False, True):
            with self.subTest(tested=tested), TemporaryDirectory() as folder:
                stage = Path(folder)
                work = stage / "build"
                (work / "assets").mkdir(parents=True)
                (work / "assets" / "extract.bin").touch()
                expected = {"game.sym", "game.map", "cartridge.json"}
                for name in expected | {"ground.chr", "core.o", "compile-rules"}:
                    (work / name).touch()
                if tested:
                    (work / "media").mkdir()
                    (work / "factory-reference").touch()
                    (work / "factory-soviet").touch()
                    expected.update({"media", "factory-reference","factory-soviet"})
                results = build.collect_results(stage, tested)
                self.assertEqual({p.name for p in results.iterdir()}, expected)

    def test_missing_report_preserves_destination(self):
        target = self.path / "working.sfc"
        target.write_bytes(b"prior build")
        result = subprocess.run([sys.executable, str(setup.ROOT / "build.py"),
                                 "--game", self.game, "--offline"],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        for name in install.KNOWN:
            self.assertIn(name, result.stderr)
        self.assertEqual(target.read_bytes(), b"prior build")
        self.assertEqual(list(self.game.iterdir()), [])

    def test_mixed_case_and_overlay_order(self):
        with mock.patch("builtins.print"):
            for name in reversed(install.KNOWN):
                (self.game / name.upper()).write_bytes(bytes([0, 0, 3, 0]) + bytes(40))
            with self.assertRaisesRegex(ValueError,"thememd.mix"):
                install.inspect_game(self.game)
            theme=self.game/"ThemeMD.mix"
            theme.write_bytes(bytes(18))
            with self.assertRaisesRegex(ValueError,"header in thememd.mix"):
                install.inspect_game(self.game)
            theme.write_bytes(bytes([1])+bytes(17))
            found = install.inspect_game(self.game)
            self.assertEqual(list(found), list(install.KNOWN | install.MUSIC))
            self.assertTrue(found["ra2.mix"]["file"].endswith("RA2.MIX"))
            (self.game / "LANGMD.MIX").write_bytes(bytes(40))
            with self.assertRaisesRegex(ValueError, "header in langmd.mix"):
                install.inspect_game(self.game)

    def test_only_one_build_target(self):
        self.assertEqual(build.PROFILE,"yr-snes")
        for flag in ("--side","--scenario","--rom-mib","--compact-music","--track","--out"):
            result=subprocess.run([sys.executable,str(setup.ROOT/"build.py"),flag,"removed"],
                                  capture_output=True,text=True)
            self.assertEqual(result.returncode,2)
            self.assertIn("unrecognized arguments",result.stderr)

    def test_shared_code_rejects_faction_drift(self):
        red=self.path/"soviet"
        red.mkdir()
        literal='.segment "RODATA"\n_x:\n .byte $01\n .word $0002\n.segment "RENDER"\n nop\n'
        (self.path/"core.s").write_text(literal)
        (red/"core.s").write_text(literal.replace("$01","$02"))
        self.assertIn("alliedRules:",banking.shared_core(self.path,red))
        self.assertEqual((red/"rules.bin").read_bytes(),bytes([2,2,0]))
        for variant in (literal.replace("nop","rts"),literal.replace(".byte",".word"),
                        literal.replace("$01","_callback")):
            (red/"core.s").write_text(variant)
            with self.assertRaises(ValueError):banking.shared_core(self.path,red)

    def test_output_safety(self):
        for path in (self.game / "test.sfc", self.path / "ra2.mix"):
            with self.assertRaises(ValueError):
                build.output_path(path, self.game)
        link = self.path / "indirect.sfc"
        link.symlink_to(self.game / "ra2.mix")
        with self.assertRaises(ValueError):
            build.output_path(link, self.game)

    def test_offline_missing_dependencies(self):
        with mock.patch.object(setup, "has_pillow", return_value=False), \
             mock.patch.object(setup, "has_reader", return_value=False), \
             mock.patch("shutil.which", return_value="/usr/bin/test"), \
             mock.patch("subprocess.run") as runner:
            with self.assertRaisesRegex(ValueError, "Offline setup incomplete"):
                setup.prepare(False, True)
            runner.assert_not_called()

    def test_atomic_save_and_invalid_rom(self):
        dest = self.path / "cartridge.sfc"
        dest.write_bytes(b"old")
        with mock.patch("os.replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                cartridge.save_atomic(dest, b"new")
        self.assertEqual(dest.read_bytes(), b"old")
        self.assertEqual(set(self.path.iterdir()), {self.game, dest})
        with self.assertRaisesRegex(ValueError, "size or header"):
            cartridge.verify(b"short", self.path)
        invalid = bytearray(4<<20)
        invalid[0x7fd5:0x7fd8] = bytes([48,2,12])
        invalid[0x7fd8]=6
        with self.assertRaisesRegex(ValueError, "checksum"):
            cartridge.verify(invalid, self.path)

    def test_capacity_and_high_bank_mapping(self):
        template=setup.ROOT/"platform/snes/lorom.cfg"
        banking.layout(self.path,template,4)
        cfg=(self.path/"lorom.cfg").read_text()
        for region,bank in (("GRAPHICS",254),("VOICES",255),("REDTALK0",216),("REDART",223)):
            self.assertIn(f"{region}: start=${bank:02x}8000",cfg)
        self.assertNotIn("# BANK",cfg)
        for mib in (1,2,3,8):
            with self.assertRaisesRegex(ValueError,"capacity"):
                banking.layout(self.path,template,mib)
        image=bytearray(1<<20)
        image[0x7fd5:0x7fd8]=bytes((32,0,8))
        with self.assertRaisesRegex(ValueError,"size or header"):
            cartridge.verify(image,self.path)

    def test_routes_include_tail_calls_and_preserve_local_calls(self):
        code='''.segment "COMBAT"
.proc _fire: near
    jsr _fire
    jsr _move
L002:   jmp _move
    jcc _move
.endproc
.segment "MOTION"
.proc _move: near
    jsr pusha
    rts
.endproc'''
        routed,edges=banking.route(code)
        self.assertEqual(edges,[("COMBAT","MOTION","_move")])
        self.assertIn("jsr _fire",routed)
        self.assertIn("jsr pusha",routed)
        self.assertIn("jsr viaCOMBAT_move",routed)
        self.assertIn("L002:   jmp viaCOMBAT_move",routed)
        self.assertIn("jcc viaCOMBAT_move",routed)
        self.assertEqual(routed.count("enter_move:"),1)
        for unsafe in ("lda #<_move",".word _move","jsr callptr4"):
            with self.assertRaisesRegex(ValueError,"bank-safe"):
                banking.route(code.replace("jsr _move",unsafe))
        with self.assertRaisesRegex(ValueError,"Unassigned"):
            banking.route(code.replace('"COMBAT"','"CODE"'))

    def test_linked_runtime_is_mirrored_without_clobbering_code(self):
        image=bytearray([255])*(1<<20)
        off=(banking.FIRST-1)*banking.BANK+banking.RUNTIME
        image[off:off+4]=b"test"
        result=banking.mirror(image)
        for n in range(len(banking.MODULES)):
            start=off+n*banking.BANK
            self.assertEqual(result[start:start+4],b"test")
        self.assertEqual(len(result),len(image))
        image[off+banking.BANK]=0
        with self.assertRaisesRegex(ValueError,"overlaps"):
            banking.mirror(image)
        with self.assertRaisesRegex(ValueError,"Truncated"):
            banking.mirror(image[:1024])


class ScriptValidation(TestCase):
    def test_menu_uses_expansion_intro(self):
        from yr.tools.score import menu_track
        self.assertEqual(menu_track(b"[INTRO]\r\nName=THEME:Intro\r\nSound=Drok\r\nRepeat=yes\r\n"),"drok.wav")
        for ini in (b"[INTRO]\nSound=Grinder\n[OTHER]\nSound=Drok",b"[OTHER]\nSound=Drok"):
            with self.assertRaisesRegex(ValueError,"main menu theme"):
                menu_track(ini)

    def test_score_boundaries(self):
        from yr.tools.score import encode, RING, PAGE
        # Feed more than a bank. Capping must retain complete packets
        # with independent BRR rings and exactly one END/LOOP per ring.
        music=encode([20000,-20000]*30000,1)
        self.assertEqual(len(music),PAGE//RING*RING)
        for offset in range(0,len(music),9):
            self.assertLessEqual(music[offset]>>4,12)
            self.assertEqual(music[offset]&3,3 if (offset+9)%RING==0 else 0)
        padded=encode([10000]*7001,1)
        self.assertEqual(len(padded),2*RING)
        self.assertEqual(padded[-9:],bytes([3])+bytes(8))

    def test_music_prediction_restarts_per_ring(self):
        from yr.tools.score import encode, RING
        music=encode([v*30 for v in range(500)]*32,1)
        self.assertTrue(any(h&4 for h in music[::9]))
        self.assertTrue(all(h&12==0 for h in music[::RING]))

    def test_compact_score_spans_banks_and_resets_at_title(self):
        from yr.tools.score import RING
        page=banking.music_page(11025)
        self.assertEqual(page,227*144)
        self.assertNotEqual(page%RING,0)
        ring=bytes(RING-9)+bytes([3])+bytes(8)
        def song(rings):
            data=ring*rings
            return data+bytes(-len(data)%page)
        data=bytearray(song(385)+song(109))
        info=dict(rate=11025,rings=385,
                  title=dict(track="drok.wav",bank=128+banking.MUSIC_FIRST+41,rings=109))
        self.assertEqual(cartridge.verify_music(data,info),(53,page))
        data[41*page+RING-9]=0
        with self.assertRaisesRegex(ValueError,"DSP loop"):
            cartridge.verify_music(data,info)

    def test_compact_title_has_no_silent_ring_padding(self):
        from yr.tools import score
        with mock.patch.object(score,"decode",return_value=[10000]*700000):
            pcm=score.menu_loop(None)
        self.assertEqual(len(pcm),109*6144)
        self.assertEqual((pcm[0],pcm[-129],pcm[-1]),(10000,10000,0))
        with self.assertRaisesRegex(ValueError,"complete DSP rings"):
            score.encode(pcm,1,loop=True)
        with self.assertRaisesRegex(ValueError,"complete DSP rings"):
            score.encode(pcm[:-1],15,loop=True)
        data=score.encode(pcm[:2*6144],1,loop=True)
        self.assertEqual(len(data),2*score.RING)
        self.assertTrue(any(data[-8:]))

    def test_invalid_score(self):
        from yr.tools.score import encode
        for pcm in ([],[100]*250,[0]*9000):
            with self.assertRaises(ValueError):encode(pcm,1)

    def test_team_subset(self):
        ai={"TeamTypes":{"0":"team"},
            "team":{"Name":"Soviet Small Armor Team","Reinforce":"no","GuardSlower":"no",
                    "Script":"script","TaskForce":"force"},
            "force":{"0":"2,HTNK"},"script":{"0":"54,0","1":"0,1"}}
        self.assertEqual(team_script(ai,1),(2,[54,1]))
        for value in ("11,HTNK","0,HTNK","2,MTNK"):
            ai["force"]["0"]=value
            with self.assertRaises(ValueError):team_script(ai,1)
        ai["force"]["0"]="2,HTNK"
        for value in ("-1,0","55,0","0,7","54,1"):
            ai["script"]["0"]=value
            with self.assertRaises(ValueError):team_script(ai,1)
