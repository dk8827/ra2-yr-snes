// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright 2026 ra2-decomp contributors
// Copyright 2025 Electronic Arts Inc.; 2026 OpenTS contributors
// Derived from Electronic Arts source code; EA's GPL Section 7 terms apply (licenses/ra2-decomp/COPYING.md).
// Adapted on 2026-12-20 from ra2-decomp 49cf10356ff4dbb8d022c5a48dd7b313a28b4f94.
// Host-only adapter. Build-time upstream methods with minimal PC services.
#include <algorithm>
#include <cstdio>
#include <cassert>
#include <cmath>
#include <cstdlib>
#include <vector>
#include "steps.h"
using std::min;
#define MIN std::min
#define Bound std::clamp
enum {SUPER_NONE=0};
struct TechnoTypeClass {
    int id;
    bool Naval=false;
    int Fetch_Heap_ID() const {return id;}
    int Fetch_RTTI() const {return 1;}
};
struct Queue : std::vector<const TechnoTypeClass*> {
    int Count() const {return int(size());}
    void Delete_Index(int i){erase(begin()+i);}
    bool Delete(const TechnoTypeClass *type){
        auto pos=std::find(begin(),end(),type);
        if(pos==end())return false;
        erase(pos);
        return true;
    }
};
struct Wallet {
    int credits;
    int resumed=0;
    void Begin_Production(int,int id,bool,bool){resumed=id;}
    int Available_Money(){return credits;}
    void Spend_Money(int n){credits-=n;}
};
struct Product {
    int ticks;
    const TechnoTypeClass *TClass=nullptr;
    int Time_To_Build(){return ticks;}
};
struct StageClass {
    int Timer=0, Rate=0, Step=1, Stage=0;
    bool HasChanged=false;
    void Set_Stage(int n){Stage=n;}
    void Set_Rate(int n){Timer=Rate=n;}
    int Fetch_Stage(){return Stage;}
    int Fetch_Rate(){return Rate;}
#include "pc_stage.inc"
};
struct FactoryClass: StageClass {
    Queue QueuedObjects;
    Wallet *House;
    Product *Object;
    int SpecialItem=0, Balance=0;
    bool IsSuspended=true, IsDifferent=false, OnHold=false, IsOnHold=false;
    bool Is_Finished(){return Object && Stage==STEP_COUNT;}
    int Build_Rate() const;
    void AI();
    bool Suspend(bool);
    bool Start(bool);
    int Cost_Per_Tick();
    bool Completed();
    int Total(const TechnoTypeClass*);
    bool Is_Queued(const TechnoTypeClass*);
    bool Remove_From_Queue(const TechnoTypeClass*);
    void Resume_Queue();
};
#include "pc_factory.inc"

// Mirror the seven states used on the console. All supported orders can commence immediately.
enum MissionType {
    MISSION_NONE, MISSION_GUARD, MISSION_MOVE, MISSION_ATTACK,
    MISSION_HARVEST, MISSION_WAIT, MISSION_DECONSTRUCTION
};
int Frame=0;
struct MissionClass {
    MissionType CurrentMission=MISSION_NONE, MissionQueue=MISSION_NONE;
    int Timer=9, Status=1, CurrentMissionStartTime=0, MissionAccumulateTime=0;
    bool IsMissionUnloadStandby=false;
    bool Ready_To_Next_Mission() const {return true;}
    bool Commence();
    void QueueMission(MissionType, bool);
    void Set_Mission(MissionType);
    MissionType Get_Mission() const;
};
#include "pc_mission.inc"

struct AbstractClass {};
struct InfantryType {
    bool DeployFire=true, Deployer=true;
    int DeployFireWeapon=1, OpenTransportWeapon=-1;
};
struct Base {
    int What_Weapon_Should_I_Use(AbstractClass*) const {return 0;}
};
struct InfantryClass : Base {
    using BASECLASS = Base;
    InfantryType type;
    InfantryType *Class=&type;
    bool InOpenToppedTransport=false;
    int Doing=0;
    const InfantryType *Techno_Type_Class() const {return Class;}
    bool IsDeployed() const;
    int What_Weapon_Should_I_Use(AbstractClass*) const;
};
#include "pc_infantry.inc"

// Standalone PC methods exercise the same live-actor and economy decisions
// as the console. Supply cell distances and prices from the installed profile.
namespace tactical_pc {
struct Object {
    int AbstractFlags=1;
    bool armed=false;
    bool Is_Weapon_Equipped(){return armed;}
};
using TechnoClass=Object;
using AbstractClass=Object;
struct FootClass : Object {
    struct TeamType { struct Type {bool IsBaseDefense;}; Type *Class; } *Team=nullptr;
    Object *TarCom=nullptr;
    int risk=0, distance=0, range=0, speed=0;
    int Risk(){return risk;}
    int Distance(Object*){return distance;}
    int Get_Max_Speed(){return speed;}
    int Weapon_Range(int){return range;}
    MissionType Get_Mission(){return MISSION_GUARD;}
    int Rescue_Mission(AbstractClass*);
};
struct Type {
    int cost=0,HeapID=0;
    int Cost_Of(void*){return cost;}
};
struct Rules {Type BaseUnit,BuildRefinery,HarvesterUnit,BuildWeapons;} settings,*Rule=&settings;
struct HouseClass {
    int CountResourceDestinations=0,CountResourceGatherers=0,CountWarfactories=0,credits=0;
    struct {int yards=0;int Count(){return yards;}} ConYards;
    struct {int Value(int){return 0;}} AUQuantity;
    Type *Get_First_Ownable(Type &type){return &type;}
    Type *FirstBuildableFromArray(Type &type){return &type;}
    int Available_Money(){return credits;}
    bool Can_Make_Money();
};
#define MAX std::max
#include "pc_tactics.inc"
#undef MAX
}

