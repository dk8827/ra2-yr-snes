"""Keep cc65 data pointers near. Route program control between LoROM banks."""
import json
import re
from struct import pack

BANK=0x8000
RUNTIME=0xf800
MODULES=("RENDER","COMBAT","MOTION","ECONOMY","HOUSE","ARSENAL")
FIRST=5
ANIMATION=tuple(f"VIEW{i}" for i in range(17))
SIZES=(4,)
SCREENS=("TITLE","LOADING","VICTORY","DEFEAT","PAUSE")
MUSIC_FIRST=30+len(SCREENS)
LAND_PAGES=3
SECOND=88
FACTION_BANKS=tuple(f"REDTALK{i}" for i in range(6))+(
    "REDRULES","REDART","REDUI","REDVOICE","REDLOOKUP","REDLOAD","REDWIN","REDLOSS","REDPAUSE")


def pair_rules(work,red):
    """Derive both choices from the converted rule values. Host checks
    still see their own constant values when compiling each reference."""
    paths=(work/"profile.h",red/"profile.h")
    sources=[p.read_text() for p in paths]
    for key in ("SOVIET_PLAYER","TEAM_SIZE","PLANT_FULL","CPU_PLANT"):
        pattern=re.compile(r"^#define "+key+r" (\d+)$",re.M)
        a,b=[pattern.search(s)[1] for s in sources]
        value="playerSide" if key=="SOVIET_PLAYER" else f"(playerSide ? {b} : {a})"
        for i in range(2):
            sources[i]=pattern.sub(lambda m:f"#ifdef __CC65__\n#define {key} {value}\n#else\n{m[0]}\n#endif",sources[i])
    for path,text in zip(paths,sources):path.write_text(text)


def combine_views(work,red):
    """Both frame directories refer to the same indivisible DMA rectangles."""
    frames=[]
    for directory in (work,red):
        sizes=json.loads((directory/"frames.json").read_text())
        with (directory/"frames.bin").open("rb") as f:
            items=[f.read(size) for size in sizes]
            if f.read(1) or list(map(len,items))!=sizes:
                raise ValueError("Invalid frame catalog")
        frames.append(items)
    if len(frames[0])!=len(frames[1]):raise ValueError("Different frame counts")
    atlas=[bytearray() for _ in ANIMATION]
    addresses={}
    # Stable first-fit decreasing keeps whole frames within a single bank.
    for blob in sorted(set(frames[0]+frames[1]),key=lambda data:(-len(data),data)):
        n=next((i for i,page in enumerate(atlas) if len(page)+len(blob)<=BANK),None)
        if n is None:raise ValueError("Animation bank overflow")
        addresses[blob]=(FIRST+len(MODULES)+n,BANK+len(atlas[n]))
        atlas[n].extend(blob)
    for directory,items in zip((work,red),frames):
        with (directory/'vehicles.h').open('a') as header:
            for i,spec in enumerate(('char viewBank','int viewSource')):
                values=','.join(hex(addresses[blob][i]) for blob in items)
                print('static const unsigned '+spec+'[]={'+values+'};',file=header)
    with (work/'views.inc').open('w') as asm:
        for key,data in zip(ANIMATION,atlas):
            name=key.lower()
            (work/(name+'.chr')).write_bytes(data.ljust(BANK,b'\0'))
            print(f'.segment "{key}"\n.export {name}\n{name}: .incbin "build/{name}.chr"',file=asm)
    print("Shared atlas",len(addresses),"rectangles,",sum(map(len,atlas)),"bytes",flush=True)


def shared_core(work,red):
    """Link one simulation. Compile both table orders and reject code drift.

    cc65 emits literal arrays into RODATA. The 65816 copies the chosen
    image over the same WRAM addresses before entering game code.
    """
    def split(directory):
        code=[]
        shape=[]
        data=bytearray()
        literal=False
        for line in (directory/'core.s').read_text().splitlines():
            if line.startswith(".segment"):
                literal='"RODATA"' in line
            if literal and line.strip() and not line.startswith(".segment") and not line.endswith(":"):
                m=re.fullmatch(r"\s*\.(byte|word)\s+\$([0-9A-Fa-f]+)",line)
                if not m:raise ValueError("Nonliteral near data: "+line)
                width=1 if m[1]=="byte" else 2
                data.extend(int(m[2],16).to_bytes(width,'little'))
                shape.append(width)
            else:
                if literal:shape.append(line)
                code.append(line)
        return code,shape,data
    code,shape,allied=split(work)
    other,layout,soviet=split(red)
    if code!=other or shape!=layout or len(soviet)!=len(allied) or not soviet:
        raise ValueError("Faction converters disagree on shared code or table layout")
    (work/"rules.bin").write_bytes(allied)
    (red/"rules.bin").write_bytes(soviet)
    src=(work/"core.s").read_text()
    start=re.search(r'^\.segment\s+"RODATA"',src,re.M).end()
    return src[:start]+"\n.export alliedRules\nalliedRules:"+src[start:]



