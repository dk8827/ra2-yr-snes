// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright 2026 ra2-decomp contributors
// Copyright 2025 Electronic Arts Inc.; 2026 OpenTS contributors
// EA's GPL Section 7 terms apply (licenses/ra2-decomp/COPYING.md).
// Modified for the SNES on 2026-12-20 from 49cf10356ff4dbb8d022c5a48dd7b313a28b4f94.
// See yr/PORTING.md for the method-level scope of these specializations.
#include "profile.h"
#include "sounds.h"
#ifdef __CC65__
#pragma static-locals(on)
#endif
typedef unsigned char Byte;
#ifdef __CC65__
typedef unsigned int Word;
#else
typedef unsigned short Word;
#endif
#define NONE 0
#define YARD 1
#define POWER 2
#define TENT 3
#define REFINERY 4
#define FACTORY 5
#define GI 6
#define TANK 7
#define MINER 8
#define MCV 9
#define GUARD 1
#define MOVE 2
#define ATTACK 3
#define HARVEST 4
#define WAIT 5
#define DECONSTRUCT 6
#define DELTA 6
#define RADAR 10
#define LAB 11
#define PILL 12
#define AA 13
#define SCOUT 14
#define HEAVY 15
#define ARTY 16
#define ENGINEER 17
#define SPECIAL 18
#define HUNTER 19
#define TYPES 20
#define FOOT(t) ((t)==GI || (t)>=ENGINEER)
#define MOBILE(t) (((t)>=GI && (t)<=MCV) || (t)>=SCOUT)
#define STRUCTURE(t) ((t) && !MOBILE(t))
// 1..5 retain the opening base, 6..19 the mobile roster, 20..29
// hold additional structures. Slot numbers never change on primary loss.
#define FLEET 19
#define SIDE 29
#define LAST (2*SIDE)
#define CELL(a,b) (((Word)(b)<<5)+(a))
#define BASE(i) ((i)>SIDE?SIDE:0)
#define LANE(t) (!MOBILE(t)?0:(FOOT(t)?1:2))
#define OWNER(i) ((i)>SIDE)
#define INDEX(b,t) ((b)?TYPES+(t):(t))
#define TYPE(i) INDEX(OWNER(i),kind[i])
#define LANE_TYPE(q,t) INDEX((q)>=3,t)
#define SOVIET(i) (OWNER(i)!=SOVIET_PLAYER)
#include "steps.h"
#define WALL 255

Word tick, cash[2], spent[2], income[2], hp[LAST+1], balance[6];
Byte kind[LAST+1], ux[LAST+1], uy[LAST+1], heading[LAST+1], cargo[LAST+1], deposit[LAST+1], blocked[LAST+1];
Byte mission[LAST+1], queued[LAST+1], destX[LAST+1], destY[LAST+1], target[LAST+1], delay[LAST+1];
int travel[LAST+1];
Byte airborne[LAST+1],turret[LAST+1],holdAim[LAST+1],construction[LAST+1];
Byte stridePhase[LAST+1],stepFacing[LAST+1];
Byte response[LAST+1],obstruction[LAST+1],scanTime[LAST+1], dug[LAST+1];
Byte muzzle[LAST+1], reload[LAST+1], shot[LAST+1], flight[LAST+1], selected[LAST+1], hit[LAST+1];
#ifdef __CC65__
#pragma bss-name("SHARED")
#endif
Byte field[1024], ore[ORE_COUNT], explored[128], sightMask[128], radarDirty, sounds[4];
Byte product[6], stage[6], rate[6], remain[6], paused[6], shortfall[6], extra[6];
Byte difficulty, funds, escort, playerSide, gameSpeed;
Byte placing, outcome, freeMiner[2], flash, notice, focus, lastClicked, doubleTime;
Byte cx, cy, cursorMode, ghostOK, nearID, homeX, homeY;
Word scroll,scrollY;
#ifdef __CC65__
#pragma bss-name("BSS")
#endif
unsigned long seed;
static const Byte squares[] = {0,1,4,9,16,25,36,49,64,81,100,121,144,169,196,225};
static const signed char vx[] = {1,1,1,0,-1,-1,-1,0};
static const signed char vy[] = {-1,0,1,1,1,0,-1,-1};
static const Byte laneOwner[] = {0,0,0,1,1,1};
Byte rack[LAST+1],beamX[LAST+1],beamY[LAST+1],beam[LAST+1],launchHouse[LAST+1];
Byte rank[LAST+1],burstLeft[LAST+1],disguised[LAST+1],aid[LAST+1];
Byte aboard[LAST+1],passType[LAST+1],loadCount[LAST+1],gunner[LAST+1];
Word experience[LAST+1];
Byte primary[2][TYPES],copies[2][TYPES],rallyX[LAST+1],rallyY[LAST+1];
Byte saleType[LAST+1],oreHome[LAST+1],bonusMiner[LAST+1];
Word tech[2];
static const Byte planX[] = {0,24,21,25,20,25,0,0,0,0,23,0,0,22};
static const Byte planY[] = {0,7,4,3,9,12,0,0,0,0,16,0,0,11};
static const Byte buildOrder[] = {POWER,REFINERY,TENT,FACTORY};

#ifdef __CC65__
#pragma code-name("MOTION")
#endif
static void eva(Byte cue) {
    sounds[1]=cue;
    notice=cue;
    flash=26;
}
static Byte diff(Byte a, Byte b) {return a>b?a-b:b-a;}
static Byte inside(Byte x, Byte y) {
    // Unprojected negative coordinates wrap to bytes. Reject them
    // before touching any per-cell state or indexing a row table.
    return y<32 && x>=mapLeft[y] && x<=mapRight[y];
}
#include "navigation.h"
static Byte sector(Byte x, Byte y) {
    return ((x+y)>>3)*16+((31+x-y)>>2);
}
// Each 64px map sector owns four independently shrouded 32px squares.
// In projected coordinates 2*r*r bounds the ellipse of a circular sight r.
static Byte known(Byte x,Byte y){
    Byte bit;
    bit=(((31+x-y)&2)>>1)+(((x+y)&4)>>1);
    return sightMask[sector(x,y)]&(1<<bit);
}
static Byte scouted[1024];
static void reveal(Byte i){
    Byte x,y,r,a,b,k,mask;
    Word pos;
    const Byte *p;
    pos=CELL(ux[i],uy[i]);r=sight[TYPE(i)];
    if(scouted[pos]>=r)return;
    scouted[pos]=r;
    x=31+ux[i]-uy[i];y=ux[i]+uy[i];
    p=revealMasks+((Word)(r-4)*16+2*(y&7)+((x&2)>>1))*45;
    x>>=2;y>>=3;
    for(b=0;b<5;++b){
        if((Byte)(y+b-2)>=8){p+=9;continue;}
        k=(y+b-2)*16+x-4;
        for(a=0;a<9;++a,++k){
            mask=*p++;
            if(!mask || (Byte)(x+a-4)>=16 || !(mask&~sightMask[k]))continue;
            sightMask[k]|=mask;
            explored[k]=1;
            if(sightMask[k]==15)radarDirty=1;
        }
    }
}
static Byte visible(Byte i){
    return i<=SIDE || known(ux[i],uy[i]);
}
static Byte mineAt(Byte x, Byte y) {
    Byte n;
    for(n=0;n<ORE_COUNT;++n) if(ore[n] && oreX[n]==x && oreY[n]==y) return n+1;
    return 0;
}

