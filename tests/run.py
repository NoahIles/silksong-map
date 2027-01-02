#!/usr/bin/env python3
"""tests/run.py: verdicts on made-up saves, then every real save kept by tests/snapshot.py (none in CI), all at once.

  SSMAP_DATA=$(nix build --no-link --print-out-paths .#data) python3 tests/run.py
  run.py souls sea     only these groups, for while you work on something (a wrong name lists them)
  run.py --page <chromium> <out dir>   instead: draw a made-up save through ss-map.sh and click through it (ui-check.py)

SSMAP_ROOT points the verdict tests at another checkout, to see them fail there."""
import base64, glob, gzip, json, os, subprocess, sys, tempfile, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor
import snapshot

ROOT = os.environ.get("SSMAP_ROOT") or snapshot.ROOT
KEY = "UKu52ePUBwetZ9wNX88o54dnfKRu0T1l"  # as in ss-save.sh
BOUGHT = ("PurchasedBonebottomHeartPiece", "PurchasedBonebottomToolMetal", "PurchasedBonebottomFaithToken")
SHOP = "Bone Bottom Shop - "


def save(tools=(), bag=(), **pd):
    """A mid Act 2 save that exists nowhere: enough abilities to get around, nothing bought."""
    p = {"completionPercentage": 40, "heartPieces": 0, "maxHealth": 6, "nailUpgrades": 1, "respawnScene": "Bonetown", "silkMax": 12,
         "silkRegenMax": 1, "silkSpoolParts": 0, "scenesVisited": ["Tut_01", "Bonetown"], "act2Started": True,
         **{k: True for k in ("hasDash", "hasBrolly", "hasWalljump", "hasDoubleJump", "hasHarpoonDash", "hasNeedolin", "hasNeedleThrow")}, **pd}
    saved = lambda names, data: {"savedData": [{"Name": n, "Data": data(n)} for n in names]}
    p["Tools"] = saved(tools, lambda n: {"IsUnlocked": True})
    p["Collectables"] = saved(dict(bag), lambda n: {"Amount": dict(bag)[n]})
    return {"playerData": p, "sceneData": {"persistentBools": {"serializedList": []}}}


POOL, DRAWS, LOCK, HERE = ThreadPoolExecutor(os.cpu_count()), {}, threading.Lock(), threading.local()


def tool(*args, text, **env):
    # no game text: no verdict needs it, and reading it takes longer than some of the draws
    return subprocess.run([sys.executable, "-I", *args], input=text, capture_output=True, text=True, env=os.environ | {"SSMAP_GAME": "/nowhere"} | env)


def draw(text, **env):
    r = tool(f"{ROOT}/ss-map/ss-map.py", "--json", text=text, **env)
    if r.returncode: raise RuntimeError(r.stderr[-1500:])
    return json.loads(r.stdout)


def drawn(text):
    """Each save is drawn once, also when two groups ask for it at the same time."""
    with LOCK: f = DRAWS[text] = DRAWS.get(text) or POOL.submit(draw, text)
    return f.result()


def page_data(s): return drawn(json.dumps(s))

def items(s): return {i["n"]: i for i in page_data(s)["items"]}


def caravan(**pd): return page_data(save(**pd)).get("caravan")


def quests(*on, over=(), **kw): return save(QuestCompletionData={"savedData": [{"Name": n, "Data": {"IsAccepted": True, "IsCompleted": n in over}} for n in (*on, *over)]}, **kw)
def wishes(s): return {w["name"]: w for w in page_data(s)["wishes"]}


def check(name, ok, got):
    HERE.log.append((bool(ok), f"{'PASS' if ok else 'FAIL'} {name}" + ("" if ok else f" -> {got}")))


def expect(name, its, item, c, scene=None, text=""):
    i = its[item]
    check(f"{name}: {item}", i["c"] == c and scene in (None, i["scene"]) and text in i["v"], (i["c"], i["v"], i["scene"]))


# --- the groups: each runs on its own, so none may lean on another -------------------------------
def shops():
    gone = items(save(BoneBottomShopKeepLeft=True))
    for n in ("Mask Shard", "Craftmetal", "Simple Key"):
        expect("keeper gone, unbought", gone, f"{SHOP}{n} (Grindle in Act 3)", "blocked", "Coral_42", "Act 3")
    stays = items(save())
    expect("keeper still there", stays, f"{SHOP}Craftmetal (Grindle in Act 3)", "reach", "Bonetown")
    bought = items(save(BoneBottomShopKeepLeft=True, **{k: True for k in BOUGHT}))
    for n in ("Mask Shard", "Craftmetal", "Simple Key"):
        expect("bought", bought, f"{SHOP}{n} (Grindle in Act 3)", "taken")
    act3 = items(save(BoneBottomShopKeepLeft=True, blackThreadWorld=True))
    expect("Act 3 sells it at Grindle", act3, f"{SHOP}Craftmetal (Grindle in Act 3)", "reach", "Coral_42")
    # Prices, from the game's shop table: the same ware costs more once Grindle has it
    ware = f"{SHOP}Craftmetal (Grindle in Act 3)"
    for name, its, n, want in (("Pebb's price", stays, ware, ("pebb", 60)), ("Grindle's price", act3, ware, ("grindle", 120)), ("needle", stays, "Pinmaster Plinney: Hivesteel Needle", ("plinney", 450)),
                               ("tool", stays, "Snitch Pick", ("grindle", 740)), ("in a shop's room, not sold", stays, "Bellhart Roof - Memory Locket", None)):
        s = its[n].get("shop"); check(f"{name}: {n}", (s and (s["by"], s["price"])) == want, s)
    check("wares priced", sum(bool(i.get("shop")) for i in stays.values()) == 40, sum(bool(i.get("shop")) for i in stays.values()))
    # Noah's report (2026-12-22), not confirmed in the game's files
    expect("before Act 3", stays, "Bone Bottom - Spool Fragment", "blocked", text="Act 3")
    expect("in Act 3", act3, "Bone Bottom - Spool Fragment", "reach")
    expect("no Craftmetal in the bag", stays, "Pimpillo", "after", text="Craftmetal")
    expect("Craftmetal in the bag", items(save(bag={"Tool Metal": 1})), "Pimpillo", "reach")


def flags():
    stays = items(save())
    early = items(save(hasWalljump=False, hasDoubleJump=False, hasHarpoonDash=False, act2Started=False))
    expect("cloak and dash only", early, "Far Fields (Above the Seamstress) - Mask Shard", "tricky")
    # What the save says for places the location list has no flag or id for
    roach = "Sinner's Road - Key Hoarding Roachkeeper In the Attic"
    karak = "Sands of Karak - Memory Locket"
    check("unflagged: known, not taken", all(stays[n]["sure"] and stays[n]["c"] != "taken" for n in (roach, karak)), [stays[n] for n in (roach, karak)])
    got = save(CollectedDustCageKey=True)
    got["sceneData"]["persistentBools"]["serializedList"] = [{"SceneName": "Coral_23", "ID": "Collectable Item Pickup", "Value": True}]
    got = items(got)
    for n in (roach, karak): expect("picked up", got, n, "taken")
    check("Simple Key page", stays[roach]["wiki"].endswith("/w/Simple_Key_(Silksong)"), stays[roach]["wiki"])


