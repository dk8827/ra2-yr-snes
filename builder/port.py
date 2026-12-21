# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 ra2-decomp contributors
# Copyright 2025 Electronic Arts Inc.; 2026 OpenTS contributors
# EA's GPL Section 7 terms apply (licenses/ra2-decomp/COPYING.md).
# Modified for SNES on 2026-12-20. See yr/PORTING.md.
"""Small, revision-specific C++ to C adapters. Only verified methods reach the compiler."""
import re
from textwrap import dedent
from .upstream import REVISION

NOTICE = f"""// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright 2026 ra2-decomp contributors
// Copyright 2025 Electronic Arts Inc.; 2026 OpenTS contributors
// EA's GPL Section 7 terms apply (licenses/ra2-decomp/COPYING.md).
// Adapted on 2026-12-20 from ra2-decomp {REVISION}. See yr/PORTING.md.
"""


def method(source, name, argument_prefix=""):
    # Only the selected, hash-locked definitions use this restricted syntax.
    signature = (r"(?m)^[ \t]*(?:static inline )?(?:(?:void|bool|double|int|MissionType|"
                 r"MPHType|HealthState|FireErrorType|UrgencyType)\s+|(?:AbstractClass|FootClass)\s+\*\s*)")
    matches = list(re.finditer(signature + re.escape(name) + r"\(" + re.escape(argument_prefix)
                               + r"[^;{}]*?\)(?: const)?\s*\{", source))
    if len(matches) != 1:
        raise ValueError(f"Expected one definition of {name}, got {len(matches)}")
    m = matches[0]
    depth = 1
    for pos in range(m.end(), len(source)):
        c = source[pos]
        depth += (c == "{") - (c == "}")
        if not depth:
            return dedent(source[m.start():pos+1]).strip()
    raise ValueError(f"Unclosed method {name}")


def translate(definition, signature, substitutions):
    body = definition[definition.index("{"):]
    for old, new in substitutions:
        body = body.replace(old, new)
    body = re.sub(r"\b(false|NULL|SUPER_NONE)\b", "0", body)
    body = re.sub(r"\btrue\b", "1", body)
    if re.search(r"::|->|\b(?:bool|float|double|new|delete)\b", body):
        raise ValueError("Untranslated C++ in " + signature)
    return "static " + signature + " " + "\n".join(l.rstrip() for l in body.splitlines() if l.strip())


def normal_tables(source):
    """Extract reviewed vector data only. Never execute the upstream translation unit."""
    tables = {}
    for kind, count in enumerate((16, 36, 64, 245), 1):
        marker = f"float VoxelNormals{kind}[][3] = {{"
        body = source.partition(marker)[2].partition("};")[0]
        rows = [[float(v.strip().removesuffix("f")) for v in row.split(",")]
                for row in re.findall(r"\{([^{}]+)\}", body)]
        if len(rows) != count or any(len(r)!=3 or not 0.99 < sum(x*x for x in r) < 1.01 for r in rows):
            raise ValueError(f"Invalid upstream normal table {kind}")
        tables[kind] = rows
    return tables


