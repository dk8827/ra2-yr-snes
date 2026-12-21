"""Build independent landscape, actor and sidebar banks from local PC artwork."""
from assets import *
import terrain
from formats import font_rows, fit_strokes
from convert import rgb15, tiles, planes, word
from PIL import ImageEnhance,ImageFilter
from functools import lru_cache
from math import sin, cos, pi, ceil
import struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'builder'))
from profile import PLAYABLE_ROWS, TREES, ORE, PLAYER, ini

out=Path('build')
BLACK=(0,0,0)
WHITE=img('pips.shp','palette',frame=3).getpixel((8,8))[:3]
GREEN,YELLOW,RED=[img('pips.shp','palette',frame=i).getpixel((8,8))[:3] for i in (1,2,4)]
resize=Image.Resampling.LANCZOS
def scale(a,w,h):
    return a.resize((w,h),resize)

def fit(a,w,h):
    if not a.getbbox():raise ValueError('Missing pixels')
    a=a.crop(a.getbbox())
    r=min(w/a.width,h/a.height)
    return scale(a,max(1,round(a.width*r)),max(1,round(a.height*r)))

def colors(a,n):
    p=a.convert('RGB').quantize(n).getpalette()
    return [tuple(p[j:j+3]) for j in range(0,n*3,3)]

def indexed(a,p):
    ref=Image.new('P',(1,1))
    ref.putpalette(bytes(v for c in p for v in c))
    return a.convert('RGB').quantize(palette=ref,dither=Image.Dither.NONE)