def one_way_wall():
    # The one-way wall in Coral_32: from below, the route must not go up through it until the save says it is broken
    def up(s):
        r = subprocess.run([sys.executable, "-I", f"{ROOT}/ss-check.py", "East Bench - Simple Key"],
                           input=json.dumps(s), capture_output=True, text=True)
        if r.returncode: raise RuntimeError(r.stderr)
        return r.stdout
    step = "Pre Last Judge Room > Sands of Karak Elevator"
    at = save(respawnScene="Coral_Judge_Arena")
    shut = up(at)
    check("one-way wall unbroken: route goes round", step not in shut and "path: Last Judge Arena >" in shut, shut)
    at["sceneData"]["persistentBools"]["serializedList"] = [{"SceneName": "Coral_32", "ID": "Coral Crust Wall Tall", "Value": True}]
    broken = up(at)
    check("one-way wall broken: route goes up", step in broken, broken)


def wrong_side():
    # Bonegrave's wall below the Wormways only breaks from the Wormways side (Noah's report 2027-01-01): go round by The Big Fall until the save says it is broken
    def way(broken):
        s = save(respawnScene="Tut_03", blackThreadWorld=True, hasSuperJump=True, scenesVisited=["Tut_01", "Tut_03", "Bonetown", "Bonegrave", "Aspid_01", "Crawl_02", "Crawl_03b", "Crawl_04", "Crawl_07", "Crawl_09", "Crawl_10"])
        s["sceneData"]["persistentBools"]["serializedList"] = [{"SceneName": "Bonegrave", "ID": "One Way Wall", "Value": broken}, {"SceneName": "Crawl_02", "ID": "aspid_sealed_gate_stone", "Value": True}]
        i = items(s)["Boss: Plasmified Zango"]; return i["c"], [x["scene"] for l in i["route"]["legs"] for x in l["steps"]]
    c, shut = way(False); check("Bonegrave wall whole: not through it", c == "reach" and "Bonegrave" not in shut and "Crawl_04" in shut, (c, shut))
    c, broken = way(True); check("Bonegrave wall broken: through it", c == "reach" and "Bonegrave" in broken, (c, broken))


def far_gates():
    # The gates into the deep Far Fields open from behind (Noah's report 2027-01-01): in by Hunter's March, then by the bottom exit, until the save says the levers are hit
    def way(*hit):
        s = save(respawnScene="Bone_East_10_Room", blackThreadWorld=True, hasSuperJump=True, silkRegenMax=3, scenesVisited=["Tut_01", "Bonetown", "Bone_East_07", "Bone_East_10", "Bone_East_10_Room", "Bone_East_11", "Ant_05b", "Ant_14", "Ant_05c"])
        s["sceneData"]["persistentBools"]["serializedList"] = [{"SceneName": r, "ID": i, "Value": (r in hit)} for r, i in (("Bone_East_11", "Bone East 11 Cross Over Group"), ("Bone_East_24", "ant_lever_persistent (1)"))]
        i = items(s)["Far Fields - Deep Fort - Last Skarr Records - Memory Locket"]; steps = [x for l in i["route"]["legs"] for x in l["steps"] if x["t"] != "fight"]
        return i["c"], [x["scene"] for x in steps], any("lever" in (x.get("how") or "") for x in steps)
    c, shut, told = way()
    check("bridge gates shut: in by Hunter's March, and told of the lever", c == "reach" and told and "Ant_09" in shut and shut.index("Ant_09") < shut.index("Bone_East_11"), (c, shut, told))
    check("deep entrance gate shut: out by the bottom", "Bone_East_18" in shut, shut)
    c, opened, told = way("Bone_East_11", "Bone_East_24")
    check("gates open: straight through both", c == "reach" and not told and "Ant_09" not in opened and "Bone_East_18" not in opened and "Bone_East_24" in opened, (c, opened, told))


def act3_walls():
    # Act 3 puts a wall between the Deep Docks and Hunter's March that only breaks from the March; before it there's a lever on that side (Noah's report 2027-01-01)
    def through(act3, *hit):
        s = save(respawnScene="Bone_East_05", blackThreadWorld=act3, scenesVisited=["Tut_01", "Bonetown", "Bone_East_05", "Bone_East_04", "Bone_East_04b", "Ant_05b", "Ant_14", "Ant_04", "Ant_03", "Ant_02", "Bone_08"])
        s["sceneData"]["persistentBools"]["serializedList"] = [{"SceneName": "Ant_05b", "ID": i, "Value": i in hit} for i in ("One Way Wall", "ant_lever_persistent")]
        ways = [[x["scene"] for l in i["route"]["legs"] for x in l["steps"]] for i in items(s).values() if (i["scene"] or "").startswith("Ant_") and "route" in i]
        return len(ways), sum("Ant_05b Ant_14" in " ".join(w) for w in ways)
    for name, act3, hit, open_ in (("Act 3, wall whole", True, ["ant_lever_persistent"], False), ("Act 3, wall broken", True, ["One Way Wall"], True),
                                   ("Act 2, lever not hit", False, [], False), ("Act 2, lever hit", False, ["ant_lever_persistent"], True)):
        n, by = through(act3, *hit); check(f"Deep Docks to Hunter's March: {name}", n and bool(by) == open_, (n, by))
    # Every wall and gate of logic/gates.json shut, in both acts: the only place without a way round is the one above the nursery, which Act 3 roofs over
    for act3, want in ((False, []), (True, [("Hunt: Baby Room Interior Secret (Hang_14)", "High Halls Baby Room")])):
        bad = [(n, t.split(" wall in ")[1].split(" only ")[0]) for n, t in through_gates(page_data(save(respawnScene="Bone_East_05", blackThreadWorld=act3)))]
        check(f"all gates shut, Act {3 if act3 else 2}: ways round them", bad == want, bad[:5])


def through_gates(d):
    return [(i["n"], n) for i in d["items"] for n in (i.get("route") or {}).get("notes", []) if "only opens from its other side" in n]


