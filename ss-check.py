#!/usr/bin/env python3
"""Silksong room logic (Archipelago randomizer, see ss-build-logic.py) evaluated against a save.

  ss-save.sh | ss-check.py              -> upgrades obtainable now, and what each missing ability unlocks
  ss-save.sh | ss-check.py Whiteward    -> verdict, requirement and path for matching locations/bosses/rooms
  ss-save.sh | ss-check.py --selftest   -> everything the save holds must come out reachable

REACHABLE = with what the save holds. TRICKY = also needs precise movement or an easy skip.
AFTER x = x is itself obtainable now, get it first. ACCEPT FIRST = a wish on offer has to be accepted. BLOCKED = needs something not obtainable yet.
Fights are assumed winnable and are listed on the path. Rosary prices are assumed affordable.
"""
import collections, functools, gzip, json, os, re, sys
from collections import deque

G = json.load(gzip.open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "logic", "ss_graph.json.gz")))
# Count towards 100%, and the logic has them only as events or not at all: [name, node, requirement]
G["checks"] += [
 *[[n, "weavenest-atla/weavenest-atla-eva#eva-pod", {"raw": f"Talk to Eva with {k} open crest slots, not counting the Hunter's once it is upgraded", "dnf": [[f"received:{k} crest slots"]]}]
   for n, k in (("Yellow Vesticrest", 12), ("Blue Vesticrest", 20), ("Evolved Hunter Crest", 27), ("Sylphsong", 32))],  # Eva's thresholds, from the randomizer's eva.py
 ["Hunter's Heart", "far-fields/memory-karmelita#arena", {"raw": "Beat Skarrsinger Karmelita", "dnf": [["event:mapper/26dd56dc-f3c6-4c9e-a181-6ee04d115736", "state:act-3"]]}],
 ["Pollen Heart", "grand-gate/nyleth-fight#room", {"raw": "Beat Nyleth", "dnf": [["event:mapper/aaa5b6fd-8789-470e-8c34-46fa8674a4ce", "state:act-3"]]}]]
# What each wish asks for, who gives it and what the game wants first (game files, 1.1.33502). A part is a check of the logic, or a place of its own.
W = json.load(open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "logic", "wishes.json")))
WISHES = W["wishes"]
NODES = {}                                                   # a place known only by its room counts as reached at any spot of the room
for n in sorted({n for a, b, _ in G["edges"] for n in (a, b)} | {c[1] for c in G["checks"]}): NODES.setdefault(n.split("#")[0], []).append(n)
SEA = "#sea"                                                 # ends the places of Sea of Sorrow: known by scene and position only, the logic has no rooms there
sea = lambda n: all(c[0].endswith(SEA) for c in CHECKS[n])
NOROUTE = "NO ROUTE: the logic has no Sea of Sorrow rooms"
for w in WISHES:
    for k in ("giver", "hand"): w[k] = W["givers"].get(w[k], w[k]) if isinstance(w.get(k), str) else w.get(k)
    w.setdefault("first", [])                                # what to do before it is on offer, placed like a part
    for p in w["parts"] + w["first"]:
        if "at" in p: G["checks"] += [[p["n"], n, {"raw": "", "dnf": [p.get("dnf", [])]}] for n in ([p["at"][3]] if "#" in p["at"][3] else NODES[p["at"][3]])]
        p["n"] = p.get("n") or p["check"]
    for k, at in (("Accept", w["giver"]), ("Hand in", w["hand"] or w["giver"])):
        if at: G["checks"].append([f"{k}: {w['name']}", at[4], {"raw": "", "dnf": [[]]}])
for c in G["checks"]:
    if c[1].endswith(SEA): G["rooms"].setdefault(r := c[1].split("#")[0], r.split("/")[1].replace("-", " ").title())
for c in G["checks"]:
    if c[0] == "Everbloom": c[2]["raw"] = "Act 3, Silk Soar and three of the four Old Hearts"
    if c[0] == "Bone Bottom - Spool Fragment": c[2] = {"raw": "Act 3", "dnf": [["state:act-3"]]}  # Noah, 2026-12-22; no such gate found in the scene files
# The upstream logic has no way right to left here without a boulder only breakable from the left, yet two playthroughs
# (2025-09 and 2026-12) took the shard with just the cloak and dash.
for a, b, r in G["edges"]:
    if (a, b) == tuple("far-fields/far-fields-pinstress-mask-shard#" + s for s in ("right-side", "left-side")):
        r["dnf"].append(["received:Drifter's Cloak", "received:Swift Step", "mapper:proficient-movement"])
# The logic breaks the rock in front of the Far Fields' Bone Scroll only from behind it. Both playthroughs had the scroll with just the cloak and dash, so
# it breaks from the floor.
next(e for e in G["events"] if e[0] == "event:mapper/b6a76f4f-c606-4404-99d9-87f54316d3da")[3] = "far-fields/far-fields-skull-room-west#main-floor"
S = json.load(sys.stdin)
P = S["playerData"]
g = lambda k: bool(P.get(k))
saved = lambda k: {e["Name"]: e["Data"] for e in (P.get(k) or {}).get("savedData", [])}
TOOLS = {n for n, d in saved("Tools").items() if d["IsUnlocked"]}
CRESTS = {n for n, d in saved("ToolEquips").items() if d["IsUnlocked"]}
RELICS = {n for n, d in saved("Relics").items() if d["IsCollected"]}
QUESTS = {n for n, d in saved("QuestCompletionData").items() if d["IsCompleted"]}
BAG = {n: d["Amount"] for n, d in saved("Collectables").items()}
BOOLS = {(b["SceneName"].lower(), b["ID"]): b["Value"] for b in S["sceneData"]["persistentBools"]["serializedList"]}
done = lambda scene, i: bool(BOOLS.get((scene.lower(), i)))
INTS = {(b["SceneName"].lower(), b["ID"]): b["Value"] for b in (S["sceneData"].get("persistentInts") or {}).get("serializedList", [])}
# The coral wall under Pre Last Judge Room's top exit only breaks for someone who came in from the top (its "Direction
# Control" in coral_32.bundle). The logic lets you go up through it from either side, so shut that way until it is broken.
if not done("Coral_32", "Coral Crust Wall Tall"):
    top = "blasted-steps/pre-last-judge-room#top-entrance"
    G["edges"] = [e for e in G["edges"] if not (e[1] == top and e[0].startswith(top.split("#")[0]))]
# The Flea Caravan takes Hornet along only when it moves on, one stop at a time and never back (Fleatopia is its last). The logic
# has it as a fast travel between all its stops, and as an arrival at each: keep only the moves still to come.
TROUPE = P.get("CaravanTroupeLocation", 0)                    # 0 The Marrow, 1 Greymoor, 2 Blasted Steps, 3 Fleatopia
STOPS = ["the-marrow/the-marrow-flea-caravan#flea-floor", "greymoor/greymoor-entry-to-bellhart#bottom-left-section", "blasted-steps/last-judge-arena#room", "putrified-ducts/fleatopia#fleatopia"]
MOVES = [("event:mapper/4bd95899-f90e-47f9-bc51-40ba084b1c1c", "event:mapper/reviewed:lost-fleas-completed"),   # what the logic calls each move
         ("event:mapper/123d9710-aa70-4bea-8091-c648ad232aad", "event:mapper/reviewed:caravan-left-greymoor"),
         ("event:mapper/7b955c23-423d-441a-a521-07dae8454a02", "event:mapper/reviewed:caravan-reached-fleatopia")]
