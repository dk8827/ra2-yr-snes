// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright 2026 ra2-decomp contributors
// Copyright 2025 Electronic Arts Inc.; 2026 OpenTS contributors
// EA's GPL Section 7 terms apply (licenses/ra2-decomp/COPYING.md).
// Modified for the SNES on 2026-12-20 from 49cf10356ff4dbb8d022c5a48dd7b313a28b4f94.
// See yr/PORTING.md for the method-level scope of these specializations.
/* Input events are captured independently of simulation speed. */
#ifdef __CC65__
#pragma bss-name("SHARED")
#endif
volatile Byte mx,my,press,buttonX,buttonY,endX,endY;
Byte drag,anchorX,anchorY,restart,tool,district,sampleX,sampleY;
static Byte edgeTime,edgeDirection;
#ifdef __CC65__
#pragma bss-name("BSS")
#endif
// Tab zero is empty while no category is available.
#define FIELD_W 176
#define MAX_X (1024-FIELD_W)
#define MAX_Y (512-224)
Byte tab,hover,menu[5][8];
static Byte panState,panX,panY;
static Word panLeft,panTop;
static Byte radarOnline(void){
    return copies[0][RADAR] && !low(0);
}
static const Byte roster[][8]={
    {POWER,TENT,REFINERY,FACTORY,RADAR,LAB,0,0},
    {PILL,AA,0,0,0,0,0,0},
    {GI,ENGINEER,SPECIAL,HUNTER,0,0,0,0},
    {TANK,MINER,SCOUT,HEAVY,ARTY,0,0,0}
};
// Update_Buildables and StripClass::Recalc over the four production tabs.
static void rebuildMenu(void){
    Byte page,i,n,t;
    for(page=1;page<5;++page){
        n=0;
        for(i=0;i<8;++i){
            t=roster[page-1][i];
            if(!t)break;
            if(unlocked(0,t))menu[page][n++]=t;
        }
        while(n<8)menu[page][n++]=0;
    }
    if(!menu[tab][0]){
        tab=1;
        while(tab<5 && !menu[tab][0])++tab;
        if(tab==5)tab=0;
    }
}
static Byte cameo(Byte x,Byte y){
    if(x<184 || x>=248 || y<96 || y>=192)return 0;
    return menu[tab][((y-96)/24)*2+(x>=216)];
}