def generate(sources, work):
    report = {}
    def get(path, name, target, argument_prefix=""):
        report.setdefault(name, {"file": path, "targets": []})["targets"].append(target)
        return method(sources[path], name, argument_prefix)
    def emit(filename, parts):
        (work / filename).write_text(NOTICE + "\n\n".join(parts) + "\n")

    def factory(n, target="host-test"):
        return get("src/factory.cpp", "FactoryClass::"+n, target)
    def mission(n, target="host-test"):
        return get("src/mission.cpp", "MissionClass::"+n, target)
    steps = int(re.search(r"STEP_COUNT\s*=\s*(\d+)", sources["include/factory.h"])[1])
    emit("steps.h", [f"#define STEP_COUNT {steps}"])
    emit("pc_stage.inc", [get("include/stage.h", n, "host-test")
                          for n in ("About_To_Change", "Graphic_Logic")])
    emit("pc_factory.inc", [factory(n) for n in ("AI", "Cost_Per_Tick", "Build_Rate",
         "Start", "Suspend", "Completed", "Total", "Is_Queued", "Remove_From_Queue", "Resume_Queue")])
    emit("pc_infantry.inc", [get("src/infantry.cpp","InfantryClass::"+n,"host-test")
                             for n in ("IsDeployed","What_Weapon_Should_I_Use")])
    emit("pc_mission.inc", [mission(n) for n in ("Commence", "QueueMission", "Set_Mission", "Get_Mission")])
    rules = []
    for file, cls, names in (
        ("house","HouseClass",("Power_Fraction","Speed_Multiplier")),
        ("techtype","",("_Scale_To_256",)),
        ("foot","FootClass",("Current_Speed",)),
        ("techtype","TechnoTypeClass",("Raw_Cost","Time_To_Build","Repair_Cost","Repair_Step","GetRefund")),
        ("techno","TechnoClass",("Time_To_Build","Refund_Amount","Get_Max_Speed","Target_Threat")),
        ("object","ObjectClass",("Get_Health_Ratio","Is_Red_HP","Is_Yellow_HP","GetHealthStatus")),
        ("building","BuildingClass",("Power_Output","Power_Drain")),
        ("factory","FactoryClass",("Build_Rate",)),
        ("combat","",("Modify_Damage","Calculate_Projectile_Speed")),
        ("weapon","WeaponTypeClass",("Get_Speed",)),
        ("bullet","BulletClass",("Is_Homing",)),
    ):
        for name in names:
            rules.append(get("src/"+file+".cpp", (cls+"::" if cls else "")+name, "rule-compiler"))
    emit("pc_rules.inc", rules)
    # The armor teams have Reinforce=no, GuardSlower=no, no tags and
    # unlimited ammunition. Specialize those branches at build time.
    def team(name):
        return get("src/team.cpp","TeamClass::"+name,"snes")
    strength=team("Recalc_Strength")
    attack=team("TMission_ATTACK")
    def script(name):
        return get("src/script.cpp","ScriptClass::"+name,"snes")
    def trigger(name):
        return get("src/trigger.cpp","TriggerClass::"+name,"snes")
    # One enabled persistent trigger, without linked country/global events.
    # The elapsed timer latches. The second condition samples the live army.
    spring=trigger("Should_Spring")
    spring=("{\n"+spring[spring.index("bool all_sprung"):spring.index("tevent->operator()")]+
            "(index==1 && teams)) {"+
            spring[spring.index("} else {",spring.index("Flag_Event_Tripped")):])
    emit("pc_director.inc",[
        get("src/"+file+".cpp",cls+"Class::"+name,"host-test")
        for file,cls,names in [
            ("script","Script",("Set_Line","Next_Mission","Has_Missions_Remaining")),
            ("trigger","Trigger",("Flag_Event_Tripped","Flag_Event_Untripped","Is_Event_Tripped")),
            ("house","House",("Base_Cell_Weight_By_Distance",))]
        for name in names])
    pc=[("CurrentLineNumber","scriptPC[squad]"),("Class->MissionCount","sizeof(script)"),
        ("Has_Missions_Remaining()","Script_Remaining()")]
    flags=[("IsTripped","eventFlags")]
    emit("taskforce.h", [
        translate(script("Has_Missions_Remaining"),"Byte Script_Remaining(void)",pc),
        translate(script("Set_Line"),"Byte Script_Line(Byte linenum)",pc),
        translate(script("Next_Mission"),"Byte Script_Next(void)",pc),
        translate(trigger("Flag_Event_Tripped"),"void Trigger_Set(Byte event)",flags),
        translate(trigger("Flag_Event_Untripped"),"void Trigger_Clear(Byte event)",flags),
        translate(trigger("Is_Event_Tripped"),"Byte Trigger_Test(Byte event)",flags),
        translate(spring,"Byte Trigger_Spring(Byte teams)",[
            ("bool all_sprung", "Byte index,all_sprung"), ("if (!forced)", ""),
            ("TEventClass * tevent = Class->FirstEvent;", ""), ("int index","index"),
            ("tevent != NULL","index<2"),("tevent = tevent->Next;",""),
            ("Is_Event_Tripped","Trigger_Test"), (" && persistent",""),
            ("Reset_All_Timed_Events();","Trigger_Clear(0);")]),
        translate(get("src/house.cpp","HouseClass::Base_Cell_Weight_By_Distance","snes"),
                  "Word House_Weight(Byte a,Byte b,Byte cx,Byte cy,Byte tie_breaker)",[
                      ("cell.X","a"),("cell.Y","b"),("house.Base.PlacementCenter.X","cx"),
                      ("house.Base.PlacementCenter.Y","cy"),("MAX(abs(x), abs(y))","maxDistance(x,y)")]),
        translate(get("src/house.cpp","HouseClass::Owned_Team_Count","snes"),
                  "Byte House_Teams(void)",[("Teams.Count()","TEAMS"),("int count = 0;","int i,count = 0;"),("for (int i","for (i"),
                      ("TeamClass * team = Teams[i];",""),
                      ("team && team->House == this && teamtype == team->Class","formed[i]")]),
        translate(team("Fetch_A_Leader"),"Byte Team_Leader(void)",[
            ("FootClass * m = Member;", "Byte m;"),("FootClass * leader = Member;","Byte leader=0;"),
            ("for (; m != NULL; m = m->Member)", "for(m=SIDE+FLEET;m>SIDE+5;--m)"),
            ("m->TClass->LeadershipRating","1"),("_Is_It_Playing(m)","member[m]==squad+1")]),
        translate(strength[:strength.index("if (Class->IsReinforcable)")]+
                  "IsUnderStrength = !IsHasBeen; } else { IsUnderStrength=true; } return !IsUnderStrength; }",
                  "Byte Team_Ready(Byte Total)",[
                      ("bool old_under = IsUnderStrength;", "Byte IsUnderStrength,IsFullStrength;"),
                      ("Class->TaskForce->Required_Object_Count()", "TEAM_SIZE"),
                      ("IsHasBeen","formed[squad]")]),
        translate(attack,"void Team_Attack(Byte leader,Byte quarry)",[
            ("Member != NULL","leader"),
            ("FootClass const * candidate = Fetch_A_Leader();",""),
            ("ThreatType threat = FUN_00645BB0(mission->Data.Quarry);",""),
            ("AbstractClass * found = candidate->Greatest_Threat(threat, candidate->PositionCoord, Class->OnlyTargetHouseEnemy);",
             "Byte found=teamTarget(leader,quarry);"),
            ("Assign_Mission_Target(found);","teamGoal[squad]=found;"),
            ("MissionTarget","teamGoal[squad]"),(" || !Ammo_Check()",""),
            ("IsNextMission = true;", "Script_Next();"),
            ("if (teamGoal[squad] == NULL) Script_Next();", ""),
            ("Coordinate_Attack();","if(teamGoal[squad])coordinate();else Script_Next();")]),
        translate(team("TMission_SUCCESS"),"void Team_Success(void)",[
            ("IsNextMission = true","Script_Next()"),("Succeeded","teamSucceeded[squad]")])])
    emit("inventory.h", inventory_code(get))
    emit("combat.h", combat_code(get, sources))
    emit("mission.h", mission_code(mission))
    emit("production.h", factory_code(factory, get))
    emit("maintenance.h", repair_code(get))
    from .tactics import generate_tactics
    generate_tactics(get, emit)
    counts = {k: sum(k in rec["targets"] for rec in report.values())
              for k in ("snes","rule-compiler","host-test")}
    print(f"  {len(report)} upstream definitions. {counts['snes']} console adaptations, "
          f"{counts['rule-compiler']} C++ rule methods, {counts['host-test']} test references", flush=True)
    return report


