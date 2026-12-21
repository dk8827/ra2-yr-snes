// SPDX-License-Identifier: GPL-3.0-or-later
// The paired weapon rows are produced by builder/profile.py. An odd
// index selects the elite version. 0..5 in warhead[] remain the original
// six ballistic profiles. The extended profiles start at offset six.
#ifdef __CC65__
#pragma code-name("ARSENAL")
#endif
#define ROCKET 14
#define PRISM 4
#define REPAIR_IFV(i) (kind[i]==SCOUT && !SOVIET(i) && gunner[i]==ENGINEER)
#define MIRAGE(i) (kind[i]==HEAVY && !SOVIET(i))
#define V3(i) (kind[i]==ARTY && SOVIET(i))
#define DOG(i) (kind[i]==HUNTER && SOVIET(i))
static Byte faster(Byte i){
    return rank[i]==2 || (rank[i] && fastReload[TYPE(i)]);
}
static Word stepSpeed(Byte i){
    Word n;
    n=speedOf[TYPE(i)]*DELTA;
    return rank[i]?n*VETERANSPEED/100:n;
}
static Byte armament(Byte i,Byte air){
    Byte t,w;
    t=kind[i];
    if(t==GI)w=SOVIET(i)?36:34;
    else if(t==TANK)w=SOVIET(i)?32:30;
    else if(t==SCOUT && !SOVIET(i) && gunner[i])w=gunner[i]==GI?24:26;
    else if(air && SOVIET(i))w=t==HEAVY?22:20;
    else w=(SOVIET(i)?10:0)+2*(t-SCOUT-(t>ENGINEER));
    return w+(rank[i]==2);
}
static Word separation(Byte i,Byte j){
    Byte x,y;
    x=diff(ux[i],ux[j]);y=diff(uy[i],uy[j]);
    return (Word)x*x+(Word)y*y;
}
static Byte canEngage(Byte i,Byte j){
    if(!kind[j] || REPAIR_IFV(i) || kind[i]==ENGINEER)return 0;
    if(disguised[j] && separation(i,j)>2)return 0;
    if(airborne[j])
        return airborne[i] || (kind[i]==SCOUT && (SOVIET(i) || !gunner[i])) ||
               (SOVIET(i) && kind[i]==HEAVY);
    // Only the Allied IFV uses its passenger as a gunner.
    if(kind[i]==HUNTER || (!SOVIET(i) && gunner[i]==HUNTER))return FOOT(kind[j]);
    return 1;
}
static Byte advancedRange(Byte i,Byte j){
    Byte w;
    Word reachLimit;
    if(!canEngage(i,j))return 0;
    w=armament(i,airborne[j]);
    if(minRange2[w] && separation(i,j)<minRange2[w])return 0;
    // TechnoClass::In_Weapon_Range, flat ground. The minimum range
    // is measured to the center before applying the foundation bonus.
    reachLimit=shotReach[w];
    if(airborne[j])reachLimit+=airBonus[TYPE(i)];
    if(STRUCTURE(kind[j]))reachLimit+=(width[TYPE(j)]+height[TYPE(j)])<<6;
    return distanceLeptons(i,ux[j],uy[j])<=reachLimit;
}
static void advancedApproach(Byte i,Byte j){
    Byte d,x,y,w,k,a;
    Word dist;
    if(!canEngage(i,j)){order(i,GUARD);return;}
    if(advancedRange(i,j)){resetPath(i);return;}
    w=armament(i,airborne[j]);
    dist=separation(i,j);
    if(dist<minRange2[w]){
        // At an edge or against a wall, sidestep away from the target.
        d=facing(j,ux[i],uy[i]);
        for(k=0;k<7;++k){
            a=(d+steer[k])&7;x=ux[i]+vx[a];y=uy[i]+vy[a];
            if(!inside(x,y) || !clearStep(CELL(ux[i],uy[i]),a))continue;
            if((Word)squares[diff(x,ux[j])]+squares[diff(y,uy[j])]<=dist)continue;
            move(i,x,y);return;
        }
    }else move(i,ux[j],uy[j]);
}
static Word damageFor(Byte w,Byte j){
    return payload[(Word)w*11+armorClass[TYPE(j)]];
}
static void advancedImpact(Byte p){
    Byte i,j,w,k,a,b;
    Word d,amount;
    i=payback[p];w=warhead[p]-6;j=shot[p];
    if((w&254)==ROCKET){
        if(known(landX[p],landY[p]))burst(landX[p],landY[p],0);
        for(k=1;k<=LAST && !outcome;++k)if(kind[k] && !airborne[k]){
            a=diff(ux[k],landX[p]);b=diff(uy[k],landY[p]);
            if(a>2 || b>2)continue;
            d=a*a+b*b;
            if(d>(w==ROCKET?1:4))continue;
            amount=d?rocketFalloff[(w==ROCKET?0:(d==4?22:d==2?11:33))+armorClass[TYPE(k)]]:damageFor(w,k);
            applyHit(i,k,amount);
        }
    }else if(j && kind[j]){
        if(known(ux[j],uy[j]))burst(ux[j],uy[j],(w&254)==12?13:0);
        if((w&254)==12 && (ux[j]!=landX[p] || uy[j]!=landY[p]))return;
        applyHit(i,j,damageFor(w,j));
    }
}
static Byte advancedFire(Byte i,Byte j){
    Byte w,base,p,k,d,count;
    Word distance;
    w=armament(i,airborne[j]);base=w&254;
    beam[i]=0;
    if(base==ROCKET && (rack[i] || (flight[i] && payback[i]==i)))return 0;
    if(!base || base==12 || base==ROCKET || base==22 || base==30 || base==32){
        p=i;
        if(flight[p]){
            for(p=1;p<=LAST && flight[p];++p){}
            if(p>LAST)return 0;
        }
        launchX[p]=ux[i];launchY[p]=uy[i];launchHouse[p]=OWNER(i);
        landX[p]=ux[j];landY[p]=uy[j];
        shot[p]=j;payback[p]=i;warhead[p]=6+w;
        distance=distanceLeptons(i,ux[j],uy[j]);
        d=1+distance/((Word)shotSpeed[w]*DELTA);
        duration[p]=flight[p]=d;
        if(base==ROCKET)rack[i]=ROCKET_RELOAD;
    }else{
        if(base==PRISM || base==16 || base==2){
            beam[i]=base;beamX[i]=ux[j];beamY[i]=uy[j];
        }
        if(base==PRISM){
            count=0;
            for(k=1;k<=LAST && count<FRAGMENTS && !outcome;++k)
                if(k!=j && kind[k] && OWNER(k)!=OWNER(i) && !airborne[k] &&
                    distanceLeptons(k,ux[j],uy[j])<=shotReach[28+(w&1)]){
                    ++count;applyHit(i,k,damageFor(28+(w&1),k));
                }
        }
        if(visible(j)){
            if(base==16)burst(ux[j],uy[j],10);
            if(base==10)burst(ux[j],uy[j],11);
            if(base==2)burst(ux[j],uy[j],12);
            if(base==8 || base==26)burst(ux[j],uy[j],14);
            if(base==6)burst(ux[j],uy[j],15);
            if(base==20)burst(ux[j],uy[j],16);
        }
        if(kind[j])applyHit(i,j,DOG(i)?65535u:damageFor(w,j));
    }
    if(!burstLeft[i])burstLeft[i]=clipSize[w];
    --burstLeft[i];
    reload[i]=burstLeft[i]?3+jitter():Techno_Rearm(shotDelay[w],faster(i));
    muzzle[i]=2;disguised[i]=0;
    return 1;
}
// Intercept an incoming V3 independently of the launcher's current slot.
static Byte intercept(Byte i,Byte gun){
    Byte p;
    int x,y;
    for(p=1;p<=LAST;++p)if(flight[p] && (warhead[p]&254)==ROCKET+6 && launchHouse[p]!=OWNER(i)){
        // Interpolate in world space. The 8-bit cc65 operands otherwise
        // promote a negative northbound delta to unsigned division.
        x=((Word)launchX[p]*flight[p]+(Word)landX[p]*(duration[p]-flight[p]))/duration[p];
        y=((Word)launchY[p]*flight[p]+(Word)landY[p]*(duration[p]-flight[p]))/duration[p];
        if(!OWNER(i) && !known(x,y))continue;
        if((x-ux[i])*(x-ux[i])+(y-uy[i])*(y-uy[i])>gunRange2[gun])continue;
        heading[i]=facing(i,x,y);muzzle[i]=2;reload[i]=Techno_Rearm(gunReload[gun],0);
        flight[p]=0;burst(x,y,0);return 1;
    }
    return 0;
}
static void updateFlight(Byte p){
    Byte w,j;
    w=warhead[p];j=shot[p];
    if(j && ((w&254)==6 || (w&254)==28)){
        landX[p]=ux[j];landY[p]=uy[j];
    }
}
static Byte boardable(Byte i,Byte j){
    return FOOT(kind[i]) && !airborne[i] && kind[j]==SCOUT &&
           loadCount[j]<(SOVIET(j)?PASSENGERS:1);
}
static Byte unloadCell(Byte j){
    Byte k,x,y;
    for(k=0;k<8;++k){
        x=ux[j]+vx[k];y=uy[j]+vy[k];
        if(inside(x,y) && !field[CELL(x,y)])break;
    }
    return k;
}
static void unload(Byte j){
    Byte i,k,x,y,t,v;
    Word life,xp;
    for(i=6;i<=FLEET;++i)if(aboard[i]==j){
        k=unloadCell(j);
        if(k==8)return;
        x=ux[j]+vx[k];y=uy[j]+vy[k];
        t=passType[i];life=hp[i];v=rank[i];xp=experience[i];
        spawn(i,t,x,y);hp[i]=life;rank[i]=v;experience[i]=xp;
        --loadCount[j];
        if(!loadCount[j]){gunner[j]=0;order(j,GUARD);}
    }
}
static void service(Byte i){
    Byte j,x,y,t,k;
    j=aid[i];t=kind[j];
    if(!t){order(i,GUARD);return;}
    if(!touches(j,ux[i],uy[i])){
        move(i,ux[j],uy[j]);return;
    }
    if(REPAIR_IFV(i)){
        if(!MOBILE(t) || FOOT(t) || hp[j]>=strength[TYPE(j)]){order(i,GUARD);return;}
        if(!reload[i]){
            hp[j]+=REPAIR_GUN;
            if(hp[j]>strength[TYPE(j)])hp[j]=strength[TYPE(j)];
            reload[i]=REPAIR_DELAY;
        }
        return;
    }
    if(boardable(i,j)){
        order(i,GUARD);field[CELL(ux[i],uy[i])]=0;
        aboard[i]=j;passType[i]=kind[i];kind[i]=selected[i]=0;
        ++loadCount[j];gunner[j]=passType[i];
        if(focus==i)focus=0;
        order(j,GUARD);
        for(k=1;k<=LAST;++k){
            if(target[k]==i)target[k]=0;
            if(shot[k]==i)shot[k]=0;
            if(payback[k]==i)payback[k]=0;
        }
        return;
    }
    if(kind[i]!=ENGINEER || !STRUCTURE(t)){order(i,GUARD);return;}
    if(j<=SIDE){
        if(hp[j]>=strength[t]){order(i,GUARD);return;}
        hp[j]=strength[t];repairing[j]=0;refreshPower(0);
    }else{
        k=buildSlot(0,t);x=ux[j];y=uy[j];
        // Retain the site's center. A different faction's equivalent
        // may need a larger footprint, so verify it before transferring.
        footprint(j,t,x,y,2);
        if(!k || !capturable[TYPE(j)] || !footprint(0,t,x,y,0)){
            footprint(j,t,x,y,1);
            order(i,GUARD);eva(SFX_Invalid);return;
        }
        transferring=1;
        removeActor(j,0);
        transferring=0;
        spawn(k,t,x,y);construction[k]=0;
        if(!outcome)sounds[1]=SFX_Captured;
        if(t==REFINERY){bonusMiner[k]=0;--freeMiner[0];}
    }
    transferring=1;removeActor(i,0);transferring=0;
}
static void abilities(Byte i){
    if(rack[i])--rack[i];
    if(MIRAGE(i))disguised[i]=!travel[i] && mission[i]==GUARD && !muzzle[i] && !target[i];
    if((rank[i]==2 || (kind[i]==HEAVY && SOVIET(i))) && !(tick&15) && hp[i]<strength[TYPE(i)])
        ++hp[i];
}
#ifdef __CC65__
#pragma code-name("COMBAT")
#endif