// Exercise the actual C implementation with the same inputs after each six PC ticks.
#ifdef CHECK_SIM
extern "C" {
#include "sim.c"
#include "orders.h"
#include "../platform/snes/display.h"
}
namespace director_pc {
struct ScriptType {int MissionCount;};
struct ScriptClass {
    ScriptType *Class;
    int CurrentLineNumber;
    bool Set_Line(int);
    bool Next_Mission();
    bool Has_Missions_Remaining();
};
struct TriggerClass {
    int IsTripped;
    void Flag_Event_Tripped(int);
    void Flag_Event_Untripped(int);
    bool Is_Event_Tripped(int);
};
struct Cell {int X,Y;};
struct HouseClass {
    struct {Cell PlacementCenter;} Base;
    static int Base_Cell_Weight_By_Distance(HouseClass const &, Cell const &, int, int);
};
#define MAX std::max
#include "pc_director.inc"
#undef MAX
}
static void clearLine(Byte q) {
    product[q]=stage[q]=shortfall[q]=remain[q]=rate[q]=0;
    balance[q]=0;
    paused[q]=1;
}
static int checks=0;
void scenario(int type, int funds, int rate0, int interrupt, bool hold, bool powerOut) {
    clearLine(0);
    kind[2]=powerOut?0:2;
    kind[3]=3;
    hp[2]=strength[POWER];
    refreshPower(0);
    cash[0]=funds;
    begin(0,type);
    FactoryClass f;
    Wallet account{funds};
    Product obj{rate0*STEP_COUNT};
    f.House=&account;
    f.Object=&obj;
    f.Balance=price[type];
    f.Start(false);
    for(int n=0;n<700;n++){
        if(n==interrupt){
            if(!hold){
                int expected=account.credits+price[type]-f.Balance;
                abandon(0);
                assert(cash[0]==expected && !product[0]);
                return;
            }
            f.Suspend(true);
            sidebar(type,1);
        }
        if(n==interrupt+5 && hold){
            f.Start(false);
            sidebar(type,0);
        }
        if(n==150){
            cash[0]+=price[type];
            account.credits+=price[type];
        }
        for(int k=0;k<DELTA;k++){
            if(f.Timer>0)--f.Timer;
            f.AI();
        }
        factoryStep(0);
        ++checks;
        assert(f.Stage==stage[0] && f.Balance==balance[0]);
        assert(account.credits==cash[0] && f.IsSuspended==bool(paused[0]));
        assert(f.OnHold==bool(shortfall[0]) && f.Timer==remain[0]);
        if(f.Stage==STEP_COUNT){
            assert(f.Completed());
            completed(0);
            assert(!product[0] && f.Stage==stage[0]);
            return;
        }
    }
    std::abort();
}
static void tacticalChecks(){
    // Start with empty slot lists after the production tests.
    std::fill_n(kind,LAST+1,0);
    std::fill_n(field,1024,0);
    std::fill_n(repairing,LAST+1,0);
    for(Byte q=0;q<6;q++)clearLine(q);
    tactical_pc::HouseClass house;
    auto &rules=tactical_pc::settings;
    rules.BuildRefinery.cost=price[REFINERY];
    rules.BuildWeapons.cost=price[FACTORY];
    rules.HarvesterUnit.cost=price[MINER];
    int wallets=0;
    for(int mask=0;mask<16;mask++){
        kind[SIDE+1]=(house.ConYards.yards=mask&1)?YARD:0;
        kind[SIDE+4]=(copies[1][REFINERY]=house.CountResourceDestinations=(mask>>1)&1)?REFINERY:0;
        kind[SIDE+5]=(house.CountWarfactories=(mask>>2)&1)?FACTORY:0;
        kind[SIDE+6]=(house.CountResourceGatherers=mask>>3)?MINER:0;
        for(int amount:{0,price[MINER]-1,price[MINER],price[REFINERY]-1,price[REFINERY],
                        price[REFINERY]+1,price[FACTORY]+price[MINER]}){
            house.credits=cash[1]=amount;
            assert(House_CanMakeMoney()==house.Can_Make_Money());
            ++wallets;
        }
    }
    std::fill_n(kind,LAST+1,0);
    tactical_pc::FootClass pc;
    tactical_pc::Object attacker;
    int comparisons=0;
    kind[7]=TANK;
    for(Byte t:{GI,TANK}){
        kind[SIDE+7]=t;mission[SIDE+7]=GUARD;target[SIDE+7]=0;
        pc.speed=speedOf[t+TYPES];pc.risk=unitRisk[t+TYPES];pc.range=reach[weaponSlot(SIDE+7)];
        ux[SIDE+7]=uy[SIDE+7]=0;
        for(int x=0;x<32;x++)for(int y=0;y<32;y++){
            ux[7]=x;uy[7]=y;
            pc.distance=int(std::sqrt(double(x*x+y*y))*256);
            assert(Foot_Rescue(SIDE+7,7)==pc.Rescue_Mission(&attacker));
            ++comparisons;
        }
    }
    std::printf("%d rescue scores and %d economy states matched C++.\n",comparisons,wallets);

    // Same scan band. A tank prefers enemy armor over nearby infantry.
    spawn(7,TANK,10,10);spawn(SIDE+7,GI,14,10);spawn(SIDE+8,TANK,10,15);
    assert(Techno_Greatest(7)==SIDE+8);
    kind[SIDE+7]=TANK;hp[SIDE+7]=strength[TYPES+TANK];
    hp[SIDE+8]=1;
    assert(threat(7,SIDE+8)<threat(7,SIDE+7) && Techno_Greatest(7)==SIDE+7);
    hp[SIDE+8]=strength[TYPES+TANK];
    target[SIDE+8]=7;
    assert(Techno_Greatest(7)==SIDE+7);
    target[SIDE+8]=0;
    kind[SIDE+7]=GI;hp[SIDE+7]=strength[TYPES+GI];
    heading[7]=1;turret[7]=3;order(7,MOVE);destX[7]=20;destY[7]=10;
    unitAI(7);
    assert(flight[7] && shot[7]==SIDE+8 && mission[7]==MOVE && ux[7]==11);
    assert(!Techno_Retaliate(7,SIDE+7));
    order(7,GUARD);
    assert(Techno_Retaliate(7,SIDE+7));
    attack(7,SIDE+8);
    assert(!Techno_Retaliate(7,SIDE+7));
    order(SIDE+7,MOVE);
    assert(!Techno_Opportunity(SIDE+7));
    // A guard never opens fire on these unarmed buildings. An explicit
    // attack still gets the foundation bonus at seven cells.
    spawn(SIDE+1,YARD,18,10);kind[SIDE+7]=kind[SIDE+8]=0;
    assert(!Techno_Greatest(7) && inRange(7,SIDE+1));
    reload[7]=0;
    flight[7]=0;attack(7,SIDE+1);unitAI(7);
    assert(!flight[7] && turret[7]==2 && heading[7]==1);
    unitAI(7);
    assert(shot[7]==SIDE+1 && flight[7] && turret[7]==1);
    assert(!inRange(7,0));
    std::fill_n(field,1024,0);
    std::fill_n(kind,LAST+1,0);
    for(Byte d=0;d<8;d++){
        assert(vx[d]+32*vy[d]==stride[d]);
        assert(facing(7,ux[7]+vx[d],uy[7]+vy[d])==d);
        Byte phase=d*32+((d&1)?16:23);
        assert(abs(strideX[phase]+16*(vx[d]-vy[d]))<=1);
        assert(abs(strideY[phase]+8*(vx[d]+vy[d]))<=1);
    }
    for(Byte t:{TANK,GI})for(int diagonal:{0,1}){
        spawn(8,t,5,5);heading[8]=diagonal?2:1;order(8,MOVE);destX[8]=25;destY[8]=diagonal?25:5;
        for(int k=0;k<30;k++){
            unitAI(8);
            int steps=1+k*DELTA*speedOf[t]/(diagonal?362:256);
            assert(ux[8]==5+steps && uy[8]==5+steps*diagonal);
        }
        field[CELL(ux[8],uy[8])]=0;
    }
    std::puts("Target priority, moving fire, retaliation, foundation range and travel passed.");

    spawn(SIDE+1,YARD,24,7);spawn(SIDE+2,POWER,21,4);
    spawn(SIDE+4,REFINERY,20,9);spawn(SIDE+5,FACTORY,25,12);
    spawn(SIDE+6,MINER,19,12);freeMiner[1]=0;
    cash[1]=5000;ore[0]=10;difficulty=1;
    House_Unit();
    assert(product[5]==MINER);
    abandon(5);
    spawn(SIDE+7,TANK,20,6);spawn(SIDE+8,TANK,22,11);spawn(7,TANK,18,4);
    flight[7]=0;assert(fire(7,SIDE+2));flight[7]=0;impact(7);
    assert(alarm==MINUTE && target[SIDE+7]==7 && target[SIDE+8]==7);
    House_Expert();
    assert(aiState==STATE_ATTACKED && !House_Replace(TENT) && House_Replace(POWER));
    repairWait=0;House_Repair(SIDE+2);
    assert(repairing[SIDE+2] && repairWait);
    Word before=cash[1];
    repairClock=REPAIR_INTERVAL-DELTA;maintain();
    assert(cash[1]==before-repairCost[TYPES+POWER] && hp[SIDE+2]==strength[TYPES+POWER]-blastDamage[9*TYPES+POWER]+REPAIR_STEP);
    alarm=0;House_Expert();
    assert(aiState==STATE_BUILDUP && House_Replace(TENT));
    cash[1]=24;House_Expert();assert(aiState==STATE_BROKE);
    cash[1]=25;House_Expert();assert(aiState==STATE_BUILDUP);
    spawn(SIDE+3,TENT,25,3);kind[SIDE+6]=0;
    cash[1]=price[MINER]-1;
    House_Expert();
    assert(!kind[SIDE+3] && cash[1]==price[MINER]-1+aiRefund[TENT]);
    kind[SIDE+1]=kind[SIDE+5]=0;
    assert(House_CheckSale()==URGENCY_CRITICAL);
    std::puts("AI economy recovery, repair spending, defense and replacement passed.");
}