#include "mission.h"
Byte oreClaim[ORE_COUNT],dock[LAST+1];
static void releaseOre(Byte i){
    if(deposit[i] && oreClaim[deposit[i]-1]==i)oreClaim[deposit[i]-1]=0;
    deposit[i]=0;
}
static void order(Byte i, Byte m) {
    resetPath(i);
    releaseOre(i);dock[i]=oreHome[i]=0;
    aid[i]=burstLeft[i]=0;
    Mission_Queue(i,m,1);
    scanTime[i]=0;
    if(m!=ATTACK) target[i]=0;
}

// The host compiler samples the PC factory loop for each producer count.
Byte member[LAST+1],formed[TEAMS],teamGoal[TEAMS],scriptPC[TEAMS],teamSucceeded[TEAMS],teamAge[TEAMS];
Byte squad,eventFlags,expansion,siteType,siteRadius,siteStep,siteX,siteY;
Word loadWatts[2],supply[2];
Byte repairClock, repairing[LAST+1];
Byte pending[6][QUEUE_LIMIT];
#ifdef __CC65__
#pragma code-name("ECONOMY")
#endif
static Byte low(Byte b) {
    Byte h;
    h=b!=0;
    return supply[h]<loadWatts[h];
}
static Byte currentRate(Byte q) {
    Byte h,count,power;
    Word index;
    h=laneOwner[q];
    count=copies[h][q%3==1?TENT:q%3==2?FACTORY:YARD];
    power=supply[h]>=loadWatts[h]?100:(supply[h]*100)/loadWatts[h];
    index=(h?303:0)+(count?count-1:0)*101+power;
    return buildRates[(Word)rateIndex[index]*TYPES+product[q]];
}
#include "inventory.h"
#ifdef __CC65__
#pragma code-name("COMBAT")
#endif
#include "combat.h"
#ifdef __CC65__
#pragma code-name("ECONOMY")
#endif
static void removeAt(Byte q,Byte n) {
    --extra[q];
    for(;n<extra[q];++n)pending[q][n]=pending[q][n+1];
}
static Byte removeType(Byte q,Byte type) {
    Byte i;
    for(i=0;i<extra[q];++i)if(pending[q][i]==type){removeAt(q,i);return 1;}
    return 0;
}
static void begin(Byte q,Byte t);
#include "production.h"
#include "maintenance.h"
static void refreshPower(Byte b){
    Byte h,i,t;
    h=b!=0;
    tech[h]=supply[h]=loadWatts[h]=0;
    for(t=1;t<TYPES;++t){
        copies[h][t]=0;
        if(kind[primary[h][t]]!=t)primary[h][t]=0;
    }
    for(i=b+1;i<=b+SIDE;++i){
        t=kind[i];
        if(!STRUCTURE(t))continue;
        if(!primary[h][t])primary[h][t]=i;
        ++copies[h][t];
        tech[h]|=(Word)1<<t;
        loadWatts[h]+=drain[TYPE(i)];
        if(t==POWER)supply[h]+=watts[(h?strength[POWER]+1:0)+hp[i]];
    }
    // An in-progress stage keeps its timer. The next stage uses the
    // aggregate power fraction and the surviving producer count.
    recalc(h);
}
static void maintain(void){
    Byte i;
    repairClock+=DELTA;
    if(repairClock<REPAIR_INTERVAL)return;
    repairClock-=REPAIR_INTERVAL;
    for(i=1;i<=LAST;++i)if(repairing[i]){
        Building_RepairAI(i);
        if(kind[i]==POWER)refreshPower(BASE(i));
    }
}
static Byte buildSlot(Byte b,Byte t){
    Byte i;
    if(copies[b!=0][t]>=3)return 0;
    if(t<=FACTORY && !kind[b+t])return b+t;
    for(i=b+FLEET+1;i<=b+SIDE;++i)if(!kind[i] && !construction[i])return i;
    return 0;
}
// HouseClass::Can_Build for the supported land roster. The installed
// prerequisite masks include each producer. Capacity is a temporary
// restriction and must not remove an otherwise unlocked cameo.
static Byte unlocked(Byte b,Byte t) {
    Word needs;
    if(!t || t==MCV || t==YARD)return 0;
    needs=requiresType[INDEX(b,t)];
    return (tech[b!=0]&needs)==needs;
}
static Byte available(Byte b, Byte t) {
    return unlocked(b,t) && (MOBILE(t) || buildSlot(b,t));
}
static void begin(Byte q,Byte t) {
    shortfall[q]=0;
    if(Factory_Set(q,t,1))Factory_Start(q,0);
}
static void abandon(Byte q) {
    Factory_Abandon(q);shortfall[q]=0;
}
// StripClass::Recalc drops orders for lost prerequisites. Preserve
// unrelated orders in FIFO order, including orders behind a held item.
static void revokeOrders(void){
    Byte q,i,n,t;
    for(q=0;q<3;++q){
        n=0;
        for(i=0;i<extra[q];++i){
            t=pending[q][i];
            if(unlocked(0,t))pending[q][n++]=t;
        }
        extra[q]=n;
        if(product[q] && !unlocked(0,product[q])){
            abandon(q);
            if(!q)placing=0;
            else Factory_Resume(q);
        }
    }
}
static void factoryStep(Byte q) {
    Byte left,wasHeld;
    if(!product[q] || paused[q])return;
    left=DELTA;
    // Skip PC frames on which the countdown cannot reach zero.
    while(left>=remain[q]) {
        left-=remain[q];remain[q]=0;
        wasHeld=shortfall[q];
        Factory_AI(q);
        if(q<3 && !wasHeld && shortfall[q])eva(SFX_Funds);
        if(paused[q]){
            if(q==0)eva(SFX_Complete);  // READY waits for the player to pick the cameo.
            return;
        }
    }
    remain[q]-=left;
}
static void completed(Byte q) {
    if(Factory_Completed(q))Factory_Resume(q);
}

