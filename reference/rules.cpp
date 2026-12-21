// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright 2026 ra2-decomp contributors
// Copyright 2025 Electronic Arts Inc.; 2026 OpenTS contributors
// EA's GPL Section 7 terms apply (licenses/ra2-decomp/COPYING.md).
// Host bindings for 49cf10356ff4dbb8d022c5a48dd7b313a28b4f94, adapted 2026-12-20.
// Enumerate stock game states with the actual PC methods. No game data is linked here.
#include <algorithm>
#include <iostream>
#include <cstdlib>
#include <cmath>
using MPHType=int;
namespace fastmath {using std::sqrt;}
#include "steps.h"
#define MAX std::max
#define MIN std::min
#define Bound std::clamp
enum { TICKS_PER_MINUTE=900, RTTI_UNIT=1, RTTI_BUILDING, BUILDING_UPGRADE_MAX=3 };
enum { RTTI_INFANTRY=3, RTTI_AIRCRAFT, RTTI_AIRCRAFTTYPE, RTTI_UNITTYPE, RTTI_INFANTRYTYPE };
constexpr int CELL_LEPTON=256, MPH_LIGHT_SPEED=255, HOUSE_NONE=-1, ABILITY_FASTER=1;
using RTTIType=int;
struct Coord {
    int x;
    int Distance_To(Coord other) const {return std::abs(other.x-x);}
    bool operator!=(Coord other) const {return x!=other.x;}
};
constexpr Coord COORD_NONE{-1};
struct BulletTypeClass {int ROT=0; bool IsFloater=false;};
struct BulletClass {
    BulletTypeClass *Class;
    bool Is_Homing() const;
};
struct WeaponTypeClass {
    struct WarheadTypeClass *WarheadPtr;
    int Range, MaxSpeed;
    BulletTypeClass *Bullet;
    int Get_Speed(int) const;
};
static double Get_Floater_Gravity(){std::abort();} // rejected by the profile
struct WeaponDataStruct {WeaponTypeClass *Weapon;};
struct TechnoTypeClass;
struct Rules {
    double DumbMyEffectivenessCoefficient, DumbTargetEffectivenessCoefficient;
    double DumbTargetSpecialThreatCoefficient, DumbTargetStrengthCoefficient;
    double DumbTargetDistanceCoefficient, EnemyHouseThreatBonus, VeteranSpeed=1;

