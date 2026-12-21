"""Compare Snes9x game state by completed simulation tick, independent of CPU time."""
import argparse
from array import array
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"yr/tools"))
from match import Player, media

# Only logical state. NMI counters, cursor samples, sprites and DMA scratch
# are allowed to vary with the cycle count of the linked implementation.
DEPOSITS = 36
FIELDS = {
    "difficulty":1,"funds":1,"escort":1,"eventFlags":1,"expansion":1,
    "siteType":1,"siteRadius":1,"siteStep":1,"siteX":1,"siteY":1,
    "tick":2,"cash":4,"spent":4,"income":4,"hp":118,"balance":12,
    **dict.fromkeys(("kind ux uy heading turret holdAim construction muzzle dock cargo deposit blocked mission queued destX destY "
                     "target delay response obstruction scanTime dug reload launchX launchY landX landY warhead duration payback member "
                     "shot flight selected hit repairing rallyX rallyY bonusMiner oreHome saleType airborne rank burstLeft disguised rack aid aboard passType loadCount gunner beamX beamY beam launchHouse").split(),59),
    "travel":118,"field":1024,"ore":DEPOSITS,"product":6,"stage":6,"rate":6,
    "remain":6,"paused":6,"shortfall":6,"extra":6,"placing":1,"outcome":1,
    "focus":1,"formed":2,"teamGoal":2,"scriptPC":2,"teamAge":2,"teamSucceeded":2,"stridePhase":59,"fxNext":1,
    "fxX":6,"fxY":6,"fxType":6,"fxLife":6,"sightMask":128,"oreClaim":DEPOSITS,
    "scroll":2,"scrollY":2,"notice":1,"flash":1,"freeMiner":2,"seed":4,"loadWatts":4,"supply":4,"primary":40,"copies":40,"experience":118,"tech":4,"repairClock":1,
    "pending":174,"alarm":2,"teamWait":2,"expertWait":2,"repairWait":1,"aiState":1,
}


# Idle retains the M10 digest. The attack uses the four-tab sidebar,
# switches tabs before training each unit class and selects via mouse chord.
BASELINE = {
    "allied-skirmish": (
        "5a6c4f02698bc9c437451eb212d187184f16183e0329e9174a240e419b497c99",
        "08eafff062f569a388d86fc98e483bce36219a28e40add5850ffaee8bc3242e2"),
    "soviet-skirmish": (
        "25f1e7ad997c8acfec497cd5e72e001c6a817250820e4eb9cb0fe8ca541452fd",
        "e45d3c433d2f4423fe81c3e854c2575ab71ae971942fdb483bcd54a1ab513fbc"),
}