CARTS = "fast-travel/flea-caravan#"                           # its #room leads on to Varga's cart and Kratt's spa, wherever the caravan is
G["arrivals"] = [a for a in G["arrivals"] if a["node_id"] not in STOPS]
G["edges"] = [e for e in G["edges"] if not (e[0] == CARTS + "room" and e[1] in STOPS) and not (e[1] == CARTS + "room" and e[0] in STOPS[:TROUPE])]
for i in range(TROUPE, len(MOVES)):
    G["edges"] += [[STOPS[i], f"{CARTS}move-{i + 1}", {"raw": "", "dnf": [[MOVES[i][0]]]}], [f"{CARTS}move-{i + 1}", STOPS[i + 1], {"raw": "", "dnf": [[]]}]]
ACT = 3 if g("act3_wokeUp") or g("blackThreadWorld") else 2 if g("act2Started") else 1
# Act 3 brings down Lace's tower and the old Cradle, and its rubble shuts the way there from the Terminus (tube_hub.bundle, "Black Thread World").
# The logic still walks through them.
FALLEN = {"the-cradle/" + r for r in ("lace-2-fight", "act2-gms-arena", "act2-cradle-connector-hallway", "act2-cradle-left-shaft", "weaver-jail-lore-room")} if ACT >= 3 else set()
fallen = lambda node: node.split("#")[0] in FALLEN
G["edges"] = [e for e in G["edges"] if not fallen(e[0]) and not fallen(e[1])]
# Ballow hands over the Diving Bell Key for the asking: no location gives it, so the logic's item is the event of getting it.
# Nothing in the logic sets off its events of owning a thing: the Everbloom is the item, the others are the event of getting them.
NAMED = {"received:Diving Bell Key": next(e[0] for e in G["events"] if e[1] == "diving bell key"), "event:mapper/owned/everbloom": "received:Everbloom",
         **{f"event:mapper/owned/{k}": next(e[0] for e in G["events"] if e[1] == n) for k, n in (("bellhome-key", "Bellhome Key"), ("crown-fragment", "crown fragment"), ("broodmothers-eye", "Broodmother's Eye"))}}
for r in [e[2] for e in G["edges"]] + [e[4] for e in G["events"]] + [c[2] for c in G["checks"]]: r["dnf"] = [[NAMED.get(a, a) for a in cl] for cl in r["dnf"] or []]
# Things the logic counts but has no item for: an event of its own, set off once that many of them can be reached (World._reach).
TALLIES = {}                                                 # event -> (how many, the events it counts)
for k, rx in (("verdania-shards", r"(?i)Verdania Essence \d+$"), ("destroy-void-masses", r"Void Mass:")):
    those = {e[0] for e in G["events"] if re.match(rx, e[1])}
    for r in [e[2] for e in G["edges"]] + [e[4] for e in G["events"]] + [c[2] for c in G["checks"]]:
        for cl in r["dnf"] or []:
            for i, a in enumerate(cl):
                if a.startswith(f"count:{k}:"): cl[i] = "event:tally/" + a[6:]; TALLIES[cl[i]] = int(a.split(":")[2]), those
# Two furnishings get the Personal Spa on offer; the save says when it is.
next(c for c in G["checks"] if c[0] == "Personal Spa")[2]["dnf"][0][0:1] = [] if g("BelltownFurnishingSpaAvailable") or g("BelltownFurnishingSpa") else ["received:Desk", "received:Gleamlights"]
# The bell breaks on its way down and the shaft back up closes behind Hornet: after that only the Everbloom gets it going again
# (dock_12.bundle, "Diving Bell/States"; abyss_09.bundle, "Ascent_Complete").
if g("completedAbyssAscent"):
    for a, b, r in G["edges"]:
        if b == "the-abyss/abyss-diving-bell-fixed#room" and a.startswith("deep-docks/"): r.update(raw="Have Everbloom", dnf=[["received:Everbloom"]])

# Names the logic uses -> what the save says. Field and asset names come from the mod's ItemSet.cs.
HAVE = {
 "Silk Soar": g("hasSuperJump"), "Cling Grip": g("hasWalljump"), "Faydown Cloak": g("hasDoubleJump"),
 "Clawline": g("hasHarpoonDash"), "Swift Step": g("hasDash"), "Drifter's Cloak": g("hasBrolly"),
 "Needolin": g("hasNeedolin"), "Needle Strike": g("hasChargeSlash"), "Silkspear": g("hasNeedleThrow"),
 "Thread Storm": g("hasThreadSphere"), "Sharpdart": g("hasSilkCharge"), "Rune Rage": g("hasSilkBomb"),
 "Cross Stitch": g("hasParry"), "Pale Nails": g("hasSilkBossNeedle"), "Elegy of the Deep": g("hasNeedolinMemoryPowerup"), "Beastling Call": g("UnlockedFastTravelTeleport"),
 "White Key": g("collectedWardKey"), "Surgeon's Key": g("collectedWardBossKey"), "Architect's Key": g("PurchasedArchitectKey"),
 "Key of Indolent": g("HasSlabKeyA"), "Key of Heretic": g("HasSlabKeyB"), "Key of Apostate": g("HasSlabKeyC"),
 "Vaultkeeper's Melody": g("HasMelodyLibrarian"), "Architect's Melody": g("HasMelodyArchitect"), "Conductor's Melody": g("HasMelodyConductor"),
 "Hunter's Heart": g("CollectedHeartHunter"), "Encrusted Heart": g("CollectedHeartCoral"),
 "Pollen Heart": g("CollectedHeartFlower"), "Conjoined Heart": g("CollectedHeartClover"),
 "Bell: The Marrow": g("bellShrineBoneForest"), "Bell: Deep Docks": g("bellShrineWilds"), "Bell: Greymoor": g("bellShrineGreymoor"),
 "Bell: Shellwood": g("bellShrineShellwood"), "Bell: Bellhart": g("bellShrineBellhart"),
 "Crest: Hunter": "Hunter" in CRESTS, "Crest: Reaper": "Reaper" in CRESTS, "Crest: Wanderer": "Wanderer" in CRESTS,
 "Crest: Beast": "Warrior" in CRESTS, "Crest: Witch": "Witch" in CRESTS, "Crest: Architect": "Toolmaster" in CRESTS, "Crest: Shaman": "Spell" in CRESTS,
 "Bellway: Deep Docks": g("UnlockedDocksStation"), "Bellway: Far Fields": g("UnlockedBoneforestEastStation"),
 "Bellway: Greymoor": g("UnlockedGreymoorStation"), "Bellway: Bellhart": g("UnlockedBelltownStation"),
 "Bellway: Shellwood": g("UnlockedShellwoodStation"), "Bellway: Blasted Steps": g("UnlockedCoralTowerStation"),
 "Bellway: The Slab": g("UnlockedPeakStation"), "Bellway: Grand Bellway": g("UnlockedCityStation"),
 "Bellway: Bilewater": g("UnlockedShadowStation"), "Bellway: Putrified Ducts": g("UnlockedAqueductStation"),
 "Ventrica: Choral Chambers": g("UnlockedSongTube"), "Ventrica: Underworks": g("UnlockedUnderTube"),
 "Ventrica: Grand Bellway": g("UnlockedCityBellwayTube"), "Ventrica: High Halls": g("UnlockedHangTube"),
 "Ventrica: Songclave": g("UnlockedEnclaveTube"), "Ventrica: Memorium": g("UnlockedArboriumTube"),
 "Ruined Tool": BAG.get("Broken SilkShot", 0) > 0, "Horn Fragment": "Beastfly Remains" in BAG, "Crown Fragment": "Skull King Fragment" in BAG,
 "Craftmetal": BAG.get("Tool Metal", 0) > 0,
}
TOOL = {"Compass": "Compass", "Straight Pin": "Straight Pin", "Throwing Ring": "Shakra Ring", "Threefold Pin": "Tri Pin", "Longpin": "Harpoon",
        "Sting Shard": "Sting Shard", "Curveclaw": "Curve Claws", "Cogwork Wheel": "Cogwork Saw", "Flea Brew": "Flea Brew", "Flintslate": "Flintstone",
        "Tacks": "Tack", "Magma Bell": "Lava Charm", "Warding Bell": "Bell Bind", "Pollip Pouch": "Poison Pouch", "Fractured Mask": "Fractured Mask",
        "Magnetite Brooch": "Rosary Magnet", "Weavelight": "White Ring", "Multibinder": "Multibind", "Injector Band": "Quickbind",
        "Claw Mirror": "Dazzle Bind", "Progressive Claw Mirror": "Dazzle Bind", "Silkspeed Anklets": "Sprintmaster", "Weighted Belt": "Weighted Anklet",
        "Ascendant's Grip": "Wallcling", "Longclaw": "Longneedle", "Shard Pendant": "Bone Necklace", "Dead Bug's Purse": "Dead Mans Purse",
        "Thief's Mark": "Thief Charm", "Spider Strings": "Musician Charm", "Wreath of Purity": "Maggot Charm", "Scuttlebrace": "Scuttlebrace",
        "Spool Extender": "Spool Extender", "Pimpillo": "Pimpilo", "Conchcutter": "Conch Drill", "Voltvessels": "Lightning Rod", "Cogfly": "Cogwork Flier",
        "Needle Phial": "Extractor", "Plasmium Phial": "Lifeblood Syringe", "Volt Filament": "Zap Imbuement", "Snare Setter": "Silk Snare",
        "Wispfire Lantern": "Wisp Lantern", "Memory Crystal": "Revenge Crystal", "Sawtooth Circlet": "Brolly Spike", "Delver's Drill": "Screw Attack",
        "Barbed Bracelet": "Barbed Wire", "Pin Badge": "Pinstress Tool", "Snitch Pick": "Thief Claw", "Egg of Flealia": "Flea Charm",
        "Quick Sling": "Quick Sling", "Magnetite Dice": "Magnetite Dice", "Rosary Cannon": "Rosary Cannon", "Reserve Bind": "Reserve Bind", "Druid's Eye": "Mosscreep Tool 1",
        "Silkshot (Original)": "WebShot Weaver", "Silkshot (Forge Daughter)": "WebShot Forge", "Silkshot (Twelfth Architect)": "WebShot Architect",
        "Bone Bottom Shop - Magnetite Brooch (Grindle in Act 3)": "Rosary Magnet", "Songclave Shop - Ascendant's Grip": "Wallcling",
        "Songclave Shop - Spool Extender": "Spool Extender", "Songclave Shop - Spider Strings": "Musician Charm"}