def mission_code(mission):
    fields = [
        ("MISSION_", ""), ("DECONSTRUCTION", "DECONSTRUCT"), ("CurrentMissionStartTime = ::Frame;", ""),
        ("MissionAccumulateTime = 0;", ""), ("IsMissionUnloadStandby = false;", ""),
        ("MissionQueue", "queued[i]"), ("CurrentMission", "mission[i]"),
        ("Timer", "delay[i]"), ("Status", "blocked[i]"),
        (" && Ready_To_Next_Mission()", ""), ("Commence()", "Mission_Commence(i)"),
    ]
    for name, sig in (("Commence","Byte Mission_Commence(Byte i)"),
                      ("Get_Mission","Byte Mission_Get(Byte i)"),
                      ("Set_Mission","void Mission_Set(Byte i, Byte m)"),
                      ("QueueMission","void Mission_Queue(Byte i, Byte m, Byte start)")):
        source = re.sub(r"\bmission\b", "m", mission(name,"snes"))
        yield translate(source, sig, fields)


def factory_code(factory, get):
    # Each q is a factory slot. A zero product is a null pointer. Superweapons
    # have no slots. Preserve C++ evaluation order, including Graphic_Logic.
    yield "static Byte changed[6], manualHold[6];"
    fields = [
        ("StageClass::", ""), ("Fetch_Stage()", "stage[q]"), ("Fetch_Rate()", "rate[q]"),
        ("Set_Stage(", "stage[q] = ("), ("Set_Rate(", "remain[q] = rate[q] = ("),
        ("About_To_Change()", "Stage_Ready(q)"),
        ("Graphic_Logic()", "Stage_Advance(q)"), ("HasChanged", "changed[q]"),
        ("Stage +=", "stage[q] +="), ("Step;", "1;"), ("Timer", "remain[q]"),
        ("Rate = rate;", "rate[q] = value;"), ("!= Rate", "!= rate[q]"),
        ("if (rate !=", "if (value !="), ("Rate !=", "rate[q] !="), ("Rate;", "rate[q];"), ("Build_Rate()", "currentRate(q)"),
        ("Is_Finished()", "Factory_Done(q)"),
        ("Cost_Per_Tick()", "Factory_Cost(q)"), ("Suspend(true)", "Factory_Suspend(q,1)"),
        ("House->Available_Money()", "cash[laneOwner[q]]"),
        ("House->Spend_Money(", "spend(laneOwner[q],"),
        ("House->Begin_Production(object->Fetch_RTTI(), id, object->Naval, true)", "begin(q,id)"),
        ("const TechnoTypeClass *object", "Byte object"),
        ("QueuedObjects.Count()", "extra[q]"), ("QueuedObjects.Delete_Index(0)", "removeAt(q,0)"),
        ("QueuedObjects.Delete(type)", "removeType(q,type)"), ("QueuedObjects[", "pending[q]["),
        ("object->Fetch_Heap_ID()", "object"), ("Object->TClass", "product[q]"),
        (" || SpecialItem", ""), ("Object", "product[q]"), ("SpecialItem = SUPER_NONE;", ""), ("SpecialItem", "0"),
        ("IsDifferent = true;", ""), ("IsSuspended", "paused[q]"), ("IsOnHold", "manualHold[q]"),
        ("OnHold", "shortfall[q]"), ("Balance", "balance[q]"),
        ("int cost = ", "cost = "), ("MIN(cost, balance[q])", "(cost < balance[q] ? cost : balance[q])"),
        ("for (int i", "for (i"), ("int id = object;", "id = object;"),
    ]
    for name, sig in (("About_To_Change","Byte Stage_Ready(Byte q)"),
                      ("Graphic_Logic","Byte Stage_Advance(Byte q)"),
                      ("Adjust_Rate","void Stage_Adjust(Byte q, Byte value)")):
        yield translate(get("include/stage.h", name,"snes"),sig,fields)
    for name, sig, locals_ in (
        ("Has_Completed","Byte Factory_Done(Byte q)",""),
        ("Cost_Per_Tick","Word Factory_Cost(Byte q)",""),
        ("Suspend","Byte Factory_Suspend(Byte q, Byte onhold)",""),
        ("Start","Byte Factory_Start(Byte q, Byte onhold)",""),
        ("AI","void Factory_AI(Byte q)","Word cost;"),
        ("Completed","Byte Factory_Completed(Byte q)",""),
        ("Total","Byte Factory_Total(Byte q, Byte type)","Byte i;"),
        ("Is_Queued","Byte Factory_Queued(Byte q, Byte type)","Byte i;"),
        ("Remove_From_Queue","Byte Factory_Remove(Byte q, Byte type)",""),
        ("Resume_Queue","void Factory_Resume(Byte q)","int id;"),
    ):
        src = factory(name,"snes").replace("int id = object;", "id = object;")
        if "if (SpecialItem" in src:
            src = src[:src.index("if (SpecialItem")] + "return(false);\n}"
        if locals_:
            src = src.replace("{","{\n\t"+locals_,1)
        yield translate(src,sig,fields)
    yield translate(get("src/house.cpp","HouseClass::Refund_Money","snes"),
                    "void House_Refund(Byte h, Word money)", [("Credits","cash[h]")])

    # One fixed producer per line, so the household's three factories are contiguous.
    recalc = get("src/factory.cpp","Recalc_House_Factories","snes")
    yield translate(recalc, "void recalc(Byte h)", [
        ("for (int i = 0; i < Factories.Count(); i++)", "Byte q; for(q=h*3; q<h*3+3; ++q)"),
        ("FactoryClass *fptr = Factories[i];",""),
        ("fptr->Get_House() == house","product[q] && !paused[q]"),
        ("int rate = fptr->Build_Rate()", "Byte nextRate = currentRate(q)"),
        ("fptr->Adjust_Rate(rate)", "Stage_Adjust(q,nextRate)")])
    # Exclude logging, PC heap teardown and the PC opponent's AI bookkeeping.
    abandon = factory("Abandon","snes")
    abandon = abandon[:abandon.index("DebugString")] + abandon[abandon.index("int money"):]
    abandon = abandon[:abandon.index("if (!House->Is_Human_Player")] + abandon[abandon.index("Object = NULL;"):]
    abandon = abandon[:abandon.index("if (SpecialItem")] + abandon[abandon.index("StageClass::Set_Rate"):]
    yield translate(abandon,"Byte Factory_Abandon(Byte q)",[
        ("Object->Class_Of()->Cost_Of(Object->House)", "price[LANE_TYPE(q,product[q])]"),
        ("House->Refund_Money(", "House_Refund(laneOwner[q],"), ("ScenarioInit--;", ""),
    ]+fields)
    # Isolate the ordinary Set overload. The nine-type profile has no limited units.
    setup = get("src/factory.cpp","FactoryClass::Set","snes","TechnoTypeClass const &")
    setup = setup[:setup.index("if (house.Is_Player_Control")] + setup[setup.index("return(false);"):]
    setup = setup[:setup.index("if (!house.Is_Human_Player")] + setup[setup.index("if (Object) {"):]
    yield translate(setup, "Byte Factory_Set(Byte q, Byte type, Byte resume)",[
        ("object.Fetch_RTTI() == RTTI_BUILDINGTYPE", "STRUCTURE(type)"),
        ("object.Fetch_RTTI() != RTTI_BUILDINGTYPE", "MOBILE(type)"),
        ("Abandon()", "Factory_Abandon(q)"), ("Is_Building()", "(rate[q] && !paused[q])"),
        ("Is_Suspended()", "(product[q] && paused[q])"),
        ("Rule->MaximumQueuedObjects && !House->FUN_0050B370(&object)", "QUEUE_LIMIT"),
        ("QueuedObjects.Add(&object)", "pending[q][extra[q]++]=type"),
        ("(TechnoClass *)object.Create_One_Of(&house)", "type"), ("House = Object->House;", ""),
        ("object.Cost_Of(House)", "price[LANE_TYPE(q,type)]"), ("Object->PurchasePrice = Balance;", ""),
    ]+fields)


