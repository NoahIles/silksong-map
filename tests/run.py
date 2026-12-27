#!/usr/bin/env python3
"""tests/run.py: verdicts on made-up saves, then both selftests on every real save kept by tests/snapshot.py (none in CI).

  SSMAP_DATA=$(nix build --no-link --print-out-paths .#data) python3 tests/run.py
  run.py --page <chromium> <out dir>   instead: draw a made-up save through ss-map.sh and click through it (ui-check.py)

SSMAP_ROOT points the verdict tests at another checkout, to see them fail there."""
import base64, glob, json, os, subprocess, sys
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


def items(s):
    r = subprocess.run([sys.executable, "-I", f"{ROOT}/ss-map/ss-map.py", "--json"], input=json.dumps(s), capture_output=True, text=True)
    if r.returncode: sys.exit(r.stderr)
    return {i["n"]: i for i in json.loads(r.stdout)["items"]}


def caravan(**pd):
    r = subprocess.run([sys.executable, "-I", f"{ROOT}/ss-map/ss-map.py", "--json"], input=json.dumps(save(**pd)), capture_output=True, text=True)
    if r.returncode: sys.exit(r.stderr)
    return json.loads(r.stdout).get("caravan")


def verdicts():
    failed = []
    def check(name, ok, got):
        print("PASS" if ok else "FAIL", name, "" if ok else f"-> {got}")
        if not ok: failed.append(name)
    def expect(name, its, item, c, scene=None, text=""):
        i = its[item]
        check(f"{name}: {item}", i["c"] == c and scene in (None, i["scene"]) and text in i["v"], (i["c"], i["v"], i["scene"]))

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
    # The one-way wall in Coral_32: from below, the route must not go up through it until the save says it is broken
    def up(s):
        r = subprocess.run([sys.executable, "-I", f"{ROOT}/ss-check.py", "East Bench - Simple Key"],
                           input=json.dumps(s), capture_output=True, text=True)
        if r.returncode: sys.exit(r.stderr)
        return r.stdout
    step = "Pre Last Judge Room > Sands of Karak Elevator"
    at = save(respawnScene="Coral_Judge_Arena")
    shut = up(at)
    check("one-way wall unbroken: route goes round", step not in shut and "path: Last Judge Arena >" in shut, shut)
    at["sceneData"]["persistentBools"]["serializedList"] = [{"SceneName": "Coral_32", "ID": "Coral Crust Wall Tall", "Value": True}]
    broken = up(at)
    check("one-way wall broken: route goes up", step in broken, broken)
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
    # The Flea Caravan's pin follows the save, and isn't shown before the player has met it
    check("caravan not met: no pin", caravan(CaravanTroupeLocation=0) is None, caravan(CaravanTroupeLocation=0))
    for n, area in enumerate(("The Marrow", "Greymoor", "Blasted Steps", "Fleatopia")):
        got = caravan(SeenFleaCaravan=True, CaravanTroupeLocation=n); check(f"caravan at {area}", got and got["area"] == area and len(got["at"]) == 2, got)
    # The parts of Silk and Soul are shown while the wish is on, by what the bag holds
    souls = ("Seeker's Soul", "Hermit's Soul", "Maiden's Soul")
    def wish(done): return {"QuestCompletionData": {"savedData": [{"Name": "Soul Snare", "Data": {"IsAccepted": True, "IsCompleted": done}}]}}
    check("wish not met: no souls, Snare Setter is a tool", not any(n in stays for n in souls) and stays["Snare Setter"]["k"] == "Tool", stays["Snare Setter"]["k"])
    for name, its in (("accepted", items(save(**wish(False), bag={"Snare Soul Swamp Bug": 1}))), ("a soul in the bag, not accepted", items(save(bag={"Snare Soul Swamp Bug": 1})))):
        check(f"wish {name}: four quest items", sorted(n for n, i in its.items() if i["k"] == "Quest item") == sorted((*souls, "Snare Setter")), name)
        expect(f"wish {name}", its, "Seeker's Soul", "taken"); expect(f"wish {name}", its, "Hermit's Soul", "reach", "Belltown_basement_03"); expect(f"wish {name}", its, "Maiden's Soul", "reach", "Bonetown")
    over = items(save(**wish(True)))
    check("wish done: souls gone, Snare Setter taken", not any(n in over for n in souls) and over["Snare Setter"]["c"] == "taken", over["Snare Setter"]["c"])
    return failed


def real():
    failed = []
    for f in sorted(glob.glob(f"{snapshot.SAVES}/*.json")):
        text = open(f).read()
        for cmd in ([f"{ROOT}/ss-check.py"], ["-I", f"{ROOT}/ss-map/ss-map.py"]):
            r = subprocess.run([sys.executable, *cmd, "--selftest"], input=text, capture_output=True, text=True)
            if r.returncode: failed.append(f); print("FAIL", os.path.basename(f), cmd[-1].rsplit("/")[-1], (r.stdout + r.stderr)[-600:])
    print(f"selftests on {len(glob.glob(snapshot.SAVES + '/*.json'))} real saves: {len(set(failed))} failing")
    return failed


def page(chromium, out):
    """A save file in the game's format, through ss-map.sh, then the page clicked through."""
    os.makedirs(out, exist_ok=True)
    s = save(tools=("Compass", "Straight Pin", "Shakra Ring", "Sting Shard", "Curve Claws", "Lava Charm", "Bell Bind", "Poison Pouch"),
             bag={"Tool Metal": 1, "Snare Soul Swamp Bug": 1}, SeenFleaCaravan=True, CaravanTroupeLocation=2, **{k: True for k in ("bellShrineBoneForest", "bellShrineWilds", "defeatedBellBeast", "defeatedLace1", "PurchasedForgeToolKit", *BOUGHT,
                 "MerchantEnclaveShellFragment", "MerchantEnclaveSpoolPiece", "PurchasedBelltownSpoolSegment", "purchasedGrindleSpoolPiece", "purchasedGrindleToolKit", "wardBossDefeated", "PurchasedArchitectToolKit")})
    hexkey = KEY.encode().hex()
    body = subprocess.run(["openssl", "enc", "-aes-256-ecb", "-K", hexkey], input=json.dumps(s).encode(), capture_output=True, check=True).stdout
    text = base64.b64encode(body); n, size = len(text), bytearray()
    while n >= 128: size.append(n & 127 | 128); n >>= 7
    size.append(n)
    with open(f"{out}/user1.dat", "wb") as f: f.write(bytes(22) + size + text + b"\x0b")
    env = os.environ | {"SSMAP_SAVE": f"{out}/user1.dat", "SSMAP_OUT": f"{out}/page.html", "SSMAP_CLAUDE_CWD": "/tmp/ssmap-checkout"}
    subprocess.run(["bash", f"{ROOT}/ss-map.sh"], env=env, check=True)
    sys.exit(subprocess.run([sys.executable, f"{ROOT}/ss-map/ui-check.py", chromium, f"{out}/page.html", out]).returncode)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--page"]: page(*sys.argv[2:4])
    sys.exit(bool(verdicts() + real()))
