#include "panel.h"
#include "vehicles.h"
#define TEXT 0x3800
#define UI 0x39
#define FX 0x2b
#define SIDEBAR(row) (hud+32*(row)+22)
#define BIG(n) (((n)&3)*4+(((n)>>2)&3)*64)
#define SMALL(n) (((n)&7)*2+((n)/8+1)*32)

#ifdef __CC65__
#pragma bss-name("SHARED")
#endif
Word hud[896],lastCash;
Byte animPhase,crane;
typedef struct {Word src,dest,width;Byte bank,rows;Word cost;} Blit;
// 40 radar tiles + 7 cameos + title + 10 core structures + 21 shared poses + 3 FX.
Blit dmaJobs[84];
Word dmaEnd;
// At most fourteen mobiles per house with a bar and selection ring each.
#define MOTIONS (7*(FLEET-5))
Byte tweenCount,tweenAddr[MOTIONS],tweenX[MOTIONS],tweenY[MOTIONS];
Byte middleX[MOTIONS],middleY[MOTIONS];
Byte tier[128],parentSlot[128],priority,ownerSlot,drawMenu[8],gridEnd;
// Low three bits are the admission pass. Building pieces form one
// transaction even when the large and small OAM pools are far apart.
#define UNIT_FIRST 0
#define UNIT_NORMAL 1
#define FACILITY 2
#define EDGE_BODY 3
#define DECORATION 4
#define CHAINED 7
Byte nextPart[128],partHead,mobileID[128],missed[LAST+1];
Byte oam[544],small,big,oldPrice[8],oldQueue[8],oldTab,oldRadar;
Word oldMask,oldSupply;
#ifdef __CC65__
#pragma bss-name("BSS")
#endif
static const Byte masks[]={1,4,16,64};
static Byte dmaCount,clockPose[7],lastHint;
static Word menuTech;
Byte radarLive,radarBits[40];
static void queue(Word frame,Word dest,Word width0,Byte rows){
    Blit *job;
    job=dmaJobs+dmaCount++;
    job->src=viewSource[frame];job->bank=viewBank[frame];
    job->dest=dest;job->width=width0;job->rows=rows;
    job->cost=(width0+96)*rows;
}
static void clocks(void){
    Byte j,q,t,phase,pose0;
    Word dest;
    Blit *job;
    for(j=0;j<7;++j){
        t=menu[tab][j];
        if(!t)continue;
        q=LANE(t);
        phase=0;
        if(product[q]==t && stage[q]<STEP_COUNT)
            phase=1+((Word)stage[q]*8)/STEP_COUNT;
        pose0=(t-POWER)*9+phase;
        if(clockPose[j]==pose0+1)continue;
        clockPose[j]=pose0+1;
        dest=0x4000+((cameoMap[j*12]&1023)<<4);
        if(t>=RADAR)queue(VIEW_ICONS+pose0-72,dest,384,1);
        else{
            job=dmaJobs+dmaCount++;
            job->src=0x8000+(Word)pose0*384;
            job->bank=0;job->dest=dest;
            job->width=384;job->rows=1;job->cost=480;
        }
    }
}
static const Word tens[]={1,10,100,1000,10000};
static void copyRow(Word *p,const Word *src,Byte count){
    while(count--)*p++=*src++;
}
static void label(Word *p,Word start,Byte width0){
    copyRow(p,letterMap+start,width0);
}
static void number(Word* p,Word n,Byte width0){
    Byte i,d,blank;
    i=width0;blank=1;
    do{
        --i;d=0;
        while(n>=tens[i]){n-=tens[i];++d;}
        if(d || !i)blank=0;
        *p++=TEXT+(blank?LBL_SPACE:NUM0+d);
    }while(i);
}
static void menuItem(Byte n){
    Byte t,q,state,v,y,x,j,count;
    Word *p;
    const Word *src;
    t=menu[tab][n];q=LANE(t);
    count=(q && extra[q])?Factory_Total(q,t)-(product[q]==t):0;
    if(!t)state=110;
    else if(product[q]==t){
        if(stage[q]==STEP_COUNT)state=101;
        else if(paused[q] || shortfall[q])state=102;
        else state=stage[q]+1;
    }else state=(!product[q] || q) && available(0,t)?105:104;
    if(oldPrice[n]==state && oldQueue[n]==count)return;
    oldQueue[n]=count;oldPrice[n]=state;
    y=12+(n>>1)*3;x=1+(n&1)*4;
    p=SIDEBAR(y)+x;
    if(!t){
        for(j=0;j<3;++j){copyRow(p,panelMap+(y+j)*10+x,4);p+=32;}
        return;
    }
    src=cameoMap+n*12;
    for(j=0;j<3;++j){
        for(v=0;v<4;++v)p[v]=*src+++(state==104?1024:0);
        p+=32;
    }
    p-=32;
    if(state==101)label(p,LBL_READY,4);
    else if(state==102)label(p,LBL_HELD,4);
    else if(state<100){
        number(p,(Word)stage[q]*100/STEP_COUNT,2);
        p[2]=TEXT+NUM10;
        p[3]=count?TEXT+NUM0+(count>9?9:count):TEXT+LBL_SPACE;
    }else if(count)number(p+2,count,2);
}
// Each half-tile spans a sector horizontally and four map pixels
// vertically. Require both ends of each 4px interval to be explored.
static Byte radarRow(Byte row,Byte x){
    static const Byte first[]={0,0,16,32,48,64,64,80,96,112};
    static const Byte last[]={0,16,32,48,48,64,80,96,112,112};
    Byte top,bottom,mask;
    top=first[row]+x;bottom=last[row]+x;
    mask=0;
    if(sightMask[top]==15 && sightMask[bottom]==15)mask=1;
    if(sightMask[top+1]==15 && sightMask[bottom+1]==15)mask|=2;
    return mask;
}
static void overview(void){
    Byte y,x,k,mask;
    Word *p;
    k=0;
    for(y=0;y<5;++y){
        p=SIDEBAR(2+y)+1;
        if(!copies[0][RADAR]){copyRow(p,panelMap+21+y*10,8);continue;}
        for(x=0;x<8;++x,++k){
            mask=radarLive?radarBits[k]:0;
            if(radarLive && radarDirty)mask=radarRow(y*2,x*2)+4*radarRow(y*2+1,x*2);
            p[x]=mask?radarMap[k]:TEXT+LBL_SPACE;
            if(mask && radarBits[k]!=mask){
                queue(VIEW_RADAR+16*k+mask,0x4000+((radarMap[k]&1023)<<4),32,1);
                radarBits[k]=mask;
            }
        }
    }
}
static void status(void){
    Byte n,v,hint;
    Word meter;
    Word *p;
    const Word *src;
    if(lastCash!=cash[0]){
        lastCash=cash[0];number(SIDEBAR(1)+2,lastCash,5);
    }
    if(oldMask!=loadWatts[0] || oldSupply!=supply[0]){
        oldMask=loadWatts[0];oldSupply=supply[0];
        meter=PLANT_FULL;
        while(meter<oldSupply || meter<oldMask)meter+=PLANT_FULL;
        for(n=0;n<12;++n)SIDEBAR(23-n)[0]=TEXT+
            (oldMask*12>n*meter?(low(0)?BAR_BAD:BAR_DRAIN):
             (oldSupply*12>n*meter?BAR_FULL:BAR_OFF));
    }
    if(!tech[0])tool=0;
    radarLive=radarOnline();
    v=radarLive?2:copies[0][RADAR]?1:0;
    if(oldRadar!=v || (radarLive && radarDirty)){
        oldRadar=v;
        overview();
        if(radarLive)radarDirty=0;
    }
    // A sale, capture or completed placement can change the grid in
    // this very tick, even under a stationary pointer.
    if(oldTab==255 || menuTech!=tech[0]){
        rebuildMenu();
        menuTech=tech[0];
        oldTab=255;
    }
    hover=cameo(sampleX,sampleY);
    clocks();
    // Pulse the correct tab while a finished structure is off the page.
    hint=0;
    if(stage[0]==STEP_COUNT && !placing && (tick&4)){
        if(product[0]==PILL || product[0]==AA)hint=2;
        else hint=1;
        if(hint==tab)hint=0;
    }
    if(oldTab!=tab){
        for(n=0;n<8;++n){
            drawMenu[n]=menu[tab][n];
            oldPrice[n]=0;
        }
    }
    if(oldTab!=tab || lastHint!=hint){
        oldTab=tab;lastHint=hint;
        for(n=0;n<4;++n){
            src=tabMap+12*n+(!menu[n+1][0]?8:(tab==n+1 || hint==n+1)?4:0);
            copyRow(SIDEBAR(10)+1+n*2,src,2);
            copyRow(SIDEBAR(11)+1+n*2,src+2,2);
        }
    }
    for(n=0;n<8;++n)menuItem(n);
    // The native strip stays visible outside a production tooltip.
    // livePointer overlays the hovered cameo and price directly in VRAM.
    if(outcome){
        p=hud+32*13+3;
        for(n=0;n<18;++n){
            p[n-33]=TEXT+LBL_SPACE;
            p[n+31]=TEXT+LBL_SPACE;
        }
        p[-1]=p[16]=TEXT+LBL_SPACE;
        label(p,outcome==1?WIN:LOSE,16);
    }
}
static void sprite(int x,int y,Byte tile,Byte attr,Byte large){
    Byte n;
    Word p;
    if(y>=224 || x>=256)return;
    // Do not waste columns behind the opaque sidebar. Radar markers
    // and selection UI live in the decoration pass.
    if(priority<DECORATION && x>=FIELD_W)return;
    if(large){if(big>=52 || x< -31 || y< -31)return;n=big++;}
    else{if(small>=128 || small==12 || x< -15 || y< -15)return;n=small++;}
    tier[n]=priority;parentSlot[n]=ownerSlot;
    nextPart[n]=mobileID[n]=0;
    if(priority==FACILITY){
        if(partHead){nextPart[partHead]=n;tier[n]=CHAINED;}
        partHead=n;
    }
    p=(Word)n<<2;
    if(x<0)oam[512+(n>>2)]|=masks[n&3];
    oam[p]=(Byte)x;oam[p+1]=(Byte)y;oam[p+2]=tile;oam[p+3]=attr;
}
#define stamp(x,y,n,a) sprite(x,y,SMALL(n),a,0)
static const Byte orient[]={0,1,2,1,0,3,4,3};
static const Byte pose[]={0,0,1,0,0,0,2,0};
static const Byte mirror[]={0,0,0,64,64,64,0,0};
// Vehicles occupy rows 0..95. The two wide buildings share rows 96..143,
// with their bottom edges on OBJ page 1. Narrow buildings end at row 191.
static const Byte baseX[]={0,0,80,48,0,64};
static const Byte baseY[]={0,96,144,144,144,96};
static const Byte baseIndex[]={0,0,25,42,59,76};
static Word bldView[LAST+1];
static Byte damageView,vehicleEnd;
static Word extraView[12];
static Byte extraSlot[LAST+1],coreActor[2*TYPES],facilitySlot[2*TYPES];
static Byte borrowTile(void);
Word imageKey[21];
Byte usedSlot[21],tankPose[LAST+1],homeSlot[40],firstSpare[2];
static const Byte footTile[]={SMALL(21),SMALL(22),SMALL(23),SMALL(24),SMALL(25),
    SMALL(26),SMALL(27),SMALL(28),SMALL(32)};
