# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 ra2-decomp contributors
# Copyright 2025 Electronic Arts Inc.; 2026 OpenTS contributors
# EA's GPL Section 7 terms apply (licenses/ra2-decomp/COPYING.md).
# Modified for SNES on 2026-12-20. See yr/PORTING.md.
"""Specialize pinned ground-combat branches to flat cells and two hostile houses."""
from textwrap import dedent
from .port import translate


def section(source, start, stop=None):
    """Fail the build if a selected PC branch has moved or disappeared."""
    a = source.index(start)
    b = source.index(stop, a+len(start)) if stop else source.rindex("}")
    return dedent(source[a:b].strip("\n\t")).strip()+"\n"


def adapt(signature, body, changes):
    return translate("{\n"+body+"\n}", signature, changes)


def generate_tactics(get, emit):
    def techno(name):
        return get("src/techno.cpp", "TechnoClass::"+name, "snes")

    parts = []
    common = [
        ("Techno_Type_Class()->CanPassiveAquire", "passive[TYPE(i)]"),
        ("Techno_Type_Class()->OpportunityFire", "opportunity[TYPE(i)]"),
        ("Techno_Type_Class()->CanRetaliate", "retaliate[TYPE(i)]"),
        ("Is_Weapon_Equipped()", "armed(i)"),
        ("CurrentMission", "mission[i]"), ("MISSION_", ""),
        ("TarCom", "target[i]"), ("TargetingTimer", "scanTime[i]"),
        ("House->Is_Human_Player()", "(i<=SIDE)"),
        ("In_Range(target, weaponIndex)", "inRange(i,j)"),
    ]
    for n, short in [("TargetingTimerFinished","ScanReady"),
                     ("Is_Moving_Guarding_Or_Harvesting","MobileMission")]:
        parts.append(translate(techno(n), "Byte Techno_"+short+"(Byte i)", common))
    src = techno("CanPassiveAcquireTargets")
    parts.append(adapt("Byte Techno_Passive(Byte i)",
        section(src,"if (!Techno_Type_Class()->CanPassiveAquire", "if (Fetch_RTTI()")+
        "\nreturn Is_Weapon_Equipped();",common))
    src = techno("CanOpportunityFire")
    parts.append(adapt("Byte Techno_Opportunity(Byte i)",
        section(src,"if (!CanPassiveAcquireTargets()", "if (CurrentMission")+
        section(src,"if (Techno_Type_Class()->OpportunityFire)", "int weapon =")+"\nreturn true;",
        [("CanPassiveAcquireTargets()", "Techno_Passive(i)")]+common))
    src = techno("Can_Fire")
    parts.append(adapt("Byte Techno_CanFire(Byte i,Byte j)",
        section(src,"if (!target)", "if (SlaveOwner)")+
        section(src,"if (Arm.Value())","\n\t}")+
        section(src,"if (check_range && !In_Range"),
        [("!target)", "!j || !kind[j] || !armed(i) || OWNER(i)==OWNER(j) || !canEngage(i,j))"),
         ("Arm.Value()", "reload[i]"), ("check_range && ", "")]+common))
    src = techno("CanAutoTargetObject")
    parts.append(adapt("Byte Techno_Candidate(Byte i,Byte j,Byte w)",
        section(src,"if (weapon != NULL && weapon->WarheadPtr", "if (TClass->LandTargeting")+
        section(src,"if (object == NULL", "if (object->Cloak")+
        section(src,"if (!tclass->IsLegalTarget)", "if (Session.Type")+
        "\nif (i<=SIDE && ((STRUCTURE(kind[j]) && kind[j]!=PILL) || !visible(j))) return false;\nreturn inRange(i,j);",
        [("weapon != NULL && weapon->WarheadPtr != NULL\n\t\t&& (float)weapon->WarheadPtr->Modifier[object->TClass->Armor]\n\t\t\t<= 0.02f",
          "!canEngage(i,j) || (kind[i]<SCOUT && !autoFire[w*TYPES+kind[j]])"),
         ("object == NULL || object->IsInLimbo || object->Strength == 0","!kind[j] || !hp[j]"),
         ("tclass->IsLegalTarget","legal[TYPE(j)]")]))
    # Greatest_Threat scans square rings with early exits at the quarter
    # and half radii. Group occupied cells by that cutoff in one slot pass.
    src = techno("Greatest_Threat")
    select = section(src,"if (bestval < value)", "\n\t\t\t\t\t}")
    parts.append(adapt("Byte Techno_Greatest(Byte i)", """
    Byte first,j,bestobject,w,crange,a,b,radius,band,limit,sx,sy,outer,quarter,half,last;
    Word bestval,value;
    first=i>SIDE?1:SIDE+1;
    bestval=bestobject=0;
    w=weaponSlot(i);
    crange=kind[i]>=SCOUT?20:weaponRange[w]+1;
    limit=3;
    sx=ux[i];sy=uy[i];last=first+SIDE;
    quarter=crange/4;half=crange/2;
    // This bound for the six standard rows is checked against all
    // structure footprints at build time. Keep advanced range checks.
    outer=kind[i]>=SCOUT?255:crange+2;
    for(j=first;j<last;++j)if(kind[j]){
        a=sx>ux[j]?sx-ux[j]:ux[j]-sx;
        if(a>=outer)continue;
        if(a>=crange && MOBILE(kind[j]))continue;
        b=sy>uy[j]?sy-uy[j]:uy[j]-sy;
        if(b>=outer)continue;
        radius=a>b?a:b;
        if(radius>=crange && MOBILE(kind[j]))continue;
        band=radius<=quarter?0:(radius<=half?1:2);
        if(band>limit || !Techno_Candidate(i,j,w))continue;
        if(band<limit){limit=band;bestval=0;}
        value=threat(i,j);
        """+select+"""
    }
    return bestobject;""", [("bestobject = object", "bestobject = j")]))
    src = techno("Target_Something_Nearby")
    parts.append(adapt("Byte Techno_Nearby(Byte i)",
        section(src,"int r = Scen->RandomNumber(0, 2);\n\t\tTargetingTimer = Rule->Normal","\n\t}")+
        "\n"+
        section(src,"if (TarCom != NULL && ShouldLose", "if (error == FIRE_CANT && SpawnManager")+
        section(src,"if (error == FIRE_CANT ||", "if (Techno_Type_Class()->DistributedFire)")+
        section(src,"if (found != NULL)", "int weapon = What_Weapon")+
        "\n}\nreturn(TarCom != NULL);",
        [("int r = Scen->RandomNumber(0, 2);", "Byte error,found;\n\tByte r = jitter();"),
         ("Rule->NormalTargetingDelay","TARGET_DELAY"),
         (" && ShouldLoseTargetNow",""),("int primary = What_Weapon_Should_I_Use(TarCom);",""),
         ("FireErrorType error = Can_Fire(TarCom, primary, true)","error = Techno_CanFire(i,TarCom)"),
         ("Assign_Target(NULL)","TarCom=0"),("Assign_Target(found)","TarCom=found"),
         ("AbstractClass * found = Greatest_Threat(threat, coord, false)","found = Techno_Greatest(i)")]+common))
    src = techno("Is_Allowed_To_Retaliate")
    parts.append(adapt("Byte Techno_Retaliate(Byte i,Byte j)",
        section(src,"if (attacker == NULL)", "if (SlaveOwner")+
        section(src,"if (House->Is_Human_Player() && TarCom", "if (attacker->IsDisguisedAs")+
        section(src,"if (House->Is_Human_Player() && !Rule->IsSmartDefense", "if (Is_Foot()")+
        section(src,"if (!House->Is_Human_Player() && TarCom", "if (Is_Foot()")+
        "\nreturn canEngage(i,j) && (kind[i]>=SCOUT || returnFire[weaponSlot(i)*TYPES+kind[j]]);",
        [("attacker == NULL","!j || !armed(i) || mission[i]>ATTACK"),
         ("Current_Mission_Control().IsRetaliate","missionRetaliate[mission[i]]"),
         ("House->Is_Ally(attacker)","OWNER(i)==OWNER(j)"),
         ("Rule->IsSmartDefense && RTTI != RTTI_BUILDING","SMART_DEFENSE"),
         ("CurrentMission != MISSION_GUARD_AREA && ",""),(" && CurrentMission != MISSION_PATROL",""),
         ("TarCom->Is_Object()","TarCom"),
         ("Target_Threat((TechnoClass *)TarCom)", "threat(i,TarCom)"),
         ("Target_Threat((TechnoClass *)attacker)", "threat(i,j)")]+common))
    emit("targeting.h",parts)
    emit("pc_tactics.inc",[get("src/foot.cpp","FootClass::Rescue_Mission","host-test"),
                           get("src/house.cpp","HouseClass::Can_Make_Money","host-test")])
    movement(get, emit)
    house_ai(get, emit)