// Refuse partial overlap with any live structure, including another copy.
static Byte footprint(Byte i, Byte t, Byte x, Byte y, Byte write) {
    Byte a,b,u,v;
    Word cell;
    u=x-((width[INDEX(i>SIDE,t)]-1)>>1);
    v=y-((height[INDEX(i>SIDE,t)]-1)>>1);
    for(a=u;a<u+width[INDEX(i>SIDE,t)];++a) for(b=v;b<v+height[INDEX(i>SIDE,t)];++b) {
        if(!inside(a,b)) return 0;
        cell=CELL(a,b);
        if(write) field[cell]=write==2?0:i;
        else if((i<=SIDE && t!=YARD && !known(a,b)) || (field[cell] && (field[cell]!=i || t!=YARD)) || mineAt(a,b)) return 0;
    }
    return 1;
}
static Byte adjacent(Byte b,Byte t,Byte x,Byte y){
    Byte j,d;
    d=adjacency[INDEX(b,t)];
    for(j=1;j<=SIDE;++j)if(STRUCTURE(kind[b+j]) &&
       diff(ux[b+j],x)<=d+((width[INDEX(b,t)]+width[TYPE(b+j)])>>1) &&
       diff(uy[b+j],y)<=d+((height[INDEX(b,t)]+height[TYPE(b+j)])>>1))return 1;
    return 0;
}
static Byte permitted(Byte b, Byte t, Byte x, Byte y) {
    if(t==YARD)return footprint(b+6,t,x,y,0);
    return buildSlot(b,t) && inside(x,y) && adjacent(b,t,x,y) && footprint(b+1,t,x,y,0);
}
static void spawn(Byte i,Byte t,Byte x,Byte y) {
    kind[i]=t;hp[i]=strength[TYPE(i)];ux[i]=x;uy[i]=y;heading[i]=i>SIDE?4:0;
    rack[i]=beam[i]=rank[i]=experience[i]=burstLeft[i]=disguised[i]=aid[i]=0;
    aboard[i]=passType[i]=loadCount[i]=gunner[i]=0;
    airborne[i]=t==SPECIAL && !SOVIET(i);turret[i]=heading[i];holdAim[i]=0;
    construction[i]=STRUCTURE(t)?BUILD_TICKS:0;
    saleType[i]=rallyX[i]=rallyY[i]=oreHome[i]=dock[i]=bonusMiner[i]=0;
    cargo[i]=deposit[i]=muzzle[i]=reload[i]=hit[i]=delay[i]=blocked[i]=0;
    travel[i]=stridePhase[i]=obstruction[i]=response[i]=0;
    scanTime[i]=45;
    dug[i]=target[i]=repairing[i]=mission[i]=pathStep[i]=pathLen[i]=0;
    Mission_Set(i,t==MINER?HARVEST:GUARD);
    if(STRUCTURE(t))refreshPower(BASE(i));
    if(!airborne[i])footprint(i,t,x,y,1);
    if(i<=SIDE) reveal(i);
    if(t==REFINERY){bonusMiner[i]=1;++freeMiner[OWNER(i)];}
}
static void deploy(Byte i) {
    Byte x,y,b,j;
    b=BASE(i); x=ux[i];y=uy[i];
    if(!permitted(b,YARD,x,y)){if(!b)eva(SFX_Invalid);return;}
    field[CELL(x,y)]=0;
    kind[i]=selected[i]=0;
    spawn(b+1,YARD,x,y);
    hp[b+1]=hp[i];
    for(j=1;j<=LAST;++j) {
        if(target[j]==i)target[j]=b+YARD;
        // A replacement unit can leave the factory in this slot on the
        // same tick. Missiles aimed at the MCV belong to the yard.
        if(flight[j] && shot[j]==i)shot[j]=b+YARD;
        if(aid[j]==i)order(j,GUARD);
    }
    for(j=0;j<TEAMS;++j)if(teamGoal[j]==i)teamGoal[j]=b+YARD;
    if(!b){focus=1; eva(SFX_Complete);}
}
static Byte vacant(Byte b) {
    Byte i;
    for(i=b+6;i<=b+FLEET;++i) if(!kind[i] && !aboard[i]) return i;
    return 0;
}
// A paid unit waits behind enemies or hard terrain. Ask one idle friendly
// blocker to scatter outwards, without stealing a player-issued order.
static Byte apron(Byte i,Byte miner){
    Byte j,k,x,y,w,a,b,id,blocker,closest,dist;
    Word cell;
    w=width[TYPE(i)];x=ux[i]-((w-1)>>1);
    y=uy[i]+(height[TYPE(i)]>>1)+1;
    blocker=0;closest=255;
    for(j=x;j<x+w;++j){
        if(!inside(j,y))continue;
        id=field[CELL(j,y)];
        if(id && id!=miner){
            if(id<=LAST && OWNER(id)==OWNER(i) && MOBILE(kind[id]) &&
               mission[id]==GUARD && !dug[id] && !target[id] && !travel[id])blocker=id;
            continue;
        }
        if(kind[i]==REFINERY){
            for(k=BASE(i)+6;k<=BASE(i)+FLEET;++k)if(k!=miner && oreHome[k]==i && dock[k]==j)break;
            if(k<=BASE(i)+FLEET)continue;
        }
        if(!miner){homeX=j;homeY=y;return 1;}
        dist=diff(j,ux[miner]);
        if(dist<closest){closest=dist;homeX=j;homeY=y;}
        if(id || dock[miner]==j){homeX=j;homeY=y;return 1;}
    }
    if(closest!=255)return 1;
    if(blocker){
        cell=CELL(ux[blocker],y);
        for(k=2;k<=4;++k){
            a=ux[blocker]+vx[k];b=y+1;
            if(inside(a,b) && clearStep(cell,k)){
                order(blocker,MOVE);destX[blocker]=a;destY[blocker]=b;
                break;
            }
        }
    }
    return 0;
}
static Byte exitCell(Byte i){return apron(i,0);}
static void production(Byte h) {
    Byte b,q,t,i,k,source;
    b=h?SIDE:0;
    if(freeMiner[h]){
        for(source=b+1;source<=b+SIDE;++source)if(bonusMiner[source] && kind[source]==REFINERY){
            i=vacant(b);
            if(i && exitCell(source)){
                spawn(i,MINER,homeX,homeY);
                bonusMiner[source]=0;--freeMiner[h];
            }
        }
    }
    for(k=0;k<3;++k){
        q=h*3+k;
        t=product[q];
        if(!t) continue;
        factoryStep(q);
        if(stage[q]!=STEP_COUNT || !k)continue;
        i=vacant(b);
        source=primary[h][k==1?TENT:FACTORY];
        if(i && source && exitCell(source)){
            spawn(i,t,homeX,homeY);
            if(t!=MINER && rallyX[source]){
                order(i,MOVE);destX[i]=rallyX[source];destY[i]=rallyY[source];
            }
            completed(q);
            if(!h) eva(SFX_Ready);
        }
    }
}
#ifdef __CC65__
#pragma code-name("MOTION")
#endif
// Local steering. Prefer the direct cell, alternate the side of a detour after waiting.
static const Byte toward[] = {6,7,0,5,0,1,4,3,2};
static Byte facing(Byte i,Byte x,Byte y){
    Byte k;
    k=(x>ux[i]?2:(x==ux[i]?1:0));
    if(y>=uy[i])k+=3;
    if(y>uy[i])k+=3;
    return toward[k];
}
static const signed char steer[]={0,1,-1,2,-2,3,-3};
static void applyHit(Byte i,Byte j,Word damage);
static void move(Byte i,Byte x,Byte y) {
    Byte j,k,d,a,b;
    Word cell;
    if(ux[i]==x && uy[i]==y){if(searcher==i)searcher=0;return;}
    if(airborne[i]){
        d=facing(i,x,y);a=ux[i]+vx[d];b=uy[i]+vy[d];
        if(!inside(a,b))return;
        ux[i]=a;uy[i]=b;heading[i]=stepFacing[i]=d;
        travel[i]+=(d&1)?256:362;
        if(i<=SIDE)reveal(i);
        return;
    }
    if(routeX[i]!=x || routeY[i]!=y){
        resetPath(i);routeX[i]=x;routeY[i]=y;
    }
    if(searcher==i || ((!searcher && !searchUsed) &&
       (pathStep[i]>=2 || obstruction[i]>=BLOCK_DELAY || blocked[i]>=3) && !pathLen[i])){
        detour(i,x,y);
        if(!pathLen[i])return;
    }
    d=facing(i,x,y);
    cell=CELL(ux[i],uy[i]);
    if(pathLen[i]){
        k=path[i][pathTop[i]];
        if(clearStep(cell,k))d=k;
        else pathLen[i]=0;
    }
    // Give a friendly column time to advance before steering off its line.
    j=field[cell+stride[d]];
    if(j && j<=LAST && OWNER(j)==OWNER(i) && travel[j]>0 && blocked[i]<2){
        ++blocked[i];return;
    }
    for(j=0;j<7;++j){
        k=(d+((i&1)?steer[j]:-steer[j]))&7;
        a=ux[i]+vx[k]; b=uy[i]+vy[k]; cell=CELL(a,b);
        if(!inside(a,b))continue;
        if(field[cell] && field[cell]<=LAST && Unit_Overrun(i,field[cell])){
            if(heading[i]==k)applyHit(i,field[cell],65535u);
            else {heading[i]=k;return;}
        }
        if(!clearStep(CELL(ux[i],uy[i]),k))continue;
        if(j>0 && k==((heading[i]+4)&7) && blocked[i]<2) continue;
        // The supported ROT advances about one sector per update. Keep the
        // selected route until the hull is aligned, even across wraparound.
        if(!FOOT(kind[i]) && heading[i]!=k){
            heading[i]=(heading[i]+(((k-heading[i])&7)<=4?1:7))&7;
            if(kind[i]==TANK && !target[i] && !holdAim[i])turret[i]=heading[i];
            if(heading[i]!=k)return;
        }
        if(pathLen[i]){
            --pathLen[i];
            pathTop[i]=(pathTop[i]-1)&(ROUTE-1);
        }
        if(diff(a,x)+diff(b,y)>=diff(ux[i],x)+diff(uy[i],y))++pathStep[i];
        else pathStep[i]=0;
        field[CELL(ux[i],uy[i])]=0;
        field[cell]=i; ux[i]=a;uy[i]=b;heading[i]=k;
        // Carry the fractional distance past the cell boundary. Heading
        // zero is north-east in cell coordinates, so even steps are diagonal.
        travel[i]+=(k&1)?256:362;
        stepFacing[i]=k;
        obstruction[i]=j?obstruction[i]+DELTA:0;
        if(i<=SIDE) reveal(i);
        blocked[i]=0;
        return;
    }
    ++blocked[i];obstruction[i]+=DELTA;
}
static void harvest(Byte i) {
    Byte n,j,best,dist,r;
    r=oreHome[i];
    if(!r || kind[r]!=REFINERY)oreHome[i]=r=primary[OWNER(i)][REFINERY];
    if(!r){if(searcher==i)searcher=0;return;}
    n=deposit[i];
    if(n && !ore[n-1]){releaseOre(i);n=0;}
    if(!n && cargo[i]<capacity[OWNER(i)]){
        best=255;
        for(j=0;j<ORE_COUNT;++j) if(!oreClaim[j] && ore[j] && (!field[CELL(oreX[j],oreY[j])] ||
                                                        field[CELL(oreX[j],oreY[j])]==i)){
            dist=diff(ux[i],oreX[j])+diff(uy[i],oreY[j]);
            if(dist<best){n=j+1;best=dist;}
        }
        deposit[i]=n;
        if(n)oreClaim[n-1]=i;
    }
    if(cargo[i]==capacity[OWNER(i)] || (!n && cargo[i])){
        // War Miners drive to the refinery. Chrono Miners teleport.
        releaseOre(i);
        // Pick a free dock from the ore field, then keep the reservation
        // while driving. A new refinery may have opened since departure.
        if(!dock[i] && copies[OWNER(i)][REFINERY]>1){
            best=255;
            for(j=BASE(i)+1;j<=BASE(i)+SIDE;++j)if(kind[j]==REFINERY){
                dist=diff(ux[i],ux[j])+diff(uy[i],uy[j]);
                if(dist<best && apron(j,i)){r=j;best=dist;}
            }
            if(best==255){delay[i]=4;return;}
            oreHome[i]=r;
        }else if(!apron(r,i)){dock[i]=0;delay[i]=4;return;}
        dock[i]=homeX;
        if(SOVIET(i) && (ux[i]!=homeX || uy[i]!=homeY)){
            move(i,homeX,homeY);return;
        }
        field[CELL(ux[i],uy[i])]=0;
        ux[i]=homeX; uy[i]=homeY; field[CELL(homeX,homeY)]=i;
        cash[OWNER(i)]+=cargo[i]*ORE_VALUE;
        income[OWNER(i)]+=cargo[i]*ORE_VALUE;
        cargo[i]=dock[i]=oreHome[i]=0;delay[i]=5;resetPath(i);
        if(i<=SIDE)reveal(i);
        return;
    }
    if(!n){if(searcher==i)searcher=0;delay[i]=15;return;}
    --n;
    if(ux[i]==oreX[n] && uy[i]==oreY[n]){
        // UnitClass::Do_MISSION_HARVEST waits nine animation stages.
        // CellClass::Reduce_Tiberium(1) transfers one usable level.
        if(!Unit_Harvesting(i,n)){releaseOre(i);return;}
        delay[i]=(9*LOAD_RATE+DELTA-1)/DELTA-1;
    } else {
        if(field[CELL(oreX[n],oreY[n])]) releaseOre(i);
        else move(i,oreX[n],oreY[n]);
    }
}
#ifdef __CC65__
#pragma code-name("COMBAT")
#endif
// Each house has rifle, cannon, then deployed GI or War Miner.
static Byte armed(Byte i){return (kind[i]>=SCOUT && kind[i]!=ENGINEER) || kind[i]==GI || kind[i]==TANK || (kind[i]==MINER && SOVIET(i));}
static Byte weaponSlot(Byte i){
    Byte first;
    first=i>SIDE?3:0;
    if(kind[i]==TANK)return first+1;
    if(kind[i]==MINER || (dug[i] && Infantry_Weapon(i)))return first+2;
    return first;
}
static Word distanceLeptons(Byte i,Byte x,Byte y){
    return leptons[CELL(diff(ux[i],x),diff(uy[i],y))];
}
static Byte distanceTo(Byte i,Byte x,Byte y){
    return distanceLeptons(i,x,y)>>8;
}
static Byte canEngage(Byte i,Byte j);
static Byte advancedRange(Byte i,Byte j);
static Byte inRange(Byte i,Byte j){
    Byte a,b;
    if(!kind[j])return 0;
    if(kind[i]>=SCOUT)return advancedRange(i,j);
    if(airborne[j])return 0;
    a=diff(ux[i],ux[j]);b=diff(uy[i],uy[j]);
    if(a>15 || b>15)return 0;
    return squares[a]+squares[b]<=fireRadius2[weaponSlot(i)*TYPES+kind[j]];
}
static Word threat(Byte i,Byte j){
    Byte w,n;
    if(kind[i]>=SCOUT)return 4096-distanceTo(i,ux[j],uy[j])*64;
    w=weaponSlot(i);
    n=w*42+(target[j]==i?21:0)+(dug[j]?20:kind[j]);
    return baseThreat[n]+scoreAt(healthOffset[n]+hp[j])+
           distanceThreat[(Word)w*45+distanceTo(i,ux[j],uy[j])];
}
enum { FIRE_OK, FIRE_ILLEGAL, FIRE_REARM, FIRE_RANGE, FIRE_CANT };
#include "targeting.h"
static void attack(Byte i,Byte j) {
    order(i,ATTACK);
    destX[i]=destY[i]=0;
    target[i]=j;
}
#define EFFECTS 6
Byte fxNext,fxX[EFFECTS],fxY[EFFECTS],fxLife[EFFECTS],fxType[EFFECTS];
static void burst(Byte x,Byte y,Byte type){
    fxX[fxNext]=x;fxY[fxNext]=y;fxType[fxNext]=type;
    fxLife[fxNext]=type && type<10?6:3;
    if(++fxNext==EFFECTS)fxNext=0;
}
// One preferred slot per firer. Reused actors cannot recall a shell.
Byte launchX[LAST+1],launchY[LAST+1],landX[LAST+1],landY[LAST+1];
Byte payback[LAST+1],warhead[LAST+1],duration[LAST+1];
static Byte transferring;
static void removeActor(Byte j, Byte sale) {
    Byte t,b,i,q;
    t=kind[j];b=BASE(j);
    if(!sale && !transferring && visible(j)){
        burst(ux[j],uy[j],t==GI?1+OWNER(j):FOOT(t)?3+2*(t-ENGINEER)+OWNER(j):0);
        sounds[3]=SFX_Blast;
    }
    saleType[j]=sale?t:0;
    construction[j]=sale && STRUCTURE(t)?BUILD_TICKS:0;
    if(!airborne[j])footprint(j,t,ux[j],uy[j],2);
    if(loadCount[j])for(i=b+6;i<=b+FLEET;++i)
        if(aboard[i]==j)aboard[i]=passType[i]=0;
    if(searcher==j)searcher=0;
    releaseOre(j);dock[j]=0;
    member[j]=0;
    for(i=0;i<TEAMS;++i)if(teamGoal[i]==j)teamGoal[i]=0;
    hp[j]=0;kind[j]=selected[j]=repairing[j]=0;
    if(STRUCTURE(t))refreshPower(b);
    if(j==focus)focus=0;
    if(t==REFINERY){
        if(bonusMiner[j]){bonusMiner[j]=0;--freeMiner[OWNER(j)];}
        for(i=b+6;i<=b+FLEET;++i)if(oreHome[i]==j)dock[i]=oreHome[i]=0;
    }
    if(STRUCTURE(t) && !copies[OWNER(j)][t]){
        if(!b)revokeOrders();
        else if(t==YARD || t==TENT || t==FACTORY){
            q=t==YARD?3:(t==TENT?4:5);
            extra[q]=0;abandon(q);
        }
    }
    for(i=1;i<=LAST;++i){
        if(target[i]==j) {target[i]=0;if(mission[i]==ATTACK)order(i,GUARD);}
        if(payback[i]==j)payback[i]=0;
        if(shot[i]==j)shot[i]=0;
        if(aid[i]==j)order(i,GUARD);
    }
    if(sale)House_Refund(b!=0,b?aiRefund[t]:saleCredit[t]);
    else if(!b && !transferring) eva(low(0) && t==POWER?SFX_Power:SFX_Lost);
    for(i=b+1;i<=b+SIDE;++i) if(kind[i] && (STRUCTURE(kind[i]) || kind[i]==MCV))return;
    outcome=b?1:2;
    eva(b?SFX_Win:SFX_Lose);
}
#define MINUTE 900
Word alarm,teamWait,expertWait,warningDelay;
Byte repairWait,aiState;
static void Techno_Defend(Byte j);
static void applyHit(Byte i,Byte j,Word damage){
    Word threshold;
    if(!damage || !kind[j])return;
    if(damage!=65535u){
        if(i && rank[i])damage+=damage*(VETERANCOMBAT-100)/100;
        if(rank[j])damage=damage*100/VETERANARMOR;
    }
    if(!damage)damage=1;
    if(damage>=hp[j] && i && OWNER(i)!=OWNER(j) && MOBILE(kind[i]) && trainable[TYPE(i)] && rank[i]<VETERANCAP){
        threshold=price[TYPE(i)]*VETERANRATIO;
        experience[i]+=price[TYPE(j)];
        while(rank[i]<VETERANCAP && experience[i]>=threshold){
            ++rank[i];experience[i]-=threshold;
            if(i<=SIDE)sounds[1]=SFX_Promoted;
        }
    }
    if(i>SIDE && j<=SIDE && STRUCTURE(kind[j]) && !warningDelay){
        sounds[1]=SFX_UnderAttack;warningDelay=MINUTE;
    }
    if(i && j>SIDE && STRUCTURE(kind[j])){
        alarm=MINUTE;
        Techno_Defend(i);
    }
    if(damage>=hp[j])removeActor(j,0);
    else {
        hp[j]-=damage;hit[j]=3;
        if(i && Techno_Retaliate(j,i) && (j>SIDE || inRange(j,i) ||
            distanceLeptons(j,ux[i],uy[i])<=((Word)sight[TYPE(j)]<<8)+128))attack(j,i);
        if(kind[j]==POWER){
            Byte before;
            before=low(BASE(j));refreshPower(BASE(j));
            if(j<=SIDE && !before && low(0))eva(SFX_Power);
        }
    }
}
#ifdef __CC65__
#pragma code-name("MOTION")
#endif
static int atLeastOne(int n){return n>0?n:1;}
static Byte arrived(Byte i){
    Byte a,b;
    a=diff(ux[i],destX[i]);b=diff(uy[i],destY[i]);
    if(!a && !b)return 1;
    if(airborne[i])return 0;
    if(a<=4 && b<=4){
        Byte id;
        id=field[CELL(destX[i],destY[i])];
        if(id && id<=LAST && STRUCTURE(kind[id]))return touches(id,ux[i],uy[i]);
    }
    return a<=2 && b<=2 && squares[a]+squares[b]<=CLOSE_ENOUGH2 &&
           field[CELL(destX[i],destY[i])]!=0;
}
static void advancedApproach(Byte i,Byte j);
static void approach(Byte i,Byte j){
    Byte k,d,x,y;
    Word n;
    if(kind[i]>=SCOUT){advancedApproach(i,j);return;}
    if(inRange(i,j)){if(searcher==i)resetPath(i);return;}
    if(Infantry_Deployed(i)){order(i,GUARD);return;}
    // Reuse a clear firing position until the target moves out of reach.
    if(destX[i] && destY[i] && !field[CELL(destX[i],destY[i])] &&
       distanceTo(j,destX[i],destY[i])<weaponRange[weaponSlot(i)]){
        move(i,destX[i],destY[i]);return;
    }
    d=facing(j,ux[i],uy[i]);
    for(k=0;k<7;++k){
        n=((Word)weaponSlot(i)*TYPES+kind[j])*8+((d+steer[k])&7);
        x=ux[j]+aimX[n];y=uy[j]+aimY[n];
        if(inside(x,y) && !field[CELL(x,y)]){
            destX[i]=x;destY[i]=y;
            move(i,x,y);return;
        }
    }
    move(i,ux[j],uy[j]);
}
#include "foot.h"
#ifdef __CC65__
#pragma code-name("COMBAT")
#endif
#include "arsenal.h"
// A shell keeps its launch and impact coordinates. On death only the
// retaliation reference is detached, even if the slot is later recycled.
static void impact(Byte p){
    Byte j,w,x,y,band,dx,dy;
    Word radius,dist;
    if(warhead[p]>=6){advancedImpact(p);return;}
    w=warhead[p];x=landX[p];y=landY[p];radius=spread[w];
    if(known(x,y)){
        burst(x,y,0);
    }
    for(j=1;j<=LAST && !outcome;++j)if(kind[j] && !airborne[j]){
        dx=diff(ux[j],x);dy=diff(uy[j],y);
        if(dx>2 || dy>2)continue;
        dist=leptons[CELL(dx,dy)];
        // A moving actor has reserved its next cell. Check the remaining
        // step in leptons when it is entering or leaving the blast cell.
        if(travel[j]>0){
            if(!dist)dist=travel[j];
            else if(ux[j]-vx[stepFacing[j]]==x && uy[j]-vy[stepFacing[j]]==y)
                dist-=travel[j];
        }
        if(dist>radius)continue;
        band=dist?(dist*8+radius/2)/radius:0;
        applyHit(payback[p],j,blastDamage[(Word)w*9*TYPES+band*TYPES+kind[j]]);
    }
}
static Byte fire(Byte i,Byte j){
    Byte w,p,d;
    w=weaponSlot(i);
    if(kind[i]>=SCOUT || (rank[i]==2 && (kind[i]==TANK || (kind[i]==GI && !dug[i]))))return advancedFire(i,j);
    if(ballistic[w]){
        p=i;
        if(flight[p]){
            for(p=1;p<=LAST && flight[p];++p){}
            if(p>LAST)return 0;
        }
        shot[p]=j;payback[p]=i;warhead[p]=w;
        launchX[p]=ux[i];launchY[p]=uy[i];
        landX[p]=ux[j];landY[p]=uy[j];
        d=(distanceLeptons(i,landX[p],landY[p])+128)>>8;
        duration[p]=flight[p]=airTime[w*13+d];
    }else{
        applyHit(i,j,blastDamage[(Word)w*9*TYPES+kind[j]]);
    }
    muzzle[i]=2;
    if(kind[i]==TANK)holdAim[i]=TURRET_WAIT;
    reload[i]=Techno_Rearm(rearm[w],faster(i));
    return 1;
}
static Byte elapsed(Byte frames){return frames>DELTA?frames-DELTA:0;}
// Defense acquisition keeps ground and air targets in separate domains.
static void defenseAI(Byte i){
    Byte j,first,best,gun,range,d,aim;
    gun=2*OWNER(i)+(kind[i]==AA);
    if(muzzle[i])--muzzle[i];
    reload[i]=elapsed(reload[i]);
    if(!Building_Online(i,gun)){target[i]=0;return;}
    if(kind[i]==AA && !reload[i] && intercept(i,gun)){target[i]=0;return;}
    first=OWNER(i)?1:SIDE+1;
    best=0;range=255;
    for(j=first;j<first+SIDE;++j)if(MOBILE(kind[j]) && !disguised[j] && airborne[j]==(kind[i]==AA)){
        Byte a,b;
        a=diff(ux[i],ux[j]);b=diff(uy[i],uy[j]);
        if(a>12 || b>12)continue;
        if((Word)squares[a]+squares[b]>gunRange2[gun] || !gunDamage[gun*TYPES+kind[j]])continue;
        d=squares[a]+squares[b];
        if(d<range && (OWNER(i) || visible(j))){range=d;best=j;}
    }
    target[i]=best;
    if(!best)return;
    aim=facing(i,ux[best],uy[best]);
    if((SOVIET(i) || kind[i]==AA) && heading[i]!=aim){
        heading[i]=(heading[i]+(((aim-heading[i])&7)<=4?1:7))&7;
        if(heading[i]!=aim)return;
    }
    heading[i]=aim;
    if(reload[i])return;
    muzzle[i]=2;reload[i]=Techno_Rearm(gunReload[gun],0);
    if(visible(i))sounds[2]=SFX_Rifle;
    applyHit(i,best,gunDamage[gun*TYPES+kind[best]]);
}
static void unitAI(Byte i) {
    Byte j,t,aim;
    t=kind[i];

    if(muzzle[i])--muzzle[i];
    reload[i]=elapsed(reload[i]);
    scanTime[i]=elapsed(scanTime[i]);
    response[i]=elapsed(response[i]);
    if(kind[i]>=SCOUT || rank[i])abilities(i);
    if(target[i] && (airborne[target[i]] || disguised[target[i]]) && !canEngage(i,target[i])){
        // Losing an incidental target must not cancel travel or harvesting.
        if(mission[i]==ATTACK)order(i,GUARD);
        else target[i]=burstLeft[i]=0;
    }
    if(armed(i) && !aid[i] && !REPAIR_IFV(i)){
        if(Techno_ScanReady(i) && Techno_MobileMission(i) && Techno_Opportunity(i))
            Techno_Nearby(i);
        j=target[i];
        aim=0;
        if(t>=SCOUT && t<=ARTY)turret[i]=j?facing(i,ux[j],uy[j]):heading[i];
        if(t==TANK && (j || holdAim[i] || turret[i]!=heading[i])){
            if(holdAim[i])--holdAim[i];
            aim=Unit_Rotation(i,j);
            if(turret[i]!=aim)turret[i]=(turret[i]+(((aim-turret[i])&7)<=4?1:7))&7;
        }
        if(j && !rack[i] && (t!=TANK || turret[i]==aim) && Techno_CanFire(i,j)==FIRE_OK){
            if(t!=TANK && mission[i]!=MOVE && mission[i]!=HARVEST)heading[i]=facing(i,ux[j],uy[j]);
            if(!fire(i,j))return;
            if(visible(i)) sounds[2]=SOVIET(i)?
                (t==TANK?SFX_Rhino:t==MINER?SFX_WarMiner:SFX_Carbine):
                (t==TANK?SFX_Cannon:dug[i]?SFX_Para:SFX_Rifle);
        }
    }
    if(travel[i]>0){
        travel[i]-=stepSpeed(i);
        if(travel[i]>0)return;
    }else travel[i]=0;
    if(delay[i]){--delay[i];return;}
    if(aid[i])service(i);
    else if(Mission_Get(i)==HARVEST)harvest(i);
    else if(mission[i]==MOVE)Foot_Move(i);
    else if(mission[i]==ATTACK)Foot_Attack(i);
}
#ifdef __CC65__
#pragma code-name("HOUSE")
#endif
#include "defense.h"