#define SMALL_ADDR(n) (0x7000+SMALL(n)*16)
static Byte gunView(Byte i){
    Byte d;
    d=heading[i];
    return OWNER(i)*40+orient[d]*8+(mirror[d]?((4-turret[i])&7):turret[i]);
}
// Reserve one tile per visible model before allocating additional poses.
// Ordnance and death animations can only use spare infantry tiles.
static Byte cached(Word frame,Byte foot,Byte model){
    Byte end,k,n;
    end=foot?21:vehicleEnd;
    n=model?homeSlot[model]:0;
    if(n && !usedSlot[n-1])k=n-1;
    else{
        if(n && imageKey[n-1]==frame+1)return n-1;
        for(k=firstSpare[foot];k<end && usedSlot[k] && imageKey[k]!=frame+1;++k){}
        if(k>=end)return n?n-1:255;
    }
    usedSlot[k]=1;
    if(imageKey[k]!=frame+1){
        imageKey[k]=frame+1;
        if(foot)queue(frame,0x7000+footTile[k-12]*16,64,2);
        else{extraView[k]=0;queue(frame,0x6000+BIG(k)*16,128,4);}
    }
    return k;
}
static Word infantry(Byte i){
    Byte d,t;
    Word key;
    d=pose[heading[i]];t=kind[i];
    if(t==GI)key=VIEW_INFANTRY+(OWNER(i)?(SOVIET_PLAYER?33:42):0);
    else key=VIEW_TROOPS+(t==ENGINEER?0:33*(t-ENGINEER+2*SOVIET(i)));
    if(dug[i])key+=muzzle[i]?36+d*2+2-muzzle[i]:33+d;
    else if(muzzle[i])key+=21+d*2+2-muzzle[i];
    else if(travel[i]>0 || airborne[i])key+=3+d*6+(tick%6);
    else key+=d;
    return key;
}
static Word armorView(Byte i){
    Byte t,d;
    Word base;
    t=kind[i];d=heading[i];
    if(t==TANK)return gunView(i);
    if(t<SCOUT)return VIEW_WHEELS+orient[d]+(t==MCV?0:5+5*OWNER(i));
    if(disguised[i] && !selected[i])return VIEW_COVER;
    if(V3(i))return VIEW_ARMOR+200+(rack[i]?5:0)+orient[d];
    if(t==SCOUT && !SOVIET(i) && gunner[i])
        return VIEW_ARMOR+210+(gunner[i]==ENGINEER?0:gunner[i]==GI?5:10)+orient[d];
    base=VIEW_ARMOR+40*(t-SCOUT+3*SOVIET(i));
    return base+orient[d]*8+(mirror[d]?((4-turret[i])&7):turret[i]);
}
static Byte borrowTile(void){
    Byte j;
    j=--vehicleEnd;
    imageKey[j]=0;
    return j+1; // Zero means no extra tile. Tile zero is usable.
}
// Compute visibility and projection once, then reuse for tile allocation,
// duplicate buildings, the main pass and the radar.
static int projectedX[LAST+1],projectedY[LAST+1];
static Byte onScreen[LAST+1],compactTanks;
static void viewArt(void){
    Byte i,j,t,mask,key;
    int x,y;
    mask=compactTanks=0;vehicleEnd=12;
    firstSpare[0]=0;firstSpare[1]=12;
    for(i=0;i<40;++i)homeSlot[i]=0;
    // Buildings of one type normally share full-size artwork. Reserve a
    // tile for each new model first, then independent damage/turn poses.
    for(t=1;t<2*TYPES;++t)coreActor[t]=facilitySlot[t]=0;
    for(j=1;j<=LAST;++j){
        onScreen[j]=0;
        if((!kind[j] && !construction[j]) || !visible(j))continue;
        onScreen[j]=1;
        x=actorX(j);
        if(x< -31 || x>=FIELD_W+32)continue;
        y=actorY(j);
        if(y< -16 || y>=268)continue;
        projectedX[j]=x;projectedY[j]=y;
        onScreen[j]=2;
        t=kind[j]?kind[j]:saleType[j];
        if(MOBILE(t)){
            if(!FOOT(t))++compactTanks;
            if(!homeSlot[TYPE(j)])homeSlot[TYPE(j)]=++firstSpare[FOOT(t)!=0];
            continue;
        }
        extraSlot[j]=0;
        key=INDEX(OWNER(j),t);
        if(t<=FACTORY)mask|=j>SIDE?2:1;
        // Reserve one tile for each of four facilities per faction.
        // Duplicates can share the first pose when all 12 tiles are in use.
        if(!coreActor[key]){
            coreActor[key]=j;
            if(t>=RADAR)facilitySlot[key]=borrowTile();
        }
    }
    for(j=FLEET+1;j<=LAST;++j)if(kind[j] || construction[j]){
        if(j>SIDE && j<=SIDE+FLEET)continue;
        if(onScreen[j]!=2)continue;
        t=kind[j]?kind[j]:saleType[j];
        key=INDEX(OWNER(j),t);
        i=coreActor[key];
        if(t>=RADAR){
            extraSlot[j]=facilitySlot[key];
            if(i!=j && vehicleEnd>firstSpare[0])extraSlot[j]=borrowTile();
        }else if(i!=j && vehicleEnd>firstSpare[0] &&
                 (construction[j] || construction[i] ||
                  (hp[i]*2<=strength[key])!=(hp[j]*2<=strength[key])))extraSlot[j]=borrowTile();
    }
    compactTanks=compactTanks>=6;
    if(mask && district!=mask-1){
        district=mask-1;
        for(i=1;i<=FACTORY;++i)bldView[i]=bldView[i+SIDE]=0;
    }
    animPhase=tick&7;
    crane=0;
    if(district<2){
        i=district?3:0;
        if(product[i] && stage[i]<STEP_COUNT)
            crane=1+8*district+((Word)stage[i]*8)/STEP_COUNT;
    }
}
static void building(Byte i,int x,int y){
    Byte n,k,wide,t,attr,stage0,damaged,dx,dy;
    Word frame0;
    t=kind[i]?kind[i]:saleType[i];attr=0x20+2*OWNER(i);
    wide=t==YARD || t==FACTORY;
    damaged=kind[i] && hp[i]*2<=strength[TYPE(i)];
    stage0=0;
    if(construction[i]){
        stage0=(construction[i]-1)*8/BUILD_TICKS;
        if(kind[i])stage0=7-stage0;
    }
    if(extraSlot[i]){
        n=extraSlot[i]-1;
        k=INDEX(OWNER(i),t);
        if(extraSlot[i]==facilitySlot[k] && i!=coreActor[k]){
            k=coreActor[k];
            sprite(x-16,y-(t>=PILL?27:25),BIG(n),attr+
                (t>=PILL && !construction[k]?mirror[heading[k]]:0),1);
            return;
        }
        if(t>=RADAR){
            frame0=VIEW_FACILITY+(OWNER(i)*4+t-RADAR)*18;
            if(construction[i])frame0+=stage0;
            else frame0+=8+5*damaged+orient[heading[i]];
        }else frame0=VIEW_MIXED+(OWNER(i)*5+t-1)*5+(construction[i]?1+stage0/3:damaged?4:0);
        if(frame0!=extraView[n]){
            extraView[n]=frame0;
            queue(frame0,0x6000+BIG(n)*16,128,4);
        }
        sprite(x-16,y-(t>=PILL?27:25),BIG(n),attr+
            (t>=PILL && !construction[i]?mirror[heading[i]]:0),1);
        return;
    }
    // Use the canonical type slot even if the first producer was sold.
    k=INDEX(OWNER(i),t);
    if(i!=coreActor[k]){
        i=coreActor[k];
        damaged=kind[i] && hp[i]*2<=strength[k];
        if(construction[i]){
            stage0=(construction[i]-1)*8/BUILD_TICKS;
            if(kind[i])stage0=7-stage0;
        }
    }
    k=BASE(i)+t;
    if(district==2){
        n=11+t+OWNER(i)*5;
        frame0=VIEW_MIXED+(n-12)*5+(construction[i]?1+stage0/3:damaged?4:0);
        if(frame0!=bldView[k])queue(frame0,0x6000+n/4*1024+(n&3)*64,128,4);
        sprite(x-16,y-25,BIG(n),attr+(n>=16),1);
    }else{
        dx=baseX[t];dy=baseY[t];
        frame0=VIEW_BASE+93*OWNER(i)+baseIndex[t];
        if(construction[i])frame0+=(t==YARD?16:8)+stage0;
        else if(damaged)frame0+=t==YARD?24:16;
        else if(t==YARD && crane)frame0+=8+((crane-1)&7);
        else frame0+=animPhase;
        if(frame0!=bldView[k] && (!bldView[k] || viewSource[frame0]!=viewSource[bldView[k]] ||
           viewBank[frame0]!=viewBank[bldView[k]]))
            queue(frame0,0x6000+(Word)dy*32+dx*2,wide?256:t==REFINERY?192:128,t==POWER?4:6);
        x-=wide?32:t==REFINERY?24:16;
        y-=wide || t==REFINERY?35:t==TENT?41:25;
        n=(dy&127)*2+(dx>>3);
        sprite(x,y,n,attr+(dy>=128),1);
        if(wide)sprite(x+32,y,n+4,attr,1);
        if(t==REFINERY){
            sprite(x+32,y,n+4,attr|1,0);
            sprite(x+32,y+16,n+36,attr|1,0);
        }
        if(t!=POWER)for(k=0;k<(wide?4:t==REFINERY?3:2);++k)
            sprite(x+16*k,y+32,n+64+2*k,attr|1,0);
    }
    bldView[BASE(i)+t]=frame0;
}
static void placement(void){
    Byte x,y,a,b,valid,near0,u,v;
    int sx,sy;
    near0=adjacent(0,placing,cx,cy);
    x=cx-((width[placing]-1)>>1);y=cy-((height[placing]-1)>>1);
    for(u=0;u<width[placing];++u)for(v=0;v<height[placing];++v){
        a=x+u;b=y+v;
        if(!inside(a,b))continue;
        sx=screenX(a,b);sy=screenY(a,b);
        if(sx>=FIELD_W+16)continue;
        valid=near0 && known(a,b) && !field[CELL(a,b)] && !mineAt(a,b);
        stamp(sx-16,sy-8,valid?30:31,0x29);
        stamp(sx,sy-8,valid?30:31,0x69);
    }
}
static const Byte explosions[]={0,35,34,52};
static void effects(void){
    Byte p,age,time,d,s;
    int x,y,ex,ey;
    for(p=0;p<EFFECTS;++p)if(fxLife[p]){
        x=screenX(fxX[p],fxY[p]);y=screenY(fxX[p],fxY[p]);
        if(x>=FIELD_W+8 || x< -7 || y< -4 || y>235)continue;
        if(fxType[p]>=10){
            s=cached(VIEW_STRIKE+(fxType[p]-10)*3+3-fxLife[p],1,0);
            if(s!=255)sprite(x-8,y-14,footTile[s-12],FX,0);
        }else if(fxType[p]){
            d=(fxType[p]-1)&1;
            if(fxType[p]<=2)s=cached(VIEW_INFANTRY+(d?(SOVIET_PLAYER?33:42):0)+33-fxLife[p],1,0);
            else{
                s=(fxType[p]-3)>>1;
                if(s && d!=SOVIET_PLAYER)s+=2;
                s=cached(VIEW_TROOPS+33*s+33-fxLife[p],1,0);
            }
            if(s!=255)sprite(x-8,y-12,footTile[s-12],0x25+2*d,0);
        }else stamp(x-8,y-14,explosions[fxLife[p]],FX);
    }
    for(p=1;p<=LAST;++p)if(muzzle[p] && kind[p] && visible(p)){
        d=heading[p];
        if(kind[p]==TANK){
            s=gunView(p);
            x=actorX(p)+(mirror[d]?-barrelX[s]:barrelX[s]);
            y=actorY(p)+barrelY[s];
        }else{
            x=actorX(p)+(vx[d]-vy[d])*(kind[p]==GI?4:7);
            y=actorY(p)+(vx[d]+vy[d])*4-7;
        }
        if(beam[p]){
            ex=screenX(beamX[p],beamY[p]);ey=screenY(beamX[p],beamY[p])-6;
            for(s=1;s<=8;++s){
                d=beam[p]==16 && (s&1)?2:0;
                if(x+(ex-x)*s/8<FIELD_W)stamp(x+(ex-x)*s/8-8,y+(ey-y)*s/8-8+d,39,FX);
            }
        }else if(x<FIELD_W+8)stamp(x-8,y-8,muzzle[p]==2?53:39,FX);
    }
    for(p=1;p<=LAST;++p)if(flight[p] && known(landX[p],landY[p])){
        time=duration[p];age=time-flight[p];
        ex=(((Word)launchX[p]*flight[p]+(Word)landX[p]*age)<<3)/time;
        ey=(((Word)launchY[p]*flight[p]+(Word)landY[p]*age)<<3)/time;
        x=496+2*(ex-ey)-(int)scroll;y=ex+ey-(int)scrollY;
        if(warhead[p]>=6){
            Byte rocket;
            rocket=(warhead[p]&254)==ROCKET+6;
            if(rocket)y-=96*age/time*flight[p]/time;
            if(x< -7 || x>=FIELD_W+8 || y< -4 || y>235)continue;
            d=toward[(landX[p]>launchX[p]?2:landX[p]==launchX[p])+
                     (landY[p]>launchY[p]?6:landY[p]==launchY[p]?3:0)];
            {
                s=cached(VIEW_ORDNANCE+(rocket?8+orient[d]:
                    (warhead[p]&254)==6 || (warhead[p]&254)==28?d:13),1,0);
                if(s!=255){sprite(x-8,y-12,footTile[s-12],rocket?0x25+mirror[d]:FX,0);continue;}
            }
        }else y-=4*age*flight[p];
        if(x<FIELD_W+8)stamp(x-8,y-12,39,FX);
    }
    for(p=1;p<=LAST;++p)if(STRUCTURE(kind[p]) &&
       hp[p]*2<=strength[TYPE(p)] && visible(p)){
        x=actorX(p);y=actorY(p);
        if(x< -7 || x>=FIELD_W+8 || y<0 || y>=250)continue;
        if(damageView!=animPhase+1){
            damageView=animPhase+1;
            queue(VIEW_DAMAGE+(animPhase&3),SMALL_ADDR(36),64,2);
            queue(VIEW_DAMAGE+4+(animPhase&3),SMALL_ADDR(15),64,2);
        }
        stamp(x-8,y-34,36,0x2d);
        if(hp[p]*4<=strength[TYPE(p)])stamp(x-4,y-23,15,0x2f);
    }
}
// Publish three positions per step. Record a unit and its decorations
// together so their offsets stay fixed during both VBlank patches.
static int prevX[LAST+1],prevY[LAST+1],stepX,stepY;
static Word lastSeen[LAST+1],prevScroll,prevScrollY;
static void moving(int x,int y,Byte tile,Byte attr,Byte large){
    Byte slot;
    slot=large?big:small;
    if((stepX || stepY) && tweenCount<MOTIONS && slot<(large?52:128) &&
       x>=0 && x+2*stepX>=0 && x+2*stepX<FIELD_W && y>=0 && y+2*stepY>=0 && y<223 && y+2*stepY<223){
        tweenAddr[tweenCount]=slot*2;
        tweenX[tweenCount]=x;tweenY[tweenCount]=y;
        middleX[tweenCount]=x+stepX;middleY[tweenCount]=y+stepY;
        ++tweenCount;
        x+=2*stepX;y+=2*stepY;
    }
    sprite(x,y,tile,attr,large);
}
static Byte mobile(Byte i,int x,int y,Byte tile,Byte attr,Byte large){
    int dx,dy;
    Byte slot,top,flip;
    dx=prevX[i]-x;dy=prevY[i]-y;
    prevX[i]=x;prevY[i]=y;
    if(lastSeen[i]+1==tick && prevScroll==scroll && prevScrollY==scrollY &&
       dx>=-32 && dx<=32 && dy>=-16 && dy<=16){
        stepX=(dx+(dx<0?-1:1))/3;
        stepY=(dy+(dy<0?-1:1))/3;
    }
    lastSeen[i]=tick;
    // Interpolate the chassis only. The texture offset changes instantly
    // with the heading, even on a turn in place.
    if(kind[i]==TANK){
        dx=tankShift[tankPose[i]];
        x+=(attr&64)?-dx:dx;
        top=tankRows[tankPose[i]];
        y+=top;
        // Whole rows of transparent pixels still consume scanline time.
        // At high density draw just the two halves of a short tank pose.
        // Keep the two halves in one budget transaction and tween together.
        if(top && compactTanks && small<=106 && x>=0 && x+16<FIELD_W &&
           x+2*stepX>=0 && x+16+2*stepX<FIELD_W && y>=0 && y<223 &&
           y+2*stepY>=0 && y+2*stepY<223 && tweenCount<=MOTIONS-2){
            slot=small;
            flip=(attr&64)?2:0;
            moving(x,y,tile+16+flip,attr,0);
            moving(x+16,y,tile+18-flip,attr,0);
            nextPart[slot]=slot+1;
            tier[slot+1]=CHAINED;
            return slot;
        }
        if(top)y-=8;
    }
    slot=large?big:small;
    moving(x,y,tile,attr,large);
    return slot==(large?big:small)?255:slot;
}
static void objects(void){
    Byte i,t,d,pal0,lvl,s;
    int x,y;
    Word n;
    for(n=1;n<512;n+=4)oam[n]=224;
    for(i=0;i<32;++i)oam[512+i]=i>=3 && i<13?0xaa:0;
    for(i=0;i<21;++i)usedSlot[i]=0;
    viewArt();
    ownerSlot=0;priority=DECORATION;
    small=1;effects();
    small=52;big=12;tweenCount=0;
    priority=UNIT_NORMAL;
    if(placing && !tool && sampleX<FIELD_W && inside(cx,cy))placement();
    gridEnd=small;
    priority=DECORATION;
    if((kind[focus]==TENT || kind[focus]==FACTORY) && rallyX[focus]){
        x=screenX(rallyX[focus],rallyY[focus]);y=screenY(rallyX[focus],rallyY[focus]);
        if(x<FIELD_W)stamp(x-8,y-5,48,0x29);
    }
    if(radarLive)stamp(184+(scroll>>4),15+((scrollY*5)>>6),51,UI);
    for(i=1;i<=LAST;++i)if(onScreen[i]){
        ownerSlot=0;
        t=kind[i];pal0=OWNER(i)*2;
        if(onScreen[i]==2){
            x=projectedX[i];y=projectedY[i];
            d=heading[i];
            stepX=stepY=0;
            n=FOOT(t)?small:big;
            if(!t || STRUCTURE(t)){
                partHead=0;priority=FACILITY;
                building(i,x,y);
                if(!t)continue;
                ownerSlot=n<big?n:0;
            }else{
                // A suppressed unit gets first claim next time, independent
                // of house or slot. Always admit combatants before scenery.
                priority=(x<0 || x>=FIELD_W || y<0 || y>=224)?EDGE_BODY:
                    missed[i] || i>SIDE || nearID==i || focus==i?UNIT_FIRST:UNIT_NORMAL;
                missed[i]=0;
                if(FOOT(t)){
                    s=cached(infantry(i),1,TYPE(i));
                    if(s==255)goto marker;
                    n=mobile(i,x-8,y-12,footTile[s-12],0x25+pal0+mirror[d],0);
                }else{
                    if(homeSlot[TYPE(i)]>vehicleEnd)goto marker;
                    s=cached(armorView(i),0,TYPE(i));
                    if(t==MCV || t==TANK)tankPose[i]=imageKey[s]-1;
                    n=mobile(i,x-16,y-20,BIG(s),0x24+pal0+mirror[d],1);
                }
                if(n==255)goto marker;
                mobileID[n]=i;
                ownerSlot=n;
            }
            priority=DECORATION;
            if(rank[i] && x<FIELD_W){
                stamp(x+2,y-22,54,FX);
                if(rank[i]==2)stamp(x+2,y-25,54,FX);
            }
            if(selected[i] || repairing[i] || hit[i] || nearID==i){
                lvl=(hp[i]*8-1)/strength[TYPE(i)];
                moving(x-8,y-(STRUCTURE(t)?(district==2 || t==POWER || t>=RADAR?29:t==TENT?(SOVIET(i)?45:29):40):21),SMALL(40+lvl),0x29,0);
                if(selected[i]){
                    if(FOOT(t))moving(x-8,y-4,SMALL(48),0x29,0);
                    else{
                        moving(x-16,y-4,SMALL(29),0x29,0);
                        moving(x,y-4,SMALL(29),0x69,0);
                    }
                }
            }
        }
marker:
        ownerSlot=0;priority=DECORATION;
        if(t && radarLive && (i<=SIDE || !disguised[i]))stamp(183+31+ux[i]-uy[i],15+((ux[i]+uy[i])*5>>3),49+OWNER(i),UI);
    }
    priority=DECORATION;ownerSlot=0;
    prevScroll=scroll;prevScrollY=scrollY;
    for(i=0;i<ORE_COUNT;++i)if(ore[i]){
        x=orePixelX[i]-scroll;
        if(x< -7 || x>=FIELD_W+8)continue;
        y=orePixelY[i]-scrollY;
        if(y>=-7 && y<231 && (sightMask[oreSector[i]]&oreBit[i]))
            stamp(x-8,y-8,ore[i]>4?38:37,FX);
    }
}
// Rebuild all streamed video slots after a menu or an SRAM restore. No
// simulation tick, pathfinding step or new order is consumed by this pass.
void refreshMap(void){
    Byte i;
    press=drag=panState=dmaCount=damageView=0;
    oldTab=oldRadar=district=255;
    lastCash=oldMask=0xffff;
    radarDirty=1;
    for(i=0;i<40;++i)radarBits[i]=0;
    for(i=0;i<7;++i)clockPose[i]=0;
    for(i=0;i<21;++i)imageKey[i]=0;
    for(i=0;i<12;++i)extraView[i]=0;
    for(i=0;i<=LAST;++i)missed[i]=bldView[i]=lastSeen[i]=0;
    for(i=0;i<4;++i)sounds[i]=0;
    status();
    objects();
    dmaEnd=dmaCount*10;
}
void openMap(void){
    Byte y;
    mx=80;my=116;scroll=144;scrollY=128;
    for(y=0;y<28;++y)copyRow(SIDEBAR(y),panelMap+10*y,10);
    oldMask=oldTab=255;
    newGame();
}
void frame(void) {
    dmaCount=0;
    commands();
    simulation();
    status();
    objects();
    dmaEnd=dmaCount*10;
}
