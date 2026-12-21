# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 ra2-decomp contributors
# Copyright 2025 Electronic Arts Inc.; 2026 OpenTS contributors
# EA's GPL Section 7 terms apply (licenses/ra2-decomp/COPYING.md).
# Modified for the SNES on 2026-12-20 from 49cf10356ff4dbb8d022c5a48dd7b313a28b4f94.
# See yr/PORTING.md for the method-level scope of these specializations.
"""Compile two bounded tech trees from the installed rules and art."""
from pathlib import Path
import json
import math
import os
import subprocess

TYPES = "GACNST GAPOWR GAPILE GAREFN GAWEAP E1 MTNK CMIN AMCV GAAIRC GATECH GAPILL NASAM FV MGTK SREF ENGINEER JUMPJET SNIPE".split()
SOVIET = "NACNST NAPOWR NAHAND NAREFN NAWEAP E2 HTNK HARV SMCV NARADR NATECH NALASR NAFLAK HTK APOC V3 SENGINEER SHK DOG".split()
PLAYER = int(os.environ.get("YR_SIDE","allied")=="soviet")
# Inclusive x bounds for each isometric row. The outer ring is reserved
# for navigation. The clipped corners also keep the map inside the PPU plane.
# The same rows drive both the SNES simulation and terrain conversion.
PLAYABLE_ROWS = tuple(
    (max(1, 8-y, y-28), min(30, 55-y, y+28)) if 1 <= y <= 30 else (1, 0)
    for y in range(32)
)
TREES = [(2,18),(3,18),(9,27),(9,28),(12,8),(13,8),(19,24),(20,24),
         (26,23),(26,24),(12,13),(17,18),(29,12),(29,13),(6,6),(7,6)]
ORE = [(x+i,y+j) for x,y in [(3,17),(11,27),(17,3),(27,8),(11,17),(18,12)]
       for i,j in [(0,0),(0,1),(1,0),(1,1),(2,0),(2,1)]]
out = Path("build")


def ini(name):
    sections = {}
    current = {}
    for line in (out / "assets" / name).read_text("latin1").splitlines():
        line = line.partition(";")[0].partition("//")[0].strip()
        if line.startswith("[") and line.endswith("]"):
            current = sections.setdefault(line[1:-1], {})
        elif "=" in line:
            k, v = line.split("=", 1)
            current[k.strip()] = v.strip()
    return sections


