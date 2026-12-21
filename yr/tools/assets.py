from pathlib import Path
import json,base64
from PIL import Image,ImageDraw
folder=Path('build/assets')
images=json.loads((folder/'images.json').read_text())
models=json.loads((folder/'models.json').read_text())
import re,colorsys,os
def teamrgb(team):
    rules=(folder/'rulesmd.ini').read_text('latin1')
    name=('DarkBlue','DarkRed')[(team-1) ^ (os.environ.get('YR_SIDE')=='soviet')]
    hsv=re.search(r'^'+name+r'=([0-9,]+)',rules,re.M)[1]
    return tuple(round(v*255) for v in colorsys.hsv_to_rgb(*(int(n)/255 for n in hsv.split(','))))
def pal(name,team=None):
    p=(folder/(name+'.pal')).read_bytes()
    colors=[tuple(int(c*255/63) for c in p[i:i+3]) for i in range(0,len(p),3)]
    if team:
        tint=teamrgb(team)
        for i in range(16,32):
            colors[i]=tuple(round(v*colors[i][0]/255) for v in tint)
    return colors
def img(name,palette='uniturb',team=None,frame=0):
    W,H,x,y,w,h,src=images[name+'_'+str(frame)]
    data=base64.b64decode(src)
    p=pal(palette,team)
    sprite=Image.new('RGBA',(w,h))
    sprite.putdata([(*p[i],255 if i else 0) for i in data])
    out=Image.new('RGBA',(W,H))
    out.paste(sprite,(x,y))
    return out