    double ConditionRed, ConditionYellow, RefundPercent;
    double BuildSpeedBias, RepairPercent, RepairRate;
    float MinLowPowerProductionSpeed, MaxLowPowerProductionSpeed, LowPowerPenaltyModifier;
    float MultipleFactory, WallBuildSpeedCoefficient=1;
    int RepairStep, MaxDamage, Gravity;
} settings, *Rule=&settings;
struct Country {float SpeedAircraftMult=1, SpeedInfantryMult=1, SpeedUnitsMult=1;} country;
struct HouseClass {
    int Enemy=HOUSE_NONE, HeapID=0;
    bool IsThreatRatingNodeActive=false;
    Country *Class=&country;
    double Speed_Multiplier(TechnoTypeClass const*) const;
    int Power=0, Drain=0;
    float FUN_0050BDF0(const void*) {return 1;}
    float FUN_0050BEB0(const void*) {return 1;}
    bool human=true;
    bool Is_Human_Player(){return human;}
    double Power_Fraction() const;
    float FUN_0050C0A0(const void*) {return 1;}
    int factories=1;
    int FUN_00500910(int,bool) {return factories;}
};
struct TechnoTypeClass {
    int Armor, ThreatRange, MaxSpeed, category;
    int Fetch_RTTI() const {return category;}
    double MyEffectivenessCoefficient, TargetEffectivenessCoefficient, TargetSpecialThreatCoefficient;
    double TargetStrengthCoefficient, TargetDistanceCoefficient, SpecialThreatValue;
    int Cost, MaxStrength, Power, Drain, ExtraPower=0, ExtraDrain=0;
    float BuildTimeMultiplier;
    bool Naval=false, IsWall=false;
    int Soylent=0;
    int GetRefund(HouseClass*,bool) const;
    int Raw_Cost() const;
    int Time_To_Build() const;
    int Repair_Cost() const;
    int Repair_Step() const;
};
struct AbstractClass {};
struct TechnoClass : AbstractClass {
    double HealthRatio=1;
    int RTTI;
    Coord center{};
    Coord Center_Coord() const {return center;}
    AbstractClass *TarCom=nullptr;
    WeaponDataStruct active{};
    int What_Weapon_Should_I_Use(AbstractClass*) const {return 0;}
    const WeaponDataStruct *Get_Class_Weapon_Data(int) const {return &active;}
    double Target_Threat(TechnoClass*, Coord const&) const;
    int Get_Max_Speed() const;
    HouseClass *House;
    TechnoTypeClass *type;
    int rtti;
    int Refund_Amount() const;
    TechnoTypeClass *Class_Of() const {return type;}
    TechnoTypeClass *Techno_Type_Class() const {return type;}
    int Fetch_RTTI() const {return rtti;}
    int Time_To_Build() const;
};
enum HealthState { HEALTH_GREEN=2, HEALTH_RED=3, HEALTH_YELLOW=4 };
struct FootClass : TechnoClass {
    TechnoTypeClass *TClass;
    double SpeedBias=1, Speed=1;
    bool Has_Ability(int) const {return false;}
    int Current_Speed();
};
struct UnitClass : FootClass {int Flagged=HOUSE_NONE;};
struct ObjectClass : TechnoClass {
    int Strength=0;
    double Get_Health_Ratio() const;
    bool Is_Red_HP() const;
    bool Is_Yellow_HP() const;
    HealthState GetHealthStatus() const;
};
struct BuildingClass : ObjectClass {
    TechnoTypeClass *Class, *Upgrades[BUILDING_UPGRADE_MAX]={};
    bool HasExtraPowerBonus=false, HasExtraPowerDrain=false, IsOn=true;
    int UpgradeLevel=0;
    bool IsBeingWarpedOut() const {return false;}
    bool IsAbsorbAllowed() const {return false;}
    struct { int How_Many() const {return 0;} } Cargo;
    int Power_Output() const;
    int Power_Drain() const;
};
struct FactoryClass {
    TechnoClass *Object;
    int Build_Rate() const;
};
struct WarheadTypeClass {
    float PercentAtMax, SpreadFactor;
    double Modifier[11];
};
using ArmorType=int;
struct Scenario {struct {bool IsInert=false;} Special;} scenario, *Scen=&scenario;
#include "pc_rules.inc"
#include "pc_terrain.inc"