HAVE.update({n: a in TOOLS for n, a in TOOL.items()})
HAVE.update({n: any(t.startswith("WebShot") for t in TOOLS) for n in TOOL if n.startswith("Silkshot")})       # one ruined tool, three ways to repair it
HAVE["Druid's Eye"] |= "Mosscreep Tool 2" in TOOLS                                                             # replaced by its upgrade
HAVE.update({f"Pinmaster Plinney: {n} Needle": P.get("nailUpgrades", 0) > i for i, n in enumerate(("Sharpened", "Shining", "Hivesteel", "Pale Steel"))})
# Crest slots as Eva counts them (CountCrestUnlockPoints in the game's code): slots open from the start, and those opened since.
LOCKED = {"Reaper": (7, (2, 3, 5)), "Wanderer": (7, (2, 3, 4)), "Warrior": (5, (3, 4)), "Witch": (6, (2, 3, 4)), "Toolmaster": (7, (3, 4, 5, 6)), "Spell": (5, (3, 4)),
          "Hunter": (7, (4, 5, 6)), "Seafarer": (7, (2, 3, 4))}
SLOTS = sum(n - sum(not (i < len(s) and s[i]["IsUnlocked"]) for i in shut) for c, (n, shut) in LOCKED.items()
            if c in CRESTS and c + "_v2" not in CRESTS for s in [saved("ToolEquips")[c].get("Slots") or []])
HAVE.update({"Sylphsong": g("HasBoundCrestUpgrader"), "Everbloom": BAG.get("White Flower", 0) > 0, "Yellow Vesticrest": g("UnlockedExtraYellowSlot"), "Blue Vesticrest": g("UnlockedExtraBlueSlot"),
             "Evolved Hunter Crest": "Hunter_v3" in CRESTS, **{f"{k} crest slots": SLOTS >= k for k in (12, 20, 27, 32)}})
RELIC = {"Weaver Effigy (Keelal, Shellwood)": "Weaver Totem Witch", "Weaver Effigy (Camora, Moss Grotto)": "Weaver Totem Bonetown_upper_room",
         "Weaver Effigy (Atla, The Slab)": "Weaver Totem Slab_Bottom", "Psalm Cylinder (East Whispering Vaults)": "Psalm Cylinder Library Roof",
         "Psalm Cylinder (Underworks)": "Psalm Cylinder Ward", "Psalm Cylinder (Vaultkeeper Cardinius)": "Psalm Cylinder Librarian",
         "Psalm Cylinder (High Halls)": "Psalm Cylinder Hang", "Psalm Cylinder (Grindle)": "Psalm Cylinder Grindle", "Sacred Cylinder": "Librarian Melody Cylinder",
         "Choral Commandment (Jubilana)": "Seal Chit City Merchant", "Choral Commandment (Western Whiteward)": "Seal Chit Ward Corpse",
         "Choral Commandment (Moss Grotto)": "Seal Chit Aspid_01", "Choral Commandment (Eastern Whiteward)": "Seal Chit Silk Siphon",
         "Rune Harp (High Halls)": "Weaver Record Conductor", "Rune Harp (Weavenest Cindril)": "Weaver Record Sprint_Challenge", "Rune Harp (Weavenest Atla)": "Weaver Record Weave_08",
         "Bone Scroll (Wisp Thicket)": "Bone Record Wisp Top", "Bone Scroll (Underworks)": "Bone Record Understore_Map_Room",
         "Bone Scroll (Greymoor) at bugs lonely resting place": "Bone Record Greymoor_flooded_corridor", "Bone Scroll (Far Fields)": "Bone Record Bone_East_14", "Bone Scroll (Greymoor)": "Bone Record Greymoor_flooded_corridor", "Arcane Egg": "Ancient Egg Abyss Middle"}
HAVE.update({"Relic: " + n: a in RELICS for n, a in RELIC.items()})
# Checks that give one of these under a name of their own. Two stand for the one in the High Halls: the logic doesn't know which room has it.
GIVES = {"Underworks Sealed Away Psalm Cylinder": "Relic: Psalm Cylinder (Underworks)", "High Halls - flooded relic psalm cylinder": "Relic: Psalm Cylinder (High Halls)",
         "High Halls  - baby's Relic Psalm Cylinder": "Relic: Psalm Cylinder (High Halls)", "Far Fields - Skull Room - Relic Bone Scroll": "Relic: Bone Scroll (Far Fields)",
         "Songclave Shop - Choral Commandment": "Relic: Choral Commandment (Jubilana)", "Claw Mirror": "Progressive Claw Mirror",
         "Relic: Bone Scroll (Greymoor) at bugs lonely resting place": "Relic: Bone Scroll (Greymoor)"}
HAVE.update({n: HAVE[i] for n, i in GIVES.items()})
# Simple Keys: the save counts the ones held, not the doors they went into, so any key held opens any of the four doors.
DOORS = [f"Simple Key ({d})" for d in ("Wormways", "Deep Docks", "Green Prince", "Rosary Bank")]
for d in DOORS:
    HAVE[d] = BAG.get("Simple Key", 0) > 0