def church():
    # The gate into Pilgrim's Rest Church opens with a switch inside: no way in there for a save that was never in the church
    flea = "Far Fields - Pilgrim's Rest Church - Flea"
    def rooms(*seen):
        i = items(save(respawnScene="Bellway_03", UnlockedBoneforestEastStation=True, scenesVisited=["Tut_01", "Bonetown", "Bellway_03", *seen]))[flea]
        return i["c"], [s["scene"] for l in i["route"]["legs"] for s in l["steps"]]
    shut, seen = rooms(), rooms("Bone_East_10_Church")
    check("church never entered: route goes in from below", shut == ("reach", ["Bellway_03", "Bone_East_09b", "Bone_East_10_Church"]), shut)
    check("church entered before: route may use its gate", "Bone_East_10" in seen[1], seen)
    # The way right from the Far Fields Bellway is under its floor: a route that takes it has to say so
    def how(bench):
        i = items(save(respawnScene=bench, UnlockedDocksStation=True, UnlockedBoneforestEastStation=True))[flea]
        return [s.get("how") or "" for l in i["route"]["legs"] for s in l["steps"] if s["scene"] == "Bellway_03"]
    for bench in ("Bellway_03", "Room_Forge"):
        got = how(bench); check(f"hidden way right of the Far Fields Bellway explained, from {bench}", any("pit" in h for h in got), got)


def library():
    # Library_05: the block over the shaft moves only once the ladder below it is down, so the way to the shard is by a lower door until the save says both are done
    def shard(ladder, block):
        s = save(respawnScene="Song_Enclave", scenesVisited=["Tut_01", "Bonetown", "Library_04", "Library_05", "Library_06"], blackThreadWorld=True)
        s["sceneData"]["persistentBools"]["serializedList"] = [{"SceneName": "Library_05", "ID": "attic_ladder", "Value": ladder},
            *({"SceneName": "Library_04", "ID": i, "Value": True} for i in ("Song_lever_side (1)", "Top Shortcut"))]      # the gates on the way to the upper door, open
        s["sceneData"]["persistentInts"] = {"serializedList": [{"SceneName": "Library_05", "ID": "Library Sliding Plat Tall", "Value": int(block)}]}
        i = items(s)["Whispering Vaults - Mask Shard"]
        return i["c"], i["route"]["legs"][-1]["steps"]
    c, steps = shard(False, False); inn = steps[-1]["in"]
    check("library shard, nothing hit: in by a lower door, told how", c == "reach" and inn[1] > 690 and "from below" in (steps[-1]["how"] or ""), (c, inn, steps[-1]["how"]))
    c, steps = shard(True, True); inn = steps[-1]["in"]
    check("library shard, block up: in by an upper door", c == "reach" and inn[1] < 670 and "from below" not in (steps[-1]["how"] or ""), (c, inn, steps[-1]["how"]))
    act3 = items(save(BoneBottomShopKeepLeft=True, blackThreadWorld=True))
    # What a room asks: moves the save has first, none that adds nothing to another
    asks = [u for i in act3.values() for l in i.get("route", {}).get("legs", []) for s in l["steps"] for u in s.get("uses", [])]
    check("ways: some, each with moves, those at hand first", asks and all(u["any"] and all(r["m"] for r in u["any"]) and [r["no"] for r in u["any"]] == sorted(r["no"] for r in u["any"]) for u in asks), asks[:2])
    last = [u for u in steps[-1]["uses"] if any(m["n"] == "Big block up" for r in u["any"] for m in r["m"])]
    check("ways: Cling Grip to the left and the block, Silk Soar alone but not had", last and {"n": "Cling Grip", "i": "Cling Grip", "d": "left"} in last[0]["any"][0]["m"] and any([m["n"] for m in r["m"]] == ["Silk Soar"] and r["no"] == 1 for r in last[0]["any"]), last)


def flea_caravan():
    # The Flea Caravan's pin follows the save, and isn't shown before the player has met it
    check("caravan not met: no pin", caravan(CaravanTroupeLocation=0) is None, caravan(CaravanTroupeLocation=0))
    for n, area in enumerate(("The Marrow", "Greymoor", "Blasted Steps", "Fleatopia")):
        got = caravan(SeenFleaCaravan=True, CaravanTroupeLocation=n); check(f"caravan at {area}", got and got["area"] == area and len(got["at"]) == 2, got)
    # It gives a ride only when it moves on: none from a stop it has left, and none at all once it is in Fleatopia
    stops = ["Bone_10", "Greymoor_08", "Coral_Judge_Arena"]
    for at in range(4):
        its = items(save(respawnScene="Bonetown", blackThreadWorld=True, hasSuperJump=True, UnlockedAqueductStation=at == 3, SeenFleaCaravan=True, CaravanTroupeLocation=at, **{f"SavedFlea_{n}": True for n in range(30)}))
        rides = {s["scene"] for i in its.values() for l in i.get("route", {}).get("legs", []) for s in l["steps"] if s["t"] == "ride" and "Flea Caravan" in s["text"]}
        check(f"caravan at stop {at}: rides only from there on", rides <= set(stops[at:]), rides)
        tablet = its["Accept: Passing of the Age"]; check(f"caravan at stop {at}: Fleatopia reached", tablet["c"] == "reach" and tablet["route"]["legs"], tablet["c"])


def green_prince():
    """Where the save's GreenPrinceLocation puts him, and when there is nobody to show."""
    at = lambda **kw: page_data(save(**kw))["prince"]; area = lambda **kw: (at(**kw) or {}).get("area")
    check("not before his cage is found", at() is None, at())
    caged, free = at(scenesVisited=["Tut_01", "Bonetown", "Dust_02"]), at(UnlockedDustCage=True); check("caged, then out", "Simple Key" in caged["says"] and "Out of" in free["says"] and caged["at"] == free["at"], (caged, free))
    got = [area(UnlockedDustCage=True, GreenPrinceLocation=n) for n in range(4)]; check("he moves on", got == ["Sinner's Road", "Choral Chambers", "Cogwork Core", "Verdania"], got)
    there = [at(UnlockedDustCage=True, GreenPrinceLocation=n)["at"] for n in range(4)]; check("four places, all exact", len({tuple(p) for p in there}) == 4 and {p[2] for p in there} == {"exact"}, there)
    check("gone once the Clover Dancers are beaten", at(UnlockedDustCage=True, GreenPrinceLocation=3, defeatedCloverDancers=True) is None, "still there")