static void skirmishChecks(){
    std::fill_n(kind,LAST+1,0);
    std::fill_n(field,1024,0);
    std::fill_n(flight,LAST+1,0);
    std::fill_n(selected,LAST+1,0);
    outcome=searcher=0;alarm=0;
    spawn(YARD,YARD,7,24);spawn(SIDE+YARD,YARD,24,7);
    spawn(7,TANK,10,10);spawn(SIDE+7,TANK,15,10);
    assert(spread[1]==76 && ballistic[1] && ballistic[4]);
    assert(airTime[13+5]>airTime[13+1]);
    assert(price[TANK]==(SOVIET_PLAYER?900:700));
    assert(strength[TANK]==(SOVIET_PLAYER?400:300));
    assert(capacity[0]==(SOVIET_PLAYER?40:20));
    assert(fire(7,SIDE+7) && flight[7]>1);
    removeActor(7,0);
    assert(!payback[7] && flight[7]);
    spawn(7,TANK,10,10);
    assert(fire(7,SIDE+7) && flight[1] && flight[7]);
    Word start=hp[SIDE+7];
    impact(7);
    assert(start-hp[SIDE+7]==(SOVIET_PLAYER?90:65));
    // Move off the impact point. The shell neither homes nor follows a
    // recycled object ID. A unit entering at the edge takes reduced damage.
    start=hp[SIDE+7];
    ux[SIDE+7]=16;impact(1);
    assert(hp[SIDE+7]==start);
    ux[SIDE+7]=15;travel[SIDE+7]=77;impact(1);
    assert(hp[SIDE+7]==start);
    travel[SIDE+7]=76;impact(1);
    assert(start-hp[SIDE+7]==blastDamage[17*TYPES+TANK]);
    assert(blastDamage[17*TYPES+TANK]<blastDamage[9*TYPES+TANK]);
    // An additional actor in the impact cell is evaluated independently.
    spawn(SIDE+8,GI,15,11);
    stepFacing[SIDE+8]=3;travel[SIDE+8]=240;
    impact(1);
    assert(hp[SIDE+8]<strength[TYPES+GI]);
    assert(hp[SIDE+7]<start-blastDamage[17*TYPES+TANK]);
    spawn(9,MINER,8,19);
    assert(armed(9)==SOVIET_PLAYER);
    spawn(SIDE+9,MINER,18,10);
    assert(armed(SIDE+9)!=SOVIET_PLAYER);
    assert(weaponSlot(SOVIET_PLAYER?9:SIDE+9)==(SOVIET_PLAYER?2:5));

    std::fill_n(field,1024,0);
    for(Byte i=6;i<=FLEET;i++){
        spawn(i,TANK,i,16);
        selected[i]=1;order(i,MOVE);
    }
    formation(16,10);
    for(Byte i=6;i<=FLEET;i++){
        assert(inside(destX[i],destY[i]) && !field[CELL(destX[i],destY[i])]);
        for(Byte j=6;j<i;j++)assert(destX[i]!=destX[j] || destY[i]!=destY[j]);
    }
    field[CELL(7,16)]=0;heading[6]=7;move(6,10,16);
    assert(heading[6]==0 && ux[6]==6);
    std::fill_n(field,1024,0);
    for(int y=5;y<24;y++)field[CELL(13,y)]=WALL;
    spawn(7,TANK,11,16);order(7,MOVE);
    for(int n=0;n<180 && (ux[7]!=16 || uy[7]!=16);n++){
        searchUsed=0;move(7,16,16);
        assert(ux[7]!=13 || uy[7]>=24 || uy[7]<5);
    }
    assert(ux[7]==16 && uy[7]==16);
    squad=formed[0]=0;
    assert(!Team_Ready(TEAM_SIZE-1));
    assert(Team_Ready(TEAM_SIZE) && Team_Ready(1) && !Team_Ready(0));
    std::puts("Shell detachment, blast edge, faction stats, formation, long detour and team strength passed.");
}