HAVE["Simple Key (Rosary Bank)"] |= done("Hang_06", "bank_door")
HAVE["Simple Key (Deep Docks)"] |= done("Room_Forge", "dock_sealed_gate")
HAVE["Simple Key (Wormways)"] |= done("Crawl_02", "aspid_sealed_gate_stone")
HAVE["Simple Key (Green Prince)"] |= g("UnlockedDustCage")  # the cell door's own bool stays false after he is out

FLEAS = sum(1 for k, v in P.items() if k.startswith("SavedFlea_") and v) + sum(map(g, ("CaravanLechSaved", "tamedGiantFlea", "MetTroupeHunterWild")))  # Kratt, the Huge Flea and Vog have flags of their own
ACCEPTED = {n for n, d in saved("QuestCompletionData").items() if d["IsAccepted"]}
KILLS = {e["Name"]: e["Record"]["Kills"] for e in (P.get("EnemyJournalKillData") or {}).get("list", [])}


def cond(s):
    """A condition of wishes.json on the save: 'a|b' is either, '!a' is not."""
    if "|" in s: return any(map(cond, s.split("|")))
    if s[0] == "!": return not cond(s[1:])
    k, _, v = s.partition(":")
    if k in ("act2", "act3"): return ACT >= int(k[3])
    if k == "num": n, _, least = v.partition(">"); return (P.get(n) or 0) > int(least)
    if k == "open": return done(*v.split("/", 1))
    return {"flag": g, "bag": lambda v: BAG.get(v, 0) > 0, "item": HAVE.get, "done": QUESTS.__contains__, "on": ACCEPTED.__contains__}[k](v)


def tally(w):
    """(how many the save has, how many the wish asks), at most what it asks."""
    have = w.get("have", ""); need = w.get("need") or len(w["parts"])
    if isinstance(have, list): return (need if w["ids"][-1] in QUESTS else sum(min(BAG.get(b[4:], 0), n) for b, n in have)), need
    k, _, v = have.partition(":")
    have = {"bag": lambda: BAG.get(v, 0), "kills": lambda: KILLS.get(v, 0), "fleas": lambda: FLEAS,
            "progress": lambda: saved("QuestCompletionData").get(v, {}).get("CompletedCount", 0), "": lambda: sum(bool(taken(p["n"])) for p in w["parts"])}[k]()
    return min(need if w["ids"][-1] in QUESTS else have, need), need


for w in WISHES:
    for p in w["first"]: HAVE[p["n"]] = cond(p["had"])
    if "enough" in w and cond(w["enough"]):                  # enough of the steps are done: the others lead nowhere now
        spare = {p["n"] for p in w["first"] if not HAVE[p["n"]]}; w["first"] = [p for p in w["first"] if p["n"] not in spare]
        G["checks"] = [c for c in G["checks"] if c[0] not in spare]
    for p in w["parts"]:                                     # handed in with the wish, so a finished wish means they were had
        if "check" not in p or p.get("had"): HAVE[p["n"]] = HAVE.get(p["n"], False) or w["ids"][-1] in QUESTS or bool(p.get("had") and cond(p["had"]))
        elif p["n"] in HAVE: HAVE[p["n"]] |= w["ids"][-1] in QUESTS and w.get("need") is None
COUNT = {"fleas": FLEAS, "craftmetal": BAG.get("Tool Metal", 0), "progressive-silkheart": P.get("silkRegenMax", 0),
         "cogheart-pieces": 3 if g("wokeSongChevalier") else BAG.get("Cog Heart Pieces", 0),  # they stay in the Second Sentinel
         "bellshrines-activated": sum(HAVE[b] for b in HAVE if b.startswith("Bell: ")), "progressive-needle-upgrade": P.get("nailUpgrades", 0),
         "threefold-melody-parts": sum(HAVE[m + " Melody"] for m in ("Vaultkeeper's", "Architect's", "Conductor's")),
         "spool-fragment": 2 * (P.get("silkMax", 9) - 9) + P.get("silkSpoolParts", 0),
         "pale-oil": max(P.get("nailUpgrades", 0) - 1, 0) + BAG.get("Pale_Oil", 0), "mossberry": 7 if "Mossberry Collection 1" in QUESTS else BAG.get("Mossberry", 0),
         "pollip-heart": 6 if "Shell Flowers" in QUESTS else BAG.get("Shell Flower", 0), "pilgrim-shawls": 12 if "Pilgrim Rags" in QUESTS else BAG.get("Pilgrim Rag", 0)}
ITEM = {"faydown-cloak": "Faydown Cloak", "drifters-cloak": "Drifter's Cloak", "needolin": "Needolin", "silk-soar": "Silk Soar", "silk-spear": "Silkspear",
        "needle-phial": "Needle Phial", "cling-grip": "Cling Grip", "thread-storm": "Thread Storm", "rune-rage": "Rune Rage"}
KIND = {"cling-grip-direction": "Cling Grip", "clawline": "Clawline", "dash-direction": "Swift Step", "sprint-direction": "Swift Step", "sharpdart": "Sharpdart",
        "silk-soar": "Silk Soar", "silk-soar-cancel": "Silk Soar", "scuttlebrace": "Scuttlebrace", "shaman-scuttler": "Crest: Shaman", "flea-brew-jump": "Flea Brew",
        "elegy-of-the-deep": "Elegy of the Deep", "silkspeed-anklets": "Silkspeed Anklets", "needle-strike-stall": "Needle Strike", "voltvessel-water-pogo": "Voltvessels"}
MACRO = {"progressive-swift-step-first": "Swift Step", "progressive-swift-step-full": "Swift Step", "usable-magma-bell": "Magma Bell", "usable-curveclaw": "Curveclaw"}
FREE = {"ledge-grab-direction", "attack", "enemy-presence", "rosary-price", "bellway-network", "marrow-bellway", "trails-end-maps"}
TIER = {"none": 0, "intended": 0, "easy": 1, "medium": 2, "hard": 3, "cbt": 4}
CRESTKIND = re.compile(r"(?:(hunter|reaper|wanderer|beast|witch|architect|shaman)-crest-|fast-needle-strike$|reserve-bind-stall$)")
OWNED = {NAMED["event:mapper/owned/crown-fragment"]: HAVE["Crown Fragment"], NAMED["event:mapper/owned/bellhome-key"]: g("BelltownHouseUnlocked"),
         NAMED["event:mapper/owned/broodmothers-eye"]: "Broodmother Remains" in BAG,
         # "Have crest cursed", which opens Yarnaby's door. The logic asks for the Twisted Bud here, but the rite uses it up.
         "event:mapper/0579d689-67d7-443a-a85b-916aa61ccabe": "Wood Witch Curse" in QUESTS,
         next(e[0] for e in G["events"] if e[1] == "final audience wish promised"): "Song Knight" in ACCEPTED | QUESTS,  # what got it offered is spent or over by then
         "event:mapper/visit-shellwood": g("visitedShellwood"), "event:mapper/visit-greymoor": g("visitedGreymoor"),
         "event:mapper/visit-blasted-steps": any(s.startswith("Coral_19") for s in P["scenesVisited"]), "event:mapper/visit-sinners-road": g("visitedDustpens"),
         # ways only opened from inside Shellwood's basement: once open, they are ways in
         **{e[0]: done("Mosstown_03", {"Breakable Roof Diddy Basement": "Shellwood Twig Wall", "Blast Rock Exit Blockade": "explode_wall"}[e[1]])
            for e in G["events"] if e[1] in ("Breakable Roof Diddy Basement", "Blast Rock Exit Blockade") and "diddy-basement" in e[3]},
         **{e: True for move in MOVES[:TROUPE] for e in move}}
# Who hands over a missing item: the logic's check of the same name, apart from these.
CHECKS = {}
for n, node, r in G["checks"]: CHECKS.setdefault(n, []).append((node, r["dnf"], r["raw"]))
UNKNOWN = set()