def repair_code(get):
    names = [("Fetch_RTTI() != RTTI_BUILDING", "MOBILE(kind[i])"),
             ("Techno_Type_Class()->IsRepairable","repairable[kind[i]]"),
             ("Class_Of()->MaxStrength","strength[TYPE(i)]"),
             ("Class->ClickRepairable","clickRepair[kind[i]]"),
             ("if (IsStrange()) {\n\t\treturn(false);\n\t}", ""), ("BASECLASS::Can_Repair()", "Techno_CanRepair(i)"),
             ("Strength","hp[i]")]
    for file, cls in (("techno","Techno"),("building","Building")):
        yield translate(get("src/"+file+".cpp",cls+"Class::Can_Repair","snes"),
                        "Byte "+cls+"_CanRepair(Byte i)",names)
    online=get("src/building.cpp","BuildingClass::IsPowerOnline","snes")
    health=online[online.index("if (Strength == 0)"):online.index("if (Class->PoweredSpecial)")]
    state=online[online.index("if (Get_Mission() == MISSION_CONSTRUCTION)"):]
    yield translate("{\n"+health+state, "Byte Building_Online(Byte i,Byte gun)",[
        ("Strength","hp[i]"), ("Class->IsPowered","gunPower[gun]"),
        ("Class->Drain","drain[TYPE(i)]"), ("House->Power_Fraction() < 1.0","low(BASE(i))"),
        (" && Overpowerers.Count() < 2",""), ("Get_Mission() == MISSION_CONSTRUCTION","construction[i]"),
        ("Get_Mission() != MISSION_DECONSTRUCTION","mission[i]!=DECONSTRUCT")])
    rally=get("src/building.cpp","BuildingClass::Assign_Rally_Point","snes")
    body=rally[rally.index("if (nearbyloc != CELL_NONE)"):rally.index("} else if (Class->IsConstructionYard")]
    yield translate("{\n"+body+"}\n}", "void Building_Rally(Byte i,Byte x,Byte y)",[
        ("nearbyloc != CELL_NONE","inside(x,y) && known(x,y) && !field[CELL(x,y)]"),
        ("OutList.Add(EventClass(Owner(), EventClass::ARCHIVE, TargetClass(this), TargetClass(&Map[nearbyloc])))",
         "rallyX[i]=x; rallyY[i]=y")])
    repair=get("src/building.cpp","BuildingClass::Repair","snes")
    # Sound/animation calls are platform services. Keep the original control switch.
    yield translate(repair[:repair.index("VocType soundid;")]+"}",
                    "void Building_Repair(Byte i, signed char control)",[("IsRepairing","repairing[i]")])
    ai=get("src/building.cpp","BuildingClass::Repair_AI","snes")
    body=ai[ai.index("if (IsRepairing &&"):]
    body=body[:body.index("Set_Anim_Damage_State")] + body[body.index("} else {"):]
    yield translate("{\n\t"+body, "void Building_RepairAI(Byte i)", [
        (" && (Frame % (int)(Rule->RepairRate * TICKS_PER_MINUTE)) == 0", ""),
        ("IsWrenchVisible = (IsWrenchVisible == false);",""),
        ("int shapenum = Shape_Number();",""), ("EstimatedHealth += step;", ""),
        ("EstimatedHealth = ", ""), ("Class->MaxStrength","strength[TYPE(i)]"),
        ("Class->Repair_Cost()", "repairCost[TYPE(i)]"), ("Class->Repair_Step()","REPAIR_STEP"),
        ("House->Available_Money()", "cash[OWNER(i)]"), ("House->Spend_Money(cost)","spend(OWNER(i),cost)"),
        ("Strength","hp[i]"), ("IsRepairing","repairing[i]")])