static void m7Checks(){
    std::fill_n(field,1024,0);
    std::fill_n(kind,LAST+1,0);
    std::fill_n(dock,LAST+1,0);
    std::fill_n(oreClaim,ORE_COUNT,0);
    std::fill_n(deposit,LAST+1,0);
    spawn(FACTORY,FACTORY,10,20);
    for(Byte x=8;x<=12;++x)field[CELL(x,22)]=WALL;
    spawn(7,TANK,10,22);
    selected[7]=1;
    assert(!exitCell(FACTORY) && mission[7]==MOVE && destY[7]==23);
    for(int n=0;n<10 && uy[7]==22;++n)unitAI(7);
    assert(exitCell(FACTORY) && homeX==10 && homeY==22);
    spawn(SIDE+7,TANK,10,22);
    assert(!exitCell(FACTORY) && mission[SIDE+7]==GUARD);

    // Both miner types can unload from their own occupied apron even
    // when all other cells are impassable. No credit for a second unload.
    for(Byte b:{0,SIDE}){
        Byte r=b+REFINERY,i=b+8;
        spawn(r,REFINERY,16,14);
        for(int x=15;x<=18;++x)field[CELL(x,16)]=WALL;
        spawn(i,MINER,17,16);
        cash[OWNER(i)]=0;cargo[i]=capacity[OWNER(i)];
        harvest(i);
        assert(!cargo[i] && !dock[i] && field[CELL(17,16)]==i);
        assert(cash[OWNER(i)]==capacity[OWNER(i)]*ORE_VALUE);
        field[CELL(17,16)]=0;
    }
    std::fill_n(field,1024,0);
    spawn(REFINERY,REFINERY,10,10);
    spawn(8,MINER,10,14);spawn(9,MINER,11,14);
    std::fill_n(ore,ORE_COUNT,0);
    ore[0]=ore[1]=11;
    harvest(8);harvest(9);
    assert(deposit[8] && deposit[9] && deposit[8]!=deposit[9]);
    assert(oreClaim[deposit[8]-1]==8 && oreClaim[deposit[9]-1]==9);
    order(8,MOVE);order(9,MOVE);
    assert(!oreClaim[0] && !oreClaim[1]);
    assert(apron(REFINERY,8));oreHome[8]=REFINERY;dock[8]=homeX;
    assert(apron(REFINERY,9) && homeX!=dock[8]);

    // Compare the packed reveal lookup with a geometric oracle, including
    // all edge clipping and sub-sector phases for the supported units.
    for(Byte t:{TANK,GI,POWER,REFINERY,RADAR,LAB,PILL,AA})for(int x=1;x<31;x++)for(int y=1;y<31;y++){
        if(!inside(x,y))continue;
        std::fill_n(sightMask,128,0);
        scouted[CELL(x,y)]=0;ux[7]=x;uy[7]=y;kind[7]=t;
        reveal(7);
        for(int a=0;a<32;a++)for(int b=0;b<16;b++){
            int dx=a*2+1-(31+x-y),dy=b*4+2-(x+y);
            int bit=(a&1)+2*(b&1);
            bool seen=sightMask[(b/2)*16+a/2]&(1<<bit);
            assert(seen==(dx*dx+dy*dy<=2*sight[t]*sight[t]));
        }
        assert(known(x,y));
    }
    fxNext=0;burst(5,6,0);burst(12,12,0);burst(21,9,2);
    assert(fxLife[0]==3 && fxLife[1]==3 && fxLife[2]==6 && fxX[0]==5 && fxX[1]==12);
    std::puts("Exit scatter, dock and ore reservations, shroud geometry and simultaneous effects passed.");
}

static void mapChecks(){
    // Lock down the original skirmish limits, including wrapped mouse
    // coordinates. The renderer must follow these, never extend the board.
    int count=0;
    for(int y=0;y<256;++y)for(int x=0;x<256;++x){
        bool valid=x>0 && x<31 && y>0 && y<31 && x+y>=8 && x+y<=55 && abs(x-y)<29;
        assert(bool(inside(x,y))==valid);
        if(!valid)continue;
        ++count;
        locateWorld(16*(31+x-y),8*(x+y));
        assert(cx==x && cy==y);
    }
    assert(count==862);
    for(int n=0;n<TREE_COUNT;++n)assert(inside(treeX[n],treeY[n]));
    for(int n=0;n<ORE_COUNT;++n)assert(inside(oreX[n],oreY[n]));
    std::puts("Map limits, wrapped coordinates and 862 playable cell centers passed.");
}

static void sidebarChecks(){
    // Independent checklist from the two installed land rosters. Include
    // combinations only reachable by selling or capturing buildings.
    const Byte keys[]={YARD,POWER,TENT,REFINERY,FACTORY,RADAR,LAB};
    enum {Y=1,P=2,B=4,R=8,F=16,A=32,L=64};
    const int needs[]={0,0,Y,Y|P,Y|P,Y|B|R,B,F,F|R,0,Y|R,Y|A|F,
                       Y|B,Y|B,F,F|L,F|(SOVIET_PLAYER?A:L),
                       B,SOVIET_PLAYER?B:B|A,SOVIET_PLAYER?B:B|A};
    for(int mask=0;mask<128;++mask){
        tech[0]=0;
        for(int j=0;j<7;++j)if(mask&(1<<j))tech[0]|=1<<keys[j];
        rebuildMenu();
        bool seen[TYPES]={};
        for(tab=0;tab<5;++tab){
            bool gap=false;
            for(int i=0;i<8;++i){
                Byte t=cameo(200+32*(i%2),108+24*(i/2));
                if(!tab || i>=6)assert(!t);
                if(!t){gap=true;continue;}
                assert(!gap && needs[t] && (mask&needs[t])==needs[t]);
                int page=FOOT(t)?3:MOBILE(t)?4:(t==PILL||t==AA)?2:1;
                assert(!seen[t] && tab==page);
                seen[t]=true;
            }
        }
        tab=0;
        for(int t=POWER;t<TYPES;++t){
            assert(seen[t]==bool(needs[t] && (mask&needs[t])==needs[t]));
        }
    }
    std::puts("All 128 prerequisite combinations, tabs and cameo hit targets passed");
}

