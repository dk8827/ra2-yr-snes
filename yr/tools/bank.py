"""Assemble the four-port SPC700 mixer and the scenario's resident BRR bank."""
from audio import cues, out, pcm, encode
from struct import pack
import json,os

RING=0xf000
DIRECTORY=0x600


def player(rate,overlay):
    code = bytearray()
    def store(addr, val):
        code.extend([0x8f, val, addr])    # MOV dp,#imm
    def reg(addr, val):
        store(0xf2, addr)
        store(0xf3, val)
    reg(0x6c,0x60)
    reg(0x5c,255)
    reg(0x4d,0)
    reg(0x5d,DIRECTORY>>8)
    reg(0x0c,112)
    reg(0x1c,112)

    for channel,volume in enumerate((108,116,45,68)):
        pitch=round((11025 if channel<2 else rate)*4096/32000)
        # Ignore the IPL transfer counter and entry point still on the ports.
        code.extend([0xfa,0xf4+channel,channel])  # MOV dp,dp
        for offset,value in enumerate((volume,volume,pitch&255,pitch>>8,0,0,0,127)):
            reg(16*channel+offset,value)
    # Independent, quiet mono score on DSP voice 4. ENDX counts ring wraps.
    from score import RATE
    music=round(RATE*4096/32000)
    for offset,value in enumerate((42,42,music&255,music>>8,0,0,0,127)):
        reg(0x40+offset,value)
    store(0xf7,0)
    store(10,0)
    reg(0x5c,0)
    reg(0x6c,0x20)
    store(0xf4,0x71)
    loop=0x200+len(code)
    # Report DSP wraps even when the 65C816 is between transfers.
    store(0xf2,0x7c)
    code.extend([0xe4,0xf3,0x28,16,0xf0,8,0xab,10,0xfa,10,0xf7])
    store(0xf3,0)
    # The command range $40..$4b cannot collide with a resident cue.
    # Read port 0 only once so a new transfer cannot become a key-on.
    jumps={}
    code.extend([0xe4,0xf4])
    for command in (0x40,0x44,0x45,0x46,0x47)+(0x48,0x49,0x4a,0x4b):
        code.extend([0x68,command,0xd0,3,0x5f,0,0])
        jumps[command]=len(code)-2
    # Each port sends nonzero directory indices alternating sequence bits.
    for n in range(4):
        if n:code.extend([0xe4,0xf4+n])
        code.extend([0x64,n,0xf0,0])   # read / compare / branch
        patch=len(code)-1
        code.extend([0xc4,n,0x28,0x3f,0xf0,0])      # remember / mask / ignore idle
        silent=len(code)-1
        store(0xf2,n*16+4)
        code.extend([0xc4,0xf3])
        reg(0x4c,1<<n)
        code.extend([0xcd,40,0x1d,0xd0,0xfd])
        for index in (patch,silent):code[index]=len(code)-index-1
    code.extend([0x5f,loop&255,loop>>8])
    def entry(command):
        i=jumps[command]
        code[i:i+2]=pack('<H',0x200+len(code))
    def go(addr):
        code.extend([0x5f,addr&255,addr>>8])
    # Wait for the CPU to restore the four sound tokens before scanning.
    finish=0x200+len(code)
    def ack(command):
        store(0xf4,command)
        code.extend([0xe4,0xf4,0x68,command,0xf0,0xfa])
        go(loop)
    reg(0x5c,0)
    ack(0x43)
    entry(0x45)                             # reset ring
    reg(0x5c,16)
    store(8,0)
    store(9,RING>>8)
    store(10,0)
    store(0xf7,0)
    ack(0x45)
    entry(0x46)
    reg(0x5c,0)
    reg(0x7c,0)
    reg(0x4c,16)
    ack(0x46)
    entry(0x47)
    reg(0x5c,19)
    # Allow DSP key-off to latch before re-enabling resident speech.
    # Music may stay disabled, so no refill is guaranteed to clear KOFF.
    code.extend([0xcd,40,0x1d,0xd0,0xfd])  # MOV X,#40 / DEC X / BNE
    reg(0x5c,16)
    ack(0x47)
    # Only the CPU changes F4. After the command ack the receiver can
    # safely consume F5..F7 together, without reading a partial triplet.
    def receive3():
        code.extend([0x8d,0,0xfa,6,0xf4])
        # One packet holds 24 pairs of three bytes. The CPU alternates
        # $41 and $42, starting with $41 for every packet. Acknowledge
        # only after reading the last byte. The pending store uses A.
        code.extend([0xcd,24])
        repeat=len(code)
        for expected in (0x41,0x42):
            code.extend([0xe8,expected,0x64,0xf4,0xd0,0xfc])
            for port in (0xf5,0xf6,0xf7):
                code.extend([0xe4,port])
                if port==0xf7:store(0xf4,expected)
                code.extend([0xd7,4,0xfc])
        code.extend([0x1d,0xd0,(repeat-len(code)-3)&255])
        code.extend([0xe8,0x43,0x64,0xf4,0xd0,0xfc])
        go(finish)
    for n,addr in enumerate((0x9000,0xbc00)):
        dp=12+n*2
        entry(0x48+n)
        reg(0x5c,1<<n)
        store(dp,0)
        store(dp+1,addr>>8)
        entry(0x4a+n)
        code.extend([0xfa,0xf4,6,0xfa,dp,4,0xfa,dp+1,5])
        code.extend([0xe4,dp,0x60,0x88,144,0xc4,dp,0x90,2,0xab,dp+1])
        receive3()
    entry(0x44)
    code.extend([0xfa,8,4,0xfa,9,5])
    code.extend([0xe4,8,0x60,0x88,144,0xc4,8,0x90,2,0xab,9,
                 0x68,0x80,0xd0,12,0xe4,9,0x68,0xfd,0xd0,6,0x8f,0,8,0x8f,0xf0,9])
    store(6,0x44)
    receive3()
    entry(0x40)
    store(4,overlay&255)
    store(5,overlay>>8)
    store(6,0x40)
    code.extend([0x8d,0])                      # MOV Y,#0
    code.extend([0xfa,6,0xf4])              # acknowledge start
    pair=0x200+len(code)
    code.extend([0xe4,0xf4,0x64,6,0xf0,0xfa,   # wait until sequence changes
                 0x68,0x43,0xf0,0])
    done=len(code)-1
    code.extend([0xc4,6,0xe4,0xf5,0xd7,4,0xfc, # MOV [$04]+Y,A / INC Y
                 0xe4,0xf6,0xd7,4,0xfc,0xd0,2,0xab,5,
                 0xfa,6,0xf4,0x5f,pair&255,pair>>8])
    code[done]=len(code)-done-1
    go(finish)
    if len(code)>1024:raise ValueError("SPC code overlaps directory")
    return code.ljust(1024,bytes(1))