def souls():
    stays = items(save())
    # What the wishes ask for, by what the save says of each wish
    names = ("Seeker's Soul", "Hermit's Soul", "Maiden's Soul")
    check("wish not on offer: no souls but the one lying free, Snare Setter is a tool", not any(n in stays for n in names[1:]) and stays["Snare Setter"]["k"] == "Tool", stays["Snare Setter"]["k"])
    offer = items(quests(over=("Soul Snare Pre",)))
    expect("wish on offer", offer, "Accept: Silk and Soul", "reach", "Song_Enclave")
    for n in names[1:]:
        expect("wish not accepted", offer, n, "accept", text="ACCEPT FIRST: Silk and Soul")
        last = offer[n]["route"]["legs"][-1]["steps"][-1]; check(f"wish not accepted: route of {n} goes to its giver", last["scene"] == "Song_Enclave" and last["text"].startswith("Accept the wish"), last)
    expect("wish not accepted, but lying free", offer, names[0], "reach", "Shadow_Bilehaven_Room")
    has = quests("Soul Snare", bag={"Snare Soul Swamp Bug": 1}); on = items(has)
    check("wish accepted: four quest items", sorted(n for n, i in on.items() if i.get("for") == ["Silk and Soul"]) == sorted((*names, "Snare Setter")) and {on[n]["k"] for n in (*names, "Snare Setter")} == {"Quest item"}, on["Snare Setter"]["k"])
    expect("wish accepted", on, names[0], "taken"); expect("wish accepted", on, names[1], "reach", "Belltown_basement_03"); expect("wish accepted", on, names[2], "reach", "Bonetown")
    check("wish accepted: tally", (wishes(has)["Silk and Soul"]["n"], wishes(has)["Silk and Soul"]["of"], wishes(has)["Silk and Soul"]["state"]) == (1, 4, "open"), wishes(has)["Silk and Soul"])
    full = items(quests("Soul Snare", tools=("Silk Snare",), bag={f"Snare Soul {n}": 1 for n in ("Swamp Bug", "Bell Hermit", "Churchkeeper")}))
    expect("all four had", full, "Hand in: Silk and Soul", "reach", "Song_Enclave"); check("not all had: nothing to hand in", "Hand in: Silk and Soul" not in on, "Hand in: Silk and Soul")
    over = items(quests(over=("Soul Snare",)))
    check("wish done: souls gone, Snare Setter taken", not any(n in over for n in names) and over["Snare Setter"]["c"] == "taken", over["Snare Setter"]["c"])


def wish_parts():
    stays = items(save())
    # Any 8 of the 14 bells will do: the count is the bag's, not the places'
    bells = quests("Shiny Bell Goomba", bag={"Silver Bellclapper": 5}); w = wishes(bells)["Silver Bells"]
    check("silver bells: 5 of 8, 14 places", (w["n"], w["of"], sum(n.startswith("Silver Bell #") for n in items(bells))) == (5, 8, 14), w)


def log_icons():
    """The quest log's icons, from a made-up quests.json: this repo and CI have none of the game's art."""
    log = {"Soul Snare": {"icon": "harp", "asks": {"Snare Soul Bell Hermit": "hermit", "Silk Snare": "snare"}}, "Shiny Bell Goomba": {"icon": "gather", "asks": {"Silver Bellclapper": "bell"}},
           "Ant Trapper": {"icon": "hunt", "asks": {"Ant Trapper Item": "doll"}}, "Citadel Ascent Melody Conductor": {"icon": "conductor", "asks": {}}}
    with tempfile.TemporaryDirectory() as home:
        os.makedirs(d := f"{home}/.local/share/silksong-map/quests"); json.dump(log, open(f"{d}/quests.json", "w"))
        ws = {w["name"]: w for w in draw(json.dumps(save()), HOME=home)["wishes"]}
    part = lambda w, n: next(p["icon"] for p in ws[w]["parts"] if p["n"] == n)
    for what, got, want in (("the wish has its type's", ws["Silk and Soul"]["icon"], "harp"), ("a part has that of what it puts in the bag", part("Silk and Soul", "Hermit's Soul"), "hermit"),
                            ("a tool is matched by name", part("Silk and Soul", "Snare Setter"), "snare"), ("all places of the one thing asked for", part("Silver Bells", "Silver Bell #9"), "bell"),
                            ("a fight doesn't get the icon of the other part's pickup", part("The Hidden Hunter", "Boss: Gurr the Outcast"), "hunt"), ("a melody has its own quest's", part("Pharloom's Crown", "Conductor's Melody"), "conductor"),
                            ("a quest the file lacks has none", ws["Berry Picking"]["icon"], None)):
        check(f"log icon: {what}", got == want, got)
    check("no game art: no log icons", not any(x["icon"] for w in draw(json.dumps(save()), HOME="/nowhere")["wishes"] for x in (w, *w["parts"])), "an icon")


def wish_states():
    stays = items(save())
    # A wish that waits for something says what, and its fight is not called reachable
    early3 = wishes(save())
    check("Act 3 wish waits for Act 3", early3["Dark Hearts"]["state"] == "later" and "Act 3" in early3["Dark Hearts"]["why"] and not any(n.startswith("Void Mass") for n in stays), early3["Dark Hearts"])
    expect("wish not on offer", stays, "Boss: Second Sentinel", "blocked", text="Final Audience")
    check("Runtfeast gone once Broodfeast is done", "Runtfeast" not in wishes(quests(over=("Huntress Quest",))) and "Runtfeast" in early3, sorted(early3))
    core = quests("Destroy Thread Cores", blackThreadWorld=True, EnemyJournalKillData={"list": [{"Name": "Black Thread Core", "Record": {"Kills": 3}}]})
    core["sceneData"]["persistentBools"]["serializedList"] = [{"SceneName": "Ant_04_left", "ID": "Black_Thread_Core", "Value": True}]
    got, w = items(core), wishes(core)["Dark Hearts"]
    expect("void mass broken", got, "Void Mass #1", "taken"); check("void masses: 3 of 12 broken, 47 places", (w["n"], w["of"], sum(n.startswith("Void Mass") for n in got)) == (3, 12, 47), w)
    age = items(quests("Mr Mushroom", blackThreadWorld=True, MushroomQuestFound1=True))
    expect("in order", age, "Mister Mushroom 1", "taken"); expect("in order", age, "Mister Mushroom 2", "reach"); expect("in order", age, "Mister Mushroom 3", "after", text="Mister Mushroom 2")
    rags = quests("Pilgrim Rags", bag={"Pilgrim Rag": 12}); expect("a wish with no places, all had", items(rags), "Hand in: Garb of the Pilgrims", "reach", "Bonetown")
    w = wishes(quests("Huntress Quest", bag={"Enemy Morsel Seared": 20, "Enemy Morsel Speared": 4}))["Broodfeast"]; check("organs count up to what is asked of each", (w["n"], w["of"]) == (19, 60), w)


def cursed():
    # The Twisted Bud is gone from the bag after the rite, and Yarnaby's door still has to open (Noah's report 2026-12-31)
    expect("not cursed", items(save()), "Crest: Witch", "blocked")
    sick = dict(over=("Shell Flowers", "Wood Witch Curse"), CurrentCrestID="Cursed")
    offer = items(quests(**sick))
    expect("cursed", offer, "Accept: Infestation Operation", "reach", "Belltown_Room_doctor")
    expect("cursed", offer, "Crest: Witch", "accept", text="ACCEPT FIRST: Infestation Operation")
    on = items(quests("Doctor Curse Cure", **sick)); expect("cure accepted", on, "Steel Spines", "reach", "dust_shack")
    had = items(quests("Doctor Curse Cure", bag={"Extractor Machine Pins": 1}, **sick)); expect("spines had", had, "Hand in: Infestation Operation", "reach", "Belltown_Room_doctor")