static void clearSelect(void){
    Byte i;
    for(i=1;i<=SIDE;++i) selected[i]=0;
    focus=0;
}
static void allCombat(Byte type){
    Byte i;
    clearSelect();
    for(i=6;i<=FLEET;++i) if(armed(i) && kind[i]!=MINER){
        if(!type || kind[i]==type){selected[i]=1;focus=i;}
    }
    if(focus)sounds[0]=SFX_Select;
}
static void sidebar(Byte t,Byte right) {
    Byte q;
    q=LANE(t);
    if(right){
        if(q && Factory_Queued(q,t)){Factory_Remove(q,t);eva(SFX_Cancel);return;}
        if(product[q]!=t)return;
        if(Factory_Suspend(q,1))eva(SFX_Hold);
        else {abandon(q);Factory_Resume(q);if(!q)placing=0;eva(SFX_Cancel);}
        return;
    }
    if(product[q]==t){
        if(stage[q]==STEP_COUNT && !q){
            clearSelect();tool=0;placing=t;
            return;
        }
        if(paused[q] && stage[q]!=STEP_COUNT){Factory_Start(q,0);eva(SFX_Building);return;}
    }
    if(!available(0,t)){eva(SFX_Invalid);return;}
    if(product[q]){
        if(!q || !Factory_Set(q,t,0))eva(SFX_Invalid);
        return;
    }
    begin(q,t);eva(SFX_Building);
}
static int screenX(Byte x,Byte y){return ((31+(int)x-y)<<4)-(int)scroll;}
static int screenY(Byte x,Byte y){return ((int)(x+y)<<3)-(int)scrollY;}
// The cell is reserved when the step starts. Draw and hit-test the same
// position along that step, independent of which way a firing unit turns.
static int actorX(Byte i){return screenX(ux[i],uy[i])+strideX[stridePhase[i]];}
static int actorY(Byte i){return screenY(ux[i],uy[i])+strideY[stridePhase[i]]-(airborne[i]?14:0);}
static Byte actorAt(Byte x,Byte y){
    Byte i,j,t,a,tall,tower;
    int dx,dy,best;
    j=0;best=80;
    for(i=1;i<=LAST;++i)if(kind[i] && visible(i)){
        // A distant Mirage must not give itself away through the hover
        // label, health bar or a blocked attack cursor.
        if(i>SIDE && disguised[i] && (!focus || separation(focus,i)>2))continue;
        t=kind[i];
        dx=actorX(i)-x;
        if(dx<0)dx=-dx;
        tower=district!=2 && t==TENT && SOVIET(i);
        tall=district!=2 && (t==FACTORY || t==YARD || t==REFINERY || tower);
        a=tall && !tower?(t==REFINERY?23:30):FOOT(t)?8:15;
        if(dx>a)continue;
        dy=actorY(i)-(tower?17:tall?11:STRUCTURE(t)?9:4)-y;
        if(dy<0)dy=-dy;
        if(dy<=(tall?23:STRUCTURE(t)?16:11) && dx+dy<best){best=dx+dy;j=i;}
    }
    return j;
}
// Inverse of screenX/screenY. Keep the same diamond edge convention
// in the terrain mask, tactical clicks, hover and radar orders.
static void locateWorld(int x,int y){
    int sum,delta;
    sum=y*2;delta=x-496;
    cx=(sum+delta+16)>>5;
    cy=(sum-delta+16)>>5;
}
static void locate(Byte x,Byte y){
    locateWorld((int)scroll+x,(int)scrollY+y);
}
static void camera(int dx,int dy){
    scroll=dx<0?0:dx>MAX_X?MAX_X:dx;
    scrollY=dy<0?0:dy>MAX_Y?MAX_Y:dy;
}
// A short right click cancels. A drag scrolls relative to the initial
// camera, preserving the current selection, tool or paid foundation.
static void rightPan(Byte x,Byte y,Byte release){
    if(diff(x,panX)>4 || diff(y,panY)>4)panState=2;
    if(panState==2){
        // Scale each coordinate before subtraction. cc65 can otherwise
        // narrow a negative byte delta to an unsigned value.
        camera((int)panLeft+4*x-4*panX,(int)panTop+4*y-4*panY);
    }else if(release){
        if(tool)tool=0;
        else if(placing)placing=0;
        else clearSelect();
    }
    if(release)panState=0;
}
static void selectBox(Byte x,Byte y) {
    Byte i,j,k;
    int sx,sy;
    if(x<anchorX){k=x;x=anchorX;anchorX=k;}
    if(y<anchorY){k=y;y=anchorY;anchorY=k;}
    clearSelect();
    j=0;
    for(i=6;i<=FLEET;++i) if(kind[i]){
        sx=actorX(i);sy=actorY(i)-4;
        if(sx>=anchorX && sx<=x && sy>=anchorY && sy<=y){
            selected[i]=1;focus=i;
            if(armed(i) && kind[i]!=MINER)j=i;
        }
    }
    if(j){
        for(i=6;i<=FLEET;++i) if(kind[i]==MINER || kind[i]==MCV)selected[i]=0;
        focus=j;
    }
    if(focus)sounds[0]=SFX_Select;
}
// MouseControl modes shared with the pointer table in presentation.s.
enum { POINTER, SELECT_UNIT, GO_TO, FIRE_HERE, FIX, SELL, NO_FIX, NO_SELL,
       NO_MOVE, APPROACH_FIRE, ENTER, DEPLOY, FIELD_REPAIR, NO_DEPLOY, NO_ENTER };