rate=8000
print("SPC sample rate",rate)
# Keep the cue IDs stable. Win and Lose are
# mutually exclusive, so only the larger payload needs room in sound RAM.
resident=bytearray()
results=bytearray()
directory=bytearray(256)
directory[:4]=pack("<HH",RING,RING)
header=[]
sizes={}
ids={}
pages=[bytearray() for _ in range(6)]
stream=[(0,0,0)]*64
for ident,(key,name) in enumerate(cues.items(),1):
    if ident>=64:raise ValueError("Reserved sound token")
    speech=key not in ("Rifle","Para","Blast","Cannon","Rhino","Carbine","WarMiner")
    payload=encode(pcm(name,11025 if speech else rate))
    if key in ("Win","Lose"):
        sizes[key]=len(payload)+(len(payload)&1)
        results.extend(payload)
        if len(payload)&1:results.append(0)
    elif speech:
        unit=not name.startswith(("ceva","csof"))
        addr=0x9000 if unit else 0xbc00
        payload.extend(bytes(-len(payload)%144))
        limit=0xbc00 if unit else RING
        if addr+len(payload)>limit:raise ValueError("Speech exceeds slot: "+key)
        page=next(n for n,p in enumerate(pages) if len(p)+len(payload)<=32768)
        stream[ident]=(len(pages[page]),(216 if os.environ["YR_SIDE"]=="soviet" else 248)+page,len(payload)//144)
        pages[page].extend(payload)
        directory[4*ident:4*ident+4]=pack("<HH",addr,addr)
    else:
        address=DIRECTORY+256+len(resident)
        directory[4*ident:4*ident+4]=pack('<HH',address,address)
        resident.extend(payload)
    ids[key]=ident
    header.append(f'#define SFX_{key} {ident}')
if len(resident)>0x9000-DIRECTORY-256:raise ValueError("Effects exceed sound RAM")
resident.extend(bytes(0x9000-DIRECTORY-256-len(resident)))
(out/"speech.bin").write_bytes(b"".join(p.ljust(32768,b"\0") for p in pages))
(out/"speech.idx").write_bytes(b"".join(pack("<HBB",*s) for s in stream))
print("Streaming speech at 11025 Hz",list(map(len,pages)))
overlay=DIRECTORY+256+len(resident)
if list(sizes)!=["Win","Lose"] or len(results)>32768 or overlay+max(sizes.values())>RING:
    raise ValueError("Sound overlay too large")
for key in sizes:
    n=ids[key]*4
    directory[n:n+4]=pack('<HH',overlay,overlay)
bank=player(rate,overlay)+directory+resident
if not 32768<len(bank)<=RING-512:raise ValueError("APU budget exceeded")
(out/'audio.bin').write_bytes(bank)
(out/'results.brr').write_bytes(results)
(out/'sounds.h').write_text(chr(10).join(header)+chr(10))
(out/'audio.inc').write_text(f'APU_SIZE = {len(bank)}\n'+''.join(
    f'{k.upper()}_ID = {ids[k]}\n{k.upper()}_SIZE = {sizes[k]}\n' for k in sizes))
(out/'overlays.json').write_text(json.dumps({k:[ids[k],sizes[k]] for k in sizes}))