def atom(a, tier):
    """(tier needed or None if impossible, item or None). An item means: true only while the save has that item."""
    p = a.split(":")
    if p[0] == "received": return 0, a[9:]
    if p[0] == "item": return 0, ITEM[p[1]]
    if p[0] == "combat": return 0, None
    if p[0] == "count":
        if COUNT.get(p[1], 0) >= int(p[2]): return 0, None
        if p[1] == "pale-oil" and COUNT["pale-oil"] == int(p[2]) - 1: return 0, "Pale Oil"  # one short
        return (0, "Craftmetal") if p[1] == "craftmetal" else (None, None)  # spent, but more can be picked up or bought
    if p[0] == "capability": return 0, None  # swim, bind, break silk: all native once the save has a needle and Silkspear
    if p[0] == "state":
        if p[1] == "act-3": return 0, None if ACT >= 3 else "Act 3"  # an item nothing gives, so a verdict can say it is what's missing
        return (0 if p[1] in ("act-1", "bellshrinesanity-off", "steel-soul-off") else None), None
    if p[0] == "macro":
        if p[1] in MACRO: return 0, MACRO[p[1]]
        return (None if p[1] == "steel-soul-resting-sites" else 0), None
    if p[0] == "mapper":
        k = p[1]
        if k == "act-2": return (0 if ACT >= 2 else None), None
        if k in FREE: return 0, None
        if k == "proficient-movement": return 1, None
        if k == "elite-ball-knowledge": return None, None
        need = next((TIER[x] for x in p[2:] if x in TIER), 0)
        m = CRESTKIND.match(k)
        if m: return need, "Crest: " + m[1].title() if m[1] else None
        if k in ("tool-stall", "skill-stall", "smart-tool", "smart-skill"): return need, p[2]
        if k in KIND: return need, KIND[k]
        if k in ("enemy-type-pogo", "naked-pogo", "air-bind-stall", "heal-stall", "enemy-damage-boost", "damage-boost", "hazard-respawn",
                 "drill-crystal-pogo", "rosary-cannon-pogo"): return need, None
    UNKNOWN.add(a)
    return None, None


def compile_dnf(dnf, tier, atom=atom):
    """[(frozenset(events), frozenset(items))] for the clauses possible at this tier."""
    out = []
    for clause in dnf or []:
        ev, it = set(), set()
        for a in clause:
            if a.startswith("event:"):
                if not OWNED.get(a): ev.add(a)
                continue
            t, item = atom(a, tier)
            if t is None or t > tier: break
            if item and not HAVE.get(item): it.add(item)
        else:
            out.append((frozenset(ev), frozenset(it)))
    return out


class World:
    """The graph at one difficulty tier. reach(extra) = nodes and events reachable with the save plus `extra` items."""
    def __init__(self, tier):
        self.memo, self.edges, once = {}, {}, functools.cache(atom)      # the same few terms in thousands of ways; not kept, as --selftest changes HAVE between worlds
        compile = lambda dnf: compile_dnf(dnf, tier, once)
        for a, b, r in G["edges"]: self.edges.setdefault(a, []).append((b, compile(r["dnf"])))
        self.events = {}
        for i, label, kind, node, r in G["events"]: self.events.setdefault(node, []).append((i, compile(r["dnf"])))
        self.checks = {n: [(node, compile(d)) for node, d, _ in v] for n, v in CHECKS.items()}
        for n, i in GIVES.items(): self.checks[i] = self.checks.get(i, []) + self.checks[n]

    def reach(self, extra=frozenset(), collect=False, ban=frozenset()):
        key = frozenset(extra), collect, frozenset(ban)
        if key not in self.memo: self.memo[key] = self._reach(*key)
        return self.memo[key]

    def _reach(self, extra, collect, ban):
        def ok(cl):                                          # called a million times a map: a loop is twice as fast as next() on a generator
            for c in cl:
                if c[0] <= got and c[1] <= items: return c
        items, got, came = set(extra), set(), {n: None for n in G["start"]}
        keys = [c for n in self.checks if "Simple Key" in n and not taken(n) for c in self.checks[n]] if collect and "Simple Key" not in ban else []
        more = {i: [c for n in self.checks if rx.search(n) and not taken(n) for c in self.checks[n]] for i, rx in MORE.items() if collect and i not in ban}
        waiting_items = [n for n in self.checks if n in NEEDED and not HAVE.get(n) and n not in ban] if collect else []
        left = {}                                            # node -> its events and ways still shut when last looked at: nothing else can change
        while True:
            size = len(came), len(got), len(items)
            for a in G["arrivals"]:
                if ((a.get("act") != "Act: 3" or ACT >= 3) and ("event" not in a or a["event"] in got)): came.setdefault(a["node_id"], None)
            q = deque(n for n in came if left.get(n, True))
            while q:  # breadth first, so `came` gives a short path within each round
                n = q.popleft()
                events, edges = left.get(n) or (self.events.get(n, ()), self.edges.get(n, ()))
                shut_events, shut_edges = [], []
                for e in events:
                    if e[0] in got: continue
                    if ok(e[1]): got.add(e[0])
                    else: shut_events.append(e)
                for e in edges:
                    if e[0] in came: continue
                    if c := ok(e[1]): came[e[0]] = (n, c); q.append(e[0])
                    else: shut_edges.append(e)
                left[n] = (shut_events, shut_edges) if shut_events or shut_edges else None
            for n in waiting_items:
                if n not in items and any(node in came and ok(cl) for node, cl in self.checks[n]): items.add(n)
            if any(node in came and ok(cl) for node, cl in keys): items.update(DOORS, ["Simple Key"])
            items.update(i for i, places in more.items() if any(node in came and ok(cl) for node, cl in places))
            got.update(t for t, (least, those) in TALLIES.items() if len(those & got) >= least)
            if size == (len(came), len(got), len(items)): return came, got, items

    def can(self, target, state):
        came, got, items = state
        return next((node for node, cl in target(self) if node in came and any(c[0] <= got and c[1] <= items for c in cl)), None)


MORE = {"Craftmetal": re.compile(r"- Craftmetal\b"), "Pale Oil": re.compile(r"- Pale Oil\b")}  # the places that give one
NEEDED = set()  # items some requirement asks for: only these can matter as "get first"
for r in [e[2] for e in G["edges"]] + [e[4] for e in G["events"]] + [c[2] for c in G["checks"]]:
    for cl in r["dnf"] or []:
        for a in cl:
            if a.split(":")[0] in ("received", "item", "mapper", "macro"):
                i = atom(a, 9)[1]
                if i: NEEDED.add(i)
EVENT = {e[0]: (e[1], e[2], e[3]) for e in G["events"]}