def compile_house(side):
    rules = ini("rulesmd.ini")
    art = ini("artmd.ini")
    ids, enemy = (SOVIET,TYPES) if side else (TYPES,SOVIET)
    units = [rules[k] for k in ids]
    text = {}
    def array(typ, name, values):
        values = list(map(int,values))
        lo, hi = {"signed char":(-127,127),"unsigned char":(0,255),"unsigned int":(0,32767),
                  "int":(-32767,32767)}[typ]
        if not all(lo <= v <= hi for v in values):
            raise ValueError("Out of range: "+name)
        text[name]=(typ,values)
    def define(name, value):
        if not 0 < value <= 32767:
            raise ValueError("Invalid rule: "+name)
        text[name]=value
    for key, name in [("Strength","strength"), ("Cost","price")]:
        array("int",name,[0]+[u.get(key,0) for u in units])
    for key,name in [("Sight","sight"),("Adjacent","adjacency")]:
        array("unsigned char",name,[0]+[u.get(key,0) for u in units])
    if units[3]["FreeUnit"]!=ids[7] or units[8]["DeploysInto"]!=ids[0]:
        raise ValueError("Unsupported deployment tree")
    for k, expected in zip(ids[1:8],["GACNST","POWER,GACNST","POWER,GACNST",
                   "PROC,GAPILE,GACNST","GAPILE","GAWEAP","GAWEAP,PROC"]):
        expected=expected.replace("GACNST",ids[0]).replace("GAPILE",ids[2]).replace("GAWEAP",ids[4])
        if set(rules[k]["Prerequisite"].split(","))!=set(expected.split(",")):
            raise ValueError("Unsupported tech tree: "+k)
    dims = [list(map(int,art[n]["Foundation"].split("x"))) for n in ids[:5]]
    if dims != [[4,4],[3,2] if side else [2,2],[2,2] if side else [3,2],[4,3],[5,3]]:
        raise ValueError("Unsupported base foundations")
    dims+=[[1,1]]*4+[list(map(int,art[n]["Foundation"].split("x"))) for n in ids[9:13]]+[[1,1]]*6
    # Collapse the installed prerequisite groups to this faction's land roster.
    groups={"POWER":2,"PROC":4,"BARRACKS":3,"RADAR":10}
    groups.update({name:n for n,name in enumerate(ids,1)})
    needs=[0]
    for n,u in enumerate(units,1):
        mask=0
        if n not in (1,9):
            for token in u["Prerequisite"].split(","):
                mask|=1<<groups[token.strip().upper()]
        needs.append(mask)
    array("unsigned int","requiresType",needs)
    for i,name in enumerate(("width","height")):
        array("unsigned char",name,[0]+[d[i] for d in dims])
    params = {}
    for section in rules.values():
        for field,value in section.items():
            params.setdefault(field,value)
    array("unsigned char","capacity",[units[7]["Storage"]])
    if any(int(u["ROT"])!=5 for u in units[6:9]):
        raise ValueError("Unsupported vehicle turn rate")
    define("LOAD_RATE",int(params.get("HarvesterLoadRate",2)))
    define("ORE_VALUE",int(rules["Riparius"]["Value"]))
    define("QUEUE_LIMIT",int(params["MaximumQueuedObjects"]))
    if any("BuildLimit" in u for u in units[5:8]):
        raise ValueError("Production limits require the PC quantity tracker")
    if not 1 <= int(params["MaximumQueuedObjects"]) <= 32:
        raise ValueError("Unsupported factory queue size")
    def fraction(value):
        return float(value[:-1])/100 if value.endswith("%") else float(value)
    # Send numeric parameters only. No INI text is interpolated into compiled code.
    keys = ("BuildSpeed", "MinLowPowerProductionSpeed", "MaxLowPowerProductionSpeed",
            "LowPowerPenaltyModifier", "MultipleFactory", "RepairStep", "RepairPercent",
            "RepairRate", "MaxDamage", "ConditionRed", "ConditionYellow","RefundPercent")
    inputs = [int(params[k]) if k in ("RepairStep","MaxDamage") else fraction(params[k]) for k in keys]
    armor = "none flak plate light medium heavy wood steel concrete special_1 special_2".split()
    for u in units:
        inputs.extend([int(u["Cost"]),int(u["Strength"]),int(u.get("Power",0)),
                       float(u.get("BuildTimeMultiplier",1)),armor.index(u["Armor"].lower()),int(u.get("Soylent",0))])
    if not side and (units[5].get("DeployFire")!="yes" or units[5].get("Deployer")!="yes"
                     or int(units[5].get("DeployFireWeapon",1))!=1):
        raise ValueError("Unsupported GI deployment")
    define("DEPLOY_WEAPON",1)
    inputs.extend([side,int(params["Gravity"])])
    ranges, verses, delays, radii, arcs = [], [], [], [], []
    for roster in (enemy,ids):
        for kind,key in ((5,"Primary"),(6,"Primary"),(7,"Primary") if roster==SOVIET else (5,"Secondary")):
            gunner=rules[roster[kind]]
            weapon=rules[gunner[key]]
            warhead=rules[weapon["Warhead"]]
            bullet=rules[weapon["Projectile"]]
            modifiers=[fraction(v.strip()) for v in warhead["Verses"].split(",")]
            spread=float(warhead.get("CellSpread",0))
            if len(modifiers)!=11 or not 0<=spread<=2:
                raise ValueError("Unsupported armor table or blast radius")
            inputs.extend([int(weapon["Damage"]),float(warhead.get("PercentAtMax",1)),spread,*modifiers])
            if roster==ids:
                continue
            inputs.extend([armor.index(gunner["Armor"]),int(bullet.get("ROT",0))])
            arc=bullet.get("Arcing","").lower() in ("yes","true")
            if bullet.get("Floater","no")!="no" or (not arc and bullet.get("Inviso")!="yes"):
                raise ValueError("Only ballistic and invisible ground projectiles are supported")
            arcs.append(arc)
            radii.append(int(spread*256))
            delays.append(int(weapon["ROF"]))
            ranges.append(int(float(weapon["Range"])*256))
            if not 256<=ranges[-1]<=2560 or int(weapon.get("MinimumRange",0)) or not 1<=delays[-1]<=253:
                raise ValueError("Unsupported ground weapon range or reload")
            verses.extend([0]+[modifiers[armor.index(u["Armor"].lower())] for u in units])
    array("unsigned char","ballistic",arcs)
    array("unsigned char","rearm",delays)
    array("unsigned int","spread",radii)
    inputs.extend(fraction(params[k]) for k in ("DumbMyEffectivenessCoefficient",
        "DumbTargetEffectivenessCoefficient","DumbTargetSpecialThreatCoefficient",
        "DumbTargetStrengthCoefficient","DumbTargetDistanceCoefficient","EnemyHouseThreatBonus"))
    inputs.extend(ranges)
    for i,dim in enumerate(dims):
        inputs.extend([0,0] if 5<=i<=8 or i>=13 else dim)
    for u in units:
        inputs.extend([fraction(u.get("SpecialThreatValue","0")),int(u.get("Speed",0))])
    def flag(u,k,default="yes"):
        return u.get(k,default).lower() in ("yes","true","1")
    for key,name,default in (("CanPassiveAquire","passive","yes"),("CanRetaliate","retaliate","yes"),
                             ("OpportunityFire","opportunity","no"),("LegalTarget","legal","yes")):
        array("unsigned char",name,[0]+[flag(u,key,default) for u in units])
    array("unsigned char","missionRetaliate",[0]+[flag(rules[m],"Retaliate") for m in ("Guard","Move","Attack")])
    array("unsigned char","autoFire",[v>.02 for v in verses])
    array("unsigned char","returnFire",[v>.01 for v in verses])
    array("unsigned char","weaponRange",[math.ceil(r/256) for r in ranges])
    array("unsigned int","reach",ranges)
    array("unsigned char","unitRisk",[0]+[u.get("ThreatPosed",0) for u in units])
    array("unsigned int","leptons",[math.isqrt((x*x+y*y)*65536) for y in range(32) for x in range(32)])
    # Settings are displayed Easy..Brutal. Westwood AI tables put the
    # most aggressive profile (shortest delay, most miners) first.
    settings=rules["MultiplayerDialogSettings"]
    lo,hi=int(settings["MinMoney"]),int(settings["MaxMoney"])
    array("unsigned int","startingCash",[lo,(lo+hi)//2,hi])
    for key,macro in (("HarvestersPerRefinery","MINER_GOAL"),("TeamDelays","TEAM_DELAY"),
                      ("MinimumAIDefensiveTeams","RESERVES")):
        values=list(map(int,params[key].split(",")))
        if len(values)!=3 or min(values)<1:raise ValueError("Invalid AI table "+key)
        array("unsigned int" if macro=="TEAM_DELAY" else "unsigned char",macro,values[::-1])
    define("DEFENSE_RESPONSE",int(params["ComputerBaseDefenseResponse"]))
    define("DEFENSE_DELAY",int(900*float(params["BaseDefenseDelay"])))
    define("REPLACE_DELAY",int(params["AIRestrictReplaceTime"]))
    define("CREDIT_RESERVE",int(params["CreditReserve"]))
    wait=float(rules["Normal"]["RepairDelay"])
    define("REPAIR_MIN",int(wait*225))
    define("REPAIR_SPAN",int(wait*1800)-int(wait*225)+1)
    define("PATH_DELAY",math.ceil(float(params["PathDelay"])*900/6))
    array("unsigned char","turretLocked",[flag(rules[units[6]["Primary"]],"TurretLocked","no")])
    define("TURRET_WAIT", math.ceil((int(params["GuardAreaTargetingDelay"])+5)/6))
    define("BUILD_TICKS", round(float(params["BuildupTime"])*900/6))
    if flag(params,"FogOfWar") or int(params["ConditionRed"].rstrip("%"))!=25 or int(params["ConditionYellow"].rstrip("%"))!=50:
        raise ValueError("Unsupported visibility or damage rules")
    if any(not 4<=int(u.get("Sight",0))<=10 for u in units):
        raise ValueError("Unsupported sight radius")
    # Precompute the 9x5 sector window for each possible sub-sector
    # origin. Screen X and Y have opposite parity on this isometric grid.
    masks=[]
    for r in range(4,11):
        for y in range(8):
            for x in (1-(y&1),3-(y&1)):
                for row in range(-2,3):
                    for col in range(-4,5):
                        masks.append(sum(1<<bit for bit in range(4)
                            if (4*col+1+2*(bit&1)-x)**2+(8*row+2+4*(bit>>1)-y)**2<=2*r*r))
    array("unsigned char","revealMasks",masks)
    define("BLOCK_DELAY",int(params["BlockagePathDelay"]))
    # Project remaining leptons to pixel offsets in the 32 x 16 isometric
    # grid. Sixteen-lepton steps keep a direction and phase in one byte.
    for axis, pixels in (("strideX",(-32,-16,0,16,32,16,0,-16)),
                         ("strideY",(0,-8,-16,-8,0,8,16,8))):
        array("signed char",axis,[round(px*phase*16/(256 if d&1 else 362))
                                  for d,px in enumerate(pixels) for phase in range(32)])
    define("TARGET_DELAY",int(params["NormalTargetingDelay"]))
    define("CLOSE_ENOUGH2",int(float(params["CloseEnough"])**2))
    text["SMART_DEFENSE"]=int(flag(params,"PlayerReturnFire","no"))
    if (max(int(u.get("ThreatPosed",0)) for u in units)>255 or
            any(int(params[k])>249 for k in ("NormalTargetingDelay","BlockagePathDelay")) or
            float(params["BaseDefenseDelay"])*900>255 or int(params["AIRestrictReplaceTime"])>900 or
            not 0<float(params["CloseEnough"])<3 or wait*1800>255 or
            any(not 1<=int(u["Strength"])<=4096 for u in units) or
            int(units[8]["Strength"])>int(units[0]["Strength"])):
        raise ValueError("Unsupported skirmish timing, threat or strength")
    guns=[rules[rules[k]["Primary"]] for k in enemy[11:13]]
    for gun in guns:
        wh=rules[gun["Warhead"]]
        inputs.extend([int(gun["Damage"]),float(wh.get("PercentAtMax",1)),float(wh.get("CellSpread",0)),
                       *(fraction(v.strip()) for v in wh["Verses"].split(","))])
    array("unsigned char","gunRange2",[int(float(g["Range"])**2) for g in guns])
    array("unsigned char","gunReload",[g["ROF"] for g in guns])
    array("unsigned char","gunPower",[flag(rules[k],"Powered","no") for k in enemy[11:13]])
    if not flag(rules[guns[1]["Projectile"]],"AA","no"):
        raise ValueError("Expected an anti-air projectile")
    # Weapons shared by both profiles. Keep elite variants adjacent.
    weapons=[]
    for name in ("FV","MGTK","SREF","JUMPJET","SNIPE","HTK","APOC","V3","SHK","DOG",
                 "HTK","APOC","FV","FV","CometFragment","MTNK","HTNK","E1","E2"):
        u=rules[name]
        slot={10:"Secondary",11:"Secondary",12:"Weapon3",13:"Weapon6"}.get(len(weapons)//2,"Primary")
        if name=="CometFragment":
            weapons.extend([name,"SuperCometFragment"])
        else:
            normal=u.get(slot,u.get("Weapon1"))
            weapons.extend([normal,u.get("Elite"+slot,u.get("EliteWeapon1",normal) if name=="SREF" else normal)])
    inputs.append(len(weapons))
    guns=[rules[k] for k in weapons]
    for n,g in enumerate(guns):
        wh=rules[g["Warhead"]]
        damage=g["Damage"]
        if weapons[n]=="V3Launcher":
            wh=rules[params["V3EliteWarhead" if n%2 else "V3Warhead"]]
            damage=params["V3RocketEliteDamage" if n%2 else "V3RocketDamage"]
        inputs.extend([int(damage),float(wh.get("PercentAtMax",1)),float(wh.get("CellSpread",0)),
                       *(fraction(v.strip()) for v in wh["Verses"].split(","))])
    array("unsigned char","armorClass",[0]+[armor.index(u["Armor"].lower()) for u in units])
    array("unsigned char","capturable",[0]+[flag(u,"Capturable","no") for u in units])
    array("unsigned char","crusher",[0]+[flag(u,"Crusher","no") for u in units])
    array("unsigned char","crushable",[0]+[flag(u,"Crushable") for u in units])
    array("unsigned char","trainable",[0]+[flag(u,"Trainable") for u in units])
    array("unsigned char","fastReload",[0]+["ROF" in u.get("VeteranAbilities","").split(",") for u in units])
    array("unsigned char","clipSize",[int(g.get("Burst",1)) for g in guns])
    array("unsigned char","shotDelay",[g["ROF"] for g in guns])
    array("unsigned int","shotReach",[int(float(g["Range"])*256) for g in guns])
    array("unsigned int","airBonus",[0]+[int(float(u.get("AirRangeBonus",0))*256) for u in units])
    array("unsigned char","minRange2",[int(float(g.get("MinimumRange",0))**2) for g in guns])
    array("unsigned char","shotSpeed",[int(g["Speed"]) for g in guns])
    for key in ("VeteranRatio","VeteranCap","VeteranCombat","VeteranSpeed","VeteranArmor","VeteranROF"):
        define(key.upper(),round(float(params[key])*(1 if key in ("VeteranRatio","VeteranCap") else 100)))
    if rules["V3"]["SpawnsNumber"]!="1":
        raise ValueError("Unsupported V3 magazine")
    define("ROCKET_RELOAD",math.ceil(int(rules["V3"]["SpawnRegenRate"])/6))
    define("REPAIR_GUN",-int(rules["RepairBullet"]["Damage"]))
    define("REPAIR_DELAY",int(rules["RepairBullet"]["ROF"]))
    define("FRAGMENTS",int(rules[rules["Comet"]["Projectile"]]["ShrapnelCount"]))
    define("PASSENGERS",int(rules["HTK"]["Passengers"]))
    rows = iter(subprocess.check_output([out/"compile-rules"], text=True,
                input=" ".join(map(str, inputs))).splitlines())
    def row(size):
        values = list(map(int,next(rows).split()))
        if len(values)!=size:
            raise ValueError("Invalid PC rule compiler output")
        return values
    step, interval = row(2)
    if not 6<=interval<=249:
        raise ValueError("Unsupported repair interval")
    define("REPAIR_STEP",step)
    define("REPAIR_INTERVAL",interval)
    array("unsigned char","repairCost",[0]+row(19))
    for flag,key in (("Repairable","repairable"),("ClickRepairable","clickRepair")):
        array("unsigned char",key,[0]+[u.get(flag,"yes").lower() in ("yes","true","1") for u in units])
    array("unsigned int","saleCredit",[0]+row(19))
    array("unsigned int","aiRefund",[0]+row(19))
    array("unsigned char","blastDamage",[n for _ in range(27) for n in [0]+row(19)])
    array("unsigned char","airTime",row(13)+row(13)+row(13))
    limits=[[0]*6]+[row(6) for _ in units]
    # An out-of-square reject in Techno_Greatest must never exclude a legal
    # hit on the edge of a large building. Check both houses' rule inputs.
    for w,reach in enumerate(ranges):
        if max(a[2*w] for a in limits) >= (math.ceil(reach/256)+3)**2:
            raise ValueError("Target footprint exceeds the acquisition search bound")
    array("unsigned char","fireRadius2",[a[w*2] for w in range(3) for a in limits])
    for k,axis in enumerate(("aimX","aimY")):
        array("signed char",axis,[round(a[w*2+1]*math.cos((d-1-2*k)*math.pi/4)/256)
                                 for w in range(3) for a in limits for d in range(8)])
    speeds=row(19)
    if min(speeds[5:9])<1 or max(speeds)*6>256:
        raise ValueError("Unsupported movement speed")
    array("unsigned char","speedOf",[0]+speeds)
    levels, offsets, seen = [], [], {}
    penalties, scores = [], []
    for _ in ranges:
        penalties.extend(row(45))
        for _ in range(2):
            offsets.append(0)
            scores.append(0)
            for u in units+[units[5]]:
                base, *increments = row(int(u["Strength"])+2)
                scores.append(base)
                key=tuple(increments)
                if key not in seen:
                    seen[key]=len(levels)
                    levels.extend(increments)
                offsets.append(seen[key])
    array("unsigned int","healthOffset",offsets)
    array("unsigned char","healthThreat",levels)
    array("signed char","distanceThreat",penalties)
    array("int","baseThreat",scores)
    (out/"health.bin").write_bytes(bytes(row(8)))
    output = row(int(units[1]["Strength"])+1)
    array("unsigned char","watts",output)
    define("PLANT_FULL",output[-1])
    array("unsigned char","drain",[0]+row(19))
    indexes,vectors=[],{}
    for _ in range(3*101):
        rates=tuple([0]+row(19))
        indexes.append(vectors.setdefault(rates,len(vectors)))
    array("unsigned char","gunDamage",[0]+row(19)+[0]+row(19))
    array("unsigned int","payload",[d for _ in weapons for d in row(11)])
    array("unsigned int","rocketFalloff",row(11)+row(11)+row(11)+row(11))
    if next(rows,None) is not None or max(indexes)>254:
        raise ValueError("Unsupported power state table")
    array("unsigned char","rateIndex",indexes)
    array("unsigned char","buildRates",[v for vector in vectors for v in vector])
    array("int","orePixelX",[(31+x-y)*16 for x,y in ORE])
    array("int","orePixelY",[(x+y)*8 for x,y in ORE])
    array("unsigned char","oreSector",[((x+y)>>3)*16+((31+x-y)>>2) for x,y in ORE])
    array("unsigned char","oreBit",[1<<((((x+y)&4)>>1)+(((31+x-y)&2)>>1)) for x,y in ORE])
    array("unsigned char","mapLeft",[a for a,b in PLAYABLE_ROWS])
    array("unsigned char","mapRight",[b for a,b in PLAYABLE_ROWS])
    for prefix,points in (("tree",TREES),("ore",ORE)):
        if any(not (0 <= y < 32 and PLAYABLE_ROWS[y][0] <= x <= PLAYABLE_ROWS[y][1]) for x,y in points):
            raise ValueError("Off-map "+prefix+" cell")
        define(prefix.upper()+"_COUNT",len(points))
        for i,axis in enumerate("XY"):
            array("unsigned char",prefix+axis,[xy[i] for xy in points])
    return text


def team_script(ai, side):
    name=("Allied","Soviet")[side]+" Small Armor Team"
    teams=[ai[key] for key in ai["TeamTypes"].values() if ai.get(key,{}).get("Name")==name]
    if len(teams)!=1 or teams[0].get("Reinforce")!="no" or teams[0].get("GuardSlower")!="no":
        raise ValueError("Unsupported armor team "+name)
    team=teams[0]
    force=ai[team["TaskForce"]]
    count,unit=force["0"].split(",")
    if sum(k.isdigit() for k in force)!=1 or unit!=(SOVIET if side else TYPES)[6] or not 1<=int(count)<=10:
        raise ValueError("Unsupported armor task force")
    script=ai[team["Script"]]
    ops=[]
    for n in range(sum(k.isdigit() for k in script)):
        if str(n) not in script:
            raise ValueError("Missing team script step")
        op,arg=map(int,script[str(n)].split(","))
        if (op,arg) not in {(54,0),(49,0),(0,3),(0,5),(0,1),(0,2)}:
            raise ValueError(f"Unsupported AI command {op},{arg}")
        ops.append(op or arg)
    if not 1<=len(ops)<=16 or ops[-1]!=1:
        raise ValueError("Unsupported attack script")
    return int(count),ops


def compile_rules():
    human,cpu = compile_house(PLAYER),compile_house(1-PLAYER)
    # Each PC run compiles incoming damage, reach and scores against the
    # current house. Runtime weapon indices 0..2 belong to the player.
    incoming=set("gunPower gunReload gunRange2 gunDamage ballistic rearm spread weaponRange reach autoFire returnFire blastDamage airTime fireRadius2 aimX aimY healthOffset healthThreat distanceThreat baseThreat".split())
    paired=set("airBonus capturable armorClass crusher crushable trainable fastReload drain requiresType turretLocked price sight strength width height adjacency capacity speedOf unitRisk repairCost passive opportunity retaliate legal watts demand rateIndex buildRates".split())
    ai=ini("aimd.ini")
    count,ops=team_script(ai,1-PLAYER)
    team_name=("Soviet" if not PLAYER else "Allied")+" Small Armor Team"
    limit=int(next(ai[k]["Max"] for k in ai["TeamTypes"].values() if ai.get(k,{}).get("Name")==team_name))
    if limit!=2:raise ValueError("Expected two concurrent armor teams")
    lines=[f"#define SOVIET_PLAYER {PLAYER}",f"#define TEAM_SIZE {count}",f"#define TEAMS {limit}",
           "static const unsigned char script[]={"+",".join(map(str,ops))+"};"]
    for name,value in human.items():
        if isinstance(value,int):
            if value!=cpu[name] and name!="PLANT_FULL":
                raise ValueError("Unpaired house constant "+name)
            lines.append(f"#define {name} {value}")
            continue
        typ,values=value
        other=cpu[name][1]
        if name in incoming:
            if name=="healthOffset":
                values=[x+len(cpu["healthThreat"][1]) for x in values]
            values=other+values
        elif name in paired:
            if name=="rateIndex":
                other=[x+len(human["buildRates"][1])//20 for x in other]
            values=values+other
        elif name=="aiRefund":
            values=other
        elif values!=other and name not in ("saleCredit",):
            raise ValueError("Unpaired house rule "+name)
        if typ=="unsigned char" and max(values)>255:
            raise ValueError("Table too large "+name)
        body=",\n".join(",".join(map(str,values[i:i+32])) for i in range(0,len(values),32))
        if name=="healthThreat":
            (out/"scores.bin").write_bytes(bytes(values))
            lines.extend(["#ifdef __CC65__","unsigned char __fastcall__ scoreAt(unsigned int index);","#else",
                          f"static const {typ} {name}[] = {{{body}}};","#define scoreAt(n) healthThreat[n]","#endif"])
        else:
            lines.append(f"static const {typ} {name}[] = {{{body}}};")
    lines.append(f'#define CPU_PLANT {cpu["PLANT_FULL"]}')
    (out/"profile.h").write_text("\n".join(lines)+"\n")


if __name__=="__main__":
    compile_rules()