def music_page(rate):
    # Compact music may cross a bank mid-ring. Keep each port burst
    # contiguous so the uploader never reads past the end of a bank.
    if rate!=11025:raise ValueError("Unsupported music rate")
    return BANK//144*144


def layout(work, template, mib):
    if mib not in SIZES:
        raise ValueError("Unsupported LoROM capacity")
    banks=mib*32
    memory=[]
    segments=[]
    for idx,name in enumerate(MODULES,FIRST):
        memory.append(f" B{idx}: start=$8000, bank={128+idx}, size=$8000, type=ro, file=%O, fill=yes, fillval=$ff;")
        segments.append(f" {name}: load=B{idx},type=ro;")
    # The same near runtime addresses work from every program bank.
    segments.append(f" CODE: load=B{FIRST},type=ro,start=${RUNTIME:x};")
    for n,name in enumerate(ANIMATION,FIRST+len(MODULES)):
        memory.append(f" {name}: start=${n:02x}8000, size=$8000, type=ro, file=%O, fill=yes;")
        segments.append(f" {name}: load={name},type=ro;")
    # A far table bank keeps large lookup tables out of the CPU's
    # 32 KiB mirror. Assembly readers take a 16-bit offset in A/X.
    bank=FIRST+len(MODULES)+len(ANIMATION)
    memory.append(f" TABLES: start=${128+bank:02x}8000, size=$8000, type=ro, file=%O, fill=yes;")
    segments.append(" LOOKUP: load=TABLES,type=ro;")
    memory.append(f" MENU: start=${bank+1:02x}8000, size=$8000, type=ro, file=%O, fill=yes;")
    segments.append(" SETUP: load=MENU,type=ro;")
    for n,name in enumerate(SCREENS,30):
        memory.append(f" {name}: start=${n:02x}8000, size=$8000, type=ro, file=%O, fill=yes;")
        segments.append(f" {name}: load={name},type=ro;")
    score=work/"score.brr"
    pages,tail=divmod(score.stat().st_size,music_page(11025)) if score.exists() else (0,0)
    if tail or pages>SECOND-MUSIC_FIRST:raise ValueError("Music exceeds allocation")
    def region(index,names,end):
        for i,name in enumerate(names,index):
            memory.append(f" {name}: start=${128+i:02x}8000, size=$8000, type=ro, file=%O, fill=yes;")
            segments.append(f" {name}: load={name},type=ro;")
        gap=end-index-len(names)
        if gap<0:raise ValueError("Bank allocation overlaps")
        if gap:
            memory.append(f" PAD{index}: start=0, size=${gap*BANK:x}, type=ro, file=%O, fill=yes, fillval=$ff;")
    land=LAND_PAGES
    voices=6
    region(MUSIC_FIRST,[f"TRACK{i}" for i in range(pages)],SECOND)
    region(SECOND,FACTION_BANKS,0x75)
    for n in range(land):
        memory.append(f" LAND{n}: start=${0xf8-land+n:02x}8000, size=$8000, type=ro, file=%O, fill=yes;")
        segments.append(f" LAND{n}: load=LAND{n},type=ro;")
    for n in range(voices):
        memory.append(f" TALK{n}: start=${0xf8+n:02x}8000, size=$8000, type=ro, file=%O, fill=yes;")
        segments.append(f" TALK{n}: load=TALK{n},type=ro;")
    for n,name in enumerate(("GRAPHICS","VOICES"),banks-2):
        # Use the high bus mirror, including $FE/$FF at 4 MiB. Low
        # addresses $7E/$7F belong to WRAM on the console.
        memory.append(f" {name}: start=${0x80+n:02x}8000, size=$8000, type=ro, file=%O, fill=yes;")
        segments.append(f" {name}: load={name},type=ro;")
    config=template.read_text()
    if any(config.count(tag)!=1 for tag in ("# BANK MEMORY","# BANK SEGMENTS")):
        raise ValueError("Incomplete bank layout template")
    config=config.replace("# BANK MEMORY","\n".join(memory))
    (work/"lorom.cfg").write_text(config.replace("# BANK SEGMENTS","\n".join(segments)))
    (work/"capacity.inc").write_text(f"ROM_EXPONENT = {(mib*1024).bit_length()-1}\n")