static Byte fieldAction(Byte j){
    Byte t;
    if(!focus || !selected[focus])return POINTER;
    t=kind[j];
    if(j==focus){
        if(t==MCV)return permitted(0,YARD,ux[j],uy[j])?DEPLOY:NO_DEPLOY;
        if(t==GI && !SOVIET_PLAYER && !doubleTime)return DEPLOY;
        if(t==SCOUT && loadCount[j])return unloadCell(j)<8?DEPLOY:NO_DEPLOY;
        return POINTER;
    }
    if(j<=SIDE && t==SCOUT && FOOT(kind[focus]) && !airborne[focus])
        return boardable(focus,j)?ENTER:NO_ENTER;
    if(kind[focus]==ENGINEER && STRUCTURE(t)){
        if(j>SIDE)return capturable[TYPE(j)] && buildSlot(0,t)?ENTER:NO_ENTER;
        return repairable[t] && hp[j]<strength[t]?FIELD_REPAIR:NO_FIX;
    }
    if(j<=SIDE && REPAIR_IFV(focus) && MOBILE(t) && !FOOT(t) && hp[j]<strength[t])
        return FIELD_REPAIR;
    return POINTER;
}
static Byte canOrderAttack(Byte i,Byte j){
    return selected[i] && armed(i) && canEngage(i,j) && (!dug[i] || inRange(i,j));
}
static Byte moveCursor(void){
    Byte i;
    if(!inside(cx,cy))return NO_MOVE;
    if(kind[focus]==TENT || kind[focus]==FACTORY)
        return known(cx,cy) && !field[CELL(cx,cy)]?GO_TO:NO_MOVE;
    // Do not reveal trees or ore behind shroud.
    if(!known(cx,cy))return GO_TO;
    if(field[CELL(cx,cy)]==WALL)return airborne[focus]?GO_TO:NO_MOVE;
    if(mineAt(cx,cy)){
        for(i=6;i<=FLEET;++i)if(selected[i] && kind[i]==MINER)return APPROACH_FIRE;
    }
    return GO_TO;
}
static Byte objectCursor(Byte j){
    Byte i,m,count;
    m=fieldAction(j);
    if(m)return m;
    if(j<=SIDE)return SELECT_UNIT;
    if(!focus)return POINTER;
    count=0;
    for(i=6;i<=FLEET;++i)if(selected[i]){
        ++count;
        if(canOrderAttack(i,j))m=inRange(i,j)?FIRE_HERE:APPROACH_FIRE;
    }
    return m && count>1?APPROACH_FIRE:m;
}
// Both the tactical field and radar issue the same orders at (cx,cy).
static void issueOrder(Byte j){
    Byte i,t,m;
    if(!j && moveCursor()==NO_MOVE){eva(SFX_Invalid);return;}
    if(!j && (kind[focus]==TENT || kind[focus]==FACTORY)){
        Building_Rally(focus,cx,cy);sounds[0]=SFX_Move;
        return;
    }
    m=!j && known(cx,cy)?mineAt(cx,cy):0;t=0;
    for(i=6;i<=FLEET;++i)if(selected[i] && kind[i]){
        if(j && canOrderAttack(i,j)) {
            attack(i,j);
            if(kind[i]==TANK)sounds[0]=SFX_Attack;
            else if(kind[i]==GI && !sounds[0])sounds[0]=SFX_Assault;
        } else if(!j){
            if(m && kind[i]==MINER){
                order(i,HARVEST);
                if(!oreClaim[m-1]){deposit[i]=m;oreClaim[m-1]=i;}
            }
            else {
                dug[i]=0;order(i,MOVE);
                destX[i]=cx;destY[i]=cy;++t;
                if(kind[i]==TANK)sounds[0]=SFX_Move;
                else if(kind[i]==GI && !sounds[0])sounds[0]=SFX_March;
            }
        }
    }
    if(t>1)formation(cx,cy);
}
static void radarClick(Byte x,Byte y,Byte right){
    int px,py;
    Byte j;
    if(!radarOnline())return;
    px=((int)x-184)*16;
    py=((int)y-16)*512L/40;
    if(right || !focus || !selected[focus] || !MOBILE(kind[focus])){
        camera(px-FIELD_W/2,py-112);
        return;
    }
    // Invert the isometric projection at the center of the radar row.
    locateWorld(px,py+6);
    if(!inside(cx,cy))return;
    j=known(cx,cy)?field[CELL(cx,cy)]:0;
    if(j==WALL || j<=SIDE || !visible(j) || disguised[j])j=0;
    issueOrder(j);
}
static void action(Byte x,Byte y) {
    Byte j,t;
    if(x>=FIELD_W){
        if(placing || tool || (diff(x,anchorX)<=4 && diff(y,anchorY)<=4))return;
        selectBox(FIELD_W-1,y);return;
    }
    locate(x,y);
    if(tool){
        j=actorAt(x,y);
        if(!j || j>SIDE || !STRUCTURE(kind[j])){eva(SFX_Invalid);return;}
        if(tool==1){
            if(repairing[j] || Building_CanRepair(j)){
                Building_Repair(j,-1);
                if(repairing[j])sounds[1]=SFX_Repair;
            }
            else eva(SFX_Invalid);
        }else {removeActor(j,1);if(!outcome)sounds[1]=SFX_Sold;}
        return;
    }
    if(placing){
        if(permitted(0,placing,cx,cy)){
            spawn(buildSlot(0,placing),placing,cx,cy);
            completed(0);
            placing=0;
            flash=0;
        }else eva(SFX_Invalid);
        return;
    }
    if(diff(x,anchorX)>4 || diff(y,anchorY)>4){
        // A small slip on the same actor is still a click.
        if(diff(x,anchorX)>7 || diff(y,anchorY)>7 || !(j=actorAt(anchorX,anchorY)) ||
           actorAt(x,y)!=j){selectBox(x,y);return;}
        x=anchorX;y=anchorY;locate(x,y);
    }
    j=actorAt(x,y);
    if(j){
        t=fieldAction(j);
        if(t==ENTER || t==FIELD_REPAIR){
            order(focus,MOVE);aid[focus]=j;return;
        }
        if(t==NO_FIX || t==NO_ENTER || t==NO_DEPLOY){eva(SFX_Invalid);return;}
        if(t==DEPLOY){
            if(kind[j]==MCV)deploy(j);
            else if(kind[j]==SCOUT)unload(j);
            else{dug[j]=Infantry_Deployed(j)?0:0x1c;order(j,GUARD);sounds[0]=SFX_Bags;}
            return;
        }
    }
    if(j && j<=SIDE){
        t=kind[j];
        if((t==FACTORY || t==TENT) && selected[j] && focus==j){
            primary[0][t]=j;
            sounds[1]=SFX_Primary;
            return;
        }
        if(doubleTime && lastClicked==j && armed(j) && t!=MINER){allCombat(t);return;}
        clearSelect();
        selected[j]=1;focus=j;lastClicked=j;doubleTime=5;
        if(t==TANK)sounds[0]=(tick&1)?SFX_Select:SFX_SelectAlt;
        if(t==MINER)sounds[0]=SFX_Miner;
        if(t==GI)sounds[0]=SFX_Infantry;
        return;
    }
    issueOrder(j);
}
static void commands(void){
    Byte bits,x,y,t;
    bits=press;press=0;sampleX=mx;sampleY=my;
    x=buttonX;y=buttonY;
    if(outcome){if(bits&1)restart=1;return;}
    if(bits&8){tool=placing=0;allCombat(0);}
    if(bits&16)sidebar(TANK,0);
    if(bits&3){
        drag=panState=0;
        t=cameo(x,y);
        if(t){
            tool=0;sidebar(t,bits&2);
        }else if(x>=184 && x<248 && y>=16 && y<56){
            radarClick(x,y,bits&2);
        }else if(bits&2){
            if(x<FIELD_W){
                panState=1;panX=x;panY=y;panLeft=scroll;panTop=scrollY;
            }else if(tool)tool=0;
            else if(placing)placing=0;
        }else if(x>=FIELD_W){
            if(y>=64 && y<80){
                if(tech[0] && !placing && x>=186 && x<246){
                    t=x<216?1:2;
                    tool=tool==t?0:t;
                    if(tool)clearSelect();
                }
            }else if(y>=80 && y<96 && x>=184 && x<248){
                t=1+((x-184)>>4);tool=0;
                if(menu[t][0])tab=t;
            }
        }else{
            anchorX=x;anchorY=y;drag=1;
        }
    }
    if((bits&4) && drag){drag=0;action(endX,endY);}
    if(panState){
        if(bits&64)rightPan(endX,endY,1);
        else rightPan(sampleX,sampleY,0);
    }
    // ScrollClass::Scroll_Edge uses the outer display (including the
    // sidebar), then chooses diagonal directions in the 16% / 21% bands.
    if(!panState && !drag && !bits && (!sampleX || sampleX==255 || !sampleY || sampleY==223)){
        t=(sampleX<41?1:sampleX>=216?2:0)+(sampleY<48?4:sampleY>=177?8:0);
        if(t!=edgeDirection)edgeTime=0;
        edgeDirection=t;
        if(edgeTime<4)++edgeTime;
        x=edgeTime*4;y=edgeTime*3;
        camera((int)scroll+((t&1)?-(int)x:(t&2)?(int)x:0),
               (int)scrollY+((t&4)?-(int)y:(t&8)?(int)y:0));
    }else edgeTime=0;
    locate(sampleX,sampleY);
    nearID=sampleX<FIELD_W?actorAt(sampleX,sampleY):0;
    ghostOK=placing && sampleX<FIELD_W && permitted(0,placing,cx,cy);
    cursorMode=0;
    if(sampleX<FIELD_W && !panState && (!drag || placing || tool)){
        if(tool){
            t=nearID && nearID<=SIDE && STRUCTURE(kind[nearID]);
            if(tool==1)cursorMode=t && (repairing[nearID] || Building_CanRepair(nearID))?FIX:NO_FIX;
            else cursorMode=t?SELL:NO_SELL;
        }
        else if(placing)cursorMode=ghostOK?GO_TO:NO_MOVE;
        else if(nearID)cursorMode=objectCursor(nearID);
        else if(focus && (MOBILE(kind[focus]) || kind[focus]==TENT || kind[focus]==FACTORY))cursorMode=moveCursor();
    }
}