def sentinel():
    stays = items(save())
    # Its reward lies behind a gate that only opens for the wish (Hang_08, Noah's report 2026-12-30)
    kit = dict(bag={"Cog Heart Pieces": 3}, HasMelodyConductor=True, HasMelodyLibrarian=True, HasMelodyArchitect=True, hasSuperJump=True, blackThreadWorld=True)
    bind = lambda *on, **kw: items(quests(*on, over=("Songclave Donation 1", "Save Sherma"), **kit, **kw))
    expect("sentinel not met, all else had", bind(), "Reserve Bind", "blocked", text="Final Audience")
    ready = bind(songChevalierQuestReady=True); expect("wish on offer", ready, "Reserve Bind", "accept", text="ACCEPT FIRST: Final Audience")
    legs = ready["Reserve Bind"].get("route", {}).get("legs"); check("wish on offer: route of Reserve Bind goes to its giver", legs and legs[-1]["steps"][-1]["scene"] == "Song_Enclave", legs)
    expect("wish accepted", bind("Song Knight", songChevalierQuestReady=True), "Reserve Bind", "wish", "Hang_17b")
    # What gets it offered: the sentinel woken, met twice, a rest. Each step is pinned until then (Noah's question, 2026-12-30)
    wake, spa, high = "Wake the Second Sentinel", "Meet the Second Sentinel: below the spa", "Meet the Second Sentinel: High Halls"
    expect("sentinel asleep", bind(), wake, "reach", "Cog_10"); expect("sentinel asleep", bind(), spa, "after", "Song_02", wake)
    why = lambda **kw: wishes(quests(over=("Songclave Donation 1", "Save Sherma"), **kit | {"enclaveLevel": 3} | kw)).get("Final Audience", {}).get("why", "")
    check("sentinel asleep: says so, not what is had", "woken" in why() and "met twice" in why() and "Melody" not in why() and "Songclave" not in why(), why())
    up = dict(wokeSongChevalier=True, songChevalierSeenInSong_02=True, songChevalierEncounters=1); met = bind(**up)
    expect("sentinel met once", met, wake, "taken"); expect("sentinel met once", met, spa, "taken"); expect("sentinel met once", met, high, "reach", "Hang_02")
    check("sentinel met once: once more", "woken" not in why(**up) and "met twice" in why(**up), why(**up))
    # It stays away until a rest, and a third meeting does nothing (Noah went to one in vain, 2027-01-01)
    expect("sentinel just met", bind(**up, songChevalierEncounterCooldown=True), high, "after", "Hang_02", "a rest at a bench")
    twice = bind(**up | {"songChevalierEncounters": 2}); check("sentinel met twice: no third meeting", high not in twice, twice.get(high))
    check("sentinel met twice: only a rest is left", why(**up | {"songChevalierEncounters": 2}).startswith("a rest at a bench"), why(**up | {"songChevalierEncounters": 2}))
    check("on offer: no steps left to it", not {wake, spa, high} & set(ready), sorted({wake, spa, high} & set(ready)))
    check("no Cogheart: nothing to wake it with", wake not in stays, stays.get(wake))

    # The pieces stay in its chest, and what got the wish offered is over once it is accepted (second account's save, 2027-01-01)
    spent = dict(HasMelodyConductor=True, HasMelodyLibrarian=True, HasMelodyArchitect=True, hasSuperJump=True, blackThreadWorld=True, wokeSongChevalier=True)
    expect("Coghearts spent, wish accepted", items(quests("Song Knight", **spent)), "Reserve Bind", "wish", "Hang_17b")


def counted():
    """What the logic only counts: furnishings, Void Masses, Verdania's essence (false BLOCKED verdicts, found 2027-01-01)."""
    home = dict(BelltownHouseUnlocked=True)
    spa = lambda *had: tool(f"{ROOT}/ss-check.py", "Personal Spa", text=json.dumps(save(**home, **{"BelltownFurnishing" + k: True for k in had}))).stdout.split("\n")[0]   # not on the map
    for had, want in (("Desk",), "AFTER Gleamlights"), (("Desk", "FairyLights", "SpaAvailable"), "REACHABLE"): check(f"{len(had)} furnishings: the spa is {want}", want in spa(*had), spa(*had))
    scroll = tool(f"{ROOT}/ss-check.py", "Skull Room - Relic", text=json.dumps(save(hasWalljump=False, hasDoubleJump=False, hasHarpoonDash=False))).stdout
    check("the Far Fields scroll needs only cloak and dash", "REACHABLE" in scroll.split("\n")[0], scroll)
    oil = lambda n: items(save(nailUpgrades=3, bag={"Pale_Oil": n}))["Pinmaster Plinney: Pale Steel Needle"]
    check("one Pale Oil short: get that first", oil(0)["c"] == "after" and "Pale Oil" in oil(0)["v"] and oil(1)["c"] == "reach", (oil(0)["v"], oil(1)["v"]))
    act3 = dict(blackThreadWorld=True, hasSuperJump=True, hasNeedolinMemoryPowerup=True)
    expect("12 Void Masses in reach", items(quests("Destroy Thread Cores", **act3)), "Dark Hearts - Mask Shard", "wish")
    expect("Verdania shut", items(save(**act3)), "Conjoined Heart", "after", text="Simple Key")
    prince = save(**act3, UnlockedDustCage=True)
    expect("Verdania open", items(prince), "Conjoined Heart", "reach")


def wish_list():
    # The wish list itself: every place is on the map, every quest name is used once
    data = json.load(open(f"{ROOT}/logic/wishes.json"))["wishes"]; names = [i for w in data for i in w["ids"]]
    check("each quest in one wish", len(names) == len(set(names)), sorted(n for n in names if names.count(n) > 1))
    loc = json.load(gzip.open(os.environ["SSMAP_DATA"] + "/geo.json.gz"))["loc"]
    lost = [p.get("n") or p["check"] for w in data for p in w["parts"] + w.get("first", []) if (p.get("n") or p["check"]) not in loc]
    check("every part has a place, but for the Bell Eater's and Hatchery Rock's, which the map doesn't draw", lost == ["Boss: Bell Eater", "Hatchery Rock's treasure"], lost)