def route(source):
    """Handle the direct-call subset of the pinned 65C02 backend.

    A caller-local stub keeps instruction lengths and conditional/tail
    jumps intact. JSL and RTL preserve A/X/Y, flags and the software stack.
    The callee still sees an ordinary two-byte JSR return address.
    """
    segments=re.compile(r'^\.segment\s+"(\w+)"')
    proc=re.compile(r'^\.proc\s+(_\w+): near$')
    call=re.compile(r'\b(?:jsr|jmp|jcc|jcs|jeq|jne|jmi|jpl|jvc|jvs)\s+(_\w+)$')
    lines=source.splitlines()
    owner={}
    segment=None
    for line in lines:
        if m:=segments.match(line):
            segment=m[1]
        if line.startswith(".proc"):
            m=proc.match(line)
            if not m or segment not in MODULES:
                raise ValueError("Unassigned cc65 function: "+line)
            owner[m[1]]=segment
    if not owner:
        raise ValueError("No cc65 functions found")
    edges=set()
    segment=None
    for index,line in enumerate(lines):
        if m:=segments.match(line):
            segment=m[1]
        if line.lstrip().startswith((".addr", ".word", ".dword", ".byte", ".faraddr")):
            if any(name in owner for name in re.findall(r'\b_\w+',line)):
                raise ValueError("Code table is not bank-safe: "+line)
        if line.lstrip().startswith((".", ";")):
            continue
        if m:=call.search(line):
            target=m[1]
            if target=="_scoreAt" and segment=="COMBAT":
                continue  # Handwritten near reader in console.s, in the same bank.
            if target not in owner or segment not in MODULES:
                raise ValueError("Unknown cc65 call: "+line)
            if segment!=owner[target]:
                edges.add((segment,target))
                lines[index]=line[:m.start(1)]+"via"+segment+target
        elif any(name in owner for name in re.findall(r'\b_\w+',line)) or "callptr" in line:
            raise ValueError("Indirect code pointer is not bank-safe: "+line)
    for name in sorted({target for _,target in edges}):
        label="enter"+name
        lines.extend([f'.segment "{owner[name]}"',f'.export {label}, impl{name}',f'impl{name} = {name}',f'{label}:',
                      '    jsr '+name,'    .byte $6b ; RTL'])
    for caller,name in sorted(edges):
        label="via"+caller+name
        lines.extend([f'.segment "{caller}"',f'.export {label}',f'{label}:',
                      '    .byte $22 ; JSL','    .word enter'+name,
                      f'    .byte .lobyte(.bank(enter{name}))','    rts'])
    return "\n".join(lines)+"\n",[(caller,owner[name],name) for caller,name in sorted(edges)]


def link(work, template, mib):
    layout(work,template,mib)
    code,edges=route(shared_core(work,work/"soviet"))
    (work/"banks.s").write_text(code)
    return edges


def mirror(rom):
    data=bytearray(rom)
    if len(rom)<(FIRST+len(MODULES))*BANK:
        raise ValueError("Truncated program banks")
    start=FIRST*BANK+RUNTIME-BANK
    runtime=data[start:(FIRST+1)*BANK]
    if len(runtime)!=65536-RUNTIME:
        raise ValueError("Missing cc65 runtime")
    for n in range(FIRST+1,FIRST+len(MODULES)):
        offset=n*BANK+RUNTIME-BANK
        if data[offset:(n+1)*BANK]!=b'\xff'*len(runtime):
            raise ValueError("Module overlaps reserved runtime")
        data[offset:(n+1)*BANK]=runtime
    return data


def check_code(rom,symbols,spans,edges):
    def check(ok,msg):
        if not ok:raise ValueError(msg)
    def code(module,address,size):
        start=(FIRST+MODULES.index(module))*BANK+address-BANK
        check(BANK<=address and address+size<=BANK+spans[module],"Invalid "+module+" address")
        return rom[start:start+size]
    runtime=rom[FIRST*BANK+RUNTIME-BANK:(FIRST+1)*BANK]
    for n,module in enumerate(MODULES,FIRST):
        check(0<spans[module]<=RUNTIME-BANK and rom[n*BANK+RUNTIME-BANK:(n+1)*BANK]==runtime,
              "Invalid runtime or code overlap in "+module)
    for caller,callee,name in edges:
        out=symbols["via"+caller+name]
        entry=symbols["enter"+name]
        check(code(caller,out,5)==pack("<BHBB",0x22,entry,128+FIRST+MODULES.index(callee),0x60),
              "Invalid long call to "+name)
        stub=code(callee,entry,4)
        check(stub==pack("<BHB",0x20,symbols["impl"+name],0x6b),"Invalid long return from "+name)
        code(callee,int.from_bytes(stub[1:3],"little"),1)
    for entry,calls in (("openMap",1),("frame",2)):
        bridge=symbols[entry+"Bridge"]
        check(code("RENDER",bridge,4)==pack("<BHB",0x20,symbols["_"+entry],0x6b)
              and rom[:symbols["hardwareEnd"]-BANK].count(pack("<BHB",0x22,bridge,128+FIRST))==calls,
              "Invalid hardware call to "+entry)