# --- what is already done -------------------------------------------------------------------------
# Given for finishing a wish: location -> (the save's quest names, what the wish asks). From quests.bundle and EN_Quests (game 1.1.33404).
WISH = {"Bugs of Pharloom - Tool Pouch": (("Journal",), "Fill the Hunter's Journal (the wish counts 100 entries), then show it to Nuu at the Halfway Home in Greymoor."),
        "Savage Beastfly - Mask Shard": (("Beastfly Hunt",), "Bellhart's wish board: track the Savage Beastfly in the Far Fields and defeat it."),
        "Balm for the Wounded - Spool Fragment": (("Save Sherma",), "For Sherma of Songclave: find Sherma, who was travelling to the Citadel's Whiteward."),
        "Great Taste of Pharloom - Pale Oil": (("Great Gourmand",), "For Mergwin of the Citadel: bring five rare delicacies of Pharloom."),
        "Crawbug Clearing (Creige) - Crafting Kit": (("Crow Feathers",), "For Creige of the Halfway Home: collect 25 Ragpelts from Crawbugs in Greymoor."),
        "Volatile Flintbeetles - Memory Locket": (("Rock Rollers",), "Bone Bottom's wish board: defeat 3 Flintbeetles in the Marrow for their Flintgems."),
        "The Hidden Hunter - Mask Shard": (("Ant Trapper",), "For Gilly of Far Fields: track who stole Gilly's keepsake, near the Bellshrine between Deep Docks and Far Fields."),
        "Dark Hearts - Mask Shard": (("Destroy Thread Cores",), "Bellhart's wish board: destroy 12 Void Masses around Pharloom."),
        "Ecstasy of the End - Pale Oil": (("Flea Games",), "For Fleamaster Mooshka of Fleatopia: get the high score in all three Flea Games."),
        "Flea Brew": (("Save the Fleas",), "Find fleas across Pharloom and guide them to the Flea Caravan."),
        "Crest: Witch": (("Doctor Curse Cure",), "For Yarnaby of Greymoor: get Steel Spines from Crull and Benjin in Sinner's Road."),
        "Tacks": (("Roach Killing",), "For Crull and Benjin of Sinner's Road: collect 10 Roach Guts from Muckroaches there."),
        "Reserve Bind": (("Song Knight",), "Track the Second Sentinel by the markers left near Songclave."),
        "Longclaw": (("Huntress Quest", "Huntress Quest Runt"), "For Huntress in the Putrified Ducts: collect organs with tools to feed the brood.")}
def wish(n):
    """(asks, 'done' | 'accepted' | 'not taken') for a wish reward, else None."""
    if n not in WISH: return None
    qs, asks = WISH[n]
    return asks, "done" if QUESTS & set(qs) else "accepted" if ACCEPTED & set(qs) else "not taken"
FLAGDONE = {"Songclave Shop - Mask Shard": "MerchantEnclaveShellFragment",
            "Songclave Shop - Spool Fragment": "MerchantEnclaveSpoolPiece", "Frey (Bellhart) - Spool Fragment": "PurchasedBelltownSpoolSegment",
            "Grindle (Blasted Steps) - Spool Fragment": "purchasedGrindleSpoolPiece", "Bell Beast - Silk Heart": "defeatedBellBeast",
            "The Unravelled - Silk Heart": "wardBossDefeated", "Lace (Cradle) - Silk Heart": "defeatedLaceTower", "Forge Daughter - Crafting Kit": "PurchasedForgeToolKit", "Twelfth Architect - Crafting Kit": "PurchasedArchitectToolKit",
            "Far Fields - Pilgrim's Rest Shop - Mort's Door Tools Pouch": "PurchasedPilgrimsRestToolPouch", "Grindle - Crafting Kit": "purchasedGrindleToolKit",
            "Bone Bottom Shop - Mask Shard (Grindle in Act 3)": "PurchasedBonebottomHeartPiece", "Bone Bottom Shop - Craftmetal (Grindle in Act 3)": "PurchasedBonebottomToolMetal",
            "Bone Bottom Shop - Simple Key (Grindle in Act 3)": "PurchasedBonebottomFaithToken",  # the game's name for that key
            "Boss: Lace (Deep Docks)": "defeatedLace1",
            "Boss: Lost Garmond": "garmondBlackThreadDefeated",
            # What the game's own object sets (the Roachkeeper's Simple Key) or tests (the two fleas the randomizer hooks).
            "Sinner's Road - Key Hoarding Roachkeeper In the Attic": "CollectedDustCageKey",
            "Flea: Greymoor - Kratt": "CaravanLechSaved", "Flea: Putrified Ducts - Vog": "MetTroupeHunterWild"}
# Pickups the location list has no id for, each the only one in its scene (game files, 1.1.33404).
for n, s in (("Sands of Karak - Memory Locket", "Coral_23"), ("Sands of Karak East Bench - Simple Key", "Bellshrine_Coral")):
    G["locations"].setdefault(n, {}).update(scene=s, id="Collectable Item Pickup")


def taken(n):
    """True / False from the save, None when the save can't say."""
    l = G["locations"].get(n, {})
    if n in HAVE: return HAVE[n]
    if n in WISH: return wish(n)[1] == "done"
    if n in FLAGDONE: return g(FLAGDONE[n])
    if n == "Boss: Pinstress": return "Pinstress Battle" in QUESTS
    if "flag" in l: return g(l["flag"])
    if "Flea" in n and "SavedFlea_" + l.get("scene", "") in P: return g("SavedFlea_" + l["scene"])
    if l.get("id") in ("Heart Piece", "Heart Piece (1)", "Silk Spool"): return done(l["scene"], l["id"])
    if "id" in l:  # the game records a pickup once its room has been loaded: False = seen there and not taken
        return BOOLS.get((l["scene"].lower(), l["id"]), None if l["scene"] in P["scenesVisited"] else False)
    return None


for n in NEEDED - HAVE.keys():                               # asked for by something else, and known only as a location: the Desk, the Craw Summons
    if taken(n) is not None: HAVE[n] = taken(n)


# Grindle takes over unbought stock, but the game only offers it in Act 3 (blackThreadWorld, shopitems.bundle).
# Bone Bottom's shopkeeper can leave before then; Mort's shop and Lumble's dice move with Act 3.
MOVED = [n for n in CHECKS if not taken(n) and ((n.startswith("Bone Bottom Shop - ") and (ACT >= 3 or g("BoneBottomShopKeepLeft")))
         or (ACT >= 3 and (n == "Magnetite Dice" or n.startswith("Far Fields - Pilgrim's Rest Shop - "))))]
for n in MOVED:
    CHECKS[n] = [("blasted-steps/blasted-steps-grindle#upper-half", [["state:act-3"]], "Sold by Grindle in Act 3")]

# --- verdicts -------------------------------------------------------------------------------------
WORLDS, STATE = {}, {}
def start_at(rooms):
    """The last bench is where Hornet stands, so it counts as reached even if the logic knows no way in (one opened from the far side, say)."""
    if any(n.split("#")[0] in rooms for n in state(0, False)[1][0]): return
    G["start"] += [e[3] for e in G["events"] if e[2] == "bench" and e[3].split("#")[0] in rooms] or [n for r in sorted(rooms) for n in NODES.get(r, [])]
    WORLDS.clear(); STATE.clear()
def state(tier, collect):
    if tier not in WORLDS: WORLDS[tier] = World(tier)
    if (tier, collect) not in STATE: STATE[tier, collect] = WORLDS[tier].reach(collect=collect)
    return WORLDS[tier], STATE[tier, collect]


def verdict(target):
    """(text, node, state, world). target(world) -> [(node, clauses)]"""
    for tier, collect in ((0, False), (1, False), (0, True), (1, True)):
        w, st = state(tier, collect)
        node = w.can(target, st)
        if not node: continue
        word = "REACHABLE" if tier == 0 else "TRICKY"
        if collect:  # which of the obtainable items does it really depend on?
            first = sorted(i for i in st[2] - set(DOORS) if not w.can(target, w.reach(collect=True, ban={i})))
            word = f"AFTER {', '.join(first) or 'other pickups'}" + ("" if tier == 0 else " (TRICKY)")
        return word, node, st, w
    w = state(1, True)[0]
    miss = [i for i in (*MISSING, *(["Act 3"] if ACT < 3 else []), "20 crest slots", "27 crest slots", "32 crest slots") if w.can(target, w.reach(extra={i}, collect=True))]
    return "BLOCKED" + (f": needs {' or '.join(miss)}" if miss else ": needs a later act, a quest step, or rooms the logic doesn't map"), None, None, w


MISSING = [i for i in ("Silk Soar", "Cling Grip", "Faydown Cloak", "Clawline", "Swift Step", "Drifter's Cloak", "Needolin", "Needle Strike",
                       "Architect's Melody", "Conductor's Melody", "White Key", "Surgeon's Key", "Simple Key (Wormways)", "Simple Key (Deep Docks)",
                       "Simple Key (Green Prince)", "Simple Key (Rosary Bank)", "Elegy of the Deep") if not HAVE.get(i)]