def sea():
    stays = items(save())
    # Sea of Sorrow: pins, but never a verdict or a route the logic can't back
    bay = quests("Bay Gull Eggs", "Courier Bay Access Pt2", over=("Bay Donation 1", "Courier Bay Access"), blackThreadWorld=True, bayIntroSequenceCompleted=True, bag={"Bay Gull Egg": 1})
    bay["sceneData"]["persistentBools"]["serializedList"] = [{"SceneName": "Bay_02", "ID": "Collectable Item Pickup Egg (4)", "Value": True}]
    got, w = items(bay), wishes(bay)
    check("bay wishes: states", {n: w.get(n, {}).get("state") for n in ("Egg Gathering", "Mercy for the Scoured", "Retrieve Squib Jigs", "The Forgotten Sea", "Sea of Sorrow")} ==
          {"Egg Gathering": "open", "Mercy for the Scoured": "done", "Retrieve Squib Jigs": "offered", "The Forgotten Sea": "open", "Sea of Sorrow": "later"}, sorted(w))
    # In the game's files, but on no board and given by nobody (1.1.33502, Noah's report 2026-12-31)
    check("no wish the game never offers", "Rebuilding the Bay" not in wishes(quests(over=("Bay Donation 1",), bayIntroSequenceCompleted=True, defeatedBayTownAssault=True)), "it is listed")
    check("bay wishes: 1 of 6 eggs", w.get("Egg Gathering", {}).get("n") == 1 and got.get("Groll Egg #5", {}).get("c") == "taken", w.get("Egg Gathering"))
    check("Reeler's Rite: not called on offer before Scratch offers it", w.get("Reeler's Rite", {}).get("state") == "later", w.get("Reeler's Rite"))
    egg = got.get("Groll Egg #2", {}); check("bay: a pin and no route", egg.get("c") == "noroute" and egg["at"][2] == "exact" and "route" not in egg, egg)
    check("bay: handed in at Bellhart, with a route", got.get("Hand in: The Forgotten Sea", {}).get("c") == "reach", got.get("Hand in: The Forgotten Sea"))
    check("bay never found: no pins there", not any(i["c"] == "noroute" for i in stays.values()), [n for n, i in stays.items() if i["c"] == "noroute"])


def odd_routes(d):
    """What breaks a rule that every route keeps: one for all that can be had and for nothing else, from the last bench, each leg on from the one before."""
    bench, odd = d["save"]["bench"]["scene"], []
    for i in d["items"]:
        if i["c"] in ("accept", "after") and (i["scene"] or "").startswith("Bay_") and "route" not in i: continue                # Sea of Sorrow: a pin and no route, whatever comes first
        r = i.get("route") or {"legs": [], "notes": []}; legs = [l["steps"] for l in r["legs"]]
        if (i["c"] in ("reach", "tricky", "after", "accept", "wish")) != (bool(legs) and all(legs)): odd.append((i["n"], i["c"], f"{len(legs)} legs")); continue
        if not legs or any("this path starts where" in n or "that part starts where" in n for n in r["notes"]): continue        # it says so itself
        at = bench
        for l in legs:
            first = next(s["scene"] for s in l if s["t"] != "fight")
            if first != at: odd.append((i["n"], f"starts in {first}, not {at}"))
            at = l[-1]["scene"]
    return odd


def routes():
    for name, s in (("mid Act 2", save()), ("Act 3", save(BoneBottomShopKeepLeft=True, blackThreadWorld=True)), ("another bench", save(respawnScene="Song_Enclave", blackThreadWorld=True))):
        odd = odd_routes(page_data(s)); check(f"every route sound: {name}", not odd, odd[:5])
    steps = lambda s, n: [x["text"] for l in items(s)[n]["route"]["legs"] for x in l["steps"] if x["t"] == "fight"]
    got = steps(save(), "Bell Beast - Silk Heart"); check("a boss on the way is a step", "Bell Beast" in got, got)
    n = "Bellshrine of Deep Docks"; got = steps(save(), n), steps(save(defeatedLace1=True), n); check("a beaten one is not", "Lace (Deep Docks)" in got[0] and "Lace (Deep Docks)" not in got[1], got)


def verdict_cli(s, n):
    """ss-check.py's first line on one location, for what the map doesn't pin."""
    return tool(f"{ROOT}/ss-check.py", n, text=json.dumps(s)).stdout.split("\n")[0]


def fallen_tower():
    # Act 3's rubble shuts the Terminus off from Lace's tower and the old Cradle (Noah's report 2026-12-31)
    kit = dict(respawnScene="Bellway_City", scenesVisited=["Tut_01", "Bonetown", "Bellway_City", "Tube_Hub", "Song_Tower_01"], defeatedLaceTower=True, defeatedCogworkDancers=True, UnlockedCityBellwayTube=True, hasSuperJump=True, HasMelodyConductor=True, HasMelodyLibrarian=True,
               HasMelodyArchitect=True, UnlockedSongTube=True, UnlockedEnclaveTube=True, bag={"Cog Heart Pieces": 3})
    scenes = lambda s: [x["scene"] for l in items(s)["Wake the Second Sentinel"]["route"]["legs"] for x in l["steps"]]
    two, three = scenes(save(**kit)), scenes(save(**kit, blackThreadWorld=True))
    check("Act 2: through Lace's tower", "Song_Tower_01" in two, two); check("Act 3: not through Lace's tower", "Song_Tower_01" not in three and three[-1] == "Cog_10", three)
    # Act 3 comes by the snare, which finishes another quest than the one that sent Hornet up
    snare = wishes(quests("Citadel Ascent Silk Defeat", over=("Silk Defeat Snare",), blackThreadWorld=True)).get("Pale Monarch", {}); check("Grand Mother Silk snared: Pale Monarch done", snare.get("state") == "done" and snare["n"] == 1, snare)


def abyss():
    # The bell takes Hornet down once, then only with the Everbloom (Noah's save failed the selftest, 2026-12-31)
    kit = dict(blackThreadWorld=True, UnlockedDocksStation=True, defeatedLace1=True); soar = "Silk Soar"; cache = "The Abyss - Shell Shard Cache #1"
    down = items(save(**kit)); expect("Act 3 begun, the key not fetched yet", down, soar, "reach"); expect("no Everbloom", down, "The last dive", "after", text="Everbloom")
    up = dict(kit, hasSuperJump=True, completedAbyssAscent=True)
    v = lambda *bag: verdict_cli(save(bag={b: 1 for b in bag}, **up), cache)
    check("back up, no Everbloom: the Abyss is shut", "REACHABLE" not in v() and "Everbloom" in v(), v()); check("back up, with the Everbloom: open", "REACHABLE" in v("White Flower"), v("White Flower"))
    # Three of the 30 fleas have flags of their own, and the basement under Shellwood is entered by a way only opened from inside
    egg = "Egg of Flealia"; fleas = {f"SavedFlea_{i}": True for i in range(27)} | dict(CaravanTroupeLocation=3)
    check("27 fleas: no egg", "REACHABLE" not in verdict_cli(save(**fleas), egg), verdict_cli(save(**fleas), egg))
    fleas |= dict(CaravanLechSaved=True, tamedGiantFlea=True, MetTroupeHunterWild=True); check("with Kratt, the Huge Flea and Vog: 30", "REACHABLE" in verdict_cli(save(**fleas), egg), verdict_cli(save(**fleas), egg))
    keelal = "Relic: Weaver Effigy (Keelal, Shellwood)"; s = save(); check("basement roof whole: no way in", "REACHABLE" not in verdict_cli(s, keelal), verdict_cli(s, keelal))
    s["sceneData"]["persistentBools"]["serializedList"] = [{"SceneName": "Mosstown_03", "ID": "Shellwood Twig Wall", "Value": True}]; check("basement roof broken: a way in", "REACHABLE" in verdict_cli(s, keelal), verdict_cli(s, keelal))