int main() {
    using std::cin;
    using std::cout;
    auto &r=settings;
    cin >> r.BuildSpeedBias >> r.MinLowPowerProductionSpeed >> r.MaxLowPowerProductionSpeed
        >> r.LowPowerPenaltyModifier >> r.MultipleFactory >> r.RepairStep >> r.RepairPercent
        >> r.RepairRate >> r.MaxDamage >> r.ConditionRed >> r.ConditionYellow >> r.RefundPercent;
    HouseClass house;
    TechnoTypeClass types[20]{};
    BuildingClass objects[20]{};
    int armor[20]{};
    for(int i=1;i<=19;i++){
        auto &t=types[i];
        int power=0;
        cin >> t.Cost >> t.MaxStrength >> power >> t.BuildTimeMultiplier >> armor[i] >> t.Soylent;
        if(!cin || armor[i]<0 || armor[i]>=11 || t.MaxStrength<1 || r.RepairStep<1 ||
           t.MaxStrength<r.RepairStep || power>255 || power< -255) return 1;
        t.Power=std::max(power,0);
        t.Drain=std::max(-power,0);
        auto &obj=objects[i];
        obj.type=obj.Class=&t;
        obj.House=&house;
        obj.rtti=(i<=5 || (i>=10 && i<=13))?RTTI_BUILDING:RTTI_UNIT;
    }
    cout << types[1].Repair_Step() << ' ' << int(r.RepairRate*TICKS_PER_MINUTE) << '\n';
    for(int i=1;i<=19;i++)cout << types[i].Repair_Cost() << ' ';
    cout << '\n';
    for(int i=1;i<=19;i++)cout << objects[i].Refund_Amount() << ' ';
    cout << '\n';
    house.human=false;
    for(int i=1;i<=19;i++)cout << objects[i].Refund_Amount() << ' ';
    cout << '\n';
    house.human=true;
    // Actors above are defenders. Compile the opposing weapons against
    // their armor and their own weapons for the return-fire term.
    int soviet;
    cin >> soviet >> r.Gravity;
    BulletTypeClass projectile[3]{};
    int shooterArmor[3]{};
    WarheadTypeClass wars[6]{};
    WeaponTypeClass weapons[6]{};
    for(int w=0;w<6;w++){
        int damage=0;
        auto &war=wars[w];
        cin >> damage >> war.PercentAtMax >> war.SpreadFactor;
        for(double &v: war.Modifier)cin >> v;
        if(!cin)return 1;
        if(w>=3){weapons[w].WarheadPtr=&war;continue;}
        cin >> shooterArmor[w] >> projectile[w].ROT;
        if(BulletClass{&projectile[w]}.Is_Homing())return 1;
        // Nine samples, including the outermost point, in lepton space.
        for(int band=0;band<=8;band++){
            int distance=band*int(war.SpreadFactor*256)/8;
            for(int i=1;i<=19;i++)cout << Modify_Damage(damage,&war,armor[i],distance) << ' ';
            cout << '\n';
        }
    }
    cin >> r.DumbMyEffectivenessCoefficient >> r.DumbTargetEffectivenessCoefficient
        >> r.DumbTargetSpecialThreatCoefficient >> r.DumbTargetStrengthCoefficient
        >> r.DumbTargetDistanceCoefficient >> r.EnemyHouseThreatBonus;
    for(int w=0;w<3;w++){
        int cells;
        cin >> cells;
        weapons[w]={&wars[w],cells,0,&projectile[w]};
        for(int d=0;d<=12;d++){
            int speed=std::max(1,weapons[w].Get_Speed(d*CELL_LEPTON));
            cout << std::max(1,(d*CELL_LEPTON+6*speed-1)/(6*speed)) << ' ';
        }
        cout << '\n';
    }
    for(int t=1;t<=19;t++){
        int width,height;
        cin >> width >> height;
        if(!cin)return 1;
        for(int w=0;w<3;w++){
            int total=fireReach(weapons[w].Range,width,height);
            cout << total*total/(CELL_LEPTON*CELL_LEPTON) << ' '
                 << approachReach(weapons[w].Range,width,height,w==0 || (w==2 && soviet)) << ' ';
        }
        cout << '\n';
    }
    for(int t=1;t<=19;t++){
        auto &type=types[t];
        int mph;
        cin >> type.SpecialThreatValue >> mph;
        if(!cin)return 1;
        type.Armor=armor[t];
        type.MaxSpeed=_Scale_To_256(mph);
        type.category=(t==6 || t>=17)?RTTI_INFANTRYTYPE:RTTI_UNITTYPE;
        objects[t].RTTI=(t<=5 || (t>=10 && t<=13))?RTTI_BUILDING:((t==6 || t>=17)?RTTI_INFANTRY:RTTI_UNIT);
        UnitClass unit{};
        unit.TClass=unit.type=&type;
        unit.House=&house;
        unit.RTTI=objects[t].RTTI;
        cout << unit.Current_Speed() << ' ';
    }
    cout << '\n';

    // Factor the full PC score into matchup, strength and distance.
    // A shared shift preserves ordering in 16 bits. Both houses have
    // exactly one enemy. The constant enemy bonus never breaks a tie.
    HouseClass rival;
    rival.Enemy=house.HeapID;
    for(int w=0;w<3;w++){
        TechnoClass shooter=objects[w==1?7:6];
        auto shooterType=*shooter.type;
        shooterType.Armor=shooterArmor[w];
        shooter.type=&shooterType;
        shooter.House=&rival;
        shooter.center={0};
        shooter.active.Weapon=&weapons[w];
        for(int d=0;d<=44;d++)
            cout << int(MAX(0,d-weapons[w].Range/CELL_LEPTON)*r.DumbTargetDistanceCoefficient) << ' ';
        cout << '\n';
        for(int returning=0;returning<=1;returning++){
            for(int v=1;v<=20;v++){
                int t=v==20?6:v; // last profile is a deployed GI
                auto &victim=objects[t];
                victim.active.Weapon=v==6?weapons+3:v==7?weapons+4:
                    ((v==20 && !soviet)||(v==8 && soviet))?weapons+5:nullptr;
                victim.TarCom=returning?&shooter:nullptr;
                victim.HealthRatio=0;
                victim.center={0};
                const int base=int(shooter.Target_Threat(&victim,COORD_NONE));
                cout << base-100000+4096 << ' ' << 0 << ' ';
                // Verify factorization against the original over every supported HP
                // and integer map distance. Fail on incompatible mod coefficients.
                for(int hp=1;hp<=types[t].MaxStrength;hp++){
                    victim.Strength=hp;
                    victim.HealthRatio=victim.Get_Health_Ratio();
                    victim.center={0};
                    int hpScore=int(shooter.Target_Threat(&victim,COORD_NONE));
                    cout << hpScore-base << ' ';
                    for(int d=0;d<=44;d++){
                        victim.center={d*CELL_LEPTON};
                        int score=hpScore
                            +int(MAX(0,d-weapons[w].Range/CELL_LEPTON)*r.DumbTargetDistanceCoefficient);
                        if(score!=int(shooter.Target_Threat(&victim,COORD_NONE)) ||
                           score<=95904 || score>128671) {
                            std::cerr << "Threat score cannot be represented exactly for weapon "
                                      << w << ", victim " << v << ", HP " << hp
                                      << ", distance " << d << '\n';
                            return 1;
                        }
                    }
                }
                cout << '\n';
            }
        }
    }
    auto &plant=objects[2];
    // These are live actors. Is_Red_HP also checks nonzero strength.
    plant.Strength=plant.type->MaxStrength;
    for(int level=1;level<=8;level++){
        plant.HealthRatio=level/8.;
        cout << plant.GetHealthStatus() << ' ';
    }
    cout << '\n';
    if(types[2].Power<=0 || types[2].MaxStrength>4096)return 1;
    for(int hp=0;hp<=types[2].MaxStrength;hp++){
        plant.Strength=hp;plant.HealthRatio=plant.Get_Health_Ratio();
        cout << plant.Power_Output() << ' ';
    }
    cout << '\n';
    for(int i=1;i<=19;i++)cout << objects[i].Power_Drain() << ' ';
    cout << '\n';
    // Evaluate the original factory loop for each supported parallel count.
    house.Drain=100;
    for(house.factories=1;house.factories<=3;++house.factories){
        for(house.Power=0;house.Power<=100;++house.Power){
            for(int t=1;t<=19;++t)cout << FactoryClass{&objects[t]}.Build_Rate() << ' ';
            cout << '\n';
        }
    }
    for(int n=0;n<2;++n){
        WarheadTypeClass war{};
        int damage;
        cin >> damage >> war.PercentAtMax >> war.SpreadFactor;
        for(double &v:war.Modifier)cin >> v;
        if(!cin)return 1;
        for(int i=1;i<=19;++i)cout << Modify_Damage(damage,&war,armor[i],0) << ' ';
        cout << '\n';
    }
    // Mobile weapons against every stock armor. The V3 resolves at
    // the target cell and the additional rings of its two warheads.
    int count;
    cin >> count;
    if(!cin || count!=38)return 1;
    WarheadTypeClass rocket[2]{};
    int power[2]{};
    for(int n=0;n<count;n++){
        WarheadTypeClass war{};
        int damage;
        cin >> damage >> war.PercentAtMax >> war.SpreadFactor;
        for(double &v:war.Modifier)cin >> v;
        if(!cin)return 1;
        for(int a=0;a<11;a++)cout << Modify_Damage(damage,&war,a,0) << ' ';
        cout << '\n';
        if(n==14 || n==15){rocket[n-14]=war;power[n-14]=damage;}
    }
    for(int ring=0;ring<4;ring++){
        int elite=ring!=0;
        for(int a=0;a<11;a++)
            cout << Modify_Damage(power[elite],rocket+elite,a,ring==1?362:256*(1+(ring==2))) << ' ';
        cout << '\n';
    }
}
