"""Pack the installed battlefield and menu tracks into integral DSP rings and LoROM pages."""
from array import array
from pathlib import Path
import json
import re
import struct
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from builder.banking import MUSIC_FIRST, SECOND, music_page

RING=3456
RATE=11025
PAGE=music_page(RATE)
SAMPLES=RING//9*16
MENU_RINGS=109
out=Path("build")


def encode(pcm,limit,*,loop=False):
    # Reset prediction at each ring. Only the last block
    # of each hardware loop sets END and LOOP, even across song repeats.
    count=min(len(pcm),limit*PAGE//RING*SAMPLES)
    if loop and (count!=len(pcm) or count%SAMPLES):
        raise ValueError("Menu loop must fit in complete DSP rings")
    if count<2*RING:raise ValueError("Music input too short")
    peak=max(map(abs,pcm[:count]))
    if not peak:raise ValueError("Silent music input")
    gain=26000/peak
    result=bytearray()
    prev=0
    for pos in range(0,count,16):
        block=[int(v*gain) for v in pcm[pos:pos+16]]
        if not loop and pos+RATE>count:
            block=[v*(count-pos)//RATE for v in block]
        block.extend([0]*(16-len(block)))
        shift=max(1,(max(map(abs,block))//7).bit_length())
        # Compare closed-loop DSP filter 1 against a direct block. Keep
        # the decoded (even-valued) history, including across a bank.
        unit=1<<shift
        q=[max(-8,min(7,(v+unit//2)>>shift)) for v in block]
        last=q[-1]*unit
        header=shift<<4
        if len(result)%RING:
            peak=max(abs(v-(w+(-w//16))) for w,v in zip([prev]+block,block))
            r=min(12,max(1,(peak//7).bit_length()))
            if r<=shift:
                error=sum((v-a*unit)**2 for v,a in zip(block,q))
                pred=prev
                alt=[]
                for v in block:
                    pred+=-pred//16
                    a=max(-8,min(7,(v-pred+(1<<(r-1)))>>r))
                    pred+=a<<r
                    error-=(pred-v)**2
                    if error<=0 or abs(pred)>31000:break
                    alt.append(a)
                if len(alt)==16:q,last,header=alt,pred,(r<<4)|4
        prev=last
        result.append(header)
        q=[v&15 for v in q]
        result.extend((x<<4)|y for x,y in zip(q[::2],q[1::2]))
    result.extend(bytes(-len(result)%RING))
    for i in range(RING-9,len(result),RING):result[i]|=3
    return result


def menu_track(ini):
    # Fetch_Main_Menu_Theme selects INTRO. Its Sound field points to
    # the expansion WAV, distinct from the base game's intro.aud.
    section=re.search(r"^\[INTRO\]\s*$([^\[]*)",ini.decode("latin1"),re.M|re.I)
    if not section or not re.search(r"^Sound\s*=\s*Drok\s*(?:;.*)?$",section[1],re.M|re.I):
        raise ValueError("Unsupported main menu theme in thememd.ini")
    return "drok.wav"


def decode(source,rate=RATE):
    raw=subprocess.check_output(["ffmpeg","-loglevel","fatal","-i",source,
        "-ac","1","-ar",str(rate),"-f","s16le","-"])
    pcm=array("h",raw)
    if sys.byteorder=="big":pcm.byteswap()
    return pcm


def menu_loop(source):
    # Drok's opening spans 96 beats at 95 BPM. Fit the downbeat to
    # 109 hardware rings (0.18% slower) without appending silent blocks.
    count=MENU_RINGS*SAMPLES
    pcm=decode(source,round(count*95/(96*60)))[:count]
    if len(pcm)!=count:raise ValueError("Incomplete Drok loop")
    # Declick the splice over ~12 ms. Preserve the attack on restart.
    for i in range(128):
        pcm[-1-i]=pcm[-1-i]*i//128
    return pcm


def build():
    name="intro.aud"
    assets=out/"assets"
    source=assets/name
    # Westwood AUD carries compressed and decoded byte counts. Some
    # ffmpeg versions report an I/O diagnostic at the normal end of AUD.
    with source.open("rb") as f:
        hz,packed,decoded,flags,codec=struct.unpack("<HIIBB",f.read(12))
    if not hz or (flags,codec)!=(2,99) or packed+12!=source.stat().st_size:
        raise ValueError("Invalid mono ADPCM track")
    pcm=decode(source)
    if abs(len(pcm)*2-decoded*RATE/hz)>4:
        raise ValueError("Incomplete soundtrack decode")
    capacity=SECOND-MUSIC_FIRST
    if len(pcm)>(capacity-2)*PAGE//RING*SAMPLES:
        raise ValueError("Full battlefield music does not fit")
    track=encode(pcm,capacity-2)
    rounds=len(track)//RING
    track.extend(bytes(-len(track)%PAGE))
    first=len(track)//PAGE

    title=menu_track((assets/"thememd.ini").read_bytes())
    title_pcm=menu_loop(assets/title)
    menu=encode(title_pcm,capacity-first,loop=True)
    loops=len(menu)//RING
    track.extend(menu)
    track.extend(bytes(-len(track)%PAGE))
    banks=len(track)//PAGE
    (out/"score.brr").write_bytes(track)
    info=dict(track=name,rings=rounds,rate=RATE,
              title=dict(track=title,rings=loops,bank=128+MUSIC_FIRST+first))
    (out/"score.json").write_text(json.dumps(info))
    lines=[f"SCORE_PAGE = {PAGE}", f"SCORE_RATE = {RATE}",
           f"SONG_RINGS = {rounds}",f"SONG_BANK = {128+MUSIC_FIRST}",
           f"TITLE_RINGS = {loops}",f"TITLE_BANK = {info['title']['bank']}"]
    for n in range(banks):
        lines.extend([f'.segment "TRACK{n}"',f'score{n}: .incbin "build/score.brr",{PAGE*n},{PAGE}'])
    (out/"score.inc").write_text("\n".join(lines)+"\n")
    print(f"Score {name}, {rounds} DSP loops across {first} banks, {rounds*6144/RATE:.1f}s")
    print(f"Title {title}, {loops} DSP loops across {banks-first} banks, {loops*6144/RATE:.1f}s")


if __name__=="__main__":
    build()
