"""Check linker output against the actual data written into this LoROM."""
from pathlib import Path
from struct import unpack_from
import json
import re
import os
import tempfile

from .banking import ANIMATION, BANK, FIRST, MODULES, RUNTIME, SIZES, SCREENS, MUSIC_FIRST, check_code, music_page, FACTION_BANKS
SECTIONS = {
    "fog": ("fog.bin",512), "hoverTiles": ("hover.bin",9728), "pointerTiles": ("pointers.bin",62*128),
    "ground": ("ground.chr", 24576), "world": ("world.map", 4096),
    "colors": ("colors.bin", 512), "sidebar": ("panel.chr", 16384),
    "units": ("actors.chr", 16384),
    "menuTiles": ("menu.chr",28672), "menuMap": ("menu.map",1792),
    "menuPalette": ("menu.pal",512), "menuPointer": ("pointer.chr",128),
    **{name.lower():(name.lower()+".chr",BANK) for name in ANIMATION},
    "clocks": ("clocks.chr",7*9*384), "resultClips": ("results.brr",None),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_music(track,info):
    """Validate each song relative to its own ring origin, even mid-bank."""
    pages=0
    page=music_page(info["rate"])
    if info["rate"]==11025:
        require(info["title"]["rings"]==109, "Incorrect compact menu loop")
    for stream in (info,info["title"]):
        if pages:
            require(stream["bank"]==128+MUSIC_FIRST+pages and stream["track"]=="drok.wav",
                    "Wrong title music source or bank")
        rings=stream["rings"]
        start=pages*page
        pages+=(rings*3456+page-1)//page
        stop=start+rings*3456
        require(rings>0 and not any(track[stop:pages*page]),"Wrong track size")
        require(all((track[i]&3)==(3 if (i-start)%3456==3447 else 0)
                    for i in range(start,stop,9)),"Invalid DSP loop boundary")
    require(len(track)==pages*page,"Incorrect music allocation")
    return pages,page


def verify(rom, work, mib=4, edges=()):
    require(mib in SIZES and len(rom) == (mib<<20) and
            rom[0x7fd5:0x7fd9] == bytes([0x30,2,(mib*1024).bit_length()-1,6]),
            "Unexpected LoROM size or header")
    complement, checksum = unpack_from("<HH", rom, 0x7fdc)
    require(complement ^ checksum == 65535 and checksum == sum(rom) & 65535,
            "ROM checksum mismatch")
    symbols = {name[1:]: int(addr,16) for _,addr,name in
               (line.split() for line in (work/"game.sym").read_text().splitlines())}
    reset = unpack_from("<H", rom, 0x7ffc)[0]
    require(0x8000 <= reset < 0xffc0 and reset == symbols["reset"], "Invalid reset vector")

    # ca65 uses 24-bit bus addresses. Each LoROM bank maps its upper 32 KiB.
    def compare(label, data):
        addr = symbols[label]
        bank, offset = divmod(addr, 65536)
        require(bank not in (0x7e,0x7f), f"{label} points into WRAM")
        bank &= 0x7f
        require(bank < len(rom)//BANK and offset >= BANK and offset + len(data) <= 65536,
                f"{label} crosses a ROM bank")
        start = bank * BANK + offset - BANK
        require(data and rom[start:start+len(data)] == data, f"Incorrect linked bytes for {label}")

    banks=len(rom)//BANK
    for label,n in (("clocks",banks-2),("resultClips",banks-1)):
        require(symbols[label]>>16==0x80+n, f"{label} outside streaming bank")
    for idx,name in enumerate(ANIMATION,FIRST+len(MODULES)):
        require(symbols[name.lower()]==idx*65536+BANK, "Unexpected animation address")
    compare("outline",(work/"outline.bin").read_bytes())
    pages=0
    buttons=(work/"buttons.bin").read_bytes()
    require(len(buttons)==12128,"Invalid pause buttons")
    compare("buttons",buttons[:12096])
    compare("buttonPalette",buttons[12096:])
    for n,name in enumerate(SCREENS,30):
        data=(work/(name.lower()+".bin")).read_bytes()
        label=name.lower()+"Card"
        require(len(data)==30976 and symbols[label]==(n<<16)+BANK,"Invalid presentation page")
        compare(label,data)
    track=(work/"score.brr").read_bytes()
    info=json.loads((work/"score.json").read_text())
    require(info["rate"] ==11025, "Invalid music rate")
    pages,page=verify_music(track,info)
    for n in range(pages):
        label=f"score{n}"
        require(symbols[label]==((128+MUSIC_FIRST+n)<<16)+BANK,"Wrong stream bank")
        compare(label,track[n*page:(n+1)*page])
    terrain=(work/"terrain.bin").read_bytes()
    directory=(work/"terrain.dir").read_bytes()
    require(len(directory)==12288 and len(terrain)==81920, "Invalid terrain stream")
    for n,label in enumerate(("landDirectory","landFirst","landSecond")):
        require(symbols[label]==((0xf5+n)<<16)+BANK,"Wrong terrain bank")
    compare("landDirectory",directory)
    compare("landFirst",terrain[:BANK])
    compare("landSecond",terrain[BANK:2*BANK])
    compare("landExtra",terrain[2*BANK:])
    require(symbols["landExtra"]==0xf5c000,"Invalid terrain tail")
    compare("scores",(work/"scores.bin").read_bytes())
    for label, (name, size) in SECTIONS.items():
        data = (work / name).read_bytes()
        require(size is None or len(data) == size, f"Unexpected size for {name}")
        compare(label, data)
    require(rom[0x7fc0:0x7fd5].rstrip() == b"SKIRMISH", "Incorrect cartridge title")
    spc = (work/"audio.bin").read_bytes()
    require(BANK < len(spc) <= 0xee00, "APU image exceeds sound RAM allocation")
    compare("audioA", spc[:BANK])
    compare("audioB", spc[BANK:])
    red=work/"soviet"
    for f in ("audio.bin","terrain.bin","terrain.dir","world.map","ground.chr","pointers.bin","sounds.h"):
        require((work/f).read_bytes()==(red/f).read_bytes(),"Non-shared asset "+f)
    for label,name in (("redOutline","outline.bin"),("redColors","colors.bin"),("redUnits","actors.chr"),
                       ("redSidebar","panel.chr"),("redClocks","clocks.chr"),("redHover","hover.bin"),
                       ("redResults","results.brr"),("redButtons","buttons.bin"),("redScores","scores.bin"),
                       ("redLoading","loading.bin"),("redVictory","victory.bin"),("redDefeat","defeat.bin"),
                       ("redPause","pause.bin"),("redRules","rules.bin")):
        compare(label,(red/name).read_bytes())
    compare("alliedRules",(work/"rules.bin").read_bytes())
    compare("speedRows",(work/"speed.chr").read_bytes())
    require(symbols["redIndex"]==symbols["speechIndex"]+256,"Wrong faction speech stride")
    for normal,alternate in (("colors","redColors"),("sidebar","redSidebar"),("units","redUnits"),
                             ("clocks","redClocks"),("hoverTiles","redHover"),("buttons","redButtons")):
        require(symbols[normal]%65536==symbols[alternate]%65536,"Unaligned faction DMA "+normal)
    speech_bytes=0
    for folder,first,index,prefix in ((work,248,"speechIndex","speech"),(red,216,"redIndex","redSpeech")):
        clips=(folder/"results.brr").read_bytes()
        overlays=json.loads((folder/"overlays.json").read_text())
        require(set(overlays)=={"Win","Lose"},"Unexpected overlay directory")
        cursor=0
        require(unpack_from("<HH",spc,1024)==(0xf000,0xf000),"Invalid DSP ring base")
        high=0
        for name in ("Win","Lose"):
            cue,size=overlays[name]
            require(0<cue<64 and size>0 and size%2==0 and cursor+size<=len(clips),
                    f"Bad sound overlay size for {name}")
            start,loop=unpack_from("<HH",spc,1024+4*cue)
            require(start==loop==len(spc)+512, f"Incorrect SPC overlay pointer for {name}")
            payload=clips[cursor:cursor+size]
            if size%9==1 and not payload[-1]:payload=payload[:-1]
            require(payload and len(payload)%9==0 and payload[-9]&1 and not any(v&1 for v in payload[:-9:9]),
                    f"Invalid BRR termination for {name}")
            cursor+=size
            high=max(high,size)
        require(cursor==len(clips) and len(spc)+high<=0xee00,"Invalid sound bank allocation")

        data=(folder/"speech.bin").read_bytes()
        directory=(folder/"speech.idx").read_bytes()
        require(len(directory)==256 and len(data)==6*BANK,"Bad streaming speech directory")
        compare(index,directory)
        for page in range(6):
            label=f"{prefix}{page}"
            require(symbols[label]==((first+page)<<16)+BANK,"Incorrect speech page")
            compare(label,data[page*BANK:(page+1)*BANK])
        require(len(spc)==0x8e00,"Unexpected resident audio size")
        used=[0]*6
        for cue in range(1,34):
            off,bank,count=unpack_from("<HBB",directory,4*cue)
            addr,loop=unpack_from("<HH",spc,1024+4*cue)
            if cue in (4,5,6,7,18,19,21,22,23):
                require(not count and addr==loop and 0x700<=addr<=0x9000,"Bad resident cue")
                continue
            cap=(0x9000,0xbc00) if cue in (1,2,3,17,20,30,31,32,33) else (0xbc00,0xf000)
            size=count*144
            require(addr==loop==cap[0] and 0<size<=cap[1]-addr,"Invalid speech buffer")
            page=bank-first
            require(0<=page<6 and off==used[page] and off+size<=BANK,"Overlapping speech")
            used[page]+=size
            speech_bytes+=size
            start=page*BANK+off
            body=data[start:start+size]
            ends=[i for i in range(0,size,9) if body[i]&1]
            require(len(ends)==1 and not any(body[ends[0]+9:]),"Invalid speech termination")

    spans={}
    for row in (work/"game.map").read_text().splitlines():
        match=re.fullmatch(r"(\w+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+[0-9A-F]+",row)
        if match:
            name,first,last,size=match.groups()
            require(first[:2]==last[:2] and int(last,16)-int(first,16)+1==int(size,16),
                    f"Segment {name} crosses a bank")
            if name in MODULES:require(int(first,16)==BANK,"Unexpected code origin")
            if name=="CODE":require(int(first,16)==RUNTIME,"Unexpected runtime origin")
            spans[name]=int(size,16)
    require(edges and "CODE" in spans,"Missing program bank directory")
    check_code(rom,symbols,spans,edges)

    used=sum(v for k,v in spans.items() if k not in ("ZEROPAGE","BSS","SHARED","DATA"))
    used+=spans["CODE"]*(len(MODULES)-1)
    report={}
    def budget(label,used,capacity):
        require(0<=used<=capacity,label+" overflow")
        report[label]=dict(used=used,capacity=capacity,free=capacity-used)
        print(f"    {label:19} {used:>9,} / {capacity:>9,} bytes   {capacity-used:>9,} free")
    print(f"  {mib} MiB LoROM, checksum {checksum:04X}, {len(edges)} verified cross-bank routes")
    budget("ROM payload",used,len(rom))
    budget("Boot + constants",spans["HARDWARE"]+spans["RODATA"],BANK-64)
    for n,module in enumerate(MODULES,FIRST):
        budget(f"${n:02X} {module}",spans[module],RUNTIME-BANK)
    budget("Runtime per bank",spans["CODE"],65536-RUNTIME)
    budget("Direct page",spans["ZEROPAGE"],256)
    # Battery snapshots cover low WRAM up to (but excluding) $1A00.
    require(symbols["runtimeStart"]==symbols["_field"] and not symbols["runtimeStart"]%2,
            "Unaligned or incomplete save payload")
    budget("Low WRAM globals",spans["SHARED"]+spans.get("DATA",0),0x1800)
    budget("Simulation WRAM",spans["BSS"],0x6000)
    # VRAM maps occupy $3000-$3fff (word addresses), including unused
    # entries. Streamed OBJ slots reuse tile storage in the 16 KiB atlas.
    video=sum(SECTIONS[name][1] for name in ("ground","sidebar","units"))
    budget("VRAM reserved",video+8192,65536)
    budget("APU + overlay",len(spc)+0x6000,0xee00)
    budget("Music ring",3456,0x1000)
    for name in ANIMATION:
        budget(name+" frames",spans[name],BANK)
    budget("Tables + menus",spans["LOOKUP"],BANK)
    budget("Skirmish setup",spans["SETUP"],BANK)
    budget("Graphics stream",spans["GRAPHICS"],BANK)
    budget("Sound stream",spans["VOICES"],BANK)
    free=banks-FIRST-len(MODULES)-len(ANIMATION)-4
    budget("Streamed speech",speech_bytes,12*BANK)
    budget("Soviet banks",sum(spans[k] for k in FACTION_BANKS),len(FACTION_BANKS)*BANK)
    budget("Terrain stream",sum(spans['LAND'+str(n)] for n in range(3)),3*BANK)
    free-=9+len(FACTION_BANKS)
    if pages:
        budget("Interludes",sum(spans[k] for k in SCREENS),len(SCREENS)*BANK)
        budget("Music",len(track),pages*BANK)
        free-=pages+len(SCREENS)
    print(f"    {free} whole bank{'s' if free!=1 else ''} unused. Linked banks verified.",flush=True)
    return report


def save_atomic(output, rom):
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as f:
        pending = Path(f.name)
        try:
            f.write(rom)
            f.flush()
            os.fsync(f.fileno())
            require(pending.read_bytes() == rom, "ROM readback failed")
            os.replace(pending, output)
        finally:
            pending.unlink(missing_ok=True)