def last_bench():
    # Resting in the basement under Shellwood, come in by the witch's chapel: the logic has no way in, but that is where routes start
    for scene in ("Shellwood_25b", "Shellwood_25"):
        d = page_data(save(respawnScene=scene, blackThreadWorld=True)); odd = odd_routes(d); check(f"routes start from {scene}", not odd and any(i.get("route") for i in d["items"]), odd[:5])
    # Two songs, two flags (EN_UI: INV_NAME_SKILL_MEMORY_MELODY, INV_NAME_SKILL_BELLBEAST_MELODY)
    one = items(save(blackThreadWorld=True, UnlockedFastTravelTeleport=True)); expect("Beastling Call learnt", one, "Beastling Call", "taken"); check("and not the Elegy", one["Elegy of the Deep"]["c"] != "taken", one["Elegy of the Deep"]["v"])
    expect("Elegy learnt", items(save(blackThreadWorld=True, hasNeedolinMemoryPowerup=True)), "Elegy of the Deep", "taken")


def completion():
    """What the Completion tab says is had and left, by the game's own sum."""
    got = lambda **kw: {r["name"]: r for r in page_data(save(**kw))["done"]["rows"]}
    a = got(tools=("Compass", "WebShot Forge", "Extractor", "Silk Snare", "Mosscreep Tool 2"), heartPieces=3, silkSpoolParts=1, ToolKitUpgrades=2)
    check("parts of the 100%", sum(r["of"] for r in a.values()) == 100, a)
    check("tools: a repaired Silkshot and an upgrade count once, the phial and the snare don't", a["Tools"]["n"] == 3 and len(a["Tools"]["left"]) == 48, a["Tools"])
    def claws(*tools):
        s = save(tools=tools); s["playerData"]["Tools"]["savedData"][0]["Data"]["IsHidden"] = True
        return {r["name"]: r for r in page_data(s)["done"]["rows"]}["Tools"]["n"]
    check("a tool handed over for a better one counts again once that is back", (claws("Curve Claws"), claws("Curve Claws", "Curve Claws Upgraded")) == (0, 1), "it doesn't")
    check("masks and spool", [(a[k]["n"], a[k]["part"]) for k in ("Masks", "Spool")] == [(1, 3), (3, 1)], a)
    check("a complete part lists nothing", got(silkRegenMax=3)["Silk Hearts"]["left"] == [], "it does"); check("kits", a["Crafting Kits and Tool Pouches"]["n"] == 2, a)
    check("abilities the game doesn't count are left out", not {"Faydown Cloak", "Drifter's Cloak"} & set(got(hasDoubleJump=False, hasBrolly=False)["Abilities"]["left"]), "listed")


def hunters_journal():
    """What the journal says is full, where the rest is hunted, and what else would fill it. Counts and places: logic/journal.json, from the game's files."""
    kills = lambda **k: {"EnemyJournalKillData": {"list": [{"Name": n.replace("_", " "), "Record": {"Kills": v}} for n, v in k.items()]}}
    def log(**kw): d = page_data(save(**kw)); return d, {e["name"]: e for e in d["journal"]}, {i["n"]: i for i in d["items"]}
    d, j, _ = log(**kills(Rock_Roller=3, Bone_Roller=29)); row = next(m for m in d["done"]["more"] if m["name"] == "Hunter's Journal")
    check("258 entries asked for, none full by one the game doesn't ask for", (row["n"], row["of"], len(j)) == (0, 258, 265), row)
    check("one kill short is not full, and is hunted somewhere", not j["Mawling"]["full"] and j["Mawling"]["spots"], j["Mawling"])
    d, j, _ = log(**kills(Bone_Roller=30)); check("full at the game's number, with no places left", j["Mawling"]["full"] and not j["Mawling"]["spots"], j["Mawling"])
    three = dict(blackThreadWorld=True, hasSuperJump=True); d, j, its = log(**three)
    check("a fight that fills others says so", "Father of the Flame" in j["Wisp"]["by"] and "Wisp" in j["Father of the Flame"]["fills"], j["Wisp"])
    check("a boss the logic knows is its place", j["Father of the Flame"]["spots"] == [["Boss: Father of the Flame", 1]], j["Father of the Flame"]["spots"])
    early = log()[1]; check("only there in Act 3: says so, and not after", early["Cragglite"]["spots"] == [] and early["Plasmified Zango"]["spots"] and not j["Cragglite"].get("later"), early["Cragglite"])
    crab = log(roofCrabDefeated=True, **three)[1]["Craggler"]["spots"]; check("one that stays dead is gone from its room", j["Craggler"]["spots"] and not crab, (j["Craggler"]["spots"], crab))
    at = lambda **kw: {i["c"] for i in log(**three | kw)[2].values() if i["k"] == "Hunt" and i["area"] == "Pharloom Bay"}
    check("the bay: blocked until found, then no route", (at(), at(bayIntroSequenceCompleted=True)) == ({"blocked"}, {"noroute"}), (at(), at(bayIntroSequenceCompleted=True)))
    check("a room named after a Mask Shard is not one", not any(n.startswith("Hunt: ") for r in d["done"]["rows"] for n in r["left"]), "it is counted")
    check("every place is an item of the map", all(n in its for e in j.values() for n, _ in e["spots"]), "one is missing")


def sound_trips(d):
    """What breaks a rule every suggestion keeps: one to three, of things that can be had now, none twice."""
    its, stops = {i["n"]: i for i in d["items"]}, [s["n"] for t in d["next"] for s in t["stops"]]; odd = [n for n in stops if stops.count(n) > 1]
    odd += [(n, "can't be had") for n in stops if its[n]["c"] not in ("reach", "tricky") or not its[n].get("route")]
    odd += [(n, "no money for it") for n in stops if its[n]["shop"] and its[n]["shop"]["price"] > d["save"]["rosaries"]]
    return odd + ([] if len(d["next"]) <= 3 and all(t["stops"] and any(not s["by"] for s in t["stops"]) for t in d["next"]) else [[t["area"] for t in d["next"]]])


