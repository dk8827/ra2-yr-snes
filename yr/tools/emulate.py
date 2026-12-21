"""Minimal Snes9x libretro frontend. All game logic executes inside the ROM."""
import ctypes as c
from pathlib import Path
import os,sys,tempfile
from collections import deque
from PIL import Image
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent))
profile="yr-snes"
work=Path(os.environ.get('YR_BUILD',root.parent/'build'/profile))
media=Path(os.environ.get('YR_MEDIA',work/'media'))
core=Path(os.environ.get('SNES9X_CORE',root.parent/'.tools/snes9x_libretro.dylib'))
u,b,p,z,i=c.c_uint,c.c_bool,c.c_void_p,c.c_size_t,c.c_int16
class Game(c.Structure):
    _fields_=[('path',c.c_char_p),('data',c.c_char_p),('size',z),('meta',c.c_char_p)]
class AV(c.Structure):
    _fields_=[('width',u),('height',u),('maxw',u),('maxh',u),('aspect',c.c_float),
              ('fps',c.c_double),('rate',c.c_double)]
class Emulator:
    def __init__(self,mouse=True,rom=None,setup=False,title=False,sram=None):
        lib=self.lib=c.CDLL(str(core))
        self.callbacks=[]
        self.mouse=mouse
        self.input={}
        self.frame=None
        self.pixel=0
        sym=work/'game.sym'
        self.symbols={k[1:]:int(a,16) for _,a,k in (line.split() for line in sym.read_text().splitlines())} if sym.exists() else {}
        def bind(name,fn,*signature):
            cb=c.CFUNCTYPE(*signature)(fn)
            self.callbacks.append(cb)
            getattr(lib,'retro_set_'+name)(cb)
        def env(cmd,data):
            if cmd==10:
                self.pixel=u.from_address(data).value
                return self.pixel==2
            if cmd==3:
                b.from_address(data).value=True
                return True
            return False
        def video(data,w,h,stride):
            if data:
                self.frame=c.string_at(data,h*stride),w,h,stride
        bind('environment',env,b,u,p)
        bind('video_refresh',video,None,p,u,u,z)
        self.audio=bytearray()
        def batch(ptr,n):
            self.audio.extend(c.string_at(ptr,n*4))
            return n
        def single(l,r):
            self.audio.extend(bytes((i*2)(l,r)))
        bind('audio_sample',single,None,i,i)
        bind('audio_sample_batch',batch,z,p,z)
        bind('input_poll',lambda:None,None)
        bind('input_state',lambda port,dev,index,key:self.input.get(key,0) if port==0 and dev==(2 if self.mouse else 1) else 0,i,u,u,u,u)
        lib.retro_init()
        path=Path(os.environ.get('YR_ROM',root.parent/'out'/(profile+'.sfc')))
        data=rom or path.read_bytes()
        game=Game(bytes(path),data,len(data),None)
        lib.retro_load_game.restype=b
        if not lib.retro_load_game(c.byref(game)): raise RuntimeError('ROM load failed')
        lib.retro_get_memory_data.restype=p
        self.ram=lib.retro_get_memory_data(2)
        lib.retro_set_controller_port_device(0,2 if mouse else 1)
        self.av=AV()
        lib.retro_get_system_av_info(c.byref(self.av))
        lib.retro_get_memory_size.restype=z
        self.sram=lib.retro_get_memory_data(0)
        self.save_size=lib.retro_get_memory_size(0)
        self.rom_path=path
        self.save_path=path.with_suffix(".srm")
        if sram is not None:
            if self.save_size==65536 and len(sram)<self.save_size:
                # A truncated file can still contain the complete first
                # 32 KiB slot. Never synthesize a valid partial second slot.
                complete=len(sram)//32768*32768
                print(f"Truncated save RAM. Keeping {complete//32768} complete slot(s).",
                      file=sys.stderr)
                sram=sram[:complete].ljust(self.save_size,b"\0")
            if not self.sram or len(sram)!=self.save_size:
                self.close()
                raise ValueError("Save RAM size mismatch")
            c.memmove(self.sram,sram,len(sram))
        if not title:self.boot(setup)

    def saves(self):
        return c.string_at(self.sram,self.save_size) if self.sram else b""

    def persist(self,previous=None):
        payload=self.saves()
        if not payload or payload==previous:return previous
        # A save takes several refreshes. Publish only once the ROM has
        # committed the changed slot, including if the window closes mid-save.
        if previous is not None:
            for pos in (0,32768):
                if (payload[pos:pos+32768]!=previous[pos:pos+32768]
                        and payload[pos:pos+2]!=b"RY"):
                    return previous
        with tempfile.NamedTemporaryFile(dir=self.save_path.parent,delete=False) as tmp:
            tmp.write(payload)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name,self.save_path)
        return payload

    def page(self):
        return self.read('screen')&255 if 'screen' in self.symbols else 0

    def choose_side(self):
        """Optional controller inputs for automated matches."""

    def boot(self,setup=False):
        for frame in range(660):
            self.run()
            if self.page()==1:
                self.run(3)
                if self.mouse:self.move(164,154)
                self.run(2,{2 if self.mouse else 8:1})
                self.run(2)
                continue
            if 'setupOpen' in self.symbols and self.read('setupOpen')&255==1:
                self.run(3)
                self.choose_side()
                if self.mouse:self.move(164,207)
                if setup:break
                self.run(2,{2 if self.mouse else 8:1})
                self.run(2)
                continue
            if '_tick' in self.symbols and self.read('_tick')>=2 and self.read('pace')&255==5 and 1<=self.read('vblanks')<420:break
            if not self.symbols and frame>20 and self.image().getbbox():break
        else:raise RuntimeError('Boot failed: '+str([self.read(k) for k in ('vblanks','_tick','_cash')]))
        self.audio.clear()
    def run(self,n=1,keys=None):
        self.audio.clear()
        self.input=keys or {}
        for _ in range(n): self.lib.retro_run()
    def read(self,key,index=0):
        return c.c_uint16.from_address(self.ram+self.symbols[key]+index*2).value
    def image(self):
        data,w,h,stride=self.frame
        return Image.frombytes('RGB',(w,h),data,'raw','BGR;16' if self.pixel==2 else 'BGR;15',stride)
    def save(self,name):
        im=self.image()
        im.resize((im.width*4,im.height*4),Image.Resampling.NEAREST).save(media/f'{name}.png')
    def close(self):
        self.lib.retro_unload_game()
        self.lib.retro_deinit()
    def move(self,x,y):
        for _ in range(64):
            dx=x-self.read('cursorX')
            dy=y-self.read('cursorY')
            if not (dx or dy): return
            self.run(1,{0:max(-8,min(8,dx)),1:max(-8,min(8,dy))})
        raise AssertionError((x,y,self.read('cursorX'),self.read('cursorY')))
    def click(self,x,y,button=2):
        self.move(x,y)
        self.run(2,{button:1})
        self.run(2)