static void m8Checks(){
    std::fill_n(kind,LAST+1,0);
    std::fill_n(field,1024,0);
    std::fill_n(construction,LAST+1,0);
    std::fill_n(bonusMiner,LAST+1,0);
    std::fill_n(sightMask,128,15);
    std::fill_n(freeMiner,2,0);
    for(Byte q=0;q<6;++q){clearLine(q);extra[q]=0;}
    outcome=0;cash[0]=10000;
    spawn(YARD,YARD,7,24);
    assert(available(0,POWER) && !available(0,LAB) && !available(0,PILL));
    spawn(POWER,POWER,4,21);spawn(TENT,TENT,4,26);
    assert(available(0,PILL) && available(0,AA) && !available(0,FACTORY));
    spawn(REFINERY,REFINERY,8,19);
    assert(available(0,FACTORY) && available(0,RADAR) && !available(0,LAB));
    spawn(FACTORY,FACTORY,14,22);
    assert(!available(0,LAB));
    spawn(20,RADAR,4,23);
    assert(available(0,LAB));
    spawn(21,LAB,8,15);
    assert(loadWatts[0]==235 && low(0));
    spawn(22,POWER,12,15);
    assert(supply[0]==2*PLANT_FULL && !low(0));
    // Losing radar cancels a paid lab and prevents placing it, even
    // when a previously placed lab survives. A vehicle still needs its
    // direct prerequisites only.
    Word funds=cash[0];
    begin(0,LAB);
    for(int i=0;i<1000 && !paused[0];++i)factoryStep(0);
    assert(!placing && Factory_Done(0) && cash[0]==funds-price[LAB]);
    sidebar(LAB,0);
    assert(placing==LAB);
    removeActor(20,1);
    assert(!product[0] && !placing && cash[0]==funds+saleCredit[RADAR]);
    assert(!available(0,LAB) && kind[21]==LAB);
    spawn(23,REFINERY,19,18);
    assert(freeMiner[0]==2);
    production(0);
    assert(!freeMiner[0] && kind[6]==MINER && kind[7]==MINER && uy[6]!=uy[7]);
    // Make the nearer dock unusable. The other refinery should accept
    // an immediate Chrono delivery or reserve a space for a War Miner.
    field[CELL(ux[6],uy[6])]=0;
    ux[6]=11;uy[6]=18;field[CELL(11,18)]=6;
    for(Byte x=7;x<=10;++x)field[CELL(x,21)]=WALL;
    cargo[6]=capacity[0];oreHome[6]=REFINERY;
    harvest(6);
    if(SOVIET_PLAYER)assert(oreHome[6]==23 && dock[6]>=18 && dock[6]<=21);
    else assert(!cargo[6] && uy[6]==uy[7] && ux[6]!=ux[7]);
    begin(2,TANK);sidebar(MINER,0);
    factoryStep(2);
    Byte base=rate[2],timer=remain[2];
    Word owed=balance[2];
    spawn(24,FACTORY,21,10);
    Byte pair=rate[2];
    assert(pair<base && remain[2]==timer && balance[2]==owed);
    spawn(25,FACTORY,12,8);
    assert(rate[2]<pair && !available(0,FACTORY));
    primary[0][FACTORY]=24;
    Building_Rally(24,20,14);
    assert(rallyX[24]==20 && rallyY[24]==14);
    field[CELL(19,13)]=WALL;
    Building_Rally(24,19,13);
    assert(rallyX[24]==20 && rallyY[24]==14);
    for(int n=0;n<300 && product[2]==TANK;++n)production(0);
    assert(kind[8]==TANK && uy[8]==12 && destX[8]==20 && destY[8]==14);
    assert(product[2]==MINER && !extra[2]);
    owed=balance[2];timer=remain[2];
    removeActor(24,1);
    assert(primary[0][FACTORY]==FACTORY && product[2]==MINER);
    assert(owed==balance[2] && remain[2]==timer);
    removeActor(FACTORY,0);
    assert(primary[0][FACTORY]==25 && available(0,TANK));
    removeActor(25,0);
    assert(!product[2] && !available(0,TANK));
    // A lab loss drops active and waiting heavy armor. A queued
    // scout and tank must resume in order with the active cost refunded.
    spawn(FACTORY,FACTORY,14,22);
    funds=cash[0];
    begin(2,HEAVY);
    for(int i=0;i<100 && !stage[2];++i)factoryStep(2);
    sidebar(SCOUT,0);sidebar(HEAVY,0);sidebar(TANK,0);
    assert(extra[2]==3 && cash[0]<funds);
    removeActor(21,0);
    assert(cash[0]==funds && product[2]==SCOUT && extra[2]==1 && pending[2][0]==TANK);
    removeActor(FACTORY,0);
    std::puts("Parallel factory intervals, rally, replacement, prerequisites and two refinery exits passed.");

    // Airborne is a host fixture until the aircraft roster lands. Exercise
    // both powered AA profiles through the same acquisition and firing path.
    spawn(26,PILL,14,13);spawn(27,AA,15,13);
    spawn(SIDE+6,GI,17,13);spawn(SIDE+7,TANK,18,13);
    airborne[SIDE+7]=1;
    heading[26]=heading[27]=1;
    defenseAI(26);defenseAI(27);
    assert(!target[26] && !target[27]);
    construction[26]=construction[27]=0;
    removeActor(POWER,0);removeActor(22,0);
    assert(low(0));
    defenseAI(26);defenseAI(27);
    assert(target[26]==SIDE+6 && muzzle[26] && !target[27]);
    assert(hp[SIDE+6]==strength[TYPES+GI]-gunDamage[GI]);
    spawn(POWER,POWER,4,21);spawn(22,POWER,12,15);
    assert(!low(0));
    defenseAI(27);
    assert(target[27]==SIDE+7 && muzzle[27]);
    assert(hp[SIDE+7]==strength[TYPES+TANK]-gunDamage[TYPES+TANK]);
    // FlakWH applies 20% of 40 against the fixture's heavy armor.
    assert(gunDamage[TYPES+TANK]==(SOVIET_PLAYER?8:75));
    airborne[SIDE+7]=0;defenseAI(27);assert(!target[27]);
    airborne[SIDE+7]=1;ux[SIDE+7]=28;defenseAI(27);assert(!target[27]);
    std::puts("Ground and AA targeting, power loss, construction lockout, damage and range passed.");
}

