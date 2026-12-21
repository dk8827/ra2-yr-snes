"""Transcode selected YR ADPCM cues, for the SNES BRR sample bank."""
from pathlib import Path
import os
from struct import pack,unpack
from subprocess import check_output
from array import array
out=Path('build')
folder=out/'assets'
cues = dict(Select='vgrasea', Move='vgramoa', Attack='vgraata', Cannon='vgriatta',
            Blast='gexp14a', Win='ceva013', Lose='ceva023', Complete='ceva048',
            Funds='ceva050', Cancel='ceva051', Building='ceva052', Power='ceva053',
            Hold='ceva056', Ready='ceva062', Invalid='ceva063', Lost='ceva064',
            Bags='igidepa', Rifle='igiat1a', Para='igiat2a', Infantry='igisea')
if os.environ.get("YR_SIDE")=="soviet":
    cues={key:value.replace("ceva","csof") for key,value in cues.items()}
    cues.update(Select="vgrssea", Move="vgrsmoa", Attack="vgrsata", Infantry="iconsea")
cues.update(Rhino="vrhiatta", Carbine="iconatta", WarMiner="vwaratta")
voice = "csof" if os.environ.get("YR_SIDE")=="soviet" else "ceva"
for key,n in (("UnderAttack",54),("Primary",55),("Repair",57),("Sold",58),("Captured",72),("Promoted",79)):
    cues[key]=f"{voice}{n:03}"
if voice=="ceva":
    cues.update(March="igimoa",Assault="igiata",Miner="vchrsea",SelectAlt="vgraseb")
else:
    cues.update(March="iconmoa",Assault="iconata",Miner="vwarsea",SelectAlt="vgrsseb")


def pcm(name,rate):
    if name.startswith(('ceva','csof')):
        wav=(folder/(name+'.wav')).read_bytes()
    else:
        data=(folder/(name+'.ima')).read_bytes()
        fmt=pack('<HHIIHHHH',17,1,22050,11178,512,4,2,1017)
        body=b'WAVEfmt '+pack('<I',len(fmt))+fmt+b'data'+pack('<I',len(data))+data
        wav=b'RIFF'+pack('<I',len(body))+body
    raw=check_output(['ffmpeg','-loglevel','fatal','-i','pipe:0','-ar',str(rate),'-ac','1','-f','s16le','pipe:1'],input=wav)
    a=array('h',raw)
    if name in ("vgriatta","vrhiatta","iconatta","vwaratta","gexp14a"):
        a=a[:int(rate*.70)]
        for k in range(1,601):a[-k]=int(a[-k]*k/600)
    peak=max(map(abs,a))
    active=[i for i,v in enumerate(a) if abs(v)>peak*.006]
    return [int(v*25000/peak) for v in a[max(0,active[0]-250):active[-1]+300]]
def encode(a):
    # Test the independent and first-order BRR filters against decoded samples.
    a=a+[0]*(-len(a)%16+16)
    result=bytearray()
    last=0
    for i in range(0,len(a),16):
        best=None
        for filt in (0,1):
            block=a[i:i+16]
            def predict(x):return x+(-x//16) if filt else 0
            residual=max(abs(v-predict(w)) for w,v in zip([last]+block,block))
            shift=max(0,min(12,(residual//7).bit_length()-1))
            for r in range(shift,min(12,shift+2)+1):
                prev=last
                error=0
                seq=[]
                for v in block:
                    pred=predict(prev)
                    q=max(-8,min(7,round((v-pred)/(1<<r))))
                    prev=pred+((q<<r)&~1)
                    if abs(prev)>31000:error+=10**12
                    error+=(v-prev)**2
                    seq.append(q&15)
                candidate=(error,r*16+4*filt,seq,prev)
                if best is None or candidate[0]<best[0]:best=candidate
        _,header,seq,last=best
        result.append(header+int(i+16==len(a)))
        result.extend((x<<4)|y for x,y in zip(seq[::2],seq[1::2]))
    return result