class MousePackets:
    """Steer the SNES mouse to window coordinates without losing click positions."""
    def __init__(self):
        self.pending=deque()
        self.target=None
        self.buttons=0
        self.active=True

    @staticmethod
    def pixel(pos,size):
        x,y=pos
        w,h=size
        return max(0,min(255,x*256//w)),max(0,min(223,y*224//h))

    def feed(self,events,pg,size,cursor,playing=True):
        for ev in events:
            if ev.type==pg.WINDOWFOCUSLOST:
                self.pending.clear()
                self.buttons=0
                self.target=None
                self.active=False
            elif ev.type==pg.WINDOWFOCUSGAINED:
                self.active=True
            elif self.active and playing and ev.type==pg.KEYDOWN and ev.key==pg.K_p:
                if not self.buttons and not self.pending:
                    self.pending.extend(((cursor,3,True),(cursor,3,False)))
            elif self.active and ev.type==pg.MOUSEMOTION:
                self.target=self.pixel(ev.pos,size)
            elif self.active and ev.type in (pg.MOUSEBUTTONDOWN,pg.MOUSEBUTTONUP) and ev.button in (1,3):
                self.target=self.pixel(ev.pos,size)
                self.pending.append((self.target,1 if ev.button==1 else 2,ev.type==pg.MOUSEBUTTONDOWN))

        # The console can reset its cursor on a screen change or skip a
        # poll during loading. Always measure the remaining trip against
        # the ROM's cursor, never against an assumed previous position.
        target=self.pending[0][0] if self.pending else self.target
        dx=dy=0
        if target is not None:
            dx,dy=target[0]-cursor[0],target[1]-cursor[1]
        if self.pending and max(abs(dx),abs(dy))<=127:
            _,mask,down=self.pending.popleft()
            self.buttons=self.buttons|mask if down else self.buttons&~mask
        return {0:max(-127,min(127,dx)),1:max(-127,min(127,dy)),
                2:self.buttons&1,3:self.buttons>>1}


def capture_pointer(pg):
    # Hiding a grabbed SDL cursor enables relative mode on macOS. A
    # transparent system cursor keeps absolute events and leaves the
    # console in charge of drawing the visible arrow and targeting icons.
    pg.mouse.set_visible(True)
    if pg.display.get_driver()!="dummy":
        pg.mouse.set_cursor(pg.cursors.Cursor((0,0),pg.Surface((16,16),pg.SRCALPHA)))
    pg.event.set_grab(True)


def play():
    import pygame as pg
    pg.display.init()
    path=Path(os.environ.get('YR_ROM',root.parent/'out'/(profile+'.sfc'))).with_suffix(".srm")
    emu=Emulator(title=True,sram=path.read_bytes() if path.is_file() else None)
    previous=emu.saves()
    for _ in range(420):
        emu.run()
        if emu.page()==1 or (emu.frame and emu.image().getbbox()):break
    try:
        pg.mixer.init(frequency=round(emu.av.rate),size=-16,channels=2,buffer=512,allowedchanges=0)
        channel=pg.mixer.Channel(0)
    except pg.error as err:
        print('Audio output unavailable',err,file=sys.stderr)
        channel=None
    pending=bytearray()
    screen=pg.display.set_mode((1024,896))
    pg.display.set_caption('Skirmish | Esc to exit')
    capture_pointer(pg)
    import time
    deadline=time.monotonic()
    mouse=MousePackets()
    try:
        while True:
            events=pg.event.get()
            for event in events:
                if event.type==pg.QUIT or event.type==pg.KEYDOWN and event.key==pg.K_ESCAPE: return
            cursor=emu.read("cursorX"),emu.read("cursorY")
            emu.run(1,mouse.feed(events,pg,screen.get_size(),cursor,emu.page()==0))
            if emu.page()==3:previous=emu.persist(previous)
            if channel is not None:
                pending.extend(emu.audio)
                if len(pending)>=8192 and channel.get_queue() is None:
                    channel.queue(pg.mixer.Sound(buffer=bytes(pending)))
                    pending.clear()
            frame=emu.image()
            surface=pg.image.frombytes(frame.tobytes(),frame.size,'RGB').convert()
            pg.transform.scale(surface,screen.get_size(),screen)
            pg.display.flip()
            deadline+=1/emu.av.fps
            now=time.monotonic()
            if deadline>now:time.sleep(deadline-now)
            elif now-deadline>.08:deadline=now
    finally:
        emu.persist(previous)
        pg.quit()
        emu.close()

if __name__=='__main__':play()