BOSSROOM = {}  # room -> is its boss beaten? (the graph and the location list name bosses differently, the room is shared)
for n, c in CHECKS.items():
    if n.startswith("Boss: "): BOSSROOM.setdefault(c[0][0].split("#")[0], []).append((n, taken(n)))


SCENE = {c[0].split("#")[0]: G["locations"][n]["scene"] for n, v in CHECKS.items() if "scene" in G["locations"].get(n, {}) for c in v}  # ss-map.py adds the rest


def shut(a, b, events):
    """Does this way from a to b need something done inside b's room (a switch, a wall broken from there), and the save has never been in it?"""
    if not events: return False
    here, there = a.split("#")[0], b.split("#")[0]
    return here != there and there in SCENE and SCENE[there].lower() not in SEEN and any(e in EVENT and EVENT[e][2].split("#")[0] == there for e in events)


SEEN = {s.lower() for s in P["scenesVisited"]}
# Switches inside a room that the save can tell on or off (those between its doors: GATES): event -> (what it is, is it done?). A path has to pass by one that isn't done before a way it opens.
# ponytail: only switches checked in the game's scene files. Every switch of the logic that the save has unhit would be too many: it has Sherma's door
# in The Marrow as one you hit from behind, and then the first hour goes by a Bellway that isn't open yet.
SWITCH = {"event:mapper/be0fea63-a83e-45b9-a3e0-0fb069abc886": ("Ladder down", done("Library_05", "attic_ladder")),
          "event:mapper/2bcd3044-2e86-4845-87d5-6b0f8a41becf": ("Big block up", INTS.get(("library_05", "Library Sliding Plat Tall"), 0) == 1)}
TODO, TODO_AT = set(), set()
USED = {}                                                    # event -> the rooms where a way asks for it
for a, b, r in G["edges"]:
    for e in {e for cl in r["dnf"] or [] for e in cl if e in EVENT}: USED.setdefault(e, {EVENT[e][2].split("#")[0]}).update(n.split("#")[0] for n in (a, b))
def still_shut():
    """Fill TODO: the switches above, and every wall the logic breaks from one spot while the save has one unbroken in that room, or was never there.
    The logic counts a wall as broken once its spot can be reached at all, so a path came up against it from the wrong side (Bonegrave, 2027-01-01)."""
    # ponytail: the save's names for walls aren't the logic's, so one unbroken wall makes a path pass by all of its room's. At worst that is a way round.
    whole = {scene for (scene, i), broken in BOOLS.items() if not broken and "wall" in i.lower()}
    for e, (_, kind, node) in EVENT.items():
        scene = SCENE.get(node.split("#")[0], "").lower()
        if (e in SWITCH and not SWITCH[e][1]) or (kind == "blockade" and scene and (scene in whole or scene not in SEEN) and e in USED and not OWNED.get(e)): TODO.add(e); TODO_AT.add(node)
still_shut()


WALKS = {}                                                   # (state, world, start) -> a search to go on with: a map asks for hundreds of paths from the same bench
# Walls and gates that open from one side only, and what Act 3 puts in the way (ss-gates.py): those still shut in this save.
# The logic has most of them as open once their lever or wall can be reached at all, and knows none that Act 3 adds.
GATES = collections.defaultdict(list)                        # room -> [({way in or out (from, to): its side}, sides it opens from, what opens it once had on the way)]
for r in json.load(open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "logic", "gates.json"))):
    if r["act"] in (0, 3 if g("blackThreadWorld") else 2) and not any(g(i[5:]) if i.startswith("flag:") else done(*i.split("/", 1)) if "/" in i else done(r["scene"], i) for i in r["ids"]):
        row = {tuple(w): n for n, ways in enumerate(r["sides"]) for w in ways}, r["from"], "Silk Soar" if "flag:hasSuperJump" in r["ids"] else None
        for room in {a.split("#")[0] for a, _ in row[0]}: GATES[room].append(row)


def enter(a, b, side, items, force=False):
    """The sides of GATES after going from a to b, None if one is in the way (unless forced). A path's first and last room have none: the save and the logic don't say where in it that is."""
    here, there = a.split("#")[0], b.split("#")[0]
    if here == there: return side
    for n, (ways, opens, by) in enumerate(GATES.get(here, ())):
        if not force and by not in items and (out := ways.get((a, b))) is not None and any(k == n and i != out and i not in opens for k, i in side): return None
    return frozenset((n, ways[b, a]) for n, (ways, *_) in enumerate(GATES.get(there, ())) if (b, a) in ways)


def forced(nodes, items):
    """The scenes where a path of walk() goes through a gate that is shut from that side, for want of another way."""
    side, out = frozenset(), []
    for (a, _), (b, _) in zip(nodes, nodes[1:]):
        if (to := enter(a, b, side, items)) is None: out.append(a.split("#")[0]); to = enter(a, b, side, items, True)
        side = to
    return out


def walk(node, st, w, start=None, walls=True, gates=True):
    """[(node, clause used to get there or None)] from `start` nodes (default: the last bench; the game's start if the logic has no room for it).
    With no way past the walls still shut, it takes them as broken: the way back out of a place breaks none, the way in did. Then, last, as few of the GATES as it can."""
    _, got, items = st
    todo = TODO if walls else TODO & SWITCH.keys()
    def ok(a, b, cl, hit):
        for c in cl:
            if c[0] <= got and c[1] <= items and c[0] & todo <= hit and not shut(a, b, c[0]): return c
    def at(n, hit, side=frozenset()):                        # a place, the switches of TODO hit by then, with those within reach there, and the sides of this room's GATES it was entered on
        hit = frozenset(e for e in hit if e in SWITCH or n.split("#")[0] in USED[e])  # ponytail: a wall is forgotten away from its room, or every set of broken walls is a search of its own
        # a spot with no way on is only there to be hit from beside it: the logic's way to write a wall that breaks from either side
        spots = [n] * (n in TODO_AT) + [b for b, cl in w.edges.get(n, ()) if b in TODO_AT and not w.edges.get(b) and ok(n, b, cl, hit)]
        while more := {i for s in spots for i, cl in w.events.get(s, ()) if i in todo and i not in hit and ok(s, s, cl, hit)}: hit = hit | more
        return n, hit, side
    if start is None:
        here = {c[0].split("#")[0] for n, v in CHECKS.items() if G["locations"].get(n, {}).get("scene") == P["respawnScene"] for c in v}
        start = [n for n in st[0] if n.split("#")[0] in here]
    start = start or [n for n, v in st[0].items() if not v]
    key = id(st), id(w), tuple(start), walls, gates
    if key not in WALKS:
        came = {at(n, frozenset()): None for n in start}; first = {}
        for t in came: first.setdefault(t[0], t)
        WALKS[key] = came, first, deque(came), {t[0]: [t[1:]] for t in came}, deque(), st, w     # st and w: kept, so their ids stay theirs
    came, first, q, best, later, *_ = WALKS[key]
    while (q or later) and node not in first:
        if not q:                                            # nowhere else to go: through the gates met so far
            for s, b, c in later:
                if (t := at(b, s[1], enter(s[0], b, s[2], items, True))) not in came: came[t] = (s, c); q.append(t); first.setdefault(b, t); best.setdefault(b, []).append(t[1:])
            later.clear(); continue
        s = q.popleft()
        for b, cl in w.edges.get(s[0], ()):
            if not (c := ok(s[0], b, cl, s[1])): continue
            if (side := enter(s[0], b, s[2], items)) is None:
                if not gates: later.append((s, b, c))
                continue
            t = at(b, s[1], side)
            if t not in came and not any(t[1] <= h and i <= t[2] for h, i in best.get(b, ())):
                came[t] = (s, c); q.append(t); first.setdefault(b, t); best.setdefault(b, []).append(t[1:])  # been here with as much done and no more shut: nothing new
    end = first.get(node)
    if not end and walls: return walk(node, st, w, start, False, gates)
    if not end and gates: return walk(node, st, w, start, True, False)
    if not end: came, end = {(n, None): v and ((v[0], None), v[1]) for n, v in st[0].items()}, (node, None)
    out, n = [], end
    while n:
        step = came[n]
        out.append((n[0], step and step[1]))
        n = step and step[0]
    return out[::-1]