static void m9Checks(){
    const Byte a=SOVIET_PLAYER?SIDE:0, s=SOVIET_PLAYER?0:SIDE;
    auto reset=[](){
        for(int i=0;i<=LAST;i++){
            kind[i]=construction[i]=flight[i]=shot[i]=payback[i]=target[i]=0;
            airborne[i]=aid[i]=aboard[i]=selected[i]=rank[i]=member[i]=0;
        }
        std::fill_n(field,1024,0);
        std::fill_n(sightMask,128,15);
        for(Byte q=0;q<6;++q){clearLine(q);extra[q]=0;}
        focus=outcome=0;tick=1;searcher=0;
        spawn(YARD,YARD,7,24);spawn(SIDE+YARD,YARD,24,7);
    };

    reset();
    spawn(TENT,TENT,4,26);spawn(FACTORY,FACTORY,14,22);
    assert(available(0,ENGINEER) && available(0,SCOUT) && !available(0,HEAVY));
    assert(available(0,HUNTER)==SOVIET_PLAYER && available(0,SPECIAL)==SOVIET_PLAYER);
    spawn(20,RADAR,4,21);assert(available(0,SPECIAL) && available(0,HUNTER));
    assert(available(0,ARTY)==SOVIET_PLAYER);
    spawn(21,LAB,9,16);assert(available(0,HEAVY) && available(0,ARTY));
    for(Byte t=SCOUT;t<TYPES;++t){
        assert(LANE(t)==(t>=ENGINEER?1:2));
        begin(LANE(t),t);assert(balance[LANE(t)]==price[t] && rate[LANE(t)]>0);
        abandon(LANE(t));
    }
    reset();
    spawn(a+6,SPECIAL,12,15);spawn(s+6,TANK,13,15);
    assert(airborne[a+6] && !field[CELL(12,15)]);
    move(a+6,13,15);
    assert(field[CELL(13,15)]==s+6 && ux[a+6]==13);
    assert(!canEngage(s+6,a+6) && canEngage(a+6,s+6));
    spawn(s+7,SCOUT,16,15);spawn(s+8,HEAVY,16,16);
    assert(armament(s+7,1)==20 && armament(s+8,1)==22);
    assert(advancedRange(s+7,a+6) && advancedRange(s+8,a+6));
    assert(fire(s+7,a+6) && hp[a+6]<strength[TYPE(a+6)]);
    removeActor(a+6,0);assert(field[CELL(13,15)]==s+6);

    reset();
    spawn(a+6,ARTY,10,16);spawn(s+6,TANK,17,16);spawn(s+7,GI,18,16);
    int start=hp[s+6];
    assert(advancedRange(a+6,s+6) && fire(a+6,s+6));
    assert(hp[s+6]==start-50 && hp[s+7]==strength[TYPE(s+7)]-30);
    spawn(a+7,HUNTER,11,16);assert(!canEngage(a+7,s+6) && canEngage(a+7,s+7));
    assert(fire(a+7,s+7) && !kind[s+7]);
    spawn(a+8,HEAVY,10,15);abilities(a+8);
    assert(disguised[a+8] && !canEngage(s+6,a+8));
    assert(fire(a+8,s+6) && !disguised[a+8]);
    spawn(s+8,HEAVY,14,14);spawn(a+9,GI,14,15);
    assert(fire(s+8,a+9) && flight[s+8] && burstLeft[s+8]==1);
    impact(s+8);assert(hp[a+9]==strength[TYPE(a+9)]-25);
    spawn(s+9,HUNTER,15,15);
    assert(!canEngage(s+9,a+8) && canEngage(s+9,a+9));
    assert(fire(s+9,a+9) && !kind[a+9]);
    spawn(s+10,SPECIAL,12,15);
    assert(!Unit_Overrun(a+8,s+10));
    assert(fire(s+10,a+8) && beam[s+10]==16 && hp[a+8]==strength[TYPE(a+8)]-42);

    reset();
    spawn(s+6,ARTY,12,14);spawn(a+6,TANK,13,14);spawn(a+7,TANK,22,14);
    assert(!advancedRange(s+6,a+6) && advancedRange(s+6,a+7));
    assert(fire(s+6,a+7) && flight[s+6] && rack[s+6]);
    assert(!fire(s+6,a+7));
    spawn(a+20,AA,18,14);spawn(a+POWER,POWER,18,18);
    construction[a+20]=0;
    defenseAI(a+20);
    assert(!flight[s+6] && muzzle[a+20] && hp[a+7]==strength[TYPE(a+7)]);
    rack[s+6]=0;reload[s+6]=0;assert(fire(s+6,a+7));
    removeActor(s+6,0);impact(s+6);
    assert(hp[a+7]==strength[TYPE(a+7)]-140);

    reset();
    spawn(6,TANK,10,13);spawn(SIDE+6,GI,11,13);
    assert(Unit_Overrun(6,SIDE+6));
    heading[6]=1;move(6,11,13);
    assert(!kind[SIDE+6] && field[CELL(11,13)]==6);
    spawn(7,GI,14,14);
    for(int n=0;n<2;n++){
        spawn(SIDE+7,TANK,14,15);
        applyHit(7,SIDE+7,1000);
    }
    assert(rank[7]==2 && faster(7) && stepSpeed(7)>speedOf[GI]*DELTA);
    applyHit(0,7,60);assert(hp[7]==strength[GI]-40);
    tick=16;abilities(7);assert(hp[7]==strength[GI]-39);
    assert(Techno_Rearm(100,1)<=62);

    reset();
    // A homing projectile must not chase the first reinforcement after
    // the MCV gives its slot to the factory. Drop any old IFV repair order.
    spawn(6,MCV,12,14);
    spawn(7,SCOUT,12,18);aid[7]=6;
    spawn(SIDE+8,SCOUT,14,18);
    shot[SIDE+8]=6;warhead[SIDE+8]=6;flight[SIDE+8]=3;
    deploy(6);
    assert(!kind[6] && !aid[7] && shot[SIDE+8]==YARD);
    spawn(6,GI,19,18);
    updateFlight(SIDE+8);
    assert(landX[SIDE+8]==12 && landY[SIDE+8]==14);

    reset();
    spawn(6,ENGINEER,12,14);spawn(7,SCOUT,13,14);
    aid[6]=7;service(6);
    assert(aboard[6]==7 && loadCount[7]==1 && vacant(0)==8);
    if(!SOVIET_PLAYER){
        spawn(8,TANK,13,15);hp[8]-=80;aid[7]=8;
        assert(REPAIR_IFV(7));service(7);assert(hp[8]==strength[TANK]-30);
    }
    unload(7);assert(kind[6]==ENGINEER && !gunner[7] && !aboard[6]);
    spawn(9,ENGINEER,7,22);hp[YARD]=100;repairing[YARD]=1;aid[9]=YARD;service(9);
    assert(!repairing[YARD]);
    assert(!kind[9] && hp[YARD]==strength[YARD]);
    spawn(SIDE+FACTORY,FACTORY,18,20);spawn(10,ENGINEER,18,18);
    aid[10]=SIDE+FACTORY;service(10);
    assert(!kind[10] && !kind[SIDE+FACTORY] && kind[FACTORY]==FACTORY && !outcome);
    assert(field[CELL(18,20)]==FACTORY && available(0,TANK));
    std::puts("M9 roster, air combat, weapons, overrun, ranks, transport, repairs and capture passed.");

    reset();
    spawn(6,ENGINEER,10,16);spawn(7,SCOUT,11,16);
    selected[6]=1;focus=6;
    assert(objectCursor(7)==ENTER && objectCursor(YARD)==NO_FIX);
    --hp[YARD];assert(objectCursor(YARD)==FIELD_REPAIR);
    assert(objectCursor(SIDE+YARD)==ENTER);
    loadCount[7]=SOVIET_PLAYER?PASSENGERS:1;
    assert(objectCursor(7)==NO_ENTER);
    spawn(SIDE+20,PILL,12,16);
    assert(objectCursor(SIDE+20)==NO_ENTER);

    reset();
    spawn(6,TANK,9,14);spawn(SIDE+6,TANK,11,14);
    selected[6]=1;focus=6;
    assert(objectCursor(SIDE+6)==FIRE_HERE);
    assert(objectCursor(SIDE+YARD)==APPROACH_FIRE);
    spawn(7,TANK,10,15);selected[7]=1;
    assert(objectCursor(SIDE+6)==APPROACH_FIRE);
    cx=12;cy=14;field[CELL(cx,cy)]=WALL;
    assert(moveCursor()==NO_MOVE);
    issueOrder(0);assert(mission[6]==GUARD && mission[7]==GUARD);
    std::fill_n(sightMask,128,0);
    assert(moveCursor()==GO_TO);

    reset();
    // A passenger replaces the gun of an IFV, never that of a Flak Track.
    spawn(s+6,SCOUT,11,15);gunner[s+6]=HUNTER;
    spawn(a+6,SPECIAL,15,15);spawn(a+7,TANK,15,16);
    assert(Techno_CanFire(s+6,a+6)==FIRE_OK && Techno_CanFire(s+6,a+7)==FIRE_OK);
    spawn(a+8,SCOUT,5,15);
    // The skirmish is cross-faction. Use a synthetic enemy airborne flag
    // to exercise the IFV's Range=6 plus AirRangeBonus=4 against aircraft.
    spawn(s+7,GI,15,15);airborne[s+7]=1;
    assert(Techno_CanFire(a+8,s+7)==FIRE_OK);
    ux[s+7]=16;assert(Techno_CanFire(a+8,s+7)==FIRE_RANGE);
    gunner[a+8]=GI;assert(Techno_CanFire(a+8,s+7)==FIRE_ILLEGAL);
    spawn(a+9,ARTY,9,12);spawn(s+FACTORY,FACTORY,20,12);
    assert(advancedRange(a+9,s+FACTORY));
    ux[a+9]=7;assert(!advancedRange(a+9,s+FACTORY));

    reset();
    spawn(s+6,TANK,11,17);spawn(a+6,HEAVY,15,17);
    order(s+6,MOVE);destX[s+6]=15;destY[s+6]=17;
    target[s+6]=a+6;disguised[a+6]=1;
    unitAI(s+6);
    assert(!target[s+6] && mission[s+6]==MOVE);
    spawn(s+7,ARTY,1,15);spawn(a+7,TANK,3,15);
    attack(s+7,a+7);
    for(int n=0;n<14 && ux[s+7]==1 && uy[s+7]==15;n++)advancedApproach(s+7,a+7);
    assert(separation(s+7,a+7)>4);
    searcher=s+7;ux[a+7]=10;advancedApproach(s+7,a+7);
    assert(!searcher);

    reset();
    // A center-goal search cannot reach any of the inner cells of a yard.
    // Force an approach from behind a wall and check the actual perimeter.
    spawn(6,ENGINEER,14,23);order(6,MOVE);aid[6]=YARD;--hp[YARD];
    for(int y=20;y<=27;y++)field[CELL(11,y)]=WALL;
    pathStep[6]=2;routeX[6]=ux[YARD];routeY[6]=uy[YARD];
    for(int n=0;n<250 && kind[6];n++){searchUsed=0;unitAI(6);}
    assert(!kind[6] && hp[YARD]==strength[YARD] && !searcher);

    reset();
    // Four alternating openings force a route beyond the 64-step cache.
    for(int x=9;x<=21;x+=4)for(int y=1;y<=30;y++)
        if(((x-9)/4)%2 ? y>5 : y<26)field[CELL(x,y)]=WALL;
    spawn(6,TANK,7,10);order(6,MOVE);destX[6]=24;destY[6]=12;
    int steps=0;
    for(int n=0;n<1300 && mission[6]==MOVE;n++){
        searchUsed=0;
        int x=ux[6],y=uy[6];
        unitAI(6);
        assert(field[CELL(ux[6],uy[6])]==6);
        steps+=x!=ux[6] || y!=uy[6];
    }
    assert(steps>ROUTE && ux[6]==24 && uy[6]==12 && mission[6]==GUARD);
    std::puts("Context cursors, AA bonuses, target loss, standoff, entrance routing and long paths passed.");
}