enum {STATE_BUILDUP, STATE_BROKE, STATE_ATTACKED};
enum {URGENCY_NONE, URGENCY_LOW, URGENCY_CRITICAL};
static Byte miners(void){
    Byte i,n;
    n=0;
    for(i=SIDE+6;i<=LAST;++i)if(kind[i]==MINER)++n;
    return n;
}
static Byte oreLeft(void){
    Byte i;
    for(i=0;i<ORE_COUNT;++i)if(ore[i])return 1;
    return 0;
}
static Byte nextNode(void);
static void liquidate(void){
    Byte i;
    for(i=SIDE+1;i<=LAST && !outcome;++i)if(STRUCTURE(kind[i]))removeActor(i,1);
}
// Supported QuarryType values in the installed small armor script.
static Byte teamTarget(Byte leader,Byte quarry){
    Byte j,goal,t;
    Word best,value;
    best=goal=0;
    for(j=1;j<=SIDE;++j)if(kind[j]){
        t=kind[j];
        if(!canEngage(leader,j))continue;
        if(quarry==3 && t!=MINER)continue;
        if(quarry==5 && (!MOBILE(t) || t<TANK))continue;
        if(quarry==2 && MOBILE(t))continue;
        value=threat(leader,j);
        if(value>best){goal=j;best=value;}
    }
    return goal;
}
static void coordinate(void){
    Byte i;
    for(i=SIDE+6;i<=LAST;++i)if(member[i]==squad+1 && target[i]!=teamGoal[squad])
        attack(i,teamGoal[squad]);
}
static int maxDistance(int x,int y){
    if(x<0)x=-x;
    if(y<0)y=-y;
    return x>y?x:y;
}
#include "taskforce.h"