def ground_tiles(ground,outside):
    """Separate foliage from paving and asphalt. Pick the lower error for each block."""
    from PIL import ImageChops, ImageStat
    # Sample original materials, including lane paint and the shadow end of
    # the range. Sydney formerly used only the grass palette for the entire map.
    def material(names,count):
        samples=[]
        for name in names:
            for n in range(64):
                if name+'.urb_'+str(n) not in images:break
                a=img(name+'.urb','isourb',frame=n)
                if name.startswith('tree'):a=fit(a,38,46)
                else:a=scale(a,34,18)
                samples.extend(p[:3] for p in a.get_flattened_data() if p[3]>=128)
        strip=Image.new('RGB',(len(samples),1))
        strip.putdata(samples)
        return colors(strip,count)
    # Keep pavement shared so concrete meets both banks at the same shade.
    # Soil would otherwise collapse to one flat brown on the custom maps.
    paving=material(('clear01',),4)
    natural=(material(('green01','green01a'),4)+material(('ruff01',),3)
             +material(('tree01','tree03'),4))
    roads=sorted({key.split('.')[0] for key in images if key.startswith('proad')})
    asphalt=material(roads,10)
    # Keep a shadow tone for the darkest Sydney asphalt and tree boundaries.
    darkest=min(asphalt,key=sum)
    shadow=tuple(round(v*.66) for v in darkest)
    banks=[[BLACK]+paving+natural,[BLACK]+paving+asphalt+[shadow]]
    # Index 0 is reserved for unexplored terrain. Evaluate the colours that
    # the PPU will actually display after the 5-bit round trip.
    variants=[]
    for bank in banks:
        tile=indexed(ground,bank[1:]).point([min(15,i+1) for i in range(256)])
        tile.putpalette(bytes((v>>3)*255//31 for c in bank for v in c))
        error=ImageChops.difference(ground,tile.convert('RGB'))
        # Cut after quantization. Palette matching must never turn void
        # into dark grass, and the clip must cut through partial tiles.
        tile.paste(0,mask=outside)
        variants.append((tile,error))
    cells={}
    for y in range(0,512,16):
        for x in range(0,1024,16):
            box=x,y,x+16,y+16
            bank=min(range(2),key=lambda j:sum(ImageStat.Stat(variants[j][1].crop(box)).sum2))
            cells[x,y]=variants[bank][0].crop(box).tobytes(),bank
    return cells,banks


def landscape():
    # Repeat ground subtiles, not complete map screenshots. Each board coordinate
    # projects to the centre of a 32 x 16 diamond and has an independent occupant.
    ground=Image.new('RGB',(1024,512))
    patterns={}
    for name in ('green01','green01a','ruff01','clear01','proad01','proad02','proad03'):
        count=9 if name=='proad03' else 3 if name.startswith('p') else 1
        for n in range(count):
            a=img(name+'.urb','isourb',frame=n)
            patterns[name,n]=scale(a,34,18)
    for s in range(-1,66):
        for x in range(-18,52):
            y=s-x
            n=0
            if 14<=y<=16 and 14<=x<=16:name,n='proad03',(y-14)*3+x-14
            elif 14<=y<=16:name,n='proad01',y-14
            elif 14<=x<=16:name,n='proad02',x-14
            elif x in (13,17) or y in (13,17):name='clear01'
            elif (x-7)**2+(y-24)**2<15 or (x-24)**2+(y-7)**2<15:name='clear01'
            elif any((x-u)**2+(y-v)**2<=4 for u,v in ORE[::6]):name='ruff01'
            else:name=('green01','green01a')[((x*31+y*17)^(x*y>>2))&1]
            a=patterns[name,n]
            ground.paste(a,((31+x-y)*16-17,s*8-9),a)
    for x,y in TREES:
        a=fit(img('tree%02d.urb'%((1,3)[(x+y)%2]),'isourb'),38,46)
        ground.paste(a,((31+x-y)*16-a.width//2,(x+y)*8-a.height+8),a)
    ground=ground.filter(ImageFilter.UnsharpMask(radius=.7,percent=30,threshold=9))
    outside=Image.frombytes('L',ground.size,terrain.outside_mask(PLAYABLE_ROWS))
    cells,banks=ground_tiles(ground,outside)
    # Scale before clipping so the black border cannot bleed into playable
    # radar samples and turn them black during palette matching.
    radar=radar_image(ground)
    ground.paste(BLACK,mask=outside)
    slots,chars=terrain.stream(cells,lambda bits:planar(Image.frombytes("P",(16,16),bits)),out)
    sheet=Image.new('P',(128,384))
    for bits,i in chars.items():
        sheet.paste(Image.frombytes('P',(16,16),bits),(i%8*16,i//8*16))
    maps=bytearray(4096)
    for ((x,y),(bits,bank)),i in zip(cells.items(),slots,strict=True):
        pos=x//512*1024+y//16*32+(x//16)%32
        # Ground patterns never use vertical flips. Mark clipped blocks so
        # paint can skip the generic fog fringe over empty space.
        clip=0x8000 if 0 in bits else 0
        maps[pos*2:pos*2+2]=word(clip+bank*1024+terrain.character(i))
    # Fade into the unexplored half of a partially scouted sector.
    # Dither a dark terrain colour, never samples of the hidden map.
    dark=min(range(1,16),key=lambda j:sum(banks[0][j]))
    for j in range(3):
        tile=Image.new("P",(16,16))
        for yy in range(16):
            for xx in range(16):
                dist=(xx,yy,min(xx,yy))[j]
                if (xx*11+yy*7+(xx^yy)*3)%37<22-2*dist:tile.putpixel((xx,yy),dark)
        sheet.paste(tile,(80+16*j,368))
    fog=bytearray()
    for row in range(4):
        for col in range(4):
            q=(row//2)*2+col//2
            for mask in range(16):
                horizontal=col in (1,2) and (mask&(1<<(q^1)))
                vertical=row in (1,2) and (mask&(1<<(q^2)))
                pattern=750 if horizontal and vertical else 746 if horizontal else 748 if vertical else 0
                if horizontal and col==1:pattern|=0x4000
                if vertical and row==1:pattern|=0x8000
                fog.extend(word(pattern))
    (out/"fog.bin").write_bytes(fog)
    print('Terrain blocks', len(chars))
    (out/'ground.chr').write_bytes(b''.join(planes(t) for x,y,t in tiles(sheet)))
    (out/'world.map').write_bytes(maps)
    return ground,banks,radar

# Five source views plus horizontal reflection cover the eight headings.
# The last diagonal is NE, mirrored by the console for NW.
FACINGS=(0,1,2,7,6)
TANKS=('gtnk','htnk')

# Normal lighting adapted on 2026-12-21 from ra2-decomp src/voxlib.cpp,
# revision 49cf10356ff4dbb8d022c5a48dd7b313a28b4f94, GPL-3.0-or-later.
# Copyright 2026 ra2-decomp contributors. Copyright 2025 Electronic Arts
# Inc. and 2026 OpenTS contributors. See licenses/ra2-decomp/COPYING.md.
@lru_cache(None)
def lighting(normal_type,direction):
    """Offline specialization of voxlib.cpp Precalculate_Normal_Lookup.

    Light from above and toward the viewer, symmetric across reflected
    facings. Rotate hull and turret normals independently. The original
    reserved indices 253..255 retain neutral lighting.
    """
    table=json.loads((out/'normals.json').read_text())[str(normal_type)]
    theta=direction*pi/4
    gain=[1.0]*256
    for i,(x,y,z) in enumerate(table):
        depth=sin(theta)*x+cos(theta)*y
        diffuse=max(0,.28*depth+.96*z)
        dot=max(0,min(1,.592*depth+.806*z))
        specular=dot/(14*(1-dot)+dot)
        gain[i]=.64+.57*diffuse+.22*specular
    return gain


def vehicle(name, turret="tur"):
    # Keep the rotation axis at the hull's ground contact centre. The
    # static HVA translation is shared by the hull and its attachments.
    parts=('', turret,'barl') if name in (*TANKS,'htk','rtnk','mtnk') else ('',turret) if name in ('harv','fv','sref') else ('',)
    points=[]
    barrel=[]
    for suffix in parts:
        for lo,hi,extent,matrix,samples,normal_type in models[name+suffix+'.vxl']:
            step=[(hi[k]-lo[k])/n for k,n in zip('xyz',extent)]
            if not suffix:
                origin=[(lo[k] if k=='z' else (lo[k]+hi[k])/2)+matrix[n*4+3]
                        for n,k in enumerate('xyz')]
            for i,j,k,c,n in samples:
                x,y,z=[lo[key]+step[n]*(q+.5)+matrix[n*4+3]-origin[n]
                       for n,(q,key) in enumerate(zip((i,j,k),'xyz'))]
                points.append((x,y,z,c,bool(suffix),normal_type,n))
                if suffix=='barl':barrel.append((x,y,z))
    if barrel:
        end=max(x for x,y,z in barrel)
        tip=[p for p in barrel if p[0]==end]
        muzzle=tuple(sum(axis)/len(axis) for axis in zip(*tip))
    # Pixels per model unit, held constant across the complete turn.
    zoom=.5 if name in TANKS else .39 if name.endswith('mcv') else .44
    # Fit an entire turn to one scale, including every attached voxel.
    if name in ('htk','rtnk','mtnk','sref','fv','v3','v3wo','v3rocket'):
        radius=max((x*x+y*y)**.5 for x,y,z,*_ in points)
        zoom=min(.5,15/radius,19/(radius*.5+.866*max(z for x,y,z,*_ in points)))
    for d,gun in ((d,g) for d in FACINGS for g in (range(8) if barrel or (name in ('fv','sref') and turret=='tur') else (d,))):
        def project(x,y,z,attachment=True):
            angle=(gun if attachment else d)*pi/4
            sn,cs=sin(angle),cos(angle)
            along=sn*x+cs*y
            return (along*.866+z*.5,zoom*(cs*x-sn*y),zoom*(along*.5-z*.866))
        projected=sorted((*project(x,y,z,s),c,lighting(t,gun if s else d)[n])
                         for x,y,z,c,s,t,n in points)
        # A long gun can extend past the right edge. Move the texture
        # inside its tile and compensate at draw time, never shrink it.
        shift=max(0,ceil(max(u for _,u,_,_,_ in projected)-15.5))
        shift=min(shift, -ceil(-min(u for _,u,_,_,_ in projected)-15.5)) if gun in (3,4,5) else shift
        if shift and not barrel:raise ValueError(f'Off-centre hull: {name}')
        views=[Image.new('RGBA',(128,128)) for _ in range(2)]
        draws=[ImageDraw.Draw(a) for a in views]
        palettes=[pal('uniturb',team) for team in (1,2)]
        shaded={}
        for _,x,y,c,gain in projected:
            u=round((16+x-shift)*4-.5)
            v=round((20+y)*4-.5)
            if not (1<=u<127 and 1<=v<127):
                raise ValueError(f'Clipped {name} heading {d}')
            if not c:continue
            if (c,gain) not in shaded:
                shaded[c,gain]=[tuple(min(255,round(q*gain)) for q in p[c]) for p in palettes]
            for draw,rgb in zip(draws,shaded[c,gain]):
                draw.rectangle((u-1,v-1,u+1,v+1),rgb)
        offsets=None
        if barrel:
            _,x,y=project(*muzzle)
            offsets=(shift,round(x),round(y))
        yield tuple(views),offsets


def sharpen(a):
    return a.filter(ImageFilter.UnsharpMask(radius=1.1,percent=120,threshold=4))

art=ini('artmd.ini')

def building_frames(soviet,team,index):
    name=('cnst','powr','hand' if soviet else 'pile','refn','weap')[index]
    key=('ng' if soviet else 'gg')+name
    base=img(key+'.shp',team=team)
    section=art[key[0].upper()+'A'+name.upper()]
    def animate(a,tag,n):
        # Sprite counts also include damaged copies and shadow planes.
        # Use the PC animation ranges, never the entire SHP as a loop.
        if tag in section:
            effect=section[tag]
            row=art[effect]
            source=row.get('Image',effect).lower()
            overlay=source[0]+'g'+source[2:]+'.shp'
            start=int(row.get('LoopStart',0))
            length=max(1,int(row['LoopEnd'])-start)
        elif key=='nghand' and tag=='ActiveAnim':
            overlay,start,length='nghand_a.shp',0,5
        else:return
        i=start+n*length//8
        if overlay+'_'+str(i) in images:
            layer=img(overlay,team=team,frame=i)
            a.alpha_composite(layer,((a.width-layer.width)//2,(a.height-layer.height)//2))
    frames=[]
    bounds=base.getchannel('A')
    for n in range(16 if index==0 else 8):
        a=base.copy()
        for tag in ('ActiveAnim','ActiveAnimTwo','ActiveAnimThree','ActiveAnimFour'):
            animate(a,tag,n%8)
        animate(a,'ProductionAnim' if n>=8 else 'IdleAnim',n%8)
        frames.append(a)
        bounds.paste(255,mask=a.getchannel('A'))
    # Sample only the image plane of the theater-specific buildup SHP.
    mk=section['Buildup'].lower()
    mk=mk[0]+'u'+mk[2:]+'.shp'
    count=sum(key.startswith(mk+'_') for key in images)//2
    for n in range(8):
        layer=img(mk,team=team,frame=round(n*(count-1)/7))
        a=Image.new('RGBA',base.size)
        a.alpha_composite(layer,((base.width-layer.width)//2,(base.height-layer.height)//2))
        frames.append(a)
    frames.append(img(key+'.shp',team=team,frame=1))
    for a in frames:bounds.paste(255,mask=a.getchannel('A'))
    crop=bounds.getbbox()
    return [a.crop(crop) for a in frames]


def palette(pairs):
    neutral=[]
    for a,b in pairs:
        neutral.extend(p[:3] for p,q in zip(a.get_flattened_data(),b.get_flattened_data())
                       if p[3]>=100 and p==q)
    strip=Image.new('RGB',(len(neutral),1))
    strip.putdata(neutral)
    common=colors(strip,10)
    warm=[p for p in neutral if p[0]-p[2]>45]
    common.append(tuple(sum(p[k] for p in warm)//len(warm) for k in range(3)) if warm else WHITE)
    return [[BLACK]+common+[pal('uniturb',team)[n] for n in (16,19,23,28)] for team in (1,2)]


blue=pal("uniturb",1+PLAYER)

def remap(pair,bank,w,h,grounded=False):
    # Use one orientation of the two remap ramps for both players. The OBJ
    # palette at draw time supplies the actual house color.
    a,b=pair[::-1] if PLAYER else pair
    if PLAYER:bank=bank[:12]+[blue[n] for n in (16,19,23,28)]
    r=min(w/a.width,h/a.height)
    dims=round(a.width*r),round(a.height*r)
    a,b=(sharpen(scale(im,*dims)) for im in (a,b))
    p=indexed(a,bank[1:12])
    raw=[]
    for v,u,other in zip(p.get_flattened_data(),a.get_flattened_data(),b.get_flattened_data()):
        if u[3]<95:raw.append(0)
        elif max(abs(x-y) for x,y in zip(u,other))>12:
            raw.append(12+min(range(4),key=lambda k:sum((x-y)**2 for x,y in zip(u,bank[12+k]))))
        else:raw.append(v+1)
    if w==16 and grounded:
        # Retain thin boots and silhouette edges when reducing the PC SHP.
        edge=min(range(1,12),key=lambda i:sum(bank[i]))
        for i,rgba in enumerate(a.get_flattened_data()):
            if not raw[i] and rgba[3]>=58:raw[i]=edge
    p.putdata(raw)
    cell=Image.new('P',(w,h))
    cell.paste(p,((w-p.width)//2,h-p.height if grounded else (h-p.height)//2))
    return cell


def planar(a):
    return b''.join(planes(t) for _,_,t in tiles(a))


class Views:
    """Pack row-major rectangles, never splitting a DMA source across banks."""
    def __init__(self):
        self.starts={}
        self.sizes=[]
        self.file=(out/'frames.bin').open('wb')

    def group(self,name):
        self.starts[name]=len(self.sizes)

    def add(self,image):
        blob=planar(image)
        self.sizes.append(len(blob))
        self.file.write(blob)

    def finish(self):
        self.file.close()
        (out/'frames.json').write_text(json.dumps(self.sizes))
        with (out/'vehicles.h').open('a') as header:
            for name,n in self.starts.items():print(f'#define VIEW_{name} {n}',file=header)


def installations(views,bank):
    # The head is a separate VXL in the original. Align its ground pivot
    # over the base SHP and keep one projection scale through a full turn.
    turrets={name:[pair for pair,_ in vehicle(name)] for name in ('laser','sam','flaktur')}
    views.group('FACILITY')
    for owner in range(2):
        soviet=owner^PLAYER
        names=('ngradr','ngtech','nglasr','ngflak') if soviet else ('ggairc','ggtech','ggpill','ngsam')
        for i,key in enumerate(names):
            head=(None,None,'laser' if soviet else None,'flaktur' if soviet else 'sam')[i]
            src=key+'.shp'
            mk=key[0]+'u'+key[2:]+'mk.shp'
            count=sum(n.startswith(mk+'_') for n in images)//2
            cycle=[]
            for frame in range(18):
                pair=[]
                for team in (1,2):
                    if frame<8:
                        a=img(mk,team=team,frame=round(frame*(count-1)/7))
                    else:
                        a=img(src,team=team,frame=(frame-8)//5)
                    pair.append(a)
                cycle.append(pair)
            bounds=Image.new('L',cycle[0][0].size)
            for a,b in cycle:bounds.paste(255,mask=a.getchannel('A'))
            box=bounds.getbbox()
            for frame,pair in enumerate(cycle):
                placed=[]
                for n,im in enumerate(pair):
                    a=im.crop(box)
                    tile=Image.new('RGBA',(32,32))
                    size=32 if i<2 else 23
                    scale0=min(size/a.width,size/a.height)
                    a=scale(a,round(a.width*scale0),round(a.height*scale0))
                    tile.alpha_composite(a,((32-a.width)//2,32-a.height))
                    if head and frame>=8:
                        gun=scale(turrets[head][(frame-8)%5][n],32,32)
                        tile.alpha_composite(gun,(0,3 if i==3 else 5))
                    placed.append(tile)
                views.add(remap(placed,bank,32,32))


def sprites(views,radar,extra):
    sheet=Image.new('P',(128,256))
    def small(a,n):
        if not 24<=n<56 or max(a.size)>16:
            raise ValueError('Small OBJ atlas overflow')
        x,y=16*(n%8),144+16*(n//8)
        sheet.paste(a,(x+(16-a.width)//2,y+(16-a.height)//2))
    buildings={}
    vehicles={}
    offsets=[]
    for owner in range(2):
        soviet=PLAYER^owner
        for i in range(5):
            buildings[owner,i]=list(zip(*(building_frames(soviet,t,i) for t in (1,2)),strict=True))
        for name in (('htnk','harv','smcv') if soviet else ('gtnk','cmin','mcv')):
            for i,(pair,gun) in enumerate(vehicle(name)):
                vehicles[name,i]=pair
                if gun is not None:offsets.append(gun)
    with (out/'vehicles.h').open('w') as header:
        for key,row in zip(('tankShift','barrelX','barrelY'),zip(*offsets),strict=True):
            header.write('static const signed char '+key+'[]={'+','.join(map(str,row))+'};\n')
    banks=palette([buildings[s^PLAYER,i][0] for s in range(2) for i in range(5)])
    banks+=palette([vehicles[k] for k in sorted(vehicles)])
    views.group('TANK')
    tankRows=[]
    for owner in range(2):
        for i in range(40):
            picture=remap(vehicles[TANKS[PLAYER^owner],i],banks[2],32,32)
            box=picture.getbbox()
            # Pack short silhouettes into two 16px objects. The same image
            # remains usable as a single object when small slots run low.
            top=box[1] if box[3]-box[1]<=16 else 0
            if top:
                aligned=Image.new('P',(32,32))
                aligned.paste(picture.crop((0,top,32,top+16)),(0,8))
                assert picture.crop((0,top,32,top+16)).tobytes()==aligned.crop((0,8,32,24)).tobytes()
                picture=aligned
            tankRows.append(top)
            views.add(picture)
    with (out/'vehicles.h').open('a') as header:
        header.write('static const unsigned char tankRows[]={'+','.join(map(str,tankRows))+'};\n')
    views.group('WHEELS')
    for name in (('smcv','harv','cmin') if PLAYER else ('mcv','cmin','harv')):
        for i in range(5):views.add(remap(vehicles[name,i],banks[2],32,32))
    views.group('ARMOR')
    for model in ('fv','rtnk','sref','htk','mtnk','v3','v3wo'):
        for pair,_ in vehicle(model):
            views.add(remap(pair,banks[2],32,32))
    # Loaded IFVs use the installed repair, gun and sniper turrets.
    for suffix in ('tur1','tur2','tur5'):
        for pair,_ in vehicle('fv',suffix):
            views.add(remap(pair,banks[2],32,32))
    # Each building has eight idle, eight buildup and one damage view.
    # Only yards have the additional eight crane poses.
    views.group('BASE')
    for (owner,i),cycle in buildings.items():
        w,h=((64,48),(32,32),(32,48),(48,48),(64,48))[i]
        for pair in cycle:views.add(remap(pair,banks[0],w,h,True))
    views.group('MIXED')
    for cycle in buildings.values():
        for pair in (cycle[0],cycle[-9],cycle[-6],cycle[-3],cycle[-1]):
            views.add(remap(pair,banks[0],32,32,True))
    views.group('INFANTRY')
    for owner in range(2):
        key='cons' if PLAYER^owner else 'gi'
        sequence=art[art[key.upper()]['Sequence']]
        for action,length in [('Ready',1),('Walk',6),('FireUp',2),('Die1',6),
                              ('Deployed',1),('DeployedFire',2)]:
            if action not in sequence:continue
            base,count,stride=map(int,sequence[action].split(','))
            for d in ((6,4,0) if stride else (0,)):
                pairs=[tuple(img(key+'.shp',team=t,frame=base+stride*d+j) for t in (1,2))
                       for j in range(count)]
                left,top,right,bottom=zip(*(a.getbbox() for a,b in pairs))
                box=min(left),min(top),max(right),max(bottom)
                for n in range(length):
                    a,b=pairs[n*count//length]
                    views.add(remap((a.crop(box),b.crop(box)),banks[2],16,16,True))
    views.group('TROOPS')
    for key in ('engineer','rock','snipe','shk','dog'):
        sequence=art[art[key.upper()]['Sequence']]
        actions=('Hover','Fly','FireFly') if key=='rock' else ('Ready','Walk','FireUp')
        for action,length in zip((*actions,'Die1'),(1,6,2,6)):
            base,count,stride=map(int,sequence[action].split(','))
            for d in ((6,4,0) if stride else (0,)):
                pairs=[tuple(img(key+'.shp',team=t,frame=base+stride*d+j) for t in (1,2)) for j in range(count)]
                bounds=[a.getbbox() for a,b in pairs if a.getbbox()]
                l,u,r,b=zip(*bounds)
                box=min(l),min(u),max(r),max(b)
                for j in range(length):
                    views.add(remap(tuple(a.crop(box) for a in pairs[j*count//length]),banks[2],16,16,True))
    ui=[BLACK,WHITE,GREEN,RED,YELLOW,teamrgb(1),teamrgb(2),BLACK]+colors(img('mouse.shp','mousepal'),8)
    # Replace two duplicate/transparent arrow colors with the original
    # gold ramp used by enter and deploy. Keep team marker slots 5/6.
    gold=sorted(rgb[:3] for rgb in img('mouse.shp','mousepal',frame=110).get_flattened_data()
                if rgb[3] and rgb[0]>rgb[1]>rgb[2])
    ui[14:]=[gold[len(gold)//3],gold[-1]]
    banks.append(ui)
    effects=[BLACK]+colors(img('s_bang48.shp','anim',frame=6),8)
    banks.append(effects)
    for name in ('durasmoke','fire01'):
        banks.append([BLACK]+colors(img(name+'.shp','anim',frame=11),15))
    def tint(a,p):
        b=indexed(a,p[1:])
        b.putdata([k+1 if alpha>=88 else 0 for k,alpha in
                   zip(b.get_flattened_data(),a.getchannel('A').get_flattened_data())])
        return b
    def icon(a,num,p):small(tint(a,p),num)
    def square(a,p):
        b=Image.new('P',(16,16))
        b.paste(tint(a,p),((16-a.width)//2,(16-a.height)//2))
        return b
    # Remap the ore overlay into the gold ramp for this theater. Preserve
    # highlights and the sparse transparency of the installed TIB01 frames.
    gold=tuple(map(int,ini("rulesmd.ini")["TIB01"]["RadarColor"].split(",")))
    effects+=[tuple(int(v*f) for v in gold) for f in (.28,.44,.62,.78,.92,1)]+[WHITE]
    views.group('COVER')
    tree=fit(img('tree01.urb','isourb'),28,31)
    views.add(remap((tree,tree),banks[2],32,32,True))
    views.group('ORDNANCE')
    for d in range(8):
        a=img('dragon.shp',frame=((d-6)*4)%32)
        views.add(square(fit(a.crop(a.getbbox()),12,12),effects))
    for pair,_ in vehicle('v3rocket'):
        views.add(remap(pair,banks[2],16,16))
    slug=img('120mm.shp')
    views.add(square(slug.crop(slug.getbbox()),effects))
    views.group('STRIKE')
    for name,frames in [('tstimpct',14),('htrkpuff',15),('ironfx',10),('apocexp',16),
                        ('piff',7),('piffpiff',12),('smkpuff',20)]:
        for j in range(3):
            a=img(name+'.shp','anim',frame=1+j*frames//4)
            views.add(square(fit(a.crop(a.getbbox()),10 if name.startswith('piff') else 16,16),effects))
    # The pointer bank is shared. Palette slots 5 and 6 swap team
    # colors between sides and must never be chosen for cursor pixels.
    pointerPalette=ui[:5]+[BLACK,BLACK]+ui[7:]
    pointers=bytearray()
    # MouseControl spans in cursorMode order. The last six modes share
    # the remaining pointer space in the graphics bank (64 frames max).
    for start,count,samples in (
            (0,1,1),(18,13,8),(31,10,8),(53,5,8),(150,20,8),(129,10,8),
            (190,1,1),(149,1,1),(41,1,1),
            (58,5,4),(89,10,4),(110,9,4),(170,20,4),(119,1,1),(99,1,1)):
        for j in range(samples):
            a=img('mouse.shp','mousepal',frame=start+j*count//samples)
            if start in (89,99,110,119):
                # Use a fixed crop for the entire animation so its hotspot
                # stays centered even as the chevrons change size.
                a=a.crop((9,3,47,41))
            pointer=square(fit(a,15,15) if not start else scale(a,18,16).crop((1,0,17,16)),pointerPalette)
            # PIL can choose the first duplicate black, including slot 5.
            pointer=pointer.point([7 if index in (5,6) else index for index in range(256)])
            if not start and not j:
                (out/'pointer.chr').write_bytes(b''.join(planes(t) for _,_,t in tiles(pointer)))
            pointers.extend(planar(pointer))
    (out/"pointers.bin").write_bytes(pointers)
    views.group('DAMAGE')
    for paletteIndex,name in enumerate(('durasmoke','fire01'),6):
        for j in range(4):
            a=img(name+'.shp','anim',frame=5+j*3)
            views.add(square(fit(a,14,16),banks[paletteIndex]))
    # The 64x40 overview can reveal a quarter-tile at a time. Use opaque
    # palette black to keep world pixels from showing through the shroud.
    views.group('RADAR')
    for _,_,tile in tiles(radar):
        for mask in range(16):
            a=tile.copy()
            for k in range(4):
                x,y=(k&1)*4,(k>>1)*4
                if not mask&(1<<k):a.paste(1,(x,y,x+4,y+4))
            views.add(a)
    installations(views,banks[0])
    views.group('ICONS')
    for picture in extra:views.add(picture)
    views.finish()
    # Quantize the alternating placement pattern before shrinking it.
    a=img('place.shp',frame=0)
    alpha=a.crop(a.getbbox()).getchannel('A').resize((32,16),Image.Resampling.BOX)
    for i in range(2):
        p=Image.new('P',(16,16))
        p.putdata([2+i if x>=abs(2*y-15)+1 and alpha.getpixel((x,y))>=100 and (x+y)%2 else 0
                   for y in range(16) for x in range(16)])
        small(p,30+i)
    for i,n in enumerate((3,10)):
        rock=fit(img('tib01.urb',frame=n),16,12)
        b=Image.new('P',rock.size)
        b.putdata([0 if a<46 else 9+min(6,(r+g+b0)//99) for r,g,b0,a in rock.get_flattened_data()])
        small(b,37+i)
    icon(fit(img('gunfire.shp','anim',frame=2),5,4),39,effects)
    icon(fit(img('gunfire.shp','anim',frame=1),12,10),53,effects)
    health=(out/"health.bin").read_bytes()
    for i in range(8):
        p=Image.new('P',(16,16))
        frame=scale(img('pipbrd.shp','palette').crop((0,0,36,4)),16,4)
        p.paste(7,(0,0,16,4),frame.getchannel('A'))
        p.paste(health[i],(1,1,1+int((i+1)*14/8),3))
        small(p,40+i)
    icon(fit(img('select.shp','palette'),16,8),48,ui)
    brackets=fit(img('select.shp','palette',frame=1),32,8)
    icon(brackets.crop((0,0,16,brackets.height)),29,ui)
    for i in range(2):
        p=Image.new('P',(16,16));p.paste(5+i,(0,0,3,3));small(p,49+i)
    for i,n in enumerate((52,34,35)):
        icon(fit(img('s_bang48.shp','anim',frame=2+i*3),16,16),n,effects)
    # Viewport extent in the 64x40 tactical overview, rounded to OBJ pixels.
    viewport=Image.new('P',(16,16))
    ImageDraw.Draw(viewport).rectangle((0,0,10,15),outline=1)
    small(viewport,51)
    chevron=img('veteran.shp','anim',frame=8)
    icon(chevron.crop(chevron.getbbox()),54,effects)
    (out/'actors.chr').write_bytes(b''.join(planes(t) for x,y,t in tiles(sheet)))
    return banks

font=(folder/'game.fnt').read_bytes()
@lru_cache(None)
def glyph(c):
    rows=font_rows(font,c)
    return Image.frombytes("L",(len(rows[0]),len(rows)),b"".join(rows))


def text_mask(text,width,*,hud=False):
    # Compose masks at the PC baseline. Only sidebar labels have a
    # one-tile height limit. Leave their eighth scanline as leading.
    parts=[]
    for char in text:
        a=glyph(char)
        if hud:
            box=a.getbbox()
            if box:
                rows=font_rows(font,char)[box[1]:box[3]]
                lines=fit_strokes(rows,7)
                a=Image.frombytes("L",(a.width,len(lines)),b"".join(lines))
            else:
                a=Image.new("L",(a.width,7))
        parts.append(a)
    # Keep a blank column between letters. Narrow spaces first, then
    # reduce the widest glyphs individually for labels such as READY.
    excess=sum(p.width for p in parts)+len(parts)-1-width
    for _ in range(excess):
        i=max(range(len(parts)),key=lambda j:(text[j]==" " and parts[j].width>2,parts[j].width))
        a=parts[i]
        cols=fit_strokes(zip(*[a.crop((0,y,a.width,y+1)).tobytes() for y in range(a.height)]),a.width-1)
        parts[i]=Image.frombytes("L",(a.width-1,a.height),b"".join(map(bytes,zip(*cols))))
    line=Image.new("L",(width,8 if hud else glyph("A").height))
    x=(width-sum(a.width for a in parts)-len(parts)+1)//2
    for a in parts:
        line.paste(a,(x,0))
        x+=a.width+1
    return line


def lettering(text,w):
    label=Image.new("P",(w,8),1)
    if text.strip():
        label.paste(2,(0,0,w,8),text_mask(text,w,hud=True))
    return label


def menu_text(canvas,text,x,y,width,tint=WHITE,large=False):
    # Do not downsample the menu to the HUD height. The original
    # 16-row font includes the dots over i and tails below the baseline.
    mask=text_mask(text,width)
    if large:
        mask=mask.crop(mask.getbbox())
        mask=mask.resize((2*mask.width,2*mask.height),Image.Resampling.NEAREST)
        if mask.width>width:raise ValueError("Heading exceeds box: "+text)
        x+=(width-mask.width)//2
        y-=2
    else:
        y-=6
    for dx,dy,color in ((1,1,BLACK),(0,0,tint)):
        canvas.paste(color,(x+dx,y+dy,x+dx+mask.width,y+dy+mask.height),mask)


def cards(ground,banks):
    """Convert installed PC title and loading graphics to 4bpp interludes."""
    import subprocess
    from io import BytesIO
    def button(a,s,x,y):
        piece=scale(img('credits.shp','sidebar'),112,23)
        a.paste(piece,(x,y),piece)
        menu_text(a,s,x,y+8,112,YELLOW)
    strip=Image.new("RGB",(112,216))
    for n,key in enumerate(("Resume","Save Game","Load Game","Music On","Main Menu",
                            "Music Off","Game Saved","No Saved Game","Compact ROM")):
        button(strip,key,0,24*n)
    p=[BLACK]+colors(strip,12)+[WHITE,YELLOW,GREEN]
    strip=indexed(strip,p)
    (out/"buttons.bin").write_bytes(b''.join(planes(t) for _,_,t in tiles(strip))+b''.join(map(rgb15,p)))
    frame=subprocess.check_output(['ffmpeg','-v','error','-i',folder/'ra2ts_l.bik',
        '-vf','select=eq(n\\,65)','-frames:v','1','-vcodec','png','-f','image2pipe','pipe:1'])
    title=scale(Image.open(BytesIO(frame)).convert('RGB'),256,224)
    loading=scale(Image.open(folder/('load480a.pcx' if PLAYER else 'load480c.pcx')).convert('RGB'),256,224)
    def pack(name,a):
        # Each tile gets the palette that minimizes RGB quantization error.
        from PIL import ImageChops
        samples=[a,a.crop((32,65,224,125)),a.crop((0,0,72,180)),
                 a.crop((176,56,244,136)),a.crop((12,145,245,210)),
                 a.crop((6,6,130,68)),a.crop((114,75,156,121))]
        palettes=[[BLACK]+colors(sample,12)+[WHITE,YELLOW,GREEN] for sample in samples]
        palettes.append(p)
        variants=[indexed(a,bank) for bank in palettes]
        errors=[ImageChops.difference(a,t.convert("RGB")).resize((32,28),Image.Resampling.BOX) for t in variants]
        data=bytearray()
        layout=bytearray()
        for x,y,_ in tiles(a):
            j=min(range(8),key=lambda i:sum(errors[i].getpixel((x//8,y//8))))
            layout.extend(word(len(data)//32+j*1024))
            data.extend(planes(variants[j].crop((x,y,x+8,y+8))))
        (out/(name+'.bin')).write_bytes(data+layout+b''.join(rgb15(v) for row in palettes+banks[8:] for v in row))
    pause=scale(Image.open(folder/"dbak6440.pcx").convert("RGB"),256,224)
    menu_text(pause,"PAUSED",32,26,192,YELLOW,True)
    pack("pause",pause)
    button(title,"Skirmish",72,144)
    button(title,"Load Game",72,168)
    pack("title",title)
    for name,message in (("loading","Loading"),("victory","Victory"),("defeat","Defeat")):
        a=loading.copy()
        menu_text(a,("Allies","Soviets")[PLAYER],172,45,76)
        a.paste(scale(ground.crop((112,64,880,448)),76,43),(172,63))
        menu_text(a,'Skirmish',172,116,76)
        menu_text(a,message.upper(),162,148,92,YELLOW,True)
        if name!="loading":button(a,"Continue",72,192)
        pack(name,a)


def setup(ground,banks):
    # One unshared character per tile. Selection changes only the tilemap
    # palette bits, leaving the installed dialog and type intact.
    canvas=scale(Image.open(folder/'dbak6440.pcx').convert('RGB'),256,224)
    def label(text,x,y,width,color,large=False):
        menu_text(canvas,text,x,y,width,color,large)
    def button(x,y,w):
        a=scale(img('credits.shp','sidebar'),w,22)
        canvas.paste(a,(x,y+1),a)
    flag=[Image.open(folder/f'obs_{key}.pcx').convert("RGB") for key in ('alli','sovi')]
    label("SKIRMISH",48,5,160,WHITE,True)
    for x,side in ((8,0),(184,1)):
        canvas.paste(scale(flag[side],64,48),(x,24))
        button(x,72,64)
        label(("Allies","Soviets")[side],x,80,64,WHITE)
    canvas.paste(scale(ground.crop((112,64,880,448)),96,48),(80,24))
    label("Choose Side",80,80,96,YELLOW)
    settings=ini("rulesmd.ini")["MultiplayerDialogSettings"]
    lo,hi=int(settings["MinMoney"]),int(settings["MaxMoney"])
    choices=(("Computer",("Easy","Medium","Brutal")),
             ("Credits",(str(lo),str((lo+hi)//2),str(hi))),
             ("Unit Count",("0","1","2")))
    for j,(key,options) in enumerate(choices):
        y=96+j*32
        label(key,0,y+8,80,WHITE)
        for i,text in enumerate(options):
            x=80+i*56
            button(x, y,56)
            label(text,x+4,y+8,48,WHITE)
    button(8,192,64)
    def speed(text):
        label(text,8,200,64,WHITE)
    speed_background=canvas.crop((8,192,72,208))
    speed("Normal")
    label("Speed",8,181,64,YELLOW)
    button(80,192,96)
    label("Start Game",80,200,96,YELLOW)
    palettes=[[BLACK]+colors(canvas,12)+[WHITE,YELLOW,GREEN]]
    for x,w in ((8,64),(184,64),(80,96)):
        palettes.append([BLACK]+colors(canvas.crop((x,24,x+w,72)),15))
    normal=[BLACK]+colors(canvas.crop((80,96,248,120)),12)+[WHITE,YELLOW,GREEN]
    normal[1:13]=[tuple(min(160,v) for v in c) for c in normal[1:13]]
    focus=[BLACK]+[(v//4,min(255,60+v),min(255,100+v)) for v in map(max,normal[1:13])]+[YELLOW,WHITE,GREEN]
    palettes.extend([normal,focus])
    sheet=bytearray()
    layout=bytearray()
    for x,y,tile in tiles(canvas):
        p=0
        if 24<=y<72:
            if 8<=x<72:p=1
            elif 184<=x<248:p=2
            elif 80<=x<176:p=3
        if 80<=x<248 and 96<=y<184 and y%32<24:p=4
        if 72<=y<96 and (8<=x<72 or 184<=x<248):p=4
        if 8<=x<72 and 192<=y<216:p=4
        layout.extend(word(len(sheet)//32+p*1024))
        sheet.extend(planes(indexed(tile,palettes[p])))
    speed_rows=bytearray()
    for name in ("Normal","Fast","Slow"):
        canvas.paste(speed_background,(8,192))
        speed(name)
        for _,_,tile in tiles(canvas.crop((8,192,72,208))):
            speed_rows.extend(planes(indexed(tile,normal)))
    (out/'speed.chr').write_bytes(speed_rows)
    (out/'menu.chr').write_bytes(sheet)
    (out/'menu.map').write_bytes(layout)
    palettes+=banks[6:]
    (out/'menu.pal').write_bytes(b''.join(rgb15(v) for p in palettes for v in p))


def radar_image(ground):
    # Reserve opaque black exclusively for shroud and off-map samples.
    # Both the sidebar and the shroud frames consume these same indices.
    radar=scale(ground,64,40)
    palette=colors(radar,14)
    if any(not any(v>>3 for v in color) for color in palette):
        raise ValueError("Radar palette lost a terrain color to black")
    data=indexed(radar,palette)
    data.putdata([index+2 if terrain.playable_pixel(PLAYABLE_ROWS,(n%64)*16,(n//64)*512//40+6)
                  else 1 for n,index in enumerate(data.get_flattened_data())])
    return data,[BLACK,BLACK]+palette


def panel(radar,radarPalette):
    # Compose the faction sidebar in native 8px increments. The frame stays
    # visible under the category buttons, credit counter and production grid.
    a=Image.new('RGB',(80,224))
    def art(name,w,h,frame=0):
        return scale(img(name+'.shp','sidebar',frame=frame),w,h)
    def patch(name,x,y,w,h,frame=0):
        piece=art(name,w,h,frame)
        a.paste(piece,(x,y),piece)
    patch('top',0,0,80,8)
    patch('credits',0,8,80,8)
    patch('radar',0,16,80,48)
    patch('side1',0,64,80,32)
    patch('repair',10,66,30,14)
    patch('sell',40,66,30,14)
    # Three rows cover the largest supported tab. Continue the original
    # strip behind the temporary hover price down to the bottom frame.
    for i in range(3):patch('side2',0,96+24*i,80,24)
    for i in range(2):patch('side2',0,168+20*i,80,20)
    patch('side3',0,208,80,16)
    # SidebarClass::UpdateScrollButtons disables both for a short list.
    patch('r-up',14,209,24,13,2)
    patch('r-dn',42,209,24,13,2)
    icons=Image.new('RGB',(64,216))
    for j,name in enumerate(('npwr','hand','nref','nwep','e2','htnk','harv',None,'nrad','ntch','plt','flak','htk','mtnk','v3','engn','shk','dog') if PLAYER else ('powr','brrk','ref','gwep','gi','gtnk','ahrv',None,'heli','tech','pill','sam','fv','rtnk','sref','engn','jjet','snip')):
        if name is None:continue  # MCV has no production entry.
        loc=(32*(j%2),24*(j//2))
        p=img(name+'icon.shp','cameo')
        p=ImageEnhance.Color(scale(p.convert("RGB"),30,22)).enhance(1.6)
        icons.paste(sharpen(p),(loc[0]+1,loc[1]+1))
    # Use a separate palette for vivid blue controls and the metal frame.
    blue=Image.new('RGB',(80,96))
    blue.paste(a.crop((0,0,80,96)))
    for j in range(4):
        blue.paste(art('tab0'+str(j),16,16,1),(8+16*j,80))
    trim=[BLACK]+colors(a.crop((0,65,80,224)),15)
    allied=[BLACK]+colors(blue,15)
    # Reserve chromatic samples for sky, steel, flesh and fire. The large
    # neutral areas otherwise crowd them out of a 15-colour median cut.
    vivid=[p for p in icons.get_flattened_data() if max(p)-min(p)>62]
    samples=Image.new('RGB',(len(vivid),1))
    samples.putdata(vivid)
    bright=[BLACK]+colors(icons,10)+colors(samples,5)
    dim=[BLACK]+[tuple((3*v+sum(c)//3)//6 for v in c) for c in bright[1:]]
    text=[BLACK,BLACK,WHITE,GREEN,RED,YELLOW]+trim[6:]
    banks=[trim,allied,bright,dim,text,radarPalette]
    values=[bytes(32)]
    cache={}
    inc=[]
    def blocks(src,bank,unique=False):
        data=indexed(src,banks[bank-2][1:])
        data.putdata([v+1 for v in data.get_flattened_data()])
        return patterns(data,bank,unique)
    def patterns(data,bank,unique):
        for x,y,t in tiles(data):
            key=planes(t)
            if unique or key not in cache:
                cache[key]=len(values)
                values.append(key)
            yield cache[key]+0x2000+1024*bank
    def table(name,items):
        seq=list(items)
        rows=[','.join(map(str,seq[i:i+10])) for i in range(0,len(seq),10)]
        inc.append('static const Word '+name+'[]={\n'+',\n'.join(rows)+'};')
    table('panelMap',(k for start,end,bank in [(0,16,2),(16,80,3),(80,224,2)]
                      for k in blocks(a.crop((0,start,80,end)),bank)))
    frames=[]
    clocks=bytearray()
    extra=[]
    for j in range(18):
        x,y=32*(j%2),24*(j//2)
        src=icons.crop((x,y,x+32,y+24))
        if j<8:frames.extend(blocks(src,4,True))
        if j==7:continue
        for phase in range(9):
            a=src.copy()
            if phase:
                mask=img('gclock2.shp',frame=phase*6-5).getchannel('A')
                a.paste(ImageEnhance.Brightness(src).enhance(.35),mask=scale(mask,32,24))
            data=indexed(a,bright[1:])
            data.putdata([v+1 for v in data.get_flattened_data()])
            if j<8:clocks.extend(planar(data))
            else:extra.append(data)
    (out/'clocks.chr').write_bytes(clocks)
    table('cameoMap',frames)
    # ShapeButtonClass uses up, down and disabled frames in this order.
    table('tabMap',(k for j in range(4) for f in (0,1,2) for k in blocks(
        art('tab0'+str(j),16,16,f).convert('RGB'),3)))
    table('radarMap',patterns(radar,7,True))
    letters=[]
    def label(name,s,w):
        if w>8:
            inc.append(f'#define {name} {len(letters)}')
            for x,y,t in tiles(lettering(s,w)):
                key=planes(t)
                if key not in cache:
                    cache[key]=len(values)
                    values.append(key)
                letters.append(0x3800+cache[key])
            return
        inc.append(f'#define {name} {len(values)}')
        values.extend(planes(t) for x,y,t in tiles(lettering(s,w)))
    for j,c in enumerate('0123456789%$/'):label('NUM'+str(j),c,8)
    for k,v in [('READY','READY'),('HELD','HOLD')]:
        label('LBL_'+k,v,32)
    label('LBL_SPACE',' ',8)
    names=[('POWER','GI','GRIZZLY','CHRONO'),('TESLA','CONSCRIPT','RHINO','WAR MINER')]
    plant,foot,tank,miner=names[PLAYER]
    facilities=[('AIRFORCE','BATTLE LAB','PILLBOX','PATRIOT','IFV','MIRAGE','PRISM','ENGINEER','ROCKETEER','SNIPER'),
                ('RADAR','BATTLE LAB','SENTRY','FLAK GUN','FLAK TRK','APOC','V3','ENGINEER','TESLA INF','DOG')]
    # Hover graphics are indexed by type ID. Slots 1 and 9 are never buildable.
    titles=['',plant,'BARRACKS','REFINERY','FACTORY',foot,tank,miner,'',*facilities[PLAYER]]
    eva=ini('evamd.ini')
    for key,name in [('WIN','MissionAccomplished'),('LOSE','YouHaveLost')]:
        label(key,eva['EVA_'+name]['Text'].upper(),128)
    for key,n in [('FULL',3),('DRAIN',5),('OFF',1),('BAD',4)]:
        inc.append(f'#define BAR_{key} {len(values)}')
        bar=Image.new('P',(8,8),1)
        for h in range(0,8,2):bar.paste(n,(2,h,7,h+1))
        values.append(planes(bar))
    table('letterMap',letters)
    print('Panel patterns',len(values))
    # The final 16 BG2 characters are owned by the VBlank hover panel.
    profile=(out/"profile.h").read_text()
    def values_for(key):
        text=profile.split(key+"[] = {")[1].split("}")[0]
        return [int(x) for x in text.split(",")]
    costs=values_for("price")
    # Four window coordinates per HDMA line. Store left and right as
    # signed offsets from the snapped cell, shared by identical shapes.
    shapes={}
    lines=bytearray(40)
    for t,(w,h) in enumerate(zip(values_for("width")[:20],values_for("height"))):
        if not w or not h:continue
        if (w,h) not in shapes:
            shapes[w,h]=len(lines)
            u,v=(w-1)//2,(h-1)//2
            lines.extend(struct.pack("<HH",8*(1+u+v),8*(w+h)))
            for i in range(8*(w+h)):
                offset=16*(v-u)
                lines.extend(struct.pack("<hh",offset-16*h+abs(2*i+1-16*h),
                                         offset+16*w-abs(2*i+1-16*w)))
        struct.pack_into("<H",lines,t*2,shapes[w,h])
    (out/"outline.bin").write_bytes(lines)
    hover=bytearray()
    for j,title in enumerate(titles,1):
        hover.extend(planar(lettering(title,64)))
        hover.extend(planar(lettering("$"+str(costs[j]),64)))
    (out/"hover.bin").write_bytes(hover)
    if len(values)>496:raise ValueError('Panel overflow')
    (out/'panel.chr').write_bytes(b''.join(values).ljust(16384,b'\0'))
    (out/'panel.h').write_text('\n'.join(inc)+'\n')
    return banks,extra
if __name__=='__main__':
    ground,banks,(radar,radarPalette)=landscape()
    views=Views()
    panelBanks,extra=panel(radar,radarPalette)
    banks+=panelBanks
    banks+=sprites(views,radar,extra)
    assert len(banks)==16 and all(len(b)==16 for b in banks)
    banks[0][0]=BLACK
    setup(ground,banks)
    cards(ground,banks)
    (out/'colors.bin').write_bytes(b''.join(rgb15(v) for b in banks for v in b))