static void m10Checks(){
    director_pc::ScriptType type{sizeof(script)};
    director_pc::ScriptClass pc{&type,0};
    for(squad=0;squad<TEAMS;++squad){
        for(int k=0;k<=type.MissionCount;++k){
            assert(Script_Line(k)==pc.Set_Line(k));
            assert(Script_Remaining()==pc.Has_Missions_Remaining());
            assert(Script_Next()==pc.Next_Mission());
            assert(scriptPC[squad]==pc.CurrentLineNumber);
        }
    }
    for(int state=0;state<256;++state)for(int k=0;k<8;++k){
        director_pc::TriggerClass trigger{state};
        eventFlags=state;
        assert(Trigger_Test(k)==trigger.Is_Event_Tripped(k));
        Trigger_Set(k);trigger.Flag_Event_Tripped(k);
        assert(eventFlags==trigger.IsTripped);
        Trigger_Clear(k);trigger.Flag_Event_Untripped(k);
        assert(eventFlags==trigger.IsTripped);
    }
    eventFlags=0;
    assert(!Trigger_Spring(1));
    Trigger_Set(0);
    assert(!Trigger_Spring(0) && Trigger_Test(0));
    assert(Trigger_Spring(1) && !Trigger_Test(0));
    director_pc::HouseClass house{};
    house.Base.PlacementCenter={24,7};
    for(int x=1;x<=30;++x)for(int y=1;y<=30;++y)
        assert(House_Weight(x,y,24,7,19)==house.Base_Cell_Weight_By_Distance(house,{x,y},19,0));

    std::fill_n(kind,LAST+1,0);
    std::fill_n(member,LAST+1,0);
    std::fill_n(formed,TEAMS,0);
    std::fill_n(field,1024,0);
    std::fill_n(ore,ORE_COUNT,0);
    outcome=alarm=siteType=0;
    spawn(YARD,YARD,7,24);spawn(SIDE+YARD,YARD,24,7);
    field[CELL(21,4)]=WALL;
    int rounds=0;
    while(!findSite(POWER))assert(++rounds<100);
    assert(permitted(SIDE,POWER,siteX,siteY));
    spawn(SIDE+POWER,POWER,siteX,siteY);
    assert(field[CELL(21,4)]==WALL);
    for(Byte i=0;i<2*TEAM_SIZE+1;++i)spawn(SIDE+6+i,TANK,12+i,13);
    difficulty=0;mobilize();mobilize();
    assert(House_Teams()==1);
    difficulty=1;mobilize();
    assert(House_Teams()==2);
    for(squad=0;squad<TEAMS;++squad){
        assert(std::count(member,member+LAST+1,squad+1)==TEAM_SIZE);
        assert(member[Team_Leader()]==squad+1);
        teamAI();
    }
    squad=1;Team_Success();
    assert(scriptPC[1]==1 && !scriptPC[0] && teamSucceeded[1] && !teamSucceeded[0]);
    for(int i=SIDE+6;i<=SIDE+FLEET;++i)if(member[i]==2)removeActor(i,0);
    teamAI();
    assert(formed[0] && !formed[1]);
    std::puts("M10 PC scripts, trigger bits, 900 placement weights, blocked site and independent teams passed.");
}

// Exercise the actual renderer with crowded combinations that normal
// replays may never reach. In particular OBJ tile zero is a valid tile.
static void crowdedView(){
    scroll=408;scrollY=120;
    std::fill_n(sightMask,128,15);
    for(int n=0;n<=10;n++){
        for(int j=1;j<=LAST;j++)kind[j]=construction[j]=0;
        for(int owner:{0,SIDE}){
            for(int k=0;k<10;k++)
                spawn(owner+20+k,RADAR+k%4,12+k%4,12+k/4+owner/10);
            for(int k=0;k<n;k++){
                static const Byte models[]={TANK,MINER,SCOUT,HEAVY,ARTY};
                spawn(owner+6+k,models[k%5],12+k%4,13+k/4);
                heading[owner+6+k]=k&7;
            }
        }
        dmaCount=0;
        viewArt();
        assert(vehicleEnd<=4);
        if(!n)assert(!vehicleEnd);
        for(int owner:{0,SIDE})for(int k=0;k<10;k++){
            int i=owner+20+k;
            assert(extraSlot[i]>vehicleEnd && extraSlot[i]<=12);
            building(i,64,64);
        }
        if(!n)assert(extraView[0]>=VIEW_FACILITY);
        for(int k=0;k<21;k++)usedSlot[k]=0;
        for(int j=1;j<=LAST;j++)if(MOBILE(kind[j]) && homeSlot[TYPE(j)]<=vehicleEnd){
            Byte slot=cached(armorView(j),0,TYPE(j));
            assert(slot<vehicleEnd);
        }
        assert(dmaCount<=12);
    }
    std::puts("Crowded bases, duplicate defenses and vehicle tile limits passed.");
}