def fights_for(events):
    """Fights left among these events: [(name, room id or None)]."""
    out = set()
    for e in events:
        if e in EVENT and EVENT[e][1] in ("boss", "miniboss", "gauntlet", "enemy"):
            room = EVENT[e][2].split("#")[0]
            bosses = BOSSROOM.get(room, [])
            if not bosses: out.add((EVENT[e][0] + " (may be done already)", room))
            out |= {(n, room) for n, beaten in bosses if not beaten}
    return sorted(out)


def path(node, st, events, w):
    """Room names from the last bench, and the fights left on the way."""
    steps, rooms, ev = walk(node, st, w), [], set(events)
    for n, clause in steps:
        if clause: ev |= clause[0]
        r = n.split("#")[0]
        if not rooms or rooms[-1] != r: rooms.append(r)
    return [G["rooms"][r] for r in rooms], [n for n, _ in fights_for(ev)]


GIVER = {}                                                   # node -> verdict: a board gives many wishes
def standing(w):
    """(state, why) of a wish: done, open, offered (can be accepted now), later (why: what it waits for), gone (can't be had in this save any more)."""
    if w["ids"][-1] in QUESTS: return "done", None
    if ACCEPTED & set(w["ids"]): return "open", None
    unmet = [text for c, text in w.get("if", {}).items() if not cond(c)]
    if None in unmet: return "gone", None
    if unmet: return "later", "; ".join(unmet)
    if not w["giver"]: return "later", "the story to get there"
    who, *_, node = w["giver"]                               # a wish board is a menu of its own in the logic, with what it takes to use it
    if node.endswith(SEA): return "offered", None
    if node not in GIVER: GIVER[node] = verdict(lambda _: [(node, [(frozenset(), frozenset())])])[0]
    v = GIVER[node]
    return ("offered", None) if v[:5] in ("REACH", "TRICK") else ("later", f"a way to {who} ({v[0] + v[1:].lower() if v.startswith('AFTER') else v.removeprefix('BLOCKED: ')})")


def held(n):
    """The wish that has to be accepted before n, a wish's reward or a part of it, can be had: None once it is, or if nothing holds n back."""
    ws = [(w, standing(w)[0]) for w in WISHES if set(w["ids"]) & set(WISH.get(n, [()])[0]) or any(p.get("check") == n and not p.get("free") for p in w["parts"])]
    ws = [(w, s) for w, s in ws if s != "gone"]
    if any(s in ("open", "done") for _, s in ws): return None
    # one that only lacks a way to its giver is left to the verdict, which names what gets there
    return next((w for w, s in ws if s == "offered" or not all(map(cond, w.get("if", {})))), None)


def judge(n):
    """verdict() of a location, and the check its path leads to: a wish that isn't accepted comes first."""
    if sea(n): return (NOROUTE, None, None, None), n
    w = None if taken(n) else held(n)
    if not w: return verdict(lambda wd: wd.checks[n]), n
    state, why = standing(w)
    if state == "later": return (f"BLOCKED: the wish {w['name']} waits for {why}", None, None, None), n
    a = "Accept: " + w["name"]
    return (f"ACCEPT FIRST: {w['name']}, from {w['giver'][0]}", *verdict(lambda wd: wd.checks[a])[1:]), a


def targets(q):
    rx = re.compile(re.escape(q).replace("_", "[ _]"), re.I)
    for n in sorted(CHECKS):
        if rx.search(n) or rx.search(G["locations"].get(n, {}).get("scene", "")) or any(rx.search(G["rooms"][x[0].split("#")[0]]) for x in CHECKS[n]):
            yield n, CHECKS[n][0][2]


def show(q):
    hits = list(targets(q))
    for n, raw in hits:
        (v, node, st, w), to = judge(n)
        l, tk = G["locations"].get(n, {}), taken(n)
        print(f"{n}  [{l.get('scene', G['rooms'][CHECKS[n][0][0].split('#')[0]])}]  " +
              ("ALREADY TAKEN" if tk else v + ("" if tk is False else "  (save can't say if taken)")))
        if raw: print(f"    there: {raw}")
        if (wi := wish(n)): print(f"    wish ({wi[1]}): {wi[0]}")
        if node and not tk:
            ev = next((c[0] for nd, cl in w.checks[to] if nd == node for c in cl if c[0] <= st[1] and c[1] <= st[2]), ())
            rooms, fights = path(node, st, ev, w)
            print("    path: " + " > ".join(rooms))
            if fights: print("    fights: " + ", ".join(fights))
    if not hits: print(f"nothing matches {q!r}")


UPGRADE = re.compile(r"Mask Shard|Spool Fragment|Silk Heart|Pale Oil|Memory Locket|Crafting Kit|Tools? Pouch|Melody$|^Crest: ")
def summary():
    print(f"Act {ACT}, {P['completionPercentage']:.0f}%, {P['maxHealth']} masks + {P['heartPieces']}/4 shards, silk {P['silkMax']} + {P['silkSpoolParts']}/2, "
          f"{P['silkRegenMax']}/3 Silk Hearts, needle +{P['nailUpgrades']}, last bench {P['respawnScene']}")
    print("Missing abilities:", ", ".join(MISSING) or "none")
    rows = {}
    for n in CHECKS:
        tk = taken(n)
        if UPGRADE.search(n) and not tk:
            v = judge(n)[0][0]
            rows.setdefault(v, []).append(n + ("" if tk is False else " (?)"))
    for v in sorted(rows, key=lambda v: (["REACH", "TRICK", "ACCEP", "AFTER", "BLOCK"].index(v[:5]), v)): print(f"\n{v}\n   " + "\n   ".join(sorted(rows[v])))
    print("\n(?) = the save can't say whether it is taken")


def selftest():
    got = [n for n in CHECKS if taken(n) and not sea(n) and not all(fallen(c[0]) for c in CHECKS[n])]  # not where the logic has no rooms, nor where the place has fallen since
    COUNT["craftmetal"] = max(COUNT["craftmetal"], 1)        # what a bought thing cost is no longer in the bag
    HAVE.update({"Craftmetal": True, "Ruined Tool": True, "Everbloom": True})  # the last: the Abyss is shut again until then
    failed = False
    for tier in (0, 1):
        w, st = state(tier, False)
        bad = [n for n in got if not w.can(lambda w, n=n: w.checks[n], st)]
        print(f"tier {tier}: {len(got) - len(bad)}/{len(got)} taken locations reachable; not: {bad}")
        failed = tier == 1 and bool(bad)
    print("unhandled requirement terms:", sorted(UNKNOWN) or "none")
    # the checker must also be able to say no: without wall jump and dash, most of it has to go dark
    HAVE.update({"Cling Grip": False, "Swift Step": False, "Faydown Cloak": False})
    w = World(0); st = w.reach()
    print(f"same without Cling Grip, Swift Step, Faydown Cloak: {sum(bool(w.can(lambda w, n=n: w.checks[n], st)) for n in got)}/{len(got)}")
    sys.exit(failed or bool(UNKNOWN))


if __name__ == "__main__":
    a = sys.argv[1:]
    selftest() if a == ["--selftest"] else [show(q) for q in a] if a else summary()