def where_next():
    book = json.load(open(f"{ROOT}/logic/journal.json")); full = {"EnemyJournalKillData": {"list": [{"Name": e["id"], "Record": {"Kills": e["need"]}} for e in book]}}
    trips = lambda **kw: page_data(save(**kw))
    for name, kw in (("mid Act 2", {}), ("Act 3", dict(blackThreadWorld=True, hasSuperJump=True)), ("rich", dict(geo=5000)), ("journal full", full)):
        d = trips(**kw); odd = sound_trips(d); check(f"suggestions sound: {name}", d["next"] and not odd, odd or "none")
    hunts = lambda d: [s["n"] for t in d["next"] for s in t["stops"] if s["n"].startswith("Hunt: ")]
    check("the journal counts, and only while it has something to fill", hunts(trips()) and not hunts(trips(**full)), (hunts(trips()), hunts(trips(**full))))
    here, there = (trips(respawnScene=b, blackThreadWorld=True)["next"][0]["stops"][0]["n"] for b in ("Bonetown", "Song_Enclave")); check("they follow the last bench", here != there, (here, there))


def coverage():
    """The two selftests on one made-up save. The map's asks nothing of the save, so once is enough."""
    text = json.dumps(save())
    for f in ("ss-check.py", "ss-map/ss-map.py"):
        r = tool(f"{ROOT}/{f}", "--selftest", text=text); check(f"{f} --selftest", not r.returncode, (r.stdout + r.stderr)[-600:])


def real():
    """Every kept save: what it holds must be reachable, and its map must draw with sound routes."""
    files = sorted(glob.glob(f"{snapshot.SAVES}/*.json")); texts = [open(f).read() for f in files]
    tests = [POOL.submit(tool, f"{ROOT}/ss-check.py", "--selftest", text=t) for t in texts]; maps = [POOL.submit(draw, t) for t in texts]
    for f, t, m in zip(map(os.path.basename, files), tests, maps):
        r = t.result(); check(f"{f}: all it holds is reachable", not r.returncode, (r.stdout + r.stderr)[-600:])
        try: d = m.result(); odd = odd_routes(d)
        except Exception as e: check(f"{f}: draws", False, e); continue
        check(f"{f}: every route sound", not odd, odd[:5]); bad = through_gates(d); check(f"{f}: no route through a shut gate", not bad, bad[:5]); bad = sound_trips(d); check(f"{f}: suggestions sound", not bad, bad)
        game, ours = d["save"]["pct"], sum(r["n"] for r in [*d["done"]["rows"], d["done"]["sea"]]); check(f"{f}: completion adds up to the game's {game}%", ours == game, ours)
    HERE.log.append((True, f"{len(files)} real saves"))


GROUPS = {g.__name__: g for g in (shops, flags, one_way_wall, wrong_side, far_gates, act3_walls, church, library, flea_caravan, green_prince, souls, wish_parts, log_icons, wish_states, cursed, sentinel, counted, wish_list, sea, routes, fallen_tower, abyss, last_bench, completion, hunters_journal, where_next, coverage, real)}


def run(group):
    """(name, seconds, [(ok, line)]). A group that breaks fails by itself; the others still report."""
    HERE.log, t = [], time.monotonic()
    try: group()
    except Exception: check(f"{group.__name__} broke off", False, traceback.format_exc())
    return group.__name__, time.monotonic() - t, HERE.log


def main(names):
    if bad := set(names) - set(GROUPS): sys.exit(f"no group {', '.join(bad)}; there are: {', '.join(GROUPS)}")
    todo, failed = [GROUPS[n] for n in names or GROUPS], []
    with ThreadPoolExecutor(len(todo)) as groups:
        for name, took, log in groups.map(run, todo):
            print(f"--- {name}: {len(log)} in {took:.0f} s", *(l for _, l in log), sep="\n", flush=True); failed += [l for ok, l in log if not ok]
    print(f"\n{len(failed)} failed", *failed, sep="\n"); return bool(failed)


def page(chromium, out):
    """A save file in the game's format, through ss-map.sh, then the page clicked through."""
    os.makedirs(out, exist_ok=True)
    s = save(tools=("Compass", "Straight Pin", "Shakra Ring", "Sting Shard", "Curve Claws", "Lava Charm", "Bell Bind", "Poison Pouch"),
             bag={"Tool Metal": 1, "Snare Soul Swamp Bug": 1}, QuestCompletionData={"savedData": [{"Name": "Soul Snare", "Data": {"IsAccepted": True, "IsCompleted": False}}]}, SeenFleaCaravan=True, CaravanTroupeLocation=2, GreenPrinceLocation=3, UnlockedDustCage=True, **{k: True for k in ("bellShrineBoneForest", "bellShrineWilds", "defeatedBellBeast", "defeatedLace1", "PurchasedForgeToolKit", *BOUGHT,
                 "MerchantEnclaveShellFragment", "MerchantEnclaveSpoolPiece", "PurchasedBelltownSpoolSegment", "purchasedGrindleSpoolPiece", "purchasedGrindleToolKit", "wardBossDefeated", "PurchasedArchitectToolKit")})
    hexkey = KEY.encode().hex()
    body = subprocess.run(["openssl", "enc", "-aes-256-ecb", "-K", hexkey], input=json.dumps(s).encode(), capture_output=True, check=True).stdout
    text = base64.b64encode(body); n, size = len(text), bytearray()
    while n >= 128: size.append(n & 127 | 128); n >>= 7
    size.append(n)
    game = f"{out}/config/unity3d/Team Cherry/Hollow Knight Silksong"   # two Steam accounts: the one played last is drawn
    for account, data, age in ("1", b"an older save", 60), ("2", bytes(22) + size + text + b"\x0b", 0):
        os.makedirs(f"{game}/{account}", exist_ok=True)
        with open(f"{game}/{account}/user1.dat", "wb") as f: f.write(data)
        os.utime(f"{game}/{account}/user1.dat", (time.time() - age,) * 2)
    env = {k: v for k, v in os.environ.items() if k != "SSMAP_SAVE"} | {"XDG_CONFIG_HOME": f"{out}/config", "SSMAP_OUT": f"{out}/page.html", "SSMAP_CLAUDE_CWD": "/tmp/ssmap-checkout"}
    subprocess.run(["bash", f"{ROOT}/ss-map.sh"], env=env, check=True)
    sys.exit(subprocess.run([sys.executable, f"{ROOT}/ss-map/ui-check.py", chromium, f"{out}/page.html", out]).returncode)


if __name__ == "__main__":
    os.nice(10)                                              # it takes every core: leave them to a running game first
    if sys.argv[1:2] == ["--page"]: page(*sys.argv[2:4])
    sys.exit(main(sys.argv[1:]))