def check_scanlines(e):
    """Count even transparent sprite columns and both interpolation phases."""
    buf=ctypes.string_at(e.ram+e.symbols["_oam"],544)
    base=buf[1:512:4]
    poses=[base]
    count=e.byte("tweenCount")
    if count:
        for phase in ("middleY","tweenY"):
            pose=bytearray(base)
            for k in range(count):
                pose[e.byte("tweenAddr",k)//2]=e.byte(phase,k)
            poses.append(pose)
    peak=0
    for pose in poses:
        # Count full width even for clipped sprites. Reserve two columns
        # on every line for the mouse, patched after the main OAM DMA.
        changes=[0]*257
        for i,y in enumerate(pose):
            if not i or y==224:continue
            cost=4 if buf[512+i//4]&(2<<(2*(i%4))) else 2
            end=y+cost*8
            changes[y]+=cost
            changes[min(end,256)]-=cost
            if end>256:
                changes[0]+=cost
                changes[end-256]-=cost
        total=2
        for change in changes[:224]:
            total+=change
            if total>peak:peak=total
    assert peak<=34,(e.read("_tick"),peak)
    return peak


class VideoChecks:
    """Inspect the published VRAM and OAM without editing emulated state."""
    def __init__(self, e):
        self.camera = None
        self.windows = self.skipped = self.worst = 0
        self.streak = {}
        self.rom = e.rom_path.read_bytes() if "landOrigin" in e.symbols else None
        if self.rom:
            assert len(self.rom) == 4*1024*1024
            self.video = e.lib.retro_get_memory_data(3)
            assert self.video and e.lib.retro_get_memory_size(3) == 65536

    def block(self, x, y):
        from struct import unpack_from
        offset = 0x75*32768 + 2*(64*y+x)
        dest, address, bank = (unpack_from("<H", self.rom, offset+i)[0]
                               for i in (0,4096,8192))
        pos = (x//32)*1024 + 32*y + x%32
        entry = unpack_from("<H", self.rom, 0xe000+pos*2)[0]
        base = (entry & 1023)*32
        if dest:
            assert dest*2 == base
            src = (bank & 127)*32768 + address - 32768
            reference = self.rom[src:src+128]
        else:
            src = 32768+base
            reference = self.rom[src:src+64] + self.rom[src+512:src+576]
        return base, reference, entry

    def boundaries(self):
        """Decode every linked 4bpp pixel against the original movement limits."""
        for y in range(32):
            for x in range(64):
                _, bits, entry = self.block(x,y)
                clipped = False
                for dy in range(16):
                    py = y*16+dy
                    for half in range(2):
                        i = (dy//8*2+half)*32+2*(dy%8)
                        opaque = bits[i] | bits[i+1] | bits[i+16] | bits[i+17]
                        for bit in range(8):
                            px = x*16+half*8+bit
                            u = (2*py+px-480)//32
                            v = (2*py-px+512)//32
                            valid = 1<=u<=30 and 1<=v<=30 and 8<=u+v<=55 and abs(u-v)<29
                            assert bool(opaque & (128>>bit)) == valid, (px,py,u,v)
                            clipped |= not valid
                assert bool(entry & 0x8000) == clipped, (x,y)
        print("Verified terrain opacity and fog flags across all 524288 world pixels")

    def ground(self, e):
        if not self.rom:
            return
        x0 = min(e.read("_scroll") // 16, 52)
        y0 = min(e.read("_scrollY") // 16, 17)
        assert e.read("landCount") == 0 and e.read("landOrigin") == 128*y0 + 2*x0
        if self.camera == (x0, y0):
            return
        self.camera = x0, y0
        self.windows += 1
        vram = ctypes.string_at(self.video, 24576)
        for y in range(y0, y0+15):
            for x in range(x0, x0+12):
                base, reference, _ = self.block(x,y)
                assert vram[base:base+64]+vram[base+512:base+576] == reference, (x,y,e.read("_tick"))

    def sidebar(self, e):
        # The narrow transfer must leave the same tiles as a full upload.
        # Rows 24–25 can be overwritten by the live hover text.
        expected = ctypes.string_at(e.ram + e.symbols["_hud"], 24 * 64)
        displayed = ctypes.string_at(self.video + 2 * 0x3800, len(expected))
        for row in range(24):
            start = 2 * (32 * row + 22)
            assert displayed[start:start+20] == expected[start:start+20], (
                "Stale sidebar row", e.read("_tick"), row, e.read("_dirtyRow"))

    def sprites(self, e, tick):
        b=e.byte
        hidden=set()
        seen=set()
        for i in (*range(12,b("big")), *range(52,b("small"))):
            missing = b("oam",4*i+1)==224
            nxt = b("nextPart",i)
            if nxt:
                assert missing == (b("oam",4*nxt+1)==224), ("Torn sprite group",tick,i,nxt)
            unit = b("mobileID",i)
            if unit and (b("tier",i)&7) < 2:
                if nxt:
                    # Compact tank poses must meet at the same row, with
                    # adjacent texture halves reversed for mirrored hulls.
                    a,c=4*i,4*nxt
                    flags=b("oam",a+3)
                    assert b("oam",c+3)==flags and b("oam",a+1)==b("oam",c+1)
                    assert b("oam",c)==b("oam",a)+16
                    assert b("oam",c+2)-b("oam",a+2)==(-2 if flags&64 else 2)
                seen.add(unit)
                if missing:
                    hidden.add(unit)
        self.streak={u:self.streak.get(u,0)+1 for u in hidden}
        self.skipped+=len(hidden)
        self.worst=max(self.worst,max(self.streak.values(),default=0))

    def sweep(self, e):
        """Cover horizontal, vertical and diagonal scrolling plus distant jumps."""
        if not self.rom:
            return
        self.boundaries()
        def sample():
            assert not e.read("lateNmi") & 255, "Late display transfer while panning"
            if e.read("pace") & 255 == 5:
                self.ground(e)
                return True
        e.tap(80,116)
        e.tap(192,87)
        e.place(0,4,21)
        e.place(2,8,19)
        e.place(3,4,23,10)
        e.run(60)
        assert e.byte("radarLive")
        for y in (0,72,157,260,288):
            for x in range(0,849,64):
                e.click(184+round((x+88)/16),16+round((y+112)*40/512))
                e.wait(sample,90,"radar pan",1)
        for target in [(0,110),(175,0),(255,123),(40,223),(0,0),(0,223)]:
            e.move(*target)
            for _ in range(750):
                e.run()
                sample()
        assert self.windows>=150, self.windows
        print("Camera sweep verified", self.windows, "VRAM windows")

    def report(self):
        print(f"VRAM windows {self.windows}, on-field mobile omissions {self.skipped}, longest run {self.worst}")
        assert self.worst <= 2, ("Sustained combat sprite loss",self.worst)


def trace(active, check_streams=False):
    e=Player()
    video=VideoChecks(e) if check_streams else None
    rows=[]
    effects=set()
    used=set()
    largest=0
    peak_columns=0
    def hardware(name):
        return ctypes.c_uint8.from_address(e.ram+e.symbols[name]).value
    regions=[(e.ram+e.symbols["_"+k],size) for k,size in FIELDS.items()]
    pace=ctypes.c_uint8.from_address(e.ram+e.symbols["pace"])
    def step():
        nonlocal largest,peak_columns
        for _ in range(80):
            e.run()
            # NMI has just accepted a complete update and reset the pacing counter.
            if pace.value==5:
                if e.byte("formed"):used.add("team")
                if e.byte("formed") and e.byte("formed",1):
                    if {1,2}<={e.byte("member",i) for i in range(35,49)}:used.add("paired")
                if e.byte("tweenCount"):used.add("motion")
                if any(e.byte("flight",i) for i in range(1,59)):used.add("shell")
                largest=max(largest,sum(bool(e.byte("kind",i)) for i in range(6,20)))
                if check_streams:
                    if sum(e.byte("fxLife",i)>0 for i in range(6))>=2:used.add("overlap")
                    if any(e.byte("fxLife",i) and 0<e.byte("fxType",i)<10 for i in range(6)):used.add("death")
                    for i in range(1,59):
                        t=e.byte("kind",i)
                        if t==7 and e.byte("turret",i)!=e.byte("heading",i):used.add("aim")
                        if t==6 and e.byte("muzzle",i):used.add("rifle")
                    for i in range(6):
                        life=e.byte("fxLife",i)
                        if life and not e.byte("fxType",i):effects.add(life)
                    peak_columns=max(peak_columns,check_scanlines(e))
                    video.ground(e)
                    video.sidebar(e)
                    if active:video.sprites(e,e.read("_tick"))
                    assert not hardware("lateNmi"),e.read("_tick")
                    assert e.read("_dmaEnd")<=840 and e.read("dmaBytes")<=16384
                tick=e.read("_tick")
                if rows and tick!=rows[-1][0]+1:
                    raise AssertionError(f"Missed tick after {rows[-1][0]}, now {tick}")
                state=b"".join(ctypes.string_at(p,n) for p,n in regions)
                state+=bytes(bool(v) for v in ctypes.string_at(e.ram+e.symbols["_explored"],128))
                rows.append((tick,sha256(state).hexdigest()))
                return
        raise AssertionError("No simulation update")
    def until(tick):
        while rows[-1][0]<tick and not e.byte("outcome"):
            step()
    def click(x,y,button=2):
        if e.byte("outcome"):return
        # Two relative moves fit the signed 7-bit mouse packets. Submit both
        # edges before the next Normal update. Pointer activity delays early work.
        for _ in range(2):
            e.run(1,{0:max(-127,min(127,x-e.read("cursorX"))),
                     1:max(-127,min(127,y-e.read("cursorY")))})
        assert (e.read("cursorX"),e.read("cursorY"))==(x,y)
        e.run(1,{button:1})
        e.run()
        step()
    def pan(x,y):
        # The opening attack has no radar. Send a right drag through
        # the controller and sample every resulting simulation step.
        for _ in range(3):
            dx=round((max(0,min(848,x-88))-e.read("_scroll"))/4)
            dy=round((max(0,min(288,y-112))-e.read("_scrollY"))/4)
            if max(abs(dx),abs(dy))<=4:return
            start=16 if dx>0 else 159
            for _ in range(2):
                e.run(1,{0:max(-127,min(127,start-e.read("cursorX"))),1:112-e.read("cursorY")})
            e.run(1,{3:1})
            e.run(1,{0:max(-127,min(127,dx)),1:dy})
            step()
        raise AssertionError(("camera",x,y))
    try:
        step()
        if active:
            if check_streams:e.save("deployment")
            click(80,116)
            assert e.byte("kind",1)==1
            for t,x,y in ((2,4,21),(4,8,19),(3,4,26),(5,14,22)):
                click(200+32*((t-2)%2),108+24*((t-2)//2))
                limit=e.read("_tick")+400
                while e.byte("stage")!=54 and e.read("_tick")<limit:
                    step()
                assert e.byte("stage")==54 and not e.byte("placing")
                click(200+32*((t-2)%2),108+24*((t-2)//2))
                assert e.byte("placing")==t
                wx,wy=(31+x-y)*16,(x+y)*8
                if not 14<=wx-e.read("_scroll")<=162:
                    pan(wx,wy)
                click(wx-e.read("_scroll"),wy-e.read("_scrollY"))
                assert e.byte("kind",t)==t,(t,e.read("_tick"),e.byte("cx"),e.byte("cy"),e.byte("ghostOK"))
            if check_streams:e.save("base")
            click(240,88)
            assert e.byte("tab")==4 and e.byte("drawMenu")==7
            for _ in range(12): click(200,108)
            click(224,88)
            assert e.byte("tab")==3 and e.byte("drawMenu")==6
            for _ in range(10): click(200,108)
            # Move before the AI can finish reinforcing the forest choke.
            until(900)
            for turn in range(96):
                if e.byte("outcome"):break
                e.run(1,{2:1,3:1})  # Both mouse buttons, equivalent to pad X.
                e.run()
                step()
                if turn==0:
                    fighters={i for i in range(6,20) if e.byte("kind",i) in (6,7)}
                    assert fighters and {i for i in range(6,20) if e.byte("selected",i)}==fighters
                # Prioritize visible armor, then push toward the opposing yard.
                candidates=[]
                for i in range(30,59):
                    if not e.byte("kind",i):continue
                    x,y=e.byte("ux",i),e.byte("uy",i)
                    bit=(((31+x-y)&2)>>1)+(((x+y)&4)>>1)
                    if e.byte("sightMask",((x+y)>>3)*16+((31+x-y)>>2)) & (1<<bit):
                        candidates.append((e.byte("kind",i)!=7,x-y,i))
                if candidates:
                    j=min(candidates)[2]
                    x,y=e.byte("ux",j),e.byte("uy",j)
                    wx,wy=(31+x-y)*16,(x+y)*8
                    pan(wx,wy)
                    click(wx-e.read("_scroll"),wy-e.read("_scrollY")-(9 if j<=34 else 4))
                else:
                    pan(672,232)
                    click(672-e.read("_scroll"),232-e.read("_scrollY"))
                until(e.read("_tick")+27)
                if check_streams and turn in (1,6,11):e.save(f"attack-{turn}")
        else:
            until(3200)
        assert e.byte("outcome")== (1 if active else 2),rows[-1][0]
        if check_streams:
            assert effects=={1,2,3}
            assert {"shell","motion"} <= used
            if active:
                assert largest>10,largest
                assert {"aim","overlap","rifle","death"}<=used,used
            else:
                assert "team" in used
                if os.getenv("YR_SIDE")=="soviet":
                    assert "paired" in used
            e.run(110)
            assert hardware("streamedCue")== (6 if active else 7)
            samples=array("h",e.audio)
            assert max(map(abs,samples[len(samples)//3:]))>500
            assert max(map(abs,samples[-4000:]))<50,"Result audio did not stop"
            # The two-color result banner must cover the cursor, units
            # and terrain even if the last order targeted screen center.
            banner=e.image().crop((16,96,160,120))
            colors=banner.getcolors(2)
            assert colors and len(colors)==2 and min(n for n,_ in colors)>120
            e.save("victory" if active else "defeat")
            if "titleCard" in e.symbols:
                e.wait(lambda:e.page()==(4 if active else 5),160,"result card",1)
                e.run(3)
                assert len(e.image().getcolors(65536))>32
                e.save("victory-card" if active else "defeat-card")
            video.report()
            print("Peak sprite columns including pointer",peak_columns)
            print("Peak simulation work",hardware("peakFrames"),"vblanks, peak player force",largest)
            e.tap(125,201)
            e.boot()
            assert not e.byte("outcome") and e.byte("kind",6)==9 and e.read("_cash")==10000
            assert not e.byte("formed") and not any(e.byte("flight",i) for i in range(1,59))
        return rows
    finally:
        e.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check",action="store_true",help="Verify gameplay, graphics and audio")
    mode.add_argument("--record",type=Path)
    mode.add_argument("--compare",type=Path)
    args=parser.parse_args()
    profile=os.getenv("YR_SIDE","allied")+"-skirmish"
    if args.check:media.mkdir(parents=True,exist_ok=True)
    if args.check:
        player=Player()
        try:
            VideoChecks(player).sweep(player)
        finally:
            player.close()
    data={}
    for name in ("idle","attack"):
        rows=trace(name=="attack",args.check)
        if args.check:
            digest=sha256(b"".join(bytes.fromhex(row) for _,row in rows)).hexdigest()
            if digest!=BASELINE[profile][name=="attack"]:
                raise SystemExit(f"{name} replay diverged from the {profile} baseline")
        data[name]=dict(rows)
        if args.compare:
            expected=json.loads(args.compare.read_text())[name]
            for tick,value in rows:
                if expected.get(str(tick))!=value:
                    raise SystemExit(f"{name} state mismatch at tick {tick}")
            if len(rows)!=len(expected):raise SystemExit(f"{name} trace length changed")
        print(name,len(rows),"completed states", "recorded" if args.record else "matched",
              "through tick",rows[-1][0])
    if args.record:
        with args.record.open("x") as f:
            json.dump(data,f)