def inventory_code(get):
    # The CMIN slot has one resource, integer cargo and no weed or growth overlay.
    cell = get("src/cell.cpp","CellClass::Reduce_Tiberium","snes")
    cell = cell[:cell.index("Rect dirty")] + cell[cell.index("if (levels >"):]
    cell = cell[:cell.index("TiberiumClass *")] + cell[cell.index("if (OverlayData+1"):]
    cell = cell[:cell.index("Recalc_Attributes();")] + "}\n\t}\n\treturn(reducer);\n}"
    yield translate(cell,"Byte Cell_Reduce(Byte n, Byte levels)",[
        ("tibtype != TIBERIUM_NONE","ore[n]"), ("Overlay = OVERLAY_NONE;", ""),
        ("OverlayData", "ore[n]")])
    unit = get("src/unit.cpp","UnitClass::Harvesting","snes")
    unit = "{\n\t"+unit[unit.index("if (Class->Harvester"):]
    unit = unit[:unit.index("if (Class->Weeder")] + unit[unit.index("int reducer"):]
    unit = unit[:unit.index("Set_Stage")] + "return(true);\n\t}\n\treturn(false);\n}"
    yield translate(unit,"Byte Unit_Harvesting(Byte i, Byte n)",[
        ("Class->Harvester","kind[i]==MINER"), ("Tiberium_Load() < 1","cargo[i]<capacity[OWNER(i)]"),
        ("ptr->Land_Type() == LAND_TIBERIUM","ore[n]"),
        ("(int)MIN(1.0f, Class->Capacity - Storage.Get_Total_Amount())","1"),
        ("ptr->Reduce_Tiberium(reducer)","Cell_Reduce(n,reducer)"),
        ("Storage.Increase_Amount(reducer, tib)", "cargo[i]+=reducer")])

    # Wallet is cash-only. Harvested ore is converted on unload.
    wallet = get("src/house.cpp","HouseClass::Spend_Money","snes")
    wallet = "{\n\t"+wallet[wallet.index("int spent;"):wallet.index("if (remaining > 0")] + wallet[wallet.index("CreditsSpent +="):]
    yield translate(wallet,"void spend(Byte h, Word money)",[
        ("int remaining = money;", ""), ("remaining -= Credits;", ""), ("remaining = 0;",""),
        ("CreditsSpent","spent[h]"), ("Credits","cash[h]"), ("int spent;", "Word paid;"),
        ("spent =", "paid ="), ("+= spent;", "+= paid;")])