def movement(get, emit):
    def foot(name, target="snes"):
        return get("src/foot.cpp","FootClass::"+name,target)

    # Evaluate the original ground range adjustments once per weapon/foundation.
    reach = get("src/techno.cpp","TechnoClass::In_Weapon_Range","rule-compiler")
    approach = foot("Approach_Target","rule-compiler")
    size = [("((BuildingClass *)target)->Class->Height(false)","height"),
            ("((BuildingClass *)target)->Class->Width()","width"),
            ("target->RTTI == RTTI_BUILDING","width>0"),
            ("TarCom->RTTI == RTTI_BUILDING","width>0"),
            ("BuildingClass * obj = (BuildingClass *)TarCom;",""),
            ("if (obj != NULL)",""), ("obj->Class->Width()","width"),("obj->Class->Height()","height"),
            ("Weapon_Range(primary)","range"), ("RTTI == RTTI_INFANTRY","infantry")]
    fire = section(reach,"if (target->RTTI == RTTI_BUILDING)", "bool inrange;")
    aim = section(approach,"int maxrange = Weapon_Range", "bool inrange =")+section(
        approach,"if (TarCom->RTTI == RTTI_BUILDING)", "Coord tcoord = TarCom->Center_Coord()")
    for old,new in size:
        aim,fire = aim.replace(old,new),fire.replace(old,new)
    emit("pc_terrain.inc",[
        "static int fireReach(int total,int width,int height){\n"+fire+"return total;\n}",
        "static int approachReach(int range,int width,int height,bool infantry){\n"+aim+"return maxrange;\n}"])

    src = foot("Rescue_Mission")
    rescue = section(src,"if (tarcom == NULL)", "bool basedefense") + section(src,"if ((Team != NULL")
    parts = [adapt("long Foot_Rescue(Byte i,Byte j)",
        "int dist,speed,ratio; long risk;\n"+rescue, [
        ("(TarCom->AbstractFlags & 1) && ((TechnoClass *)TarCom)->Is_Weapon_Equipped()", "armed(target[i])"),
        ("(Team != NULL && !basedefense) || ",""), ("TarCom","target[i]"), ("tarcom","j"),
        ("Get_Mission()","mission[i]"), ("MISSION_",""), ("Risk()", "unitRisk[TYPE(i)]"),
        ("int dist = Distance(j) - Weapon_Range(0)", "dist = (int)distanceLeptons(i,ux[j],uy[j]) - (int)reach[weaponSlot(i)]"),
        ("int threat =","risk = (long)"), ("int speed =", "speed ="), ("int ratio =","ratio ="),
        ("MAX((unsigned)Get_Max_Speed(), (unsigned)1)","speedOf[TYPE(i)]"),
        ("MAX(dist / speed, 1)","atLeastOne(dist/speed)"),
        ("threat = MAX(threat/ratio, 1)", "risk /= ratio; if(!risk)risk=1"), ("return(threat)", "return(risk)")])]
    src=foot("Do_MISSION_MOVE")
    parts.append(adapt("void Foot_Move(Byte i)",
        section(src,"if (NavCom", "return(Current_Mission")+
        "move(i,destX[i],destY[i]);",[
        ("NavCom == NULL && !Locomotion->Is_Moving()", "arrived(i)"),
        ("MissionQueue == MISSION_NONE","queued[i]==NONE"),("Enter_Idle_Mode()", "order(i,GUARD)"),
        ("return(1)", "return")]))
    src=foot("Do_MISSION_ATTACK")
    parts.append(adapt("void Foot_Attack(Byte i)",section(src,"if (TarCom != NULL)", "int delay ="),[
        ("TarCom","target[i]"),("Approach_Target(false)","approach(i,target[i])"),
        ("Enter_Idle_Mode()", "order(i,GUARD)")]))
    # Standard turret-equipped tanks, no bunker, spin or locomotor effects.
    src=get("src/unit.cpp","UnitClass::Rotation_AI","snes")
    aim=section(src,"if (((YRWeaponDataStruct", "\n\t\t\t}")
    wait=section(src,"if (Frame - LastFireBulletFrame", "if (BunkerLinkedItem")
    parts.append(adapt("Byte Unit_Rotation(Byte i,Byte j)",
        "Byte ready=1;\nif(j){\n"+aim+"}\n"+wait+
        "return ready?heading[i]:turret[i];",[
        ("((YRWeaponDataStruct const *)weapon)->TurretLocked","turretLocked[OWNER(i)]"),
        ("SecondaryFacing.Set_Desired(PrimaryFacing.Current())","return heading[i]"),
        ("SecondaryFacing.Set_Desired(dir)","return facing(i,ux[j],uy[j])"),
        ("Frame - LastFireBulletFrame < Rule->GuardAreaTargetingDelay + 5","holdAim[i]")]))
    emit("foot.h",parts)


