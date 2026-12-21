"""End-to-end Snes9x matches. All commands use controller ports, RAM is read-only."""
import ctypes, os
SOVIET = os.environ.get("YR_SIDE")=="soviet"
PLANT=600 if SOVIET else 800
from array import array
from itertools import product
import subprocess
from emulate import Emulator, media, work


class Player(Emulator):
    def choose_side(self):
        if self.byte("playerSide")!=SOVIET:
            if self.mouse:
                self.click(212 if SOVIET else 42,48)
            else:
                self.run(2,{1:1})  # Y toggles side in setup
                self.run(2)
        assert self.byte("playerSide")==SOVIET

    def byte(self, name, i=0):
        return ctypes.c_uint8.from_address(self.ram + self.symbols["_"+name] + i).value

    def tap(self, x, y, button=2):
        self.click(x,y,button)
        self.run(13)
        # Busy battles can take longer than 13 refreshes. Let the game
        # consume both edges before the next click changes the coordinates.
        def consumed():
            return (self.read("inputHead")&255)==(self.read("inputTail")&255)
        if not consumed() and not self.byte("outcome"):
            self.wait(consumed,45,"mouse input",1)
            self.run(2)

    def select_all(self):
        self.run(2,{2:1,3:1})
        self.run(15)
        self.wait(lambda:(self.read("inputHead")&255)==(self.read("inputTail")&255),
                  45,"select all chord",1)

    def wait(self, condition, limit, why, frames=9):
        for _ in range(limit):
            if condition():
                return
            self.run(frames)
        raise AssertionError(f"{why}, simulation tick {self.read('_tick')}")

    def place(self,index,x,y,kind=None):
        icon=(200+32*(index%2),108+24*(index//2))
        self.tap(*icon)
        self.wait(lambda:self.byte("stage")==54,360,"construction")
        if kind is None:kind=index+2
        assert self.byte("product")==kind and not self.byte("placing")
        self.tap(*icon)
        assert self.byte("placing")==kind
        count=self.byte("copies",kind)
        self.cell(x,y)
        self.wait(lambda:not self.byte("placing"),6,"place structure",1)
        assert self.byte("copies",kind)==count+1
        if kind<=5 and not count:assert self.byte("kind",kind)==kind

    def cell(self,x,y,offset=0):
        px,py=(31+x-y)*16,(x+y)*8
        if not 14<=px-self.read("_scroll")<=162 or not 14<=py-self.read("_scrollY")<=210:
            self.pan(px,py)
        self.tap(px-self.read("_scroll"),py-self.read("_scrollY")-offset)

    def pan(self,x,y):
        if self.byte("radarLive"):
            self.tap(184+round(x/16),16+round(y*40/512),3)
            return
        # Pan the battlefield with right drags before radar is online.
        for _ in range(4):
            dx=round((max(0,min(848,x-88))-self.read("_scroll"))/4)
            dy=round((max(0,min(288,y-112))-self.read("_scrollY"))/4)
            if max(abs(dx),abs(dy))<=4:return
            self.move(16 if dx>0 else 159,112)
            self.run(1,{3:1})
            self.run(1,{3:1,0:max(-127,min(127,dx)),1:dy})
            self.run(30)
        raise AssertionError(("right drag",x,y))

    def advance(self,frames):
        for _ in range(frames//20):
            if self.byte("outcome"):return
            self.run(20)


def faction_switch():
    """Select with controllers, save, then load from the opposing house."""
    e=Player(setup=True)
    try:
        assert e.byte("playerSide")==SOVIET and e.byte("gameSpeed")==0
        for side in (0,1,int(SOVIET)):
            e.click(215 if side else 36,82)
            e.run(2)
            assert e.byte("playerSide")==side
        for speed in (1,2,0,1):
            e.click(36,200)
            e.run(2)
            assert e.byte("gameSpeed")==speed
        e.click(104,108)
        e.click(104,140)
        e.click(104,172)
        e.click(125,206)
        e.wait(lambda:e.read("_tick")>=4,350,"fast game",1)
        assert e.read("_cash")==5000
        e.click(216,9)
        e.wait(lambda:e.page()==3,110,"pause",1)
        e.run(3)
        e.click(128,99)
        e.run(75)
        data=e.saves()
        assert e.read("generation")==1
    finally:
        e.close()
    e=Player(setup=True,sram=data)
    try:
        e.click(36 if SOVIET else 212,42)
        for _ in range(2):e.click(36,201)
        e.click(150,203)
        e.wait(lambda:e.read("_tick")>=3,350,"slow game",1)
        assert e.byte("playerSide")!=SOVIET and e.byte("gameSpeed")==2
        def pace():
            return e.read("pace")&255
        e.wait(lambda:pace()==7,60,"slow pace",1)
        e.click(216,9)
        e.wait(lambda:e.page()==3,110,"pause",1)
        e.run(3)
        e.click(128,123)
        e.wait(lambda:e.page()==2,160,"load other side",1)
        assert tuple(e.byte(k) for k in ("playerSide","gameSpeed","difficulty","funds","escort"))==(SOVIET,1,0,0,0)
        e.run(110)
        e.wait(lambda:pace()==4,60,"fast pace",1)
        assert e.read("_cash")==5000
        # Compare the restored sidebar atlas to the selected ROM bank.
        ptr=e.lib.retro_get_memory_data(3)
        bank=95 if SOVIET else 2
        panel=e.rom_path.read_bytes()[bank*32768:bank*32768+512]
        assert ctypes.string_at(ptr+0x8000,512)==panel
        e.tap(80,116)
        e.run(60)
        assert e.byte("kind",1)==1
        e.tap(200,108)
        e.run(100)
        e.wait(lambda:e.byte("stage")==54,900,"restored power plant",4)
        assert e.read("_cash")==5000-PLANT
        e.save("switch")
    finally:
        e.close()
    print("Side and speed controls, cross-faction restore, sidebar and costs passed")


def setup_matrix():
    """Exercise every side/difficulty/credits/units/speed choice through port 1."""
    for difficulty,credits,units,speed in product(range(3),repeat=4):
        e=Player(setup=True)
        try:
            for _ in range(speed):e.click(35,203)
            for y,k in zip((108,140,172),(difficulty,credits,units)):
                e.click(104+56*k,y)
            assert (e.byte("playerSide"),e.byte("gameSpeed"),e.byte("difficulty"),
                    e.byte("funds"),e.byte("escort"))==(SOVIET,speed,difficulty,credits,units)
            e.click(142,203)
            e.wait(lambda:e.read("_tick")>=3 and e.read("pace")&255==(5,4,7)[speed],400,"start",1)
            assert e.read("_cash")==5000+2500*credits
            assert e.read("_teamWait")+6*e.read("_tick")==(3500,2500,2000)[difficulty]
            assert not e.read("lateNmi")&255
            for base in (0,29):
                assert sum(e.byte("kind",i+base)==7 for i in (7,8))==units
            if not difficulty and not credits and units==2:
                e.tap(80,116)
                e.run(50)
                assert e.byte("kind",1)==1
                e.select_all()
                e.run(19)
                assert e.read("talkBank")&255 in (range(216,222) if SOVIET else range(248,254))
        finally:
            e.close()
    print("All 81 in-game setup combinations and unit speech bank passed")


def setup_controls():
    for options in product("012",repeat=3):
        subprocess.run([work/("factory-soviet" if SOVIET else "factory-reference"),*options],check=True)
    print("All 27 setup combinations completed on the host")
    for mode in (0,1,2):
        e=Player(setup=True)
        try:
            b=e.byte
            assert e.read("_tick")==0 and (b("difficulty"),b("funds"),b("escort"))==(1,2,2)
            if mode==0:
                e.save("setup")
                # The spaces between rows and outside Start are inert.
                e.click(100,121)
                e.click(200,205)
                assert b("difficulty")==1 and not e.read("_tick")
            before=e.image().crop((80,96,248,120)).tobytes()
            for y in (108,140,172):
                e.click(104+56*mode,y)
            e.move(164,207)
            e.run(3)
            if mode!=1:assert before!=e.image().crop((80,96,248,120)).tobytes()
            assert (b("difficulty"),b("funds"),b("escort"))==(mode,mode,mode)
            e.click(120,204)
            e.boot()
            assert e.read("_cash")==5000+2500*mode
            assert e.read("_teamWait")+6*e.read("_tick")==(3500,2500,2000)[mode]
            assert b("kind",6)==9 and b("kind",30)==1
            for side in (0,29):
                assert sum(b("kind",i+side)==7 for i in (7,8))==mode
        finally:
            e.close()
    print("Setup highlights, difficulty, credits, tank counts and start passed")


def expansion():
    # Defend long enough for the computer to fund an expansion. The
    # aggressive victory replay can destroy its producers before this.
    e=Player()
    b=e.byte
    try:
        e.tap(80,116)
        e.tap(192,87)
        e.place(0,4,21)
        e.place(1,4,26)
        e.tap(208,87)
        for x,y in ((10,21),(12,20),(11,21)):e.place(0,x,y,12)
        e.wait(lambda:b("copies",24)==2,650,"second CPU refinery",40)
        e.run(24)
        assert b("copies",22)==2 and b("copies",24)==2
        sites=[(b("ux",i),b("uy",i)) for i in range(30,59) if b("kind",i)==4]
        assert len(set(sites))==2 and e.read("_income",1)>0
        print("Paid CPU expansion passed at",sites)
    finally:
        e.close()


def factory_trace():
    rows=subprocess.check_output([work/("factory-soviet" if SOVIET else "factory-reference"),"trace"],text=True).splitlines()
    expected=[tuple(map(int,row.split())) for row in rows]
    e=Player()
    try:
        e.tap(80,116)
        e.move(200,108)
        checked=0
        last=0
        for frame in range(1500):
            e.run(1,{2:1} if frame<3 else {})
            # The cartridge publishes a completed simulation step at this fence.
            ready=ctypes.c_uint8.from_address(e.ram+e.symbols["ready"]).value
            if not ready or not e.byte("product") or last==e.read("_tick"):
                continue
            last=e.read("_tick")
            state=e.byte("stage"),e.read("_balance"),e.read("_cash")
            assert state==expected[checked], (checked, state, expected[checked])
            checked+=1
            if checked==len(expected):break
        assert checked==len(expected) and not e.byte("placing")
        e.tap(200,108)
        assert e.byte("placing")==2
        print(checked,"consecutive SNES power plant ticks matched C++ stage, balance and cash")
        # Attempting to build on the yard must leave the paid object ready.
        e.tap(80,120)
        assert e.byte("placing")==2 and e.read("_cash")==10000-PLANT
    finally:
        e.close()


def maintenance():
    e=Player()
    b=e.byte
    try:
        e.tap(80,116)
        e.place(0,4,21)
        e.place(2,8,19)
        e.place(1,4,26)
        e.place(3,14,22)
        e.tap(240,88)
        e.tap(200,108) # Active tank, queued miner and second tank.
        e.tap(232,108)
        e.tap(200,108)
        assert b("product",2)==7 and b("extra",2)==2
        e.tap(200,108,3)
        assert b("extra",2)==1 and not b("paused",2)
        e.tap(240,88)
        assert b("tab")==4
        e.save("queue")
        e.tap(240,88)
        assert b("tab")==4
        e.wait(lambda:b("product",2)==8,250,"miner did not start after tank")
        assert not b("extra",2)
        e.wait(lambda:not b("product",2),250,"miner did not exit")
        assert sum(b("kind",i)==8 for i in range(6,20))==2
        print("Mouse mixed queue, targeted cancellation and FIFO production passed")
        # Restart with just a yard. Have the opponent inflict actual damage.
    finally:
        e.close()
    e=Player()
    b=e.byte
    try:
        e.tap(80,116)
        e.wait(lambda:e.read("_hp",1)<1000,550,"yard was never attacked",40)
        assert b("kind",1)==1
        e.tap(198,72)
        assert b("tool")==1
        e.tap(80,114)
        e.wait(lambda:e.read("_spent")>0,25,"yard repair did not start")
        assert e.read("_spent")%3==0 and e.read("_cash")+e.read("_spent")==10000
        e.wait(lambda:e.read("tokens")>>8&63==26,30,"repair EVA",1)
        e.save("repair")
        assert b("tool")==1 and not b("focus")
        if b("repairing",1):
            e.tap(80,114)
            assert not b("repairing",1)
        e.tap(80,114,3)
        assert not b("tool")
        pace=ctypes.c_uint8.from_address(e.ram+e.symbols["pace"])
        for name,threshold,attr in (("smoke",500,0x2d),("fire",250,0x2f)):
            e.wait(lambda:pace.value==5 and e.read("_hp",1)<=threshold,
                   6000,"yard damage",1)
            assert b("kind",1) and any(b("oam",4*j+3)==attr and
                   b("oam",4*j+1)!=224 for j in range(1,12)),name
            e.save(name)
        print("Paid repairs, damaged yard, smoke and fire under AI attack passed")
    finally:
        e.close()


def roster(armor, march=False):
    """Build each new type through its own tab, using only mouse orders."""
    e=Player()
    b=e.byte
    def slot(t):
        return next((i for i in range(6,20) if b("kind",i)==t),0)
    def pick(i):
        e.cell(b("ux",i),b("uy",i),5)
    try:
        e.tap(80,116)
        e.tap(192,87)
        for n,x,y,t in ((0,4,21,2),(2,8,19,4),(1,4,26,3),(4,4,23,10),(3,14,22,5)):
            e.place(n,x,y,t)
        if armor:
            e.place(5,8,15,11)
            e.place(0,8,12,2)
            e.tap(240,87)
            e.tap(200,156)
            e.tap(232,132)
            e.wait(lambda:slot(16) and slot(15),1300,"artillery and heavy vehicle")
            if not march:
                e.run(48)
                e.pan(328,300)
                e.move(200,156)
                e.run(18)
                assert b("hover")==16 and bool(b("disguised",slot(15)))!=SOVIET
                e.save("advanced-armor")
                print("Artillery, Battle Lab armor and idle camouflage passed")
            else:
                # March as soon as both vehicles leave the factory. Waiting
                # at the exit lets the attackers surround the column.
                e.tap(240,87)
                e.select_all()
                # Stop the Allied column within Mirage range
                # of the defenders. Moving all the way through them can kill
                # the tank before it has a chance to stop and fire.
                if SOVIET:
                    e.cell(21,10)
                else:
                    e.cell(18,18)
                e.move(200,180)
                observed=set()
                for step in range(800):
                    e.run(7)
                    if step==240:
                        e.select_all()
                        e.cell(24,7,9)
                    for t in (15,16):
                        i=slot(t)
                        if i and (b("muzzle",i) or b("reload",i)):
                            observed.add(t)
                    if len(observed)==2:break
                assert observed=={15,16},observed
                e.save("armor-attack")
                print("Live heavy vehicle and artillery fire passed")
        else:
            e.tap(240,87)
            e.tap(200,132)
            e.tap(224,87)
            for x,y in ((232,108),(200,132),(232,132)):e.tap(x,y)
            e.wait(lambda:all(slot(t) for t in (14,17,18,19)),950,"specialist infantry")
            assert bool(b("airborne",slot(18)))!=SOVIET
            e.pan(156,234)
            e.move(200,132)
            e.run(30)
            e.save("specialists")
            i,j=slot(17),slot(14)
            pick(i)
            pick(j)
            e.wait(lambda:b("aboard",i)==j,320,"engineer boarding")
            assert b("gunner",j)==17 and not b("kind",i)
            pick(j)
            e.run(22)
            e.save("transport")
            pick(j)
            e.wait(lambda:slot(17)==i and not b("loadCount",j),12,"unload")
            print("Three infantry types, airborne flag, transport loading and unloading passed")
        assert not ctypes.c_uint8.from_address(e.ram+e.symbols["lateNmi"]).value
    finally:
        e.close()


def air_defense():
    e=Player()
    b=e.byte
    try:
        e.tap(80,116)
        e.tap(192,87)
        e.place(0,4,21)
        e.place(1,4,26)
        e.tap(208,87)
        e.place(1,10,21,13)
        e.place(0,12,20,12)
        e.place(0,11,21,12)
        e.move(230,108)
        enemy=18 if SOVIET else 16
        e.wait(lambda:any(b("kind",i)==enemy for i in range(35,49)),1600,"air attack")
        if not SOVIET:
            e.wait(lambda:any(b("flight",i) and b("warhead",i)==20
                              for i in range(1,59)),500,"V3 launch",4)
        e.wait(lambda:b("muzzle",20),500,"air interception",4)
        if SOVIET:
            assert b("airborne",b("target",20))
        else:
            assert not any(b("flight",i) and b("warhead",i)==20 for i in range(1,59))
            assert e.read("_hp",1)==1000
        e.run(12)
        e.save("interception")
        print("Live Rocketeer intercepted" if SOVIET else "Live V3 rocket intercepted")
    finally:
        e.close()


def ground_defenses():
    # The opening attack can take over 1,300 simulation ticks to arrive.
    e=Player()
    b=e.byte
    try:
        e.tap(80,116)
        e.place(0,4,21)
        e.place(1,4,26)
        e.tap(208,87)
        e.place(0,10,21,12)
        e.place(0,12,20,12)
        # Read the published shot after the simulation sets the reload timer.
        e.wait(lambda:(b("muzzle",20) or b("muzzle",21)) and e.read("pace")&255==5,
               32000,"ground defense firing",1)
        gun=20 if b("muzzle",20) else 21
        target=b("target",gun)
        assert 35<=target<=48 and b("kind",target) and not b("airborne",target)
        assert b("reload",gun) and not b("construction",gun)
        e.run(6)
        e.save("gunfire")
        print("Two ground defenses deployed, live enemy acquired and shot fired")
    finally:
        e.close()


def expanded_base():
    e=Player()
    b=e.byte
    try:
        e.tap(80,116)
        e.tap(208,87)
        assert b("tab")==1 and not b("product")  # No defenses without barracks.
        e.tap(192,87)
        e.place(0,4,21)
        e.place(1,4,26)
        e.place(1,4,23)
        e.run(100)
        assert b("copies",3)==2 and b("primary",3)==3
        e.cell(4,23,7)
        e.cell(4,23,7)
        assert b("primary",3)==20
        e.wait(lambda:e.read("tokens")>>8&63==25,30,"primary EVA",1)
        e.cell(6,28)
        assert (b("rallyX",20),b("rallyY",20))==(6,28)
        e.run(18)
        e.save("rally")
        e.tap(224,87)
        e.tap(200,108)
        e.wait(lambda:b("kind",6)==6,150,"second barracks exit",1)
        e.wait(lambda:(b("destX",6),b("destY",6))==(6,28),12,"rally order",1)
        e.wait(lambda:b("ux",6)==6 and b("uy",6)==28,130,"rally arrival")
        e.tap(208,87)
        e.place(0,6,22,12)
        e.place(1,8,22,13)
        e.move(232,108)
        e.run(115)
        assert b("kind",21)==12 and b("kind",22)==13 and not b("target",22)
        e.save("defenses")
        e.tap(232,72)
        e.cell(4,23,7)
        assert b("primary",3)==3 and b("copies",3)==1
        e.wait(lambda:e.read("tokens")>>8&63==27,30,"sold EVA",1)
        print("Two barracks, primary change, rally arrival, defenses and automatic promotion passed")
    finally:
        e.close()

    e=Player()
    b=e.byte
    try:
        e.tap(80,116)
        e.tap(192,87)
        e.place(0,4,21)
        e.place(2,8,19)
        e.place(1,4,26)
        e.place(4,4,23,10)
        e.tap(232,156)
        assert not b("product")  # The radar alone cannot unlock a lab.
        e.place(3,14,22)
        e.move(232,156)
        e.run(18)
        e.save("technology")
        e.place(5,8,15,11)
        e.move(184,84)
        e.run(105)
        assert e.read("_tech") & (1<<11) and e.read("_loadWatts")==235
        assert e.read("_supply")<235 and not b("radarLive")
        e.save("battle-lab")
        e.place(0,8,12,2)
        assert e.read("_supply")==2*(150 if SOVIET else 200)
        assert e.read("_supply")>e.read("_loadWatts")
        e.wait(lambda:b("radarLive"),40,"radar restored",1)
        print("Radar and laboratory prerequisites, power drain and second plant recovery passed")
    finally:
        e.close()


def compact_base():
    # Build the whole base in one camera view through regular controller input.
    e=Player()
    try:
        e.tap(80,116)
        e.place(0,3,22)
        e.place(2,7,20)
        e.place(1,7,27)
        e.select_all()
        e.tap(62,191)
        e.advance(220)
        e.place(3,12,25)
        e.tap(163,198,3)
        e.move(100,65)
        e.run(28)
        e.wait(lambda:e.read("_income")>0,440,"first ore delivery")
        assert e.byte("supply")==(150 if SOVIET else 200)
        e.save("soviet-base" if SOVIET else "allied-base")
        e.tap(216,34)
        e.tap(240,88)
        e.move(200,108)
        e.run(20)
        assert e.byte("hover")==7 and not e.byte("radarLive")
        e.tap(200,108)
        e.tap(232,108)
        e.move(110,132)
        e.run(60)
        e.save("production")
    finally:
        e.close()


def sidebar_unlocks():
    """Check the visible slots, VBlank tooltips, and both mouse buttons."""
    e=Player()
    b=e.byte
    def grid(*items):
        e.move(120,116)
        e.run(30)
        expected=bytes(items).ljust(8,b"\0")
        assert bytes(b("drawMenu",j) for j in range(8))==expected
        assert ctypes.string_at(e.ram+e.symbols["hoverSlots"],8)==expected
        return e.image().crop((184,96,248,192))
    try:
        empty=grid()
        strip=(184,168,248,208)
        idle=e.image().crop(strip).tobytes()
        e.tap(232,180)
        assert b("kind",6)==9 and not b("kind",1)
        e.tap(80,116)
        grid(2)
        assert b("tab")==1 and e.image().crop(strip).tobytes()==idle
        e.tap(232,180)
        assert not b("selected",7) and not b("selected",8)
        e.move(200,108)
        e.run(24)
        assert b("hover")==2 and e.image().crop(strip).tobytes()!=idle
        e.move(80,116)
        e.run(30)
        assert not b("hover") and e.image().crop(strip).tobytes()==idle
        e.save("sidebar-yard")
        e.place(0,4,21)
        before=grid(2,3,4)
        assert before.crop((0,24,32,48))!=empty.crop((0,24,32,48))
        assert before.crop((32,24,64,48))==empty.crop((32,24,64,48))
        assert before.crop((0,48,64,72))==empty.crop((0,48,64,72))
        e.save("before-barracks")
        e.tap(224,88)
        assert b("tab")==1
        for button in (2,3):
            e.tap(200,156,button)
            assert not b("hover") and not b("product",1) and not b("extra",1)
        e.place(1,4,26)
        after=grid(2,3,4)
        assert after.tobytes()==before.tobytes()
        e.tap(224,88)
        assert b("tab")==3
        e.move(200,108)
        e.run(24)
        assert b("hover")==6 and e.read("hoverLive")&255==6
        e.save("after-barracks")
        # A second plant finishes while the infantry tab hides its icon.
        e.tap(192,88)
        e.tap(200,108)
        e.tap(224,88)
        e.wait(lambda:b("stage")==54,350,"second plant ready")
        e.move(130,157)
        frames=set()
        for _ in range(165):
            e.run()
            frames.add(e.image().crop((184,80,200,96)).tobytes())
        assert len(frames)==2 and not b("placing")
        e.tap(192,88)
        e.tap(200,108)
        assert b("placing")==2
        funds=e.read("_cash")
        e.tap(98,120,3)
        assert not b("placing") and e.read("_cash")==funds and b("stage")==54
        e.tap(200,108,3)
        assert not b("product") and e.read("_cash")==funds+PLANT
        e.tap(224,88)
        grid(6,17,*((18,19) if SOVIET else ()))
        e.tap(232,108)  # Engineer
        e.tap(200,108)  # Queue a GI or Conscript behind it.
        assert b("product",1)==17 and b("extra",1)==1
        e.tap(232,72)
        e.cell(4,26,7)
        assert not b("copies",3) and not b("product",1) and not b("extra",1)
        assert b("tab")==1 and e.read("_cash")==10000-PLANT-250
        assert grid(2,3,4).crop((32,24,64,48))==empty.crop((32,24,64,48))
        e.save("barracks-sold")
        print("Locked cameos, disabled tabs, tooltip slots and barracks sale refund passed")
    finally:
        e.close()


def panel_controls():
    e=Player()
    b=e.byte
    try:
        e.tap(80,116)
        e.place(0,4,21)
        e.tap(232,72)
        assert b("tool")==2
        e.tap(80,63)
        assert not b("kind",2) and e.read("_cash")==10000-PLANT//2
        e.tap(192,87)
        assert b("tab")==1
        e.tap(229,215)
        assert b("tab")==1  # Scroll buttons are inactive when everything fits.
        e.place(0,4,21)
        e.place(1,4,26)
        e.tap(192,87)
        e.tap(229,215)
        assert b("tab")==1
        e.tap(208,88)
        assert b("tab")==2
        e.move(200,108)
        e.run(25)
        assert b("hover")==12
        e.tap(229,215)
        assert b("tab")==2
        e.tap(224,88)
        e.tap(224,88)
        assert b("tab")==3
        e.tap(209,89)
        assert b("tab")==2
        e.tap(209,89)
        e.select_all()
        assert b("selected",7) and b("selected",8)
        camera=e.read("_scroll"),e.read("_scrollY")
        e.tap(214,34)
        e.tap(214,23)
        assert not b("radarLive") and camera==(e.read("_scroll"),e.read("_scrollY"))
        print("Faction tabs, arrows, sell, squad selection and locked radar passed")
    finally:
        e.close()


def selection_outline():
    e=Player()
    try:
        white=(255,255,255)
        e.run(16)
        deploy=e.image().crop((192,192,240,208)).tobytes()
        for x,y,dx,dy in ((171,186,-73,-74),(25,38,73,74)):
            e.move(x,y)
            e.run(2,{2:1})
            e.run(2,{0:dx,1:dy,2:1})
            e.run(12,{2:1})
            pixels=e.image().load()
            for row in range(38,187):
                assert pixels[25,row]==pixels[171,row]==white
            for col in range(25,172):
                assert pixels[col,38]==pixels[col,186]==white
            assert pixels[26,39]!=white and pixels[170,185]!=white
            if dx>0:
                # Clearing a group before deployment must restore MCV / DEPLOY.
                assert e.image().crop((192,192,240,208)).tobytes()==deploy
                e.save("drag")
                e.run(1,{0:70,2:1})
                e.run(2,{2:1})
                assert e.image().getpixel((175,100))==white
            e.run(25)
            assert e.image().getpixel((25,38))!=white
            assert [e.byte("selected",i) for i in (6,7,8)]==[0,1,1]
            e.tap(96,168,3)
        print("Pixel outline in both directions and sidebar release passed")
    finally:
        e.close()


def building_animation():
    e=Player()
    try:
        pace=ctypes.c_uint8.from_address(e.ram+e.symbols["pace"])
        e.tap(80,116)
        e.place(0,3,22)
        e.move(118,160)
        phases={}
        for _ in range(200):
            e.run()
            if not pace.value:
                x,y=(32,47)
                phases[e.byte("animPhase")]=e.image().crop((x,y,x+32,y+32)).tobytes()
                if len(phases)==8:break
        assert len(phases)==8 and len(set(phases.values()))>=3, "Static power plant"
        e.tap(232,108)
        e.move(118,160)
        cranes={}
        for _ in range(1600):
            e.run()
            if not pace.value:
                k=e.byte("crane")
                if k and k not in cranes:
                    cranes[k]=e.image().crop((48,85,112,133)).tobytes()
                    if k==4:e.save("construction")
                if e.byte("stage")==54:break
        assert len(cranes)==8 and len(set(cranes.values()))>=4, "Missing yard animation"
        print("Power plant and construction frames verified in video output")
    finally:
        e.close()


def interface_animation():
    e=Player()
    try:
        b=e.byte
        pace=ctypes.c_uint8.from_address(e.ram+e.symbols["pace"])
        def publication():
            e.run()
            e.wait(lambda:pace.value==5,50,"graphics publication",1)
        e.tap(80,116)
        e.tap(200,108)
        e.move(100,180)
        masks=set()
        while b("stage")!=54 and e.read("_tick")<200:
            publication()
            if 0<b("stage")<54:
                # Exclude the bottom row, which also shows percentage text.
                masks.add(e.image().crop((184,96,216,112)).tobytes())
                if b("stage")==27:e.save("clock")
        assert len(masks)>=7 and not b("placing") and b("stage")==54,len(masks)
        e.save("ready")
        e.tap(200,108)
        assert b("placing")==2
        for x,y,legal in ((80,120,False),(80,72,True)):
            e.move(x,y)
            pointers=set()
            for _ in range(9):
                publication()
                pointers.add(e.image().crop((x-8,y-8,x+8,y+8)).tobytes())
            assert bool(b("ghostOK"))==legal
            assert b("cursorMode")==(2 if legal else 8)
            if legal:assert len(pointers)>1
            else:assert e.read("pointerLast")&255==44
            tile=32*(1+30//8)+2*(30%8)+(0 if legal else 2)
            assert sum(b("oam",4*j+2)==tile and b("oam",4*j+1)!=224
                       for j in range(52,128))>=8
            e.save("placement" if legal else "blocked")
        e.tap(80,72)
        e.move(112,150)
        def sequence(name):
            poses=set()
            for _ in range(10):
                publication()
                if b("construction",2):
                    poses.add(e.image().crop((64,47,96,79)).tobytes())
                    if b("construction",2)==4:e.save(name)
            assert len(poses)>=4,(name,len(poses))
        sequence("buildup")
        e.place(2,8,19)
        e.tap(192,87)
        e.place(3,4,23,10)
        e.run(70)
        assert b("radarLive")
        e.save("overview")
        e.tap(192,87)
        e.select_all()
        camera=e.read("_scroll"),e.read("_scrollY")
        e.tap(211,33)
        assert (b("destX",7),b("destY",7))==(12,16)
        assert b("mission",7)==b("mission",8)==2
        assert camera==(e.read("_scroll"),e.read("_scrollY"))
        e.tap(214,23,3)
        assert e.read("_scrollY")==0 and b("selected",7)
        e.tap(80,112,3)
        e.tap(214,54)
        assert e.read("_scrollY")==288
        e.pan(224,240)
        publication()
        assert b("radarLive") and any(b("radarBits",i) for i in range(40))
        assert not b("radarBits",22) and not b("radarBits",23)
        e.tap(232,72)
        e.tap(224-e.read("_scroll"),191-e.read("_scrollY"))
        assert not b("kind",2)
        sequence("sale")
        assert not b("radarLive") and e.read("_cash")>0
        assert e.image().crop((184,16,248,56)).getbbox() is None
        e.save("blackout")
        camera=e.read("_scroll"),e.read("_scrollY")
        e.tap(240,53)
        assert camera==(e.read("_scroll"),e.read("_scrollY"))
        assert b("tool")==2
        e.cell(4,23,7)
        e.run(34)
        assert not b("copies",10) and not b("radarLive")
        assert e.image().crop((184,16,248,56)).getbbox()
        assert not e.read("lateNmi")&255
        print("Cameo clock, cursor, grid, buildup, sale, shroud and radar power passed")
    finally:
        e.close()


def tank_turns():
    # Drive the lower tank one cell west and back. During each half turn
    # three intermediate headings are visible before the tracks advance.
    from PIL import Image, ImageChops
    e=Player()
    try:
        pace=ctypes.c_uint8.from_address(e.ram+e.symbols["pace"])
        e.tap(144,152)
        assert e.byte("focus")==8
        frames=[]
        for start,target in ((0,112),(4,144)):
            e.move(120,57)
            e.run(96)
            assert e.byte("heading",8)==start
            frames.append(e.image())
            e.click(target,152)
            for d in range(start+1,start+4):
                e.wait(lambda:pace.value==4 and e.byte("heading",8)==d,32,"tank turn",1)
                frames.append(e.image())

        # The opposite stop gives us an unobstructed view of the same
        # terrain. Measure actual video pixels below the health bar.
        strip=Image.new("RGB",(320,32))
        areas=[]
        for d,frame in enumerate(frames):
            x=144 if d<4 else 112
            strip.paste(frame.crop((x-20,132,x+20,164)),(40*d,0))
            box=(x-20,136,x+20,158)
            empty=frames[6 if d<4 else 2].crop(box)
            mask=ImageChops.difference(frame.crop(box),empty).convert("L")
            pixels=[(i%40,i//40) for i,v in enumerate(mask.tobytes()) if v>4]
            areas.append(len(pixels))
            # One scanline above ground level the hull must stay centred
            # on the same cell, including the long east/west gun views.
            hull=[u for u,v in pixels if v==15]
            assert hull and abs(min(hull)+max(hull)-39)<=3, ("Shifted hull",d,hull)
            if d in (5,7):
                # The barrel is the highest part of the NW and NE views.
                direction=sum(2*u-39 for u,v in pixels if v<6)
                assert direction*(-1 if d==5 else 1)>0, ("Reversed barrel",d)
        # Foreshortening changes the outline. Refitting each view to
        # the tile used to more than double the Grizzly's visible area.
        assert min(areas)>100 and max(areas)<1.35*min(areas),areas
        strip.resize((1280,128),Image.Resampling.NEAREST).save(media/"tank-turns.png")
        print("Eight tank headings, relative size and barrel directions passed",areas)
    finally:
        e.close()


def moving_selection():
    e=Player()
    try:
        e.tap(154,120)
        e.tap(43,65)
        # Keep the independently animated pointer outside the motion crop.
        e.run(1,{0:120,1:-34})
        e.run(1,{0:35})
        pace=ctypes.c_uint8.from_address(e.ram+e.symbols["pace"])
        e.wait(lambda:pace.value==5 and e.byte("tweenCount")>=3,150,"moving selection",1)
        # The tank, its health bar and the selection ring move together.
        for axis in ("X","Y"):
            positions=[]
            for i in range(3):
                addr=2*e.byte("tweenAddr",i)+(axis=="Y")
                positions.append((e.byte("oam",addr),e.byte("middle"+axis,i),e.byte("tween"+axis,i)))
            for overlay in positions[1:]:
                assert len({b-a for a,b in zip(positions[0],overlay)})==1
        frames=[]
        for _ in range(6):
            e.run()
            frames.append(e.image().crop((20,36,176,165)).tobytes())
        assert len(set(frames))==3, "Expected three visible positions during a step"
        print("Tank motion and selection alignment passed")
    finally:
        e.close()


def graphics_stream():
    e=Player()
    try:
        e.tap(80,162)
        e.run(40)
        assert e.byte("kind",6)==9 and e.byte("heading",6)==2
        e.wait(lambda:ctypes.c_uint8.from_address(e.ram+e.symbols["pace"]).value==5,40,"MCV publication",1)
        assert e.byte("tankPose",6)==82
        assert 83 in [e.byte("imageKey",i*2) for i in range(12)]
        print("MCV turn loaded from the graphics bank")
    finally:
        e.close()


def controls():
    e=Player()
    b=e.byte
    try:
        e.tap(80,116)
        e.run(25)
        samples=array("h",e.audio)
        assert max(map(abs,samples))>400, "Expected audible EVA response"
        e.tap(200,108)
        e.run(130)
        e.tap(200,108,3)
        stage=b("stage")
        assert b("paused") and 0<stage<54
        assert e.read("_cash")==10000-PLANT+e.read("_balance")
        e.run(70)
        assert b("stage")==stage
        e.tap(200,108)
        e.run(80)
        assert b("stage")>stage
        e.tap(200,108,3)
        e.tap(200,108,3)
        assert e.read("_cash")==10000 and not b("product")
        e.place(0,4,21)
        e.place(1,4,26)
        e.tap(224,88)
        e.tap(200,108)
        e.wait(lambda:b("kind",6)==6,60,"GI production")
        wx,wy=(31+b("ux",6)-b("uy",6))*16,(b("ux",6)+b("uy",6))*8
        e.pan(wx,wy)
        x=wx-e.read("_scroll")
        y=wy-e.read("_scrollY")-4
        e.tap(x,y)
        e.run(55)
        e.tap(x,y)
        assert bool(b("dug",6))!=SOVIET
        e.tap(112,148)
        assert not b("dug",6)
        print("EVA, suspend/resume, refund and infantry deployment rules passed")
    finally:
        e.close()
    e=Player(mouse=False)
    try:
        e.run(4,{8:1})
        e.run(20)
        assert e.byte("kind",1)==1
        e.run(8,{7:1})
        assert e.read("cursorX")==96
        e.run(3,{9:1})
        e.wait(lambda:e.byte("selected",7) and e.byte("selected",8),36,"gamepad select",1)
        e.run(2,{0:1})
        e.wait(lambda:not e.byte("focus"),36,"gamepad cancel",1)
        print("Gamepad deploy, movement, select-all and cancel passed")
    finally:
        e.close()


def tank_engagement():
    """Hold the pointer over one enemy through the entire approach."""
    e=Player()
    b=e.byte
    try:
        e.tap(80,116)
        e.tap(160,124)
        assert b("focus")==7
        e.cell(16,13)
        e.pan(624,232)
        e.wait(lambda:b("mission",7)==1 and not e.read("_travel",7),80,"firing approach")
        assert (b("ux",7),b("uy",7))==(16,13)
        x,y=672-e.read("_scroll"),260-e.read("_scrollY")
        e.move(x,y)
        e.wait(lambda:b("nearID")==37 and b("cursorMode")==9 and 45<=e.read("pointerLast")&255<=48,
               80,"out of range reticle",1)
        e.run(2)
        e.save("approach-fire")
        start=e.read("_hp",37)
        e.tap(x,y)
        e.wait(lambda:b("target",7)==37 and b("cursorMode")==3 and 18<=e.read("pointerLast")&255<=25,
               180,"in range reticle",1)
        e.run(2)
        e.save("in-range")
        e.wait(lambda:e.read("_hp",37)<start,60,"tank shell damage",3)
        print("Out-of-range order, approach, in-range cursor and shell damage passed")
    finally:
        e.close()


def map_boundary():
    """Reproduce the apparent grass northwest of the starting yard."""
    e=Player()
    b=e.byte
    def hover(x,y,cell,mode,first,last):
        e.move(x,y)
        e.wait(lambda:(b("cx"),b("cy"))==cell and b("cursorMode")==mode and
               first<=e.read("pointerLast")&255<=last,75,"boundary cursor "+str(cell),1)
        assert not b("nearID")
    try:
        e.tap(80,116)
        e.tap(200,108)
        e.tap(160,124)
        e.tap(48,56)
        e.wait(lambda:b("stage")==54,250,"plant ready")
        assert b("selected",7) and (b("ux",7),b("uy",7))==(2,21)
        e.move(120,80)
        e.run(1,{3:1})
        e.run(1,{3:1,0:-18,1:-9})
        e.run(36)
        e.move(116,0)
        e.wait(lambda:e.read("_scrollY")==74,80,"northwest camera",1)
        e.run(1,{0:-83,1:57})
        e.run(40)
        assert (e.read("_scroll"),e.read("_scrollY"))==(72,74)
        hover(33,57,(-4 & 255,20),8,44,44)
        e.save("map-edge")
        e.tap(33,57)
        assert b("mission",7)==1 and (b("ux",7),b("uy",7))==(2,21)
        frame=e.image()
        for x in range(42,96):
            edge=(293-x)//2
            assert not any(frame.getpixel((x,edge-1))) and any(frame.getpixel((x,edge))), x
        hover(80,105,(0,22),8,44,44)
        hover(80,106,(1,22),2,10,17)
        e.save("map-edge-move")
        e.tap(80,106)
        e.wait(lambda:b("mission",7)==1 and (b("ux",7),b("uy",7))==(1,22)
               and not e.read("_travel",7),90,"reach playable edge")
        print("Terrain cutoff, off-map click and first playable pixel passed")
    finally:
        e.close()


def contextual_orders():
    e=Player()
    b=e.byte
    def hover(x,y,mode,first,last):
        e.move(x,y)
        e.wait(lambda:b("cursorMode")==mode and first<=e.read("pointerLast")&255<=last,
               65,"context cursor "+str(mode),1)
        e.run(2)
    try:
        hover(80,116,11,53,56)
        e.save("deploy-cursor")
        for x,y in ((13,10),(64,160)):
            hover(x,y,8,44,44)
            e.tap(x,y)
            assert b("mission",6)==1 and (b("ux",6),b("uy",6))==(7,24)
        e.save("blocked-tree")
        hover(80,152,2,10,17)
        e.tap(80,152)
        e.wait(lambda:b("mission",6)==1 and (b("ux",6),b("uy",6))==(9,26),
               90,"move adjacent to tree")
        hover(80,148,13,61,61)
        e.save("blocked-deploy")
        e.tap(80,148)
        assert b("kind",6)==9 and not b("kind",1) and b("selected",6)
        print("Deploy animation, map limits, tree collision, movement and blocked deployment passed")
    finally:
        e.close()


def screen_edges():
    """ScrollClass::Scroll_Edge tests the whole screen, including the sidebar."""
    e=Player()
    b=e.byte
    def camera():
        return e.read("_scroll"),e.read("_scrollY")
    try:
        for x in (174,175,176,177,254):
            e.move(x,112)
            e.run(30)
            assert camera()==(144,128),("interior edge",x,camera())
        for x,y,dx,dy in ((255,112,1,0),(200,0,0,-1),(235,0,1,-1),
                          (200,223,0,1),(255,185,1,1),(0,112,-1,0),(0,20,-1,-1)):
            e.move(x,y)
            left,top=camera()
            e.run(24)
            a,c=camera()
            assert ((a>left)-(a<left),(c>top)-(c<top))==(dx,dy),(x,y,left,top,a,c)
        assert b("selected",6) and not e.read("lateNmi")&255
        print("Interior divider, full screen edges and corner scrolling passed")
    finally:
        e.close()


def battlefield_modes():
    e=Player()
    b=e.byte
    def drag(dx,dy):
        e.move(90,112)
        e.run(1,{3:1})
        e.run(1,{3:1,0:dx,1:dy})
        e.run(30)
    def camera():
        return e.read("_scroll"),e.read("_scrollY")
    try:
        e.tap(232,72)
        assert not b("tool") and b("focus")==6
        drag(33,-20)
        assert camera()==(276,48) and b("selected",6)
        drag(-33,20)
        assert camera()==(144,128) and b("selected",6)
        e.tap(80,116)
        e.tap(200,108)
        e.select_all()
        e.wait(lambda:b("stage")==54,300,"ready without placement")
        assert b("selected",7) and not b("placing")
        e.tap(200,108)
        assert b("placing")==2 and not b("selected",7) and not b("focus")
        e.tap(232,72)
        assert not b("tool") and b("placing")==2
        drag(-23,12)
        assert camera()==(52,176) and b("placing")==2
        drag(23,-12)
        drag(2,-2)
        assert camera()==(144,128) and not b("placing") and b("stage")==54
        e.tap(200,108)
        e.tap(80,72)
        assert b("kind",2)==2
        e.run(100)
        e.tap(232,72)
        e.move(80,64)
        e.run(26)
        assert b("cursorMode")==5 and 34<=e.read("pointerLast")&255<=41
        e.save("sell-cursor")
        e.tap(80,64)
        assert b("tool")==2 and not b("kind",2)
        e.move(134,153)
        e.run(28)
        assert b("cursorMode")==7 and e.read("pointerLast")&255==43
        e.tap(134,153,3)
        assert not b("tool") and not e.read("lateNmi")&255
        print("Right drags, READY selection, placement cancellation and sell cursors passed")
    finally:
        e.close()


def pointer_latency():
    """Reproduce quick sweeps, a slight click slip and an invalid drop site."""
    e=Player()
    try:
        e.tap(80,116)
        e.move(160,124)
        e.run(25)
        e.wait(lambda:e.read("pace")&255==5,60,"cursor sync",1)
        e.run(1,{0:40,1:-16})
        e.run()
        assert e.read("hoverLive")&255==2 and e.read("pointerLast")&255==1
        early=e.image().crop((184,192,248,208)).tobytes()
        e.save("instant-hover")
        e.run(24)
        assert early==e.image().crop((184,192,248,208)).tobytes()
        e.move(255,223)
        e.run(2)
        assert e.read("pointerAttr")&255==0xf9
        e.save("corner")
        # A centered move cursor used to stick at x=7 over the first
        # seven columns. Let the battlefield settle before inspecting it.
        tip=e.image().getpixel((255,223))
        assert min(tip)>120
        for x,y in ((0,0),(1,78),(4,95),(6,131),(108,223),(175,0),(255,0)):
            e.move(x,y)
            e.run(20)
            assert (e.read("cursorX"),e.read("cursorY"))==(x,y)
            assert e.image().getpixel((x,y))==tip,(x,y)
        e.move(200,108)
        for i in range(150):
            x,y=((200,108),(232,108),(232,132),(200,156))[i%4]
            e.run(1,{0:x-e.byte("mx"),1:y-e.byte("my")})
        assert not e.read("lateNmi")&255
    finally:
        e.close()
    e=Player()
    try:
        e.run(1,{2:1})
        e.run(1,{0:5})
        e.wait(lambda:e.byte("kind",1)==1,50,"click drift",1)
        e.tap(200,108)
        e.wait(lambda:e.byte("stage")==54,300,"ready")
        e.tap(200,108)
        e.wait(lambda:e.byte("placing"),30,"grid")
        e.move(80,72)
        e.run(40)
        e.wait(lambda:e.read("pace")&255==5,60,"placement sync",1)
        e.run(1,{0:64,1:72})
        e.run(3)
        assert e.read("shapeReady")&255 and e.read("gridOrigin")==144
        im=e.image()
        assert sum(v==(255,255,255) for v in im.crop((96,128,176,181)).get_flattened_data())>=40
        assert not any(v==(255,255,255) for v in im.crop((135,195,151,220)).get_flattened_data())
        e.save("moving-grid")
        e.run(40)
        assert not e.byte("ghostOK") and not e.read("lateNmi")&255
        print("M12 instant hover, corners, click drift and moving foundation passed")
    finally:
        e.close()


def rapid_orders():
    e=Player()
    try:
        e.tap(80,116)
        e.place(0,4,21)
        e.place(1,4,26)
        e.tap(224,88)
        e.move(200,108)
        e.wait(lambda:e.read("pace")&255==5,50,"input window",1)
        # Four fast infantry orders followed by two clicks on a different
        # tab. No waits between clicks, even during a long render.
        for _ in range(4):
            e.run(1,{2:1})
            e.run()
        e.run(1,{0:-8,1:-21,2:1})
        e.run()
        e.run(1,{0:16,2:1})
        e.run()
        e.wait(lambda:e.byte("tab")==2,120,"queued tab changes",1)
        # Count completed conscripts too. They train faster than GIs.
        produced=sum(e.byte("kind",i)==6 for i in range(6,20))
        active=int(e.byte("product",1)==6)
        queued=e.byte("extra",1)
        assert produced+active+queued==4,(produced,active,queued)
        assert not e.read("lateNmi")&255
        print("Rapid orders and tab changes preserved across slow frames")
    finally:
        e.close()


def check_menu_text(image, text, center, top):
    """Compare native framebuffer ink with the font before conversion."""
    from formats import font_rows
    path=work/"assets/game.fnt"
    if not path.exists():
        return  # Standalone replays keep no extracted PC assets.
    font=path.read_bytes()
    letters=[font_rows(font,c) for c in text]
    width=sum(len(rows[0]) for rows in letters)+len(letters)-1
    x=center-(width+1)//2
    for char,rows in zip(text,letters):
        for y,row in enumerate(rows,top):
            for col,ink in enumerate(row,x):
                # White and yellow ink both have bright red and green.
                if ink:
                    assert min(image.getpixel((col,y))[:2])>=180,(text,char,col,y)
        x+=len(rows[0])+1


def presentation():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    def state():
        return e.read("_tick"),e.read("_cash"),e.byte("kind",1),e.byte("placing")

    def pause():
        e.click(216,9)
        e.wait(lambda:e.page()==3,110,"pause",1)
        e.run(3)
        assert not e.read("musicActive")&255
        return state()

    def save(number):
        before=state()
        e.click(128,99)
        e.run(75)
        assert e.read("generation")==number and state()==before

    e=Player(title=True)
    assert "titleCard" in e.symbols
    try:
        assert e.save_size==65536
        e.wait(lambda:e.page()==1,500,"title",1)
        e.run(3)
        e.save("title")
        check_menu_text(e.image(),"Skirmish",128,146)
        for x,y in ((255,223),(0,223),(255,0),(0,0)):
            e.move(x,y)
            e.run(2)
            assert min(e.image().getpixel((x,y)))>120,(x,y)
        # Cross at least one bank on the shared cartridge. Verify
        # audio from the DSP, including the non-interrupt menu loop.
        first=e.read("musicFirst")&255
        assert first>163 and e.read("musicActive")&255
        e.run(600)
        assert e.read("musicWraps")>=9 and e.read("musicPage")&255>first
        assert max(map(abs,array("h",e.audio)[-24000:]))>100
        e.click(130,178)
        e.run(12)
        assert e.page()==1
        e.click(130,155)
        e.boot(True)
        check_menu_text(e.image(),"Credits",40,130)
        check_menu_text(e.image(),"Normal",40,194)
        before=e.read("musicWraps")
        e.run(120)
        assert e.read("musicWraps")>before and e.read("musicFirst")&255==first
        assert max(map(abs,array("h",e.audio)))>100
        e.click(130,204)
        e.wait(lambda:e.page()==2,90,"loading",1)
        assert not e.read("musicActive")&255
        assert e.byte("playerSide")==SOVIET
        e.save("loading")
        check_menu_text(e.image(),"Skirmish",210,110)
        e.boot()
        assert e.read("musicFirst")&255==163
        print("Title stream, skirmish setup and change to gameplay music passed")
        e.run(600)
        assert e.read("musicWraps")>=9 and e.read("musicPage")&255>163
        assert not e.read("lateNmi")&255
        assert max(map(abs,array("h",e.audio)[-24000:]))>100
        e.tap(80,116)
        e.tap(200,108)
        e.run(150)
        first=pause()
        assert first[2]==1
        e.save("pause")
        save(1)
        e.click(128,147)
        e.run(3)
        assert not e.read("musicOn")&255
        e.click(128,75)
        e.run(150)
        assert not e.page() and not e.read("musicActive")&255
        assert (e.read("cursorX"),e.read("cursorY"))==(216,9)
        # The select-all chord triggers the streamed Select cue. With
        # music off there is no score refill to clear a stuck DSP key-off.
        e.select_all()
        e.run(25)
        assert e.read("tokens")&63==1 and max(map(abs,array("h",e.audio)))>100
        second=pause()
        assert second[0]>first[0] and second[1]<first[1],(first,second)
        save(2)
        with TemporaryDirectory() as tmp:
            e.save_path=Path(tmp)/"test.srm"
            assert e.persist()==e.saves()
            data=e.save_path.read_bytes()
            assert data==e.saves()
        e.click(128,123)
        e.run(125)
        assert e.page()==0 and e.read("generation")==2
    finally:
        e.close()

    damaged=bytearray(data)
    damaged[0x8000+0x2200]^=1
    for version,expected,payload in ((2,second,data),(1,first,bytes(damaged)),(1,first,data[:40000])):
        e=Player(title=True,sram=payload)
        try:
            e.wait(lambda:e.page()==1,500,"cold boot",1)
            e.click(128,179)
            e.wait(lambda:e.page()==2,160,"restore",1)
            assert e.byte("playerSide")==SOVIET
            assert state()==expected,(state(),expected)
            e.run(145)
            assert e.page()==0 and e.read("generation")==version
            assert (e.read("cursorX"),e.read("cursorY"))==(216,9)
            assert state()[0]>expected[0] and state()[2]==1
        finally:
            e.close()
    e=Player(mouse=False)
    try:
        pointer=e.read("cursorX"),e.read("cursorY")
        e.run(2,{3:1})
        e.wait(lambda:e.page()==3,120,"pad pause",1)
        tick=e.read("_tick")
        e.run(20)
        assert e.read("_tick")==tick
        e.run(2,{3:1})
        e.run(160)
        assert not e.page() and e.read("_tick")>tick
        assert (e.read("cursorX"),e.read("cursorY"))==pointer
    finally:
        e.close()
    print("M11 menus, audio, pause, cold reload and damaged save fallback passed")


if __name__=="__main__":
    media.mkdir(parents=True,exist_ok=True)
    presentation()
    map_boundary()
    contextual_orders()
    tank_engagement()
    screen_edges()
    battlefield_modes()
    pointer_latency()
    rapid_orders()
    faction_switch()
    setup_matrix()
    setup_controls()
    expansion()
    factory_trace()
    selection_outline()
    building_animation()
    moving_selection()
    interface_animation()
    tank_turns()
    graphics_stream()
    controls()
    sidebar_unlocks()
    panel_controls()
    compact_base()
    expanded_base()
    ground_defenses()
    roster(False)
    roster(True)
    roster(True,march=True)
    air_defense()
    maintenance()