def combat_code(get, sources):
    # For the PC RandomClass stream, make the 32-bit wrap explicit on LP64 hosts too.
    random = get("src/random.cpp","RandomClass::operator ()","snes")
    constants = [(name, re.search(r"\b"+name+r"=(\w+)",sources["include/random.h"])[1])
                 for name in ("MULT_CONSTANT","ADD_CONSTANT","THROW_AWAY_BITS","SIGNIFICANT_BITS")]
    # cc65 int has only 16 bits. Force unsigned long for both operands.
    constants = [(name, value+"UL" if name.endswith("_CONSTANT") else value)
                 for name, value in constants]
    yield translate(random, "Word Random_Next(void)", [
        ("Seed = (Seed * MULT_CONSTANT) + ADD_CONSTANT;",
         "seed = (seed * MULT_CONSTANT + ADD_CONSTANT) & 0xffffffffUL;"),
        ("(~((~0) << SIGNIFICANT_BITS))","((1UL << SIGNIFICANT_BITS) - 1)"),
        ("Seed","seed"), *constants])
    pick = get("include/random.h","Pick_Random_Number","snes")
    # min=0, max=2 folds the template mask to two bits.
    pick = "{\n\t" + pick[pick.index("int pick ="):]
    yield translate(pick,"Byte jitter(void)", [("magnitude","2"),("generator()","Random_Next()"),
                    ("mask","3"),("minval","0")])
    reload = get("src/techno.cpp","TechnoClass::Rearm_Delay","snes")
    # Specialize the original infantry overrun branch for one ground
    # occupant, without trains, vehicle thieves, falling or bridges.
    overrun=get("src/unit.cpp","UnitClass::Overrun_Square","snes")
    outer=overrun[overrun.index("if (Class->IsCrusher"):overrun.index("if (threaten)")]
    inner=overrun[overrun.index("if (object->IsCrushable(this)"):overrun.index("if (object->Fetch_RTTI()")]
    yield translate("{\n"+outer+inner+"return 1;\n}\n}\nreturn 0;\n}", "Byte Unit_Overrun(Byte i,Byte j)",[
        ("Class->IsCrusher || Has_Ability(ABILITY_CRUSHER)", "crusher[TYPE(i)]"),
        ("object->IsCrushable(this)", "FOOT(kind[j]) && crushable[TYPE(j)] && !airborne[j]"),
        ("(!House->Is_Ally(object) || Class->IsTrain)", "OWNER(i)!=OWNER(j)"),
        (" && Relative_Distance(object->Center_Coord()) < CELL_LEPTON * 64 && !object->IsFalling","")])
    # Apply veterancy to the jittered delay, as in the PC method.
    reload = "{\n\t"+reload[reload.index("int delay = weapon->ROF"):reload.index("if (CanOccupyFire")]+"return(delay);\n}"
    yield translate(reload,"Byte Techno_Rearm(Byte rof,Byte faster)",[
        ("Has_Ability(ABILITY_ROF)", "faster"), ("delay * Rule->VeteranROF", "(Word)delay * VETERANROF / 100"),
        ("weapon->ROF * House->ROFBias", "rof"), ("Random_Pick(0, 2)","jitter()")])
    deployed = get("src/infantry.cpp","InfantryClass::IsDeployed","snes")
    yield translate(deployed,"Byte Infantry_Deployed(Byte i)",[
        ("Class->Deployer","kind[i]==GI"), ("Doing","dug[i]")])
    select = get("src/infantry.cpp","InfantryClass::What_Weapon_Should_I_Use","snes")
    select = select[:select.index("if (InOpenToppedTransport")]+"return(0);\n\t}\n\treturn(0);\n}"
    yield translate(select,"Byte Infantry_Weapon(Byte i)",[
        ("Class->DeployFireWeapon","DEPLOY_WEAPON"), ("Class->DeployFire","kind[i]==GI"),
        ("Doing","dug[i]")])


def main():
    """Verify the dependency and both host adapters without a game installation."""
    import argparse
    from pathlib import Path
    import subprocess
    import tempfile
    from . import upstream
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--decomp-dir", type=Path)
    args = parser.parse_args()
    sources = upstream.prepare(args.decomp_dir, offline=args.offline)
    with tempfile.TemporaryDirectory() as folder:
        report = generate(sources, Path(folder))
        for filename in ("rules.cpp", "factory.cpp"):
            subprocess.run(["c++", "-std=c++17", "-fsyntax-only", "-I", folder,
                            upstream.ROOT / "reference" / filename], check=True)
    for name, record in sorted(report.items()):
        print(f"{record['file']:20} {name:44} {', '.join(record['targets'])}")


if __name__ == "__main__":
    main()