static void mobilize(void){
    Byte i,n,leader;
    if(House_Teams()>=(difficulty?TEAMS:1))return;
    squad=formed[0]?1:0;
    n=0;
    for(i=SIDE+6;i<=SIDE+FLEET;++i)if(!member[i] && kind[i]==TANK && mission[i]!=ATTACK)++n;
    if(n<TEAM_SIZE || (kind[SIDE+YARD] && difficulty<2 && n<TEAM_SIZE+RESERVES[difficulty])){
        // With no ore or production left, use the surviving defenders.
        if((!kind[SIDE+FACTORY] && !kind[SIDE+YARD]) ||
           (!oreLeft() && !product[5] && cash[1]<price[TYPES+TANK])){
            for(i=SIDE+6;i<=SIDE+FLEET;++i)if(!member[i] && (kind[i]==TANK || kind[i]==GI)){
                leader=teamTarget(i,1);if(leader)attack(i,leader);
            }
        }
        return;
    }
    n=0;
    for(i=SIDE+6;i<=SIDE+FLEET && n<TEAM_SIZE;++i)
        if(!member[i] && kind[i]==TANK && mission[i]!=ATTACK){member[i]=squad+1;++n;}
    teamAge[squad]=teamGoal[squad]=teamSucceeded[squad]=0;
    Script_Line(0);
    Team_Ready(n);
}
static void teamAI(void){
    Byte i,n,leader,op,ready;
    if(!formed[squad])return;
    n=0;
    for(i=SIDE+6;i<=SIDE+FLEET;++i)if(member[i]==squad+1)++n;
    if(!Team_Ready(n)){formed[squad]=teamGoal[squad]=0;return;}
    if(alarm)return;
    leader=Team_Leader();
    op=script[scriptPC[squad]];
    if(op==54){
        ready=1;
        for(i=SIDE+6;i<=SIDE+FLEET;++i)if(member[i]==squad+1){
            if(!teamAge[squad]){
                order(i,MOVE);destX[i]=17+squad*3;destY[i]=7+(i%TEAM_SIZE)+squad*7;
            }
            if(mission[i]==MOVE)ready=0;
        }
        if(ready || ++teamAge[squad]>=36)Script_Next();
    }else if(op==49)Team_Success();
    else Team_Attack(leader,op);
    if(!Script_Remaining())Script_Line(sizeof(script)-1);
}
// Raise money in reverse base-node order. Preserve the recovery chain and
// stop as soon as the outstanding refinery or miner can be financed.
static void raiseMoney(void){
    Byte t,q;
    Word needed;
    t=kind[SIDE+REFINERY]?MINER:REFINERY;
    q=t==MINER?5:3;
    needed=product[q]==t?balance[q]:price[TYPES+t];
    if(product[q] && product[q]!=t)abandon(q);
    if(cash[1]<needed && t==REFINERY && kind[SIDE+FACTORY])removeActor(SIDE+FACTORY,1);
    if(cash[1]<needed && kind[SIDE+TENT])removeActor(SIDE+TENT,1);
    if(cash[1]<needed)mobilize();
}
#include "house.h"
static Byte nextNode(void){
    Byte i,t;
    for(i=0;i<4;++i){
        t=buildOrder[i];
        if(!kind[SIDE+t] && available(SIDE,t) && House_Replace(t))return t;
    }
    // A team check latches the elapsed-time event. Expansion waits for
    // a working economy and uses the same paid queue as the opening.
    if(expansion && difficulty && copies[1][FACTORY] && oreLeft() &&
       (!(copies[0][AA] || copies[0][RADAR]) || copies[1][AA])){
        if(copies[1][POWER]<2 && available(SIDE,POWER) && cash[1]>price[TYPES+POWER]+CREDIT_RESERVE)return POWER;
        if(copies[1][REFINERY]<2 && available(SIDE,REFINERY) && cash[1]>price[TYPES+REFINERY]+CREDIT_RESERVE)return REFINERY;
    }
    if((copies[0][AA] || copies[0][RADAR] || (difficulty==2 && expansion)) && cash[1]>CREDIT_RESERVE){
        if(!copies[1][RADAR] && available(SIDE,RADAR))return RADAR;
        if(!SOVIET_PLAYER && copies[1][POWER]==1 && available(SIDE,POWER))return POWER;
        if(!copies[1][AA] && available(SIDE,AA) && !low(SIDE))return AA;
    }
    return 0;
}
static void supportTeam(void){
    Byte i,t,n;
    t=SOVIET_PLAYER?SPECIAL:ARTY;
    n=0;
    for(i=SIDE+6;i<=SIDE+FLEET;++i)if(kind[i]==t){
        ++n;
        if(kind[YARD] && mission[i]==GUARD && !target[i])attack(i,YARD);
    }
    i=SOVIET_PLAYER?4:5;
    if(n<1 && !product[i] && available(SIDE,t) && cash[1]>=price[TYPES+t]+CREDIT_RESERVE)begin(i,t);
}
// Search from a preferred base node in widening rings. Score a bounded
// batch per AI turn so a blocked site cannot stall the SNES frame.
static Byte findSite(Byte t){
    Byte x,y,r,k,u,v,i,d,cx,cy;
    Word weight,best;
    if(siteType!=t){
        siteType=t;siteStep=siteRadius=0;
        siteX=planX[t]+ux[SIDE+YARD]-24;
        siteY=planY[t]+uy[SIDE+YARD]-7;
        if(t==POWER && copies[1][POWER]){siteX=27;siteY=16;}
        if(t==REFINERY && copies[1][REFINERY]){
            u=ux[SIDE+REFINERY];v=uy[SIDE+REFINERY];
            best=0xffff;
            for(i=0;i<ORE_COUNT;++i)if(ore[i]){
                weight=House_Weight(oreX[i],oreY[i],u,v,i);
                if(weight<best){best=weight;siteX=oreX[i];siteY=oreY[i];}
            }
        }
    }
    cx=siteX;cy=siteY;best=0xffff;
    for(i=0;i<8;++i){
        r=siteRadius;k=siteStep;
        x=cx-r;y=cy-r;d=r*2;
        if(r){
            if(k<d)x+=k;
            else if(k<2*d){x+=d;y+=k-d;}
            else if(k<3*d){x+=3*d-k;y+=d;}
            else y+=4*d-k;
        }
        if(!r || ++siteStep>=8*r){
            siteStep=0;
            if(++siteRadius>30)siteRadius=0;
        }
        if(!inside(x,y) || !permitted(SIDE,t,x,y))continue;
        weight=House_Weight(x,y,cx,cy,diff(x,ux[SIDE+YARD])+diff(y,uy[SIDE+YARD]));
        if(weight<best){u=x;v=y;best=weight;}
        if(!r)break;
    }
    if(best==0xffff)return 0;
    siteX=u;siteY=v;siteType=0;
    return 1;
}
static void opponent(void){
    Byte i,t;
    if(kind[SIDE+6]==MCV)deploy(SIDE+6);
    if(!expertWait){
        House_Expert();
        expertWait=105+1+Random_Next()%7;
    }
    if(outcome)return;
    for(i=SIDE+1;i<=SIDE+FACTORY && !repairWait;++i)if(kind[i])House_Repair(i);
    if(stage[3]==STEP_COUNT){
        t=product[3];
        if(findSite(t)){
            if(t==REFINERY && copies[1][REFINERY])expansion=0;
            spawn(buildSlot(SIDE,t),t,siteX,siteY);completed(3);
        }
    }else siteType=0;
    House_Building();
    if(vacant(SIDE)){
        if(copies[1][RADAR])supportTeam();
        if(kind[SIDE+FACTORY])House_Unit();
        else if(!kind[SIDE+YARD] && kind[SIDE+TENT] && !product[4] && cash[1]>=price[TYPES+GI])begin(4,GI);
    }
    // Infantry hold the approaches while the tank team is away.
    if(kind[SIDE+TENT] && !product[4] && cash[1]>=price[TYPES+GI]+CREDIT_RESERVE &&
       kind[SIDE+FACTORY] && vacant(SIDE)){
        t=0;
        for(i=SIDE+6;i<=LAST;++i)if(kind[i]==GI)++t;
        if(t<RESERVES[difficulty]+1)begin(4,GI);
    }
    if(!teamWait){
        Trigger_Set(0);
        if(!alarm){
            mobilize();
            if(Trigger_Spring(House_Teams()))expansion=1;
        }
        teamWait=TEAM_DELAY[difficulty];
    }
    // Dispatch a flanking team as soon as there is a second full group.
    if(difficulty && !alarm && (tick&31)==1 && House_Teams()==1){
        mobilize();
    }
    for(squad=0;squad<TEAMS;++squad)teamAI();
    squad=0;
}
#ifdef __CC65__
#pragma code-name("COMBAT")
#endif
void newGame(void) {
    Byte n;
    teamWait=TEAM_DELAY[difficulty];
    cash[0]=cash[1]=startingCash[funds]; seed=1;
    for(n=0;n<TREE_COUNT;++n) field[CELL(treeX[n],treeY[n])]=WALL;
    for(n=0;n<ORE_COUNT;++n) ore[n]=11;
    spawn(6,MCV,7,24);
    if(escort)spawn(7,TANK,10,22);
    if(escort==2)spawn(8,TANK,11,24);
    spawn(SIDE+6,MCV,24,7);
    if(escort)spawn(SIDE+7,TANK,20,6);
    if(escort==2)spawn(SIDE+8,TANK,22,11);
    selected[6]=1;focus=6;
}
void simulation(void) {
    Byte i;
    if(outcome)return;
    ++tick;searchUsed=0;
    if(searcher && (!kind[searcher] || (mission[searcher]!=MOVE &&
       mission[searcher]!=ATTACK && mission[searcher]!=HARVEST)))searcher=0;
    if(flash)--flash;
    for(i=0;i<EFFECTS;++i)if(fxLife[i])--fxLife[i];
    for(i=YARD;i<=SIDE;++i){
        if(construction[i])--construction[i];
        if(construction[i+SIDE])--construction[i+SIDE];
    }
    for(i=1;i<=LAST && !outcome;++i)if(flight[i]){
        if(warhead[i]>=6)updateFlight(i);
        if(!--flight[i])impact(i);
    }
    if(outcome)return;
    if(doubleTime)--doubleTime;
    alarm=alarm>DELTA?alarm-DELTA:0;
    warningDelay=warningDelay>DELTA?warningDelay-DELTA:0;
    teamWait=teamWait>DELTA?teamWait-DELTA:0;
    expertWait=expertWait>DELTA?expertWait-DELTA:0;
    repairWait=elapsed(repairWait);
    if((tick&3)==1)opponent();
    maintain();
    production(0); production(1);
    for(i=1;i<=LAST && !outcome;++i)if(kind[i]){
        if(hit[i])--hit[i];
        if(kind[i]==PILL || kind[i]==AA)defenseAI(i);
        else if(MOBILE(kind[i])){
            unitAI(i);
            stridePhase[i]=travel[i]>0?(stepFacing[i]<<5)+((travel[i]+8)>>4):0;
        }
    }
    // A moving target can enter range or a miner can begin unloading
    // without another move() call. Never leave the shared queue locked.
    if(searcher && !searchUsed)searcher=0;
}