def house_ai(get, emit):
    def house(name):
        return get("src/house.cpp","HouseClass::"+name,"snes")

    # The skirmish has one yard, one ground factory and a single side's
    # harvester type. The node list and task forces are scenario data.
    common = [("CountResourceDestinations","copies[1][REFINERY]"),
              ("CountResourceGatherers","miners()"),("CountWarfactories","kind[SIDE+FACTORY]"),
              ("ConYards.Count()","kind[SIDE+YARD]"),("Available_Money()", "cash[1]"),
              ("BuildUnit","product[5]"),("BuildStructure","product[3]"),
              ("STRUCT_NONE","NONE"),("UNIT_NONE","NONE"),("bool ","Byte ")]
    src=house("Can_Make_Money")
    parts=[adapt("Byte House_CanMakeMoney(void)",
        "Word credits,harvcost,wfcost,refcost;\n"+
        section(src,"bool hasdest", "if (AUQuantity")+
        section(src,"if (hasdest && hasgath)", "bool canbuildref")+
        "harvcost=price[TYPES+MINER];wfcost=price[TYPES+FACTORY];refcost=price[TYPES+REFINERY];\n"+
        section(src,"if (hasdest) {\n\t\tif ((haswf"),
        [("int credits =", "credits =")]+common)]
    src=house("Check_Raise_Money")
    parts.append(adapt("Byte House_CheckMoney(void)",
        "Word owed; Byte urgency=URGENCY_NONE;\nif (!Can_Make_Money()) {\n"
        "if(CountResourceDestinations){\nif(BuildUnit!=MINER){\n"+
        section(src,"if (Available_Money() < harv->Cost_Of(this))", "\n\t\t\t} else")+
        "}else{\n"+section(src,"int owed = fptr->Balance;", "\n\t\t\t\t}")+
        "}}else if(cash[1]<(product[3]==REFINERY?balance[3]:price[TYPES+REFINERY]))urgency=URGENCY_LOW;\n}"
        "\nreturn urgency;", [("Can_Make_Money()", "House_CanMakeMoney()"),
        ("harv->Cost_Of(this)", "price[TYPES+MINER]"),("int owed = fptr->Balance", "owed=balance[5]")]+common))
    src=house("Check_Fire_Sale")
    parts.append(translate(src,"Byte House_CheckSale(void)",[
        ("for (int i = 0; i < Buildings.Count(); i++)", "Byte i; for (i=SIDE+1;i<=SIDE+FACTORY;++i)"),
        ("BuildingClass * bptr = Buildings[i];",""),
        ("bptr != NULL && bptr->IsActive && !bptr->IsInLimbo && bptr->Class->ToBuild != RTTI_NONE",
         "kind[i]==YARD || kind[i]==TENT || kind[i]==FACTORY"), ("State","aiState")]))
    parts.append(translate(house("AI_Fire_Sale"),"Byte House_FireSale(Byte urgency)",[
        ("Fire_Sale()", "liquidate()"),("All_To_Hunt()", "mobilize()")]))
    src=house("Expert_AI")
    parts.append(adapt("void House_Expert(void)",
        section(src,"if (State == STATE_BUILDUP)", "\n\t}\n\n\tif (Session.Type")+
        "\nif(!House_FireSale(House_CheckSale()) && House_CheckMoney())raiseMoney();",
        [("State","aiState"),("LATime + TICKS_PER_MINUTE < Frame","!alarm"),
         ("LATime + TICKS_PER_MINUTE > Frame","alarm")]+common))
    src=house("FUN_0050CAD0")
    parts.append(adapt("Byte House_Replace(Byte t)",section(src,"if (btype->Power > 0)"),[
        ("btype->Power > 0","t==POWER"), ("LATime + Rule->AIRestrictReplaceTime <= ::Frame",
         "alarm<=MINUTE-REPLACE_DELAY")]+common))
    src=house("AI_Building")
    parts.append(adapt("void House_Building(void)",
        "Byte node;\n"+section(src,"if (BuildStructure != STRUCT_NONE)", "if (node->Type >=")+
        section(src,"BuildStructure = node->Type;", "\n\t}") ,
        [("return(TICKS_PER_SECOND)","return"),("BaseNodeClass * node = Base.Next_Buildable()","node=nextNode()"),
         ("BuildStructure = node->Type;", "begin(3,node);")]+common))
    src=house("AI_Unit")
    parts.append(adapt("void House_Unit(void)",
        "Byte gatherers,wanted;\n"+section(src,"if (BuildUnit !=", "UnitTypeClass const * harvtype")+
        section(src,"int gatherers =", "if (FirstBuildableFromArray")+
        section(src,"if (IQ >= Rule->IQHarvester","\n\t} else if (CountResourceGatherers")+
        "\nif(price[TYPES+TANK]<=cash[1])begin(5,TANK);",[
         ("return(TICKS_PER_SECOND)", "return"),("int gatherers", "gatherers"),("int wanted","wanted"),
         ("Rule->HarvestersPerRefinery[Difficulty]", "MINER_GOAL[difficulty]"),
         ("IQ >= Rule->IQHarvester && !IsTiberiumShort && !Is_Human_Player()", "!freeMiner[1] && oreLeft()"),
         ("if ((unsigned int)harvtype->Level <= (unsigned int)Control.TechLevel)", ""),
         ("BuildUnit = harvtype->HeapID", "begin(5,MINER)")]+common))
    src=get("src/building.cpp","BuildingClass::Repair_AI","snes")
    parts.append(adapt("void House_Repair(Byte i)",
        section(src,"if (Can_Repair())", "if (!House->Is_Human_Player())")+
        "repairWait=REPAIR_MIN+Random_Next()%REPAIR_SPAN;\n}}}}",[
        ("Can_Repair()", "Building_CanRepair(i)"),("Rule->RepairThreshhold", "CREDIT_RESERVE"),
        ("House->Available_Money()", "cash[1]"), ("!House->DidRepair","!repairWait"),
        ("House->DidRepair = true;", ""), ("!IsRepairing && (IsCaptured || IsToRepair || House->Is_Human_Player())",
        "!repairing[i]"), ("Repair(1)", "Building_Repair(i,1)")]))
    emit("house.h", parts)

    src=get("src/techno.cpp","TechnoClass::Base_Is_Attacked","snes")
    # Bind the two PC lists to the same mobile slots. Bounds are smaller than
    # the PC object pool so we can rank all candidates without truncation.
    defend=adapt("void Techno_Defend(Byte j)", """
    Byte defender[SIDE-5],count,lp,lp2,temp,i;
    long value[SIDE-5],threat; int risktotal,desired;
    count=0;
    """+section(src,"int desired =", "if (enemy == NULL")+
    """if(response[j])return;
    for(i=SIDE+6;i<=LAST && desired>0;++i)if(armed(i) && canEngage(i,j)){
    """+section(src,"int threat = unit->Rescue_Mission", "if (SlaveOwner")+
    section(src,"if (threat < 0)", "if (count < ARRAY_SIZE(defender))")+
    "defender[count]=i;value[count++]=threat;\n}\n"+
    section(src,"if (desired > 0) {\n\n\t\tint lp;", "bool basedefense = defender[lp]")+
    section(src,"defender[lp]->Assign_Target"),[
        ("int desired =", "desired ="), ("int risktotal =", "risktotal ="),
        ("enemy->Risk()", "unitRisk[kind[j]]"),("Rule->ComputerBaseDefenseResponse", "DEFENSE_RESPONSE"),
        ("int threat = unit->Rescue_Mission((AbstractClass *)enemy)", "threat=Foot_Rescue(i,j)"),
        ("int lp;", ""), ("lp < count - 1", "lp+1 < count"),("int lp2 =", "lp2 ="),
        ("FootClass *temp;", ""), ("defender[lp]->Assign_Target((AbstractClass *)enemy)", "attack(defender[lp],j)"),
        ("defender[lp]->Risk()", "unitRisk[TYPE(defender[lp])]"), (" && enemy->Is_Foot()", ""),
        ("((FootClass *)enemy)->BaseAttackTimer = TICKS_PER_MINUTE * Rule->BaseDefenseDelay","response[j]=DEFENSE_DELAY")])
    emit("defense.h",[defend])