int main(int argc,char** argv){
    if(argc==4){
        // A separate process gives each opening the same zeroed WRAM as reset.
        for(int k=1;k<=3;++k)if(argv[k][0]<'0' || argv[k][0]>'2' || argv[k][1])return 2;
        difficulty=argv[1][0]-'0';funds=argv[2][0]-'0';escort=argv[3][0]-'0';
        newGame();
        for(int n=0;n<4300 && !outcome;++n){
            simulation();
            assert(difficulty || House_Teams()<=1);
            for(int i=1;i<=LAST;++i)if(kind[i])assert(inside(ux[i],uy[i]) && kind[i]<TYPES);
            for(int i=0;i<TEAMS;++i)assert(teamGoal[i]<=SIDE && scriptPC[i]<sizeof(script));
        }
        assert(outcome==2 && income[1]>0);
        return 0;
    }
    if(argc==2){
        // A stock power plant build. One output row per group of PC frames.
        FactoryClass f;
        Product item{int(price[POWER]*.7*.9)};
        Wallet account{10000};
        f.House=&account; f.Object=&item; f.Balance=price[POWER];
        f.Start(false);
        while(!f.Is_Finished()){
            for(int k=0;k<DELTA;k++){
                if(f.Timer>0)--f.Timer;
                f.AI();
            }
            std::printf("%d %d %d\n", f.Stage, f.Balance, account.credits);
        }
        return 0;
    }
    int transitions=0;
    for(int current=NONE;current<=DECONSTRUCT;++current){
        for(int pending=NONE;pending<=DECONSTRUCT;++pending){
            for(int request=NONE;request<=DECONSTRUCT;++request){
                MissionClass unit;
                unit.CurrentMission=MissionType(mission[1]=current);
                unit.MissionQueue=MissionType(queued[1]=pending);
                delay[1]=unit.Timer;
                blocked[1]=unit.Status;
                unit.QueueMission(MissionType(request),true);
                order(1,request);
                assert(unit.CurrentMission==mission[1] && unit.MissionQueue==queued[1]);
                assert(unit.Timer==delay[1] && unit.Status==blocked[1]);
                assert(unit.Get_Mission()==Mission_Get(1));
                unit.Set_Mission(MissionType(request));
                Mission_Set(1,request);
                assert(unit.CurrentMission==mission[1] && unit.MissionQueue==queued[1]);
                ++transitions;
            }
        }
    }
    std::printf("%d mission comparisons passed.\n",transitions);
    InfantryClass infantry;
    kind[7]=GI;
    for(int doing=0;doing<256;doing++){
        infantry.Doing=dug[7]=doing;
        assert(infantry.IsDeployed()==bool(Infantry_Deployed(7)));
        assert(infantry.What_Weapon_Should_I_Use(nullptr)==Infantry_Weapon(7));
    }
    kind[9]=MINER;
    for(int load=0;load<=capacity[0];load++){
        for(int levels=0;levels<=11;levels++){
            cargo[9]=load;ore[0]=levels;
            int take=levels && load<capacity[0];
            assert(Unit_Harvesting(9,0)==take);
            assert(cargo[9]==load+take && ore[0]==levels-take);
        }
    }
    kind[9]=0;ore[0]=cargo[9]=0;
    std::puts("256 infantry states matched C++ and ore conservation passed.");
    // Hitscan weapons apply on the firing tick. Only GIs have a second weapon.
    spawn(7,GI,10,10);spawn(SIDE+7,TANK,15,10);
    attack(7,SIDE+7);dug[7]=SOVIET_PLAYER?0:0x1c;
    seed=1;unitAI(7);
    if(!SOVIET_PLAYER){
        assert(!flight[7] && reload[7]>=rearm[2] && reload[7]<=rearm[2]+2);
        assert(hp[SIDE+7]==strength[TYPES+TANK]-blastDamage[18*TYPES+TANK]);
        dug[7]=0;reload[7]=0;unitAI(7);
    }
    assert(!flight[7] && ux[7]==11);
    // Route around a solid wall instead of oscillating at the far wall.
    for(int y=16;y<=20;y++)field[CELL(6,y)]=WALL;
    spawn(8,TANK,5,18);
    for(int k=0;k<80;k++){searchUsed=0;move(8,11,18);}
    assert(ux[8]==11 && uy[8]==18);
    for(int t=POWER;t<=FACTORY;t++){
        for(int funds:{0,117,price[t]-1,price[t]}){
            for(bool outage:{false,true}){
                int r=buildRates[rateIndex[outage?0:100]*TYPES+t];
                for(int stop:{1,17,30}){
                    scenario(t,funds,r,stop,true,outage);
                    scenario(t,funds,r,stop,false,outage);
                }
            }
        }
    }
    // Compare a mixed vehicle line to the real queue methods, including duplicate removal.
    TechnoTypeClass tank{TANK},miner{MINER};
    Wallet house{10000};
    Product active{300,&tank};
    FactoryClass queue;
    queue.House=&house;queue.Object=&active;
    kind[FACTORY]=FACTORY;kind[REFINERY]=REFINERY;
    refreshPower(0);begin(2,TANK);
    for(auto t:{&miner,&tank,&miner,&tank}){
        sidebar(t->id,0);
        queue.QueuedObjects.push_back(t);
        assert(queue.Total(t)==Factory_Total(2,t->id));
        assert(queue.Is_Queued(t)==bool(Factory_Queued(2,t->id)));
    }
    sidebar(MINER,1);assert(queue.Remove_From_Queue(&miner));
    queue.Object=nullptr;
    while(extra[2]){
        queue.Resume_Queue();
        stage[2]=STEP_COUNT;
        completed(2);
        assert(house.resumed==product[2] && extra[2]==queue.QueuedObjects.Count());
    }
    clearLine(2);
    // Repairs use global frame boundaries. Partial power changes only the next interval.
    kind[POWER]=POWER;hp[POWER]=strength[POWER];refreshPower(0);
    begin(2,TANK);int initial=remain[2];
    hp[POWER]=241;refreshPower(0);
    assert(low(0) && rate[2]>initial && remain[2]==initial);
    assert(Building_CanRepair(POWER));
    cash[0]=repairCost[POWER];Building_Repair(POWER,-1);
    for(int k=0;k<REPAIR_INTERVAL/DELTA;k++)maintain();
    assert(hp[POWER]==241);
    maintain();assert(hp[POWER]==241+REPAIR_STEP && !cash[0]);
    for(int k=0;k<4;k++)maintain();
    assert(!repairing[POWER]);
    hp[POWER]=strength[POWER]-1;cash[0]=999;
    Building_Repair(POWER,1);Building_RepairAI(POWER);refreshPower(0);
    assert(!repairing[POWER] && !low(0) && hp[POWER]==strength[POWER]);
    assert(rate[2]==initial && !Building_CanRepair(POWER));
    clearLine(2);
    std::puts("Mixed queue, damaged power and paid repair checks passed.");
    // A paid vehicle must not disappear or be charged again at a blocked exit.
    kind[FACTORY]=FACTORY; ux[FACTORY]=10; uy[FACTORY]=20;
    for(int x=8;x<=12;x++)field[CELL(x,22)]=WALL;
    refreshPower(0);cash[0]=price[TANK];
    begin(2,TANK);
    for(int i=0;i<300;i++)production(0);
    assert(stage[2]==STEP_COUNT && product[2]==TANK && !cash[0]);
    field[CELL(10,22)]=0;
    production(0);
    assert(!product[2] && kind[6]==TANK && !cash[0]);
    std::printf("%d factory comparisons and blocked exit passed.\n",checks);
    tacticalChecks();
    skirmishChecks();
    m7Checks();
    mapChecks();
    sidebarChecks();
    m8Checks();
    m9Checks();
    m10Checks();
    crowdedView();
}
#endif
