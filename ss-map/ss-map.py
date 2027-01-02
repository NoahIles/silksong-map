#!/usr/bin/env python3
"""Interactive Silksong map from a save: one self-contained HTML file, no network, no server.

  ss-save.sh | ss-map.py <out.html>      (save JSON on stdin, like ss-check.py; ../ss-map.sh does it all)

Verdicts and paths are ss-check.py's. Positions are geo.json.gz's (ss-map-build.py). Each step and pin says
how its place is known, and the page draws anything else than `exact` as a guess.
"""
import base64, collections, glob, gzip, importlib.util, json, os, re, subprocess, sys, urllib.parse

HERE = os.path.dirname(os.path.realpath(__file__))
spec = importlib.util.spec_from_file_location("sscheck", f"{HERE}/../ss-check.py"); C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
DATA = os.environ["SSMAP_DATA"]                              # art, room outlines and js traced from the game: built by package.nix, never committed
GEO = json.load(gzip.open(f"{DATA}/geo.json.gz"))
G, P = C.G, C.P
BOOK = json.load(open(f"{HERE}/../logic/journal.json"))      # the Hunter's Journal: ss-journal.py
HUNT = {}                                                    # "Hunt: a room" -> [(entry, how many of it are there now)], for the entries not full yet
# Entries a fight doesn't fill. From the game's MaggotRegion, RangeAttacker and Saltspore.
HOW_TO = {"Maggots": "Set off an explosion or lightning in water with maggots in it, in any area: each one counts as several.",
          **dict.fromkeys(("Sand Centipede", "Centipede Trap"), "Your needle doesn't count: it takes an explosion, or a tool that shreds, while it is out of the ground."), "Saltspore": "Counts when you set it off.", "Void Tendrils": "Look at them, in the Abyss."}


def book():
    """Adds to each entry: n (kills had), full, by (the fights that would fill it too), later (every place of it waits for Act 3). Fills HUNT, and makes each of its rooms a place to go to."""
    box, rooms = {k.lower(): (k, v) for k, v in GEO["boxes"].items()}, collections.defaultdict(list)
    for r, s in GEO["rooms"].items():
        if s and not r.startswith(("fast-travel/", "wish-menus/", "flea-caravan/")): rooms[s.lower()].append(r)
    bosses = {n.removeprefix("Boss: "): n for n in C.CHECKS if n.startswith("Boss: ")}
    for e in BOOK: e["n"] = C.KILLS.get(e["id"], 0); e["full"] = e["n"] >= e["need"]; e["by"] = []
    byid = {e["id"]: e for e in BOOK}
    for e in BOOK:
        if not e["full"]:
            for o in e.get("with", ()): byid[o]["by"].append(e["id"])
    now, names = collections.defaultdict(list), {}
    for e in BOOK:
        if e["full"]: continue
        b = bosses.get(e["name"]); e["boss"] = b if b and not C.taken(b) else None
        if e["boss"]: continue                               # the logic knows the fight itself: better than its room
        here = {s: k for s, l in e["rooms"].items() if (k := sum(n for n, on in l if all(map(C.cond, on))))}
        e["later"] = not here and C.ACT < 3 and any(all(C.cond(c) or c == "flag:blackThreadWorld" for c in on) for l in e["rooms"].values() for _, on in l)
        if e["id"] != "Maggots":
            for s, k in here.items(): now[s].append((e["id"], k))
    for s, l in now.items():
        rs, (scene, b) = rooms.get(s, []), box.get(s, (None, None))
        name = f"{G['rooms'][rs[0]]} ({GEO['rooms'][rs[0]]})" if rs else (scene or s).replace("_", " ").title()
        n = f"Hunt: {name}"; HUNT[n] = l; scene = scene or (rs and GEO["rooms"][rs[0]]) or s
        C.CHECKS[n] = [(node, [[]], "") for r in rs for node in C.NODES.get(r, ())] or [(scene + C.SEA, [[]], "")]
        door = next((p for r in rs for k, p in GEO["ports"].items() if k.split("@")[0] == r and p[2] is not None), None)
        GEO["loc"][n] = [scene, round(b[0] + b[2] / 2, 1), round(b[1] + b[3] / 2, 1), "room"] if b else [scene, *door[2:4], "door"] if door else None
        if not GEO["loc"][n]: del GEO["loc"][n]; G["locations"][n] = {"scene": scene}


book()
C.start_at({r for r, s in GEO["rooms"].items() if s == C.P["respawnScene"]})
C.SCENE.update({r: s for r, s in GEO["rooms"].items() if s}); C.still_shut()

KINDS = [  # kind, icon (file in art/pins), shown at first, name pattern
 ("New wish", "Lore", 1, r"^Accept: "), ("Quest item", "Wish", 1, r"^Hand in: "),       # the parts of a wish are quest items while it is on: see items()
 ("Silk Heart", "Silk Hearts", 1, r"Silk Heart$"), ("Mask Shard", "Mask Shards", 1, r"Mask Shard"), ("Spool Fragment", "Spool Fragments", 1, r"Spool Fragment"),
 ("Melody", "Conductor Melody", 1, r"Melody$"), ("Memory Locket", "Memory Lockets", 1, r"Memory Locket"), ("Crest", "Crests", 1, r"^Crest: "),
 ("Kit or pouch", "Tool Pouch", 1, r"Crafting Kit|Tools? Pouch"), ("Pale Oil", "Pale Oil", 1, r"Pale Oil"),
 ("Needle", "Needle Upgrades", 1, r"^Pinmaster Plinney: "), ("Everbloom", "Everbloom", 1, r"^Everbloom$"),
 ("Crest upgrade", "Crests", 1, r"Vesticrest$|^Evolved Hunter Crest$"),
 ("Ability", "Abilities", 0, "^(%s)$" % "|".join(map(re.escape, ["Silk Soar", "Cling Grip", "Faydown Cloak", "Clawline", "Swift Step", "Drifter's Cloak", "Needolin", "Needle Strike", "Elegy of the Deep", "Beastling Call", "Sylphsong"]))),
 ("Silk Skill", "Skills", 0, "^(Silkspear|Thread Storm|Sharpdart|Rune Rage|Cross Stitch|Pale Nails)$"),
 ("Key", "Keys", 0, r"\bKey\b(?!.*Mask Shard)"), ("Boss", "First Time Kill", 0, r"^Boss: "), ("Lost Flea", "Fleas", 0, r"^(?!.*(?i:bounty|bonus|rosaries)).*Flea\b(?! (Caravan|Brew))"),
 ("Tool", "Red Tools", 0, "^(%s)$" % "|".join(map(re.escape, C.TOOL))), ("Craftmetal", "Craftmetal", 0, r"Craftmetal"), ("Relic", "Relic", 0, r"^Relic: "),
 ("Old Heart", "Hunter Heart", 0, r"^(Hunter's|Pollen|Encrusted|Conjoined) Heart$"), ("Hunt", "Farsight", 0, r"^Hunt: ")]
kind_of = lambda n: KINDS[-1] if n in HUNT else next(  # rooms are named after what lies in them: "... Mask Shard"
    (k for k in KINDS if re.search(k[3], n)), None)
MENUS = ("fast-travel/", "wish-menus/")
title = lambda slug: re.sub(r"\b(And|Of|The|To)\b", lambda m: m[1].lower(), slug.replace("-s-", "'s-").replace("-", " ").title()).replace("'S", "'s")
GENERIC = ("Silk Heart", "Mask Shard", "Spool Fragment", "Memory Locket", "Pale Oil", "Craftmetal")


def subject(n, kind):
    """What the location gives, as the game and the wiki name it."""
    if kind in GENERIC: return kind
    if "Simple Key" in n or "Roachkeeper" in n: return "Simple Key"
    if kind == "Lost Flea": return "Lost Flea"
    if kind == "Kit or pouch": return "Tool Pouch" if "Pouch" in n else "Crafting Kit"
    s = re.sub(r"^(Boss|Crest|Relic|Pinmaster Plinney|[^:]* Shop -)[: ] *| \(.*?\)| at bugs .*", "", n)
    return {"Progressive Claw Mirror": "Claw Mirror"}.get(s, s)


def wiki(s, kind):
    """The item's page on hollowknight.wiki (titles checked against its API, 2026-12-22)."""
    if kind == "Crest": t = f"{s} Crest"
    elif "Vesticrest" in s: t = "Crests"
    else: t = {"Lost Flea": "Flea", "Evolved Hunter Crest": "Hunter Crest", "Arcane Egg": "Arcane Egg (Silksong)",
               "Mask Shard": "Mask Shard (Silksong)", "Simple Key": "Simple Key (Silksong)"}.get(s, s)
    return "https://hollowknight.wiki/w/" + urllib.parse.quote(t.replace(" ", "_"), safe="()_")


def area(room):
    t = title(room.split("/")[0]); return t[0].upper() + t[1:]
RAW = collections.defaultdict(list)
for a, b, r in G["edges"]: RAW[a, b].append((r["raw"], r["dnf"]))
KEY = re.compile(r"^have ((?:[A-Z][\w']* )*Key(?: of \w+)?)$", re.I)
USES = re.compile(r"^(nothing|none|have |unlock )", re.I)


# A requirement's moves, for the table of ways. Anything the player always has (ledge grabs, attacks, swimming) isn't shown.
MOVES = {"proficient-movement": "Precise jumps", "enemy-type-pogo": "Bounce off an enemy", "naked-pogo": "Bounce off something", "drill-crystal-pogo": "Bounce off a crystal", "rosary-cannon-pogo": "Bounce off a rosary cannon",
         "air-bind-stall": "Bind in the air", "heal-stall": "Bind in the air", "enemy-damage-boost": "Take a hit", "damage-boost": "Take a hit", "hazard-respawn": "Let a hazard put you back"}
WHAT = {"switch": "Switch hit", "blockade": "Wall or barrier broken", "logic-point": "Block moved", "lock": "Door unlocked", "bench": "Bench reached", "travel": "Station open"}


def move(a, got):
    """One term as {n: name, i: icon, d: direction, x: times, no: 1 if the save lacks it}, None if it needn't be said."""
    p = a.split(":")
    if p[0] == "event":
        if C.OWNED.get(a): return None
        label, kind, _ = C.EVENT.get(a, ("", "", ""))
        if a in C.SWITCH: return {"n": C.SWITCH[a][0]}
        return {"n": re.sub(r"^Boss: |^[^:]*: | boss fight$", "", label, flags=re.I).strip() + " beaten" if kind in ("boss", "miniboss") else "Fight won" if kind in ("gauntlet", "enemy") else WHAT.get(kind, "Something done first")} | ({} if a in got else {"no": 1})
    if p[0] == "macro" and p[1] == "spike-pogo": return {"n": "Bounce off spikes"}
    if p[0] == "count" and C.COUNT.get(p[1], 0) < int(p[2]): return {"n": f"{p[2]} {p[1].replace('-', ' ')}", "no": 1}
    if p[0] == "mapper" and p[1] in MOVES: return {"n": MOVES[p[1]]}
    item = C.atom(a, 9)[1]
    if not item: return None
    out = {"n": item.removeprefix("Crest: "), "i": item} | ({} if C.HAVE.get(item) else {"no": 1})
    if p[1].endswith("-pogo") or p[1] == "voltvessel-water-pogo": out["n"] += " bounce"
    elif p[1].endswith("-stall"): out["n"] += " in the air"
    elif p[1].endswith("-needle-strike"): out["n"] += " Needle Strike"
    if p[0] == "mapper" and p[2:] and p[2] in ("left", "right", "both"): out["d"] = p[2]
    if p[0] == "mapper" and p[3:] and p[3].isdigit() and int(p[3]) > 1: out["x"] = int(p[3])
    return out


def ways(dnf, got):
    """The ways to meet a requirement, for the page: {all: moves every way needs, any: [{m: moves, no, hard}]}, or None if nothing is asked.

    Ways that take harder tricks than the verdicts allow are left out, and so is a way that only adds to another."""
    key = id(dnf), frozenset(a for c in dnf or [] for a in c if a in got)
    if key not in WAYS: WAYS[key] = _ways(dnf or [], got)
    return WAYS[key]


WAYS = {}
def _ways(dnf, got):
    seen = {a: (0 if a.startswith("event:") else C.atom(a, 9)[0], (m := move(a, got)) and tuple(sorted(m.items()))) for a in {a for c in dnf for a in c}}
    rows = {}                                                # moves -> the easiest tier they do at
    def add(ms, t): rows[ms] = min(t, rows.get(ms, t))
    for clause in dnf:
        tiers = [seen[a][0] for a in clause]
        if None not in tiers and max(tiers, default=0) < 2: add(frozenset(seen[a][1] for a in clause if seen[a][1]), max(tiers, default=0))
    turned = lambda m: tuple(kv for kv in m if kv[0] != "d")
    for ms, t in list(rows.items()):                         # left or right: either will do
        for m in ms:
            if ("d", "left") in m and (o := rows.get(ms - {m} | {tuple(("d", "right") if kv == ("d", "left") else kv for kv in m)})) is not None: add(ms - {m} | {turned(m)}, max(t, o))
    if not rows or frozenset() in rows: return None
    full = {ms: ms | {turned(m) for m in ms} for ms in rows}
    rows = {ms: t for ms, t in rows.items() if not any(o != ms and u <= t and o <= full[ms] for o, u in rows.items())}
    both = frozenset.intersection(*rows) if len(rows) > 1 else frozenset()
    show = lambda ms: sorted(map(dict, ms), key=lambda m: ("i" not in m, m["n"], m.get("d", "")))
    out = [{"m": show(ms - both), "no": sum(("no", 1) in m for m in ms), "hard": t} for ms, t in rows.items()]
    return {"all": show(both), "any": sorted(out, key=lambda r: (r["no"], r["hard"], len(r["m"]), json.dumps(r["m"])))}


def way_out(p):
    """'lower left exit' from a placed port [scene, gate, x, y, how, fx, fy, exits on that side]."""
    _, g, *_, fx, fy, same = p
    side = re.match(r"left|right|top|bot|door", g)
    v = "upper " if fy > .66 else "lower " if fy < .33 else "middle " if same > 1 else ""
    h = "left" if fx < .33 else "right" if fx > .66 else "middle"
    return {"left": v + "left exit", "right": v + "right exit", "top": f"exit at the top, {h}", "bot": f"exit at the bottom, {h}",
            "door": f"doorway, {v}{h}"}.get(side and side[0], "exit")


# How to cross a room whose way on is hidden: (node it is entered at, node it is left from), read from the scene's collision and cover masks.
HOW = {("far-fields/far-fields-bellway#bellway", "far-fields/far-fields-bellway#right-exit-area"):
       "The way right is hidden under the floor. Drop into the open pit right of the Bellway platform and go right through the bells, under the ledge. "
       "Break the blast rock in the floor with a downward attack, float up the shaft on its wind, cross right over the thorns on the platforms, then drop down the next shaft to the exit."}
_L = "whispering-vaults/whispering-vaults-east-to-west#"
HOW[_L + "bottom", _L + "shard"] = ("Come in by a lower door: from the upper hallway the big block is the floor, and it only moves when hit from below. In the lower corridor, hit the hatch in the ceiling "
    "(just left of the middle) with an upward attack, and a ladder drops. Climb to the hidden room above. The big block closes the shaft in its ceiling, just right of the ladder: hit it from below and it shoots up past the upper hallway. "
    "Climb the shaft, cling to the block's right side, climb over its top and go left. The shard is in the glass lamp hanging there: break it.")
HOW[_L + "top", _L + "shard"] = "The big block is up: cling to its right side, climb over its top and go left. The shard is in the glass lamp hanging there: break it."
if not C.done("Bone_East_11", "Bone East 11 Cross Over Group"):
    _F = "far-fields/far-fields-upper-shaft#"
    HOW[_F + "left-march-bridge-room", _F + "right-march-bridge-room"] = ("Hit the lever just inside: it opens the gates at both ends and puts the bridge across the shaft, for good. "
        "From the shaft itself the gates stay shut, so this is the way in until then.")


def steps_of(nodes, final, item, got):
    """Turns a node path into numbered steps: go (a door), ride, fight, get."""
    rooms = []                                              # [(room id, [clauses], [raw requirements])]
    for i, (n, clause) in enumerate(nodes):
        r = n.split("#")[0]
        if not rooms or rooms[-1]["id"] != r: rooms.append({"id": r, "ev": set(), "uses": [], "keys": [], "first": n})
        rooms[-1]["last"] = n
        if clause:                                          # met on the way in, or inside this room
            rooms[-1]["ev"] |= clause[0]
            if nodes[i - 1][0].split("#")[0] == r:
                rooms[-1]["keys"] += [m[1] for x, _ in RAW[nodes[i - 1][0], n] if (m := KEY.match(x))]
                rooms[-1]["uses"] += [y for x, dnf in RAW[nodes[i - 1][0], n] if x and not USES.match(x) and (y := ways(dnf, got)) and y not in rooms[-1]["uses"]]
    if rooms[-1]["id"].startswith("wish-menus/") and rooms[1:]: rooms[-2]["ev"] |= rooms.pop()["ev"]      # a wish board: the step is in the room it hangs in
    rooms[-1]["ev"] |= set(final)
    out, seen = [], set()
    def fights(r):
        for name, where in C.fights_for(r["ev"]):
            if name in seen: continue
            seen.add(name); l = GEO["loc"].get(name) or (GEO["loc"].get(name.replace(" (may be done already)", "")))
            scene = GEO["rooms"].get(where)
            out.append({"t": "fight", "text": name.removeprefix("Boss: "), "elsewhere": where != r["id"], "scene": scene, "area": area(where), "at": l[1:] if l else None})
    prev_in = None
    for r, nx in zip(rooms, rooms[1:] + [None]):
        if r["id"].startswith(MENUS): continue
        scene = GEO["rooms"].get(r["id"])
        for key in r["keys"]:
            *at, s, bid, flag = GEO["locks"].get((scene or "").lower(), (None, None, None))
            if s and ((bid and C.done(s, bid)) or (flag and C.g(flag))): continue     # already open
            out.append({"t": "use", "text": f"Use {key} on the lock", "scene": scene, "area": area(r["id"]), "at": at or None})
        fights(r)
        base = {"scene": scene, "room": G["rooms"][r["id"]], "area": area(r["id"]), "in": prev_in, "uses": r["uses"], "how": HOW.get((r["first"], r["last"]))}
        prev_in = None
        if nx is None:
            l = GEO["loc"].get(item)
            out.append({**base, "t": "do" if item in DO else "get", "text": DO.get(item, item), "at": l[1:] if l else None}); continue
        if nx["id"].startswith(MENUS):
            to = rooms[rooms.index(nx) + 1]; s2 = GEO["rooms"].get(to["id"]); kind = nx["id"].split("/")[1].replace("-menu", "")
            at_map = {"Bellway_01": "Bonetown", "Belltown_basement": "Belltown"}                        # stations the map draws in their parent room
            pin = lambda s, r: next(([p[1], p[2], "exact"] for p in GEO["pins"] if p[0] == kind.replace("flea-", "") and s and p[3].startswith(at_map.get(s, s))), None)
            a, b = pin(scene, r), pin(s2, to)
            name = {"bellway": "Bellway", "ventrica": "Ventrica"}.get(kind, G["rooms"][nx["id"]])
            out.append({**base, "t": "ride", "text": (f"Take the {name} to " if kind in ("bellway", "ventrica", "flea-caravan") else f"{name}, to ") + (GEO["stations"].get(s2) or area(to["id"])), "at": a, "to": b}); prev_in = b; continue
        ports = GEO["edges"].get(r["last"] + ">" + nx["first"]) or [[None, None]]
        a, b = (GEO["ports"].get(x) for x in ports[0])
        at, to = (p[2:5] if p and p[2] is not None else None for p in (a, b))
        out.append({**base, "t": "go", "text": f"Take the {way_out(a)}" if a else "Go on to the next room (exit not placed)", "at": at, "to": to,
                    "next": area(nx["id"]) if area(nx["id"]) != area(r["id"]) else None, "ways": len(ports)}); prev_in = to
    return out


def route(name, text, node, st, w):
    """Legs from the last bench: what has to be fetched first, nearest first, then the target."""
    start_room = {r for r, s in GEO["rooms"].items() if s == P["respawnScene"]}
    bench = [e[3] for e in G["events"] if e[2] == "bench" and e[3].split("#")[0] in start_room]
    start = [n for n in st[0] if n in bench] or [n for n in st[0] if n.split("#")[0] in start_room]
    first = [x for x in re.sub(r"^AFTER | \(TRICKY\)$", "", text).split(", ")] if text.startswith("AFTER") else []
    legs, have, notes = [], set(), []
    if "other pickups" in first: first = []; notes.append("Needs other pickups the checker can't name.")
    def leg(target, state, start):
        n = w.can(lambda w: w.checks[target], state)
        if not n: return None
        nodes = C.walk(n, state, w, start)
        final = next((c[0] for nd, cl in w.checks[target] if nd == n for c in cl if c[0] <= state[1] and c[1] <= state[2]), ())
        return {"to": target, "ok": not start or nodes[0][0] in start, "steps": steps_of(nodes, final, target, state[1]), "shut": C.forced(nodes, state[2]), "n": len(nodes), "node": n}
    keys = [n for n in w.checks if "Simple Key" in n and not C.taken(n)]
    more = {i: [n for n in w.checks if rx.search(n) and not C.taken(n)] for i, rx in C.MORE.items()}
    while first:
        now = w.reach(extra=have)
        opts = [(l["n"], f, l) for f in first for t in {"Simple Key": keys, **more}.get(f, [f]) if (l := leg(t, now, start))]
        if not opts: notes.append("No order found for: " + ", ".join(first)); break
        _, f, l = min(opts, key=lambda o: o[:2]); legs.append(l); first.remove(f); start = [l["node"]]
        have |= {f, *C.DOORS} if f == "Simple Key" else {f}
    now = w.reach(extra=have); last = leg(name, now, start) or leg(name, st, start)
    if last: legs.append(last)
    if not start_room: notes.append("The logic has no room for your last bench; this path starts where the game does.")
    elif any(not l["ok"] for l in legs): notes.append("No way found from the previous stop: that part starts where the game does.")
    for room in dict.fromkeys(r for l in legs for r in l["shut"]): notes.append(f"A gate or wall in {G['rooms'][room]} only opens from its other side, and no way round it was found.")
    for l in legs: del l["node"], l["n"], l["shut"]
    return {"legs": legs, "notes": notes}


# What the route can't say about the last room, read from that scene's collision and cover masks.
TIPS = {"Flea: The Slab - Bellway": "No wall to break: it's in a hidden room, covered until you're inside. From the station go to the right end "
        "of the room, climb the narrow shaft up (Cling Grip, Faydown Cloak), then go left."}


TIPS |= {"Seeker's Soul": "Lying in the shack left of Groal the Great's arena in Bilewater.",
         "Hermit's Soul": "Given by the Bell Hermit, in the tunnels under Bellhart.", "Maiden's Soul": "Given by the Chapel Maid, at the left of Bone Bottom.",
         "Snare Setter": "The Weaver tool the Caretaker needs as the base of the trap."}
SOULS = ("Seeker's Soul", "Hermit's Soul", "Maiden's Soul")

PART = {}                                                    # part -> [(wish, part)], of the wishes not finished yet
for w in C.WISHES:
    w["state"], w["why"] = C.standing(w)
    w["n"], w["of"] = C.tally(w)
    if w["state"] in ("open", "offered", "later"):
        for p in w["parts"]: PART.setdefault(p["n"], []).append((w, p))
    if w["state"] == "later":
        for p in w["first"]: PART[p["n"]] = [(w, p | {"free": True})]
for n in C.WISH:                                             # a reward waits for its wish like a part does (the Second Sentinel's gate only opens for the wish)
    if n not in PART and (w := C.held(n)): PART[n] = [(w, {"check": n})]
DO = {p["n"]: p["do"] for w in C.WISHES for p in w["parts"] + w["first"] if "do" in p}
for w in C.WISHES:
    if w["giver"]: DO["Accept: " + w["name"]] = f"Accept the wish {w['name']} from {w['giver'][0]}"
    DO["Hand in: " + w["name"]] = f"Hand in the wish {w['name']} to {(w['hand'] or w['giver'] or [''])[0]}"


ART = os.path.expanduser("~/.local/share/silksong-map")      # what ss-traders.py cut from the installed game, if it was run
try: LOG = json.load(open(f"{ART}/quests/quests.json"))      # the quest log's icons: {quest: {icon, asks: {what it counts: icon}}}
except OSError: LOG = {}
# What a wish counts for a part, by the game's name, where the part's `had` doesn't hold it.
COUNTS = {"Snare Setter": "Silk Snare", "Hunter's Heart": "Hunter Heart", "Encrusted Heart": "Coral Heart", "Pollen Heart": "Flower Heart", "Conjoined Heart": "Clover Heart",
          "Juggling game": "FleaGamesIsJugglingChampion", "Dodging game": "FleaGamesIsDodgingChampion", "Bouncing game": "FleaGamesIsBouncingChampion"}
NEW_WISH = "QI_Wayfarer"                                     # the log's icon of most wishes, for the filter of the new ones
MELODY = {"Architect's Melody": "Citadel Ascent Melody Architect", "Conductor's Melody": "Citadel Ascent Melody Conductor", "Vaultkeeper's Melody": "Citadel Ascent Melody Librarian"}
HEARTS = ("Black Thread Pt5 Heart Ant", "Black Thread Pt5 Heart Coral", "Black Thread Pt5 Heart Flower")      # the log keeps The Old Hearts' hearts under quests of their own


def log_icon(w, part=None):
    """The quest log's icon of a wish, or of what it counts if the part is that. None without the game's art."""
    qs = [LOG[q] for q in w["ids"] if q in LOG]
    if part and part["n"] in MELODY and MELODY[part["n"]] in LOG: return LOG[MELODY[part["n"]]]["icon"]
    if part in w["parts"]:
        asks = {k: i for q in qs + [LOG[h] for h in HEARTS if h in LOG and "Black Thread Pt5 Heart" in w["ids"]] for k, i in q["asks"].items() if k != "Extractor"}      # the tool two wishes need, not what they count
        mine = lambda p: next((asks[k] for k in (COUNTS.get(p["n"]), *re.findall(r"bag:([^|>]+)", p.get("had", ""))) if k in asks), None)
        if i := mine(part): return i
        if len(set(asks.values())) == 1 and not any(map(mine, w["parts"])): return next(iter(asks.values()))
    return qs[-1]["icon"] if qs else None


# What the game calls a ware in its shop table, where that isn't a tool.
WARE = {"INV_NAME_CREST_SOCKET": "Memory Locket", "SHOP_SHELLFRAG_NAME": "Mask Shard", "SHOP_SPOOL_SEGMENT_NAME": "Spool Fragment", "INV_NAME_TOOL_METAL": "Craftmetal",
        "INV_NAME_TOKEN_FAITH": "Simple Key", "INV_MSG_TOOLKIT": "Crafting Kit", "INV_NAME_TOOLPOUCH": "Tool Pouch", "INV_NAME_WARD_KEY": "White Key",
        "INV_NAME_ARCHITECT_KEY": "Architect's Key", "INV_NAME_R_PSALM_CYL": "Psalm Cylinder"}
slug = lambda s: s.lower().replace("'", "").replace(" ", "-")
SOLD = {(s, w.get("tool") or slug(WARE[w["name"]])): w for w in GEO["shop"] if "tool" in w or w["name"] in WARE for s in w["scenes"]}
FOUND = ("Bellhart Roof - Memory Locket", "Volatile Flintbeetles - Memory Locket")     # in a shop's room, but not from the shop
NEEDLES = {"Sharpened": {}, "Shining": {"oil": 1}, "Hivesteel": {"price": GEO["needle"]["further"], "oil": 1}, "Pale Steel": {"price": GEO["needle"]["final"], "oil": 1}}


def sold(n, item, scene):
    """Who sells it and for what: {by, name, price, craftmetal, oil}, or None."""
    if n.startswith("Pinmaster Plinney: "): w = {"vendor": "plinney", "price": 0} | NEEDLES[item.removesuffix(" Needle")]
    else: w = None if n in FOUND else SOLD.get(((scene or "").lower(), slug(item)))
    return w and {"by": w["vendor"], "name": w["vendor"].replace("-", " ").title()} | {k: w[k] for k in ("price", "craftmetal", "oil") if k in w}


def descriptions():
    """The game's own words for each item, if the game is installed here (ss-text.py)."""
    try: return json.loads(subprocess.check_output([sys.executable, "-I", f"{HERE}/ss-text.py"]))
    except (subprocess.CalledProcessError, OSError, ValueError) as e: print(f"no item descriptions: {e}", file=sys.stderr); return {}


def hunt(n):
    """A room with enemies the journal still asks for, as an item of the map."""
    l, node0 = GEO["loc"].get(n), C.CHECKS[n][0][0]; bay = C.sea(n)
    it = {"n": n, "k": "Hunt", "at": l and l[1:], "scene": l[0] if l else G["locations"][n]["scene"], "area": "Pharloom Bay" if bay else area(node0), "req": "", "asks": None, "sure": True, "tip": None, "item": n.removeprefix("Hunt: "),
          "wiki": None, "desc": None, "shop": None, "prey": [[NAME[e], k] for e, k in HUNT[n]]}
    if bay: return it | ({"v": C.NOROUTE, "c": "noroute"} if C.g("bayIntroSequenceCompleted") else {"v": "BLOCKED: needs the way to Pharloom Bay", "c": "blocked"})
    v, node, st, w = C.verdict(lambda w: w.checks[n])
    it |= {"v": v, "c": {"REACH": "reach", "TRICK": "tricky", "AFTER": "after", "BLOCK": "blocked"}[v[:5]]}
    return it | ({"route": route(n, v, node, st, w)} if node else {})


NAME = {e["id"]: e["name"] for e in BOOK}


def journal(its):
    """Every entry as the journal lists them: {name, n, need, full, spots: [item, how many there], ...}, the best place first."""
    by = {i["n"]: i for i in its}; spots = collections.defaultdict(list)
    for n, l in HUNT.items():
        for e, k in l: spots[e].append([n, k])
    rank = lambda s: (EASY.index(by[s[0]]["c"]), steps(by[s[0]]) / min(1, s[1] / 4))      # a room with one of them has to be come back to
    return [{"id": e["id"], "name": e["name"], "n": e["n"], "need": e["need"], "full": e["full"], "icon": os.path.exists(f"{ART}/journal/{e['id']}.webp")} | ({"optional": True} if e.get("optional") else {})
            | {k: v for k, v in (("by", [NAME[b] for b in e["by"]]), ("fills", [NAME[o] for o in e.get("with", ()) if not FULL[o]]), ("how", HOW_TO.get(e["id"])), ("later", e.get("later"))) if v and not e["full"]}
            | {"spots": [] if e["full"] else [[e["boss"], 1]] if e["boss"] in by else sorted(spots[e["id"]], key=rank)} for e in BOOK]


EASY = ("reach", "tricky", "wish", "accept", "after", "noroute", "blocked", "taken")
FULL = {e["id"]: e["full"] for e in BOOK}
steps = lambda i: sum(len(l["steps"]) for l in (i.get("route") or {"legs": []})["legs"])


def suggest(its, done, most=3):
    """Where to go next: the areas where one trip from the last bench gets the most done for the rooms it crosses.

    What a stop is worth, in points of the percentage times 4: a whole entry of the journal 1, by how much of it one visit gives.
    The cost is every room on the way to all its stops, each once. An area with things that have to wait is marked down, as it
    has to be come back to, and what the same rooms hold for other areas is taken along.
    ponytail: made-up weights, and it knows rooms, not how hard a fight is: change the numbers here if it sends Noah the wrong way."""
    by, worth = {i["n"]: i for i in its}, {}
    rows = {r["name"]: r for r in done["rows"]}
    for name, _, _, _, per in SCORE:                         # more places than points left (a ware that may have been bought): each is worth less
        r = rows[name]; each = 4 / per
        for n in r["left"]: worth[n] = each * min(1, (r["of"] - r["n"] - r.get("part", 0) / per) * per / len(r["left"]))
    for i in its:
        if i["n"].startswith("Accept: "): worth[i["n"]] = .5
        elif i["n"].startswith("Hand in: "): worth[i["n"]] = 2
        elif i["k"] in ("Lost Flea", "Memory Locket", "Relic", "Old Heart", "Crest upgrade"): worth[i["n"]] = 1
    for w in C.WISHES:
        if w["state"] == "open" and w["n"] < w["of"]:
            for p in w["parts"]: worth[p["n"]] = worth.get(p["n"], 0) + 2 / w["of"]
    prey = {n: [(e, k) for e, k in l if e not in HOW_TO and not ENTRY[e].get("optional")] for n, l in HUNT.items()}
    prey |= {e["boss"]: [(e["id"], 1)] + [(o, ENTRY[o]["need"]) for o in e.get("with", ()) if not FULL[o]] for e in BOOK if e.get("boss") and not e.get("optional")}
    poor = lambda i: i["shop"] and i["shop"]["price"] > P.get("geo", 0)
    can = [i for i in its if i["c"] in ("reach", "tricky") and i.get("route") and not poor(i) and (worth.get(i["n"]) or prey.get(i["n"]))]
    wait = [i for i in its if worth.get(i["n"]) and i["c"] != "taken" and (i["c"] in ("after", "blocked") or poor(i))]
    path = {i["n"]: {s["scene"] for l in i["route"]["legs"] for s in l["steps"] if s["scene"] and not s.get("elsewhere")} for i in can}
    left, used, out = {e["id"]: e["need"] - e["n"] for e in BOOK}, set(), []

    def trip(a):
        """(score, stops, rooms, {entry: kills}) of a trip to area a, with the best stop for its cost taken first."""
        stops, rooms, got, value, own = [], set(), collections.Counter(), 0, 0
        def gain(i):                                         # under a quarter of an entry isn't worth a stop: that one is left to a better room
            return worth.get(i["n"], 0) * (.8 if i["c"] == "tricky" else 1) + sum(min(k, left[e] - got[e]) / left[e] for e, k in prey.get(i["n"], ()) if left[e] > got[e] and k * 4 >= left[e])
        todo = [i for i in can if i["n"] not in used]
        while True:
            best = max(((g / (len(path[i["n"]] - rooms) + 1), -steps(i), i["n"], g) for i in todo if (i["area"] == a or (stops and path[i["n"]] <= rooms)) and (g := gain(i)) >= .2), default=None)
            # the way there is paid by the whole trip: only once under way does a stop have to be worth its detour
            if not best or (stops and best[3] / (len(path[best[2]] - rooms) or .5) < .15): break
            i = by[best[2]]; stops.append(i); todo.remove(i); rooms |= path[i["n"]]; value += best[3]; own += best[3] * (i["area"] == a)
            for e, k in prey.get(i["n"], ()): got[e] += k
        if own < value / 2 or not stops: return None         # mostly about what is on the way: that area's own trip says it better
        for i in [i for i in stops if not worth.get(i["n"])]:      # a hunt the later stops made needless
            if all(left[e] <= 0 or got[e] - k >= left[e] for e, k in prey[i["n"]]): stops.remove(i); got.subtract(dict(prey[i["n"]]))
        later = [i for i in wait if i["area"] == a]; lost = sum(worth[i["n"]] for i in later)
        return value / (len(rooms) + 3) * (value / (value + lost)) ** .5, stops, rooms, got, later

    while len(out) < most:
        best = max(((t[0], a, t) for a in sorted({i["area"] for i in can if i["n"] not in used}) if (t := trip(a))), key=lambda t: t[:2], default=None)
        if not best: break
        _, a, (_, stops, rooms, got, later) = best
        out.append({"area": a, "rooms": len(rooms),
                    "entries": [NAME[e] for e, k in got.items() if 0 < left[e] <= k], "later": [i["n"] for i in later],
                    "stops": [{"n": i["n"], "by": i["area"] != a, "prey": [[NAME[e], min(k, left[e]), left[e]] for e, k in prey.get(i["n"], ()) if k >= left[e] / 4 > 0]} for i in sorted(stops, key=steps)]})
        used |= {i["n"] for i in stops}
        for e, k in got.items(): left[e] = max(0, left[e] - k)
    return out


ENTRY = {e["id"]: e for e in BOOK}


def items():
    out, text = [], descriptions()
    for n, l in GEO["loc"].items():                         # the checker's file has a scene for 356 locations, this one for all that are placed
        G["locations"].setdefault(n, {}).setdefault("scene", l[0])
    for n in C.MOVED:                                       # sold somewhere else now: pin it there
        GEO["loc"][n] = GEO["loc"]["Grindle - Crafting Kit"]; G["locations"][n] = {"scene": "Coral_42"}
    G["locations"]["Flea: The Slab - Cell"]["scene"] = "Slab_Cell"                  # its flag isn't named after its scene
    G["locations"]["Flea: Memorium - Huge Flea"]["flag"] = "tamedGiantFlea"
    ends = {f"{k}: {w['name']}": w for w in C.WISHES for k, on in (("Accept", w["state"] == "offered"), ("Hand in", w["state"] == "open" and w["n"] == w["of"] > 0 and (w["hand"] or w["giver"]))) if on}
    for n in sorted(C.CHECKS):
        if n in HUNT: out.append(hunt(n)); continue
        k, on = kind_of(n), PART.get(n, [])
        if n.startswith(("Accept: ", "Hand in: ")) and n not in ends: continue
        w, p = next((x for x in on if x[0]["state"] == "open"), on[0] if on else (None, None))      # the wish that decides, if more than one asks for it
        if w and w["state"] == "open": k = KINDS[1]
        elif w and not k and (w["state"] == "offered" or p.get("free")): k = KINDS[1]
        if not k: continue
        tk = C.taken(n); l = GEO["loc"].get(n)
        it = {"n": n, "k": k[0], "at": l and l[1:], "scene": l and l[0], "area": area(C.CHECKS[n][0][0]), "req": C.CHECKS[n][0][2], "asks": None, "sure": tk is not None, "tip": TIPS.get(n)}
        if w: it["for"] = [x["name"] for x, _ in on]
        if n in ends or k is KINDS[1]: it["icon"] = log_icon(ends[n]) if n in ends else log_icon(w, p)
        if n in ends: it |= {"for": [ends[n]["name"]], "sure": True}; tk = False
        s = subject(n, k[0]); own = n in ends or (p and "check" not in p)
        it |= {"item": s, "wiki": wiki(it["for"][0], "Wish") if own else wiki(s, k[0]), "desc": None if k[0] == "Boss" else text.get(s), "shop": sold(n, s, it["scene"])}
        if own and n not in SOULS: it["item"] = it["for"][0]
        free = not w or w["state"] == "open" or p.get("free")
        if tk: it |= {"v": "Already taken", "c": "taken"}
        elif w and w["state"] == "later" and not free: it |= {"v": f"BLOCKED: the wish {w['name']} waits for {w['why']}", "c": "blocked"}
        else:
            v, node, st, wd = (C.NOROUTE, None, None, None) if C.sea(n) else C.verdict(lambda wd, n=n: wd.checks[n])
            it |= {"v": v, "c": {"NO RO": "noroute", "REACH": "reach", "TRICK": "tricky", "AFTER": "after", "BLOCK": "blocked"}[v[:5]]}
            if w and w["state"] == "later" and k is KINDS[1] and it["c"] in ("blocked", "noroute"): continue      # nothing to do for it yet
            if not free and it["c"] in ("reach", "tricky", "noroute"):     # there is a way to it, but nothing to get before the wish is accepted: go there first
                a = "Accept: " + w["name"]; it |= {"v": f"ACCEPT FIRST: {w['name']}, from {w['giver'][0]}", "c": "accept"}
                if not C.sea(a): va, na, sa, wa = C.verdict(lambda wd: wd.checks[a]); it["route"] = route(a, va, na, sa, wa)
            elif node: it["route"] = route(n, v, node, st, wd)
            if (a := ways(C.CHECKS[n][0][1], st[1] if st else ())) and len(a["any"]) > 1: it["asks"] = a
            if w and w.get("order") and it["c"] in ("reach", "tricky", "noroute") and (before := next((q["n"] for q in w["parts"][:w["parts"].index(p)] if not C.taken(q["n"])), None)): it |= {"v": f"AFTER {before}", "c": "after"}
            if p and it["c"] in ("reach", "tricky") and (a := p.get("after")) and not C.taken(a): it |= {"v": f"AFTER {a}", "c": "after"}
            if p and p.get("free") and it["c"] in ("reach", "tricky") and "wait" in w and C.cond(w["wait"][0]): it |= {"v": f"AFTER {w['wait'][1]}", "c": "after"}
            if (wi := C.wish(n)) and node: it |= {"c": it["c"] if it["c"] == "accept" else "wish", "wish": wi}      # ponytail: a blocked wish stays blocked
        out.append(it)
    return out


def wishes():
    """Every wish the save can still have: state, tally, and its parts by name (a part that isn't pinned yet has no item)."""
    keep = ("name", "asks", "state", "why", "n", "of", "reward", "note", "story", "order", "how"); at = lambda n: GEO["loc"].get(n, [None])[1:] or None
    place = lambda w, p: {"n": p["n"], "had": bool(C.taken(p["n"])), "at": at(p["n"]), "area": area(C.CHECKS[p["n"]][0][0]), "icon": log_icon(w, p)}
    return [{k: w[k] for k in keep if w.get(k)} | {"n": w["n"], "icon": log_icon(w), "parts": [place(w, p) for p in w["parts"]], "first": [place(w, p) for p in w["first"]] if w["state"] == "later" else [],
             "giver": w["giver"] and w["giver"][0], "hand": (w["hand"] or w["giver"] or [None])[0], "giverAt": at("Accept: " + w["name"]), "handAt": at("Hand in: " + w["name"])}
            for w in C.WISHES if w["state"] != "gone"]


# What the game's own percentage counts (PlayerData.CountGameCompletion, 1.1.33404): (name, icon, its part of the 100, kind, pickups a point takes).
SCORE = [("Tools", "Red Tools", 51, "Tool", 1), ("Spool", "Spool Fragments", 9, "Spool Fragment", 2), ("Crafting Kits and Tool Pouches", "Tool Pouch", 8, "Kit or pouch", 1), ("Abilities", "Abilities", 7, "Ability", 1),
         ("Silk Skills", "Skills", 6, "Silk Skill", 1), ("Crests", "Crests", 6, "Crest", 1), ("Masks", "Mask Shards", 5, "Mask Shard", 4), ("Needle", "Needle Upgrades", 4, "Needle", 1), ("Silk Hearts", "Silk Hearts", 3, "Silk Heart", 1), ("Everbloom", "Everbloom", 1, "Everbloom", 1)]
SEA_TOOLS = {"Deep Pearl": "Deep Pearl", "Saltpillo": "Dustpilo", "Linecaster": "Linecaster", "Salt Satchel": "Salt Satchel", "Trextant": "Treasure Tracker"}      # the 7 points past 100: not in the logic
SEA_CRESTS = {"Seafarer Crest": "Seafarer", "Evolved Seafarer Crest": "Seafarer_v2"}


def scored(kind):
    """The point each pickup of a kind goes to, {location: point}: a tool sold in two places is one point. What the game doesn't count is left out."""
    ns = [n for n in C.CHECKS if (k := kind_of(n)) and k[0] == kind and n in GEO["loc"]]
    if kind == "Tool": return {n: t for n in ns if (t := re.sub("WebShot.*", "WebShot", C.TOOL[n])) not in ("Extractor", "Silk Snare")}
    if kind == "Ability": return {n: n for n in ns if n in ("Needolin", "Swift Step", "Cling Grip", "Clawline", "Silk Soar", "Needle Strike", "Sylphsong")}
    return {n: n for n in ns if n != "Crest: Hunter"}


def completion(its):
    """The percentage by what makes it up, and what is left of each: the rows of the page's Completion tab. tests/run.py adds them up against the game's own figure."""
    had = {"Spool Fragment": P["silkMax"] - 9, "Mask Shard": P["maxHealth"] - 5, "Silk Heart": P["silkRegenMax"], "Kit or pouch": P.get("ToolPouchUpgrades", 0) + P.get("ToolKitUpgrades", 0)}      # the save counts these
    parts = {"Spool Fragment": P["silkSpoolParts"], "Mask Shard": P["heartPieces"]}
    lent = {n for n, d in C.saved("Tools").items() if d.get("IsHidden") and f"{n} Upgraded" not in C.TOOLS}      # handed over, and the better one not back yet: the game takes the point off until then
    by, easy, rows = {i["n"]: i for i in its}, ("reach", "tricky", "wish", "accept", "after", "noroute", "blocked"), []
    for name, icon, of, kind, per in SCORE:
        at, left = scored(kind), {}
        for n, p in at.items():                              # one pickup for each point, the easiest to get
            if n in by and by[n]["c"] != "taken" and (p not in left or easy.index(by[n]["c"]) < easy.index(by[left[p]]["c"])): left[p] = n
        n = had[kind] if kind in had else len({p for x, p in at.items() if C.taken(x)} - lent)
        rows.append({"name": name, "icon": icon, "n": n, "of": of, "left": list(left.values()) if n < of else []} | ({"part": parts[kind], "per": per} if per > 1 else {}))
    sea = [(n, t in C.TOOLS) for n, t in SEA_TOOLS.items()] + [(n, c in C.CRESTS) for n, c in SEA_CRESTS.items()]
    every = lambda kind: [C.taken(n) for n in C.CHECKS if (k := kind_of(n)) and k[0] == kind]
    due = [e for e in BOOK if not e.get("optional")]
    more = [("Hunter's Journal", "Farsight", sum(e["full"] for e in due), len(due)), ("Wishes finished", "Wish", sum(w["state"] == "done" for w in C.WISHES), sum(w["state"] != "gone" for w in C.WISHES)), ("Lost Fleas", "Fleas", C.FLEAS, 30),
            *((name, icon, sum(map(bool, t)), len(t)) for name, icon, t in (("Memory Lockets", "Memory Lockets", every("Memory Locket")), ("Relics", "Relic", every("Relic"))))]
    return {"rows": rows, "sea": {"name": "Sea of Sorrow", "icon": "Maps", "n": sum(h for _, h in sea), "of": len(sea), "names": [n for n, h in sea if not h]}, "more": [dict(zip(("name", "icon", "n", "of"), m)) for m in more]}


def vendors(its):
    """Every shopkeeper. The wares are the items' own; `more` is the stock of a Sea of Sorrow shop, which the logic has no locations for."""
    rooms, out = {w["vendor"]: w["scenes"] for w in GEO["shop"]}, {}
    for i in its:
        if (s := i["shop"]) and s["by"] not in out: out[s["by"]] = {"by": s["by"], "name": s["name"], "at": i["at"], "area": i["area"], "moves": len(rooms.get(s["by"], ())) > 1}
    for v, at in GEO["stalls"].items():
        if v not in out and rooms[v][0].startswith("bay_"):
            out[v] = {"by": v, "name": v.title(), "at": at, "area": "Pharloom Bay", "more": [{"item": WARE.get(w["name"]) or title(w["tool"]), "price": w["price"]} for w in GEO["shop"] if w["vendor"] == v and ("tool" in w or w["name"] in WARE)]}
    return [*out.values()]


def selftest():
    """The pinned things must add up to 100%, by the game's own sum. Sea of Sorrow's 7 extra points aren't in the logic."""
    pts = [(name, len(set(scored(kind).values())) / per, of) for name, _, of, kind, per in SCORE]
    for k, n, want in pts: print("ok  " if n == want else "FAIL", k, f"{n:g}/{want}")
    print(f"{sum(n for _, n, _ in pts):g}% of 100% has a pin"); sys.exit(any(n != w for _, n, w in pts) or sum(w for _, _, w in pts) != 100)


# Where the Flea Caravan is by the save's CaravanTroupeLocation, from the conditions on the map's own caravan pins (pharloom-calculator js/map.js).
CARAVAN = [("Bone_10_left", "The Marrow"), ("Greymoor_08", "Greymoor"), ("Coral_Judge_Arena", "Blasted Steps"), ("Aqueduct_05", "Fleatopia")]


def caravan():
    """{at, area}, or None until the player has met it."""
    n = P.get("CaravanTroupeLocation", 0)
    if not P.get("SeenFleaCaravan") or not 0 <= n < len(CARAVAN): return None
    scene, name = CARAVAN[n]
    return next(({"at": p[1:3], "area": name} for p in GEO["pins"] if p[0] == "caravan" and p[3] == scene), None)


PRINCE = [("Sinner's Road", "Locked in a cage. A Simple Key opens it."), ("Choral Chambers", "Standing in a hall near the spa."),
          ("Cogwork Core", "Kneeling where the Cogwork Dancers fought. Talk to him."), ("Verdania", "Home, past Craw Lake in Greymoor. The Elegy of the Deep takes you into his memory.")]


def prince():
    """The Green Prince, who moves on as the game does: {name, id, at, area, says}. None before his cage is found, and after the Clover Dancers, when he is gone."""
    n = P.get("GreenPrinceLocation", 0); free = P.get("UnlockedDustCage")
    if not (n or free or "Dust_02" in P["scenesVisited"]) or P.get("defeatedCloverDancers") or not 0 <= n < len(PRINCE): return None
    return {"name": "Green Prince", "id": "green-prince", "at": GEO["prince"][n], "area": PRINCE[n][0], "says": "Out of his cage, but still beside it." if free and not n else PRINCE[n][1]}


def data():
    its = items()
    sv = C.S; first = lambda k, d=None: P.get(k, d)
    maps = [k[3:-3] for k, v in P.items() if re.fullmatch(r"Has\w+Map", k) and v]
    labels = collections.defaultdict(list)
    for r, s in GEO["rooms"].items():
        b = s and GEO["boxes"].get(s)
        if b and not r.startswith(MENUS + ("flea-caravan/",)): labels[area(r)].append((b[0] + b[2] / 2, b[1] + b[3] / 2))
    mid = lambda v: sorted(v)[len(v) // 2]
    done = completion(its); plan, log = suggest(its, done), journal(its)
    near = {s["n"] for t in plan for s in t["stops"]} | {n for e in log for n, _ in e["spots"][:3]}
    for e in log: e["more"], e["spots"] = len([0 for n, _ in e["spots"] if n not in near]), [x for x in e["spots"] if x[0] in near]
    its = [i for i in its if i["k"] != "Hunt" or i["n"] in near]      # a room that is nobody's best place to hunt is only noise, and a route takes 10 kB
    used = {s["scene"].lower() for i in its for l in i.get("route", {}).get("legs", []) for s in l["steps"] if s.get("scene")}
    bench = GEO["benches"].get(P["respawnScene"].lower())
    return {"save": {"act": C.ACT, "pct": round(first("completionPercentage", 0)), "played": round(first("playTime", 0) / 3600),
                     "rosaries": first("geo", 0), "missing": C.MISSING, "bench": {"scene": P["respawnScene"], "at": bench, "name": next((G["rooms"][r] for r, s in GEO["rooms"].items() if s == P["respawnScene"]), P["respawnScene"])}},
            "game": {"act": C.ACT, "mapped": P.get("scenesMapped") or [], "mappedRead": True, "visited": P["scenesVisited"], "quill": bool(P.get("hasQuill")), "mapAll": bool(P.get("mapAllRooms")), "maps": maps,
                     "pd": {k: v for k, v in P.items() if k in VARS and k not in ("CurrentCrestID", "MazeEntranceScene")}},
            "caravan": caravan(), "done": done, "next": plan, "journal": log, "wishes": wishes(), "vendors": vendors(its), "prince": prince(), "kinds": [(k[0], NEW_WISH if LOG and k is KINDS[0] else k[1], k[2]) for k in KINDS], "items": its, "labels": {a: [mid([p[0] for p in v]), mid([p[1] for p in v])] for a, v in labels.items() if len(v) > 2},
            "pins": [p for p in GEO["pins"] if p[0] in ("bench", "bellway", "ventrica")], "boxes": {k: v for k, v in GEO["boxes"].items() if k.lower() in used},
            "masks": {k: v for k, v in GEO["masks"].items() if k in used}}


b64 = lambda p: base64.b64encode(open(p, "rb").read()).decode()
txt = lambda p: open(p, encoding="utf-8").read()
VARS = set(json.loads(re.search(r'"VARS":(\[[^\]]*\])', txt(f"{DATA}/js/map.js"))[1]))

if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]: selftest()
    D = data()
    D["ask"] = {"cwd": os.environ.get("SSMAP_CLAUDE_CWD"), "url": os.environ.get("SSMAP_URL")}
    if sys.argv[1:] == ["--json"]: sys.stdout.write(json.dumps(D)); sys.exit()      # not json.dump: that is several times slower
    art = f"{DATA}/art"
    D["icons"] = {k[1]: "data:image/png;base64," + b64(f"{art}/pins/{k[1]}.png") for k in KINDS + SCORE} | {k: "data:image/png;base64," + b64(f"{art}/pins/{f}.png") for k, f in
                  (("bench", "Benches"), ("bellway", "Bellways"), ("ventrica", "Ventrica"), ("Hermit's Soul", "Bellhermit Soul"), ("Architect's Melody", "Architect Melody"), ("Vaultkeeper's Melody", "Vaultkeeper Melody"), ("rosaries", "Rosaries"), ("craftmetal", "Craftmetal"), ("oil", "Pale Oil"), ("trader", "Merchants"), ("Maps", "Maps"))}
    D["icons"]["caravan"] = "data:image/webp;base64," + b64(f"{art}/fleamaster.webp")
    D["icons"] |= {i: "data:image/webp;base64," + b64(f"{ART}/quests/{i}.webp") for i in {x["icon"] for w in D["wishes"] for x in (w, *w["parts"], *w["first"])} | {i.get("icon") for i in D["items"]} | {NEW_WISH} if i and LOG}
    names, stack = set(), [D["items"]]                       # the game's icon of each move in a table of ways, if ss-traders.py has cut them; else the page has just the name
    while stack:
        x = stack.pop()
        if isinstance(x, dict): names |= {x["i"]} if "i" in x and "n" in x and isinstance(x["i"], str) else set(); stack += x.values()
        elif isinstance(x, list): stack += x
    D["icons"] |= {f"journal:{e['name']}": "data:image/webp;base64," + b64(f"{ART}/journal/{e['id']}.webp") for e in D["journal"] if e["icon"]}
    D["moves"] = {n: "data:image/webp;base64," + b64(f) for n in names if os.path.exists(f := f"{ART}/moves/{slug(n.replace(':', ''))}.webp")}
    D["traders"] = {}                                        # the game's own art if ss-traders.py has cut it, else the small figures from the build
    for v in {i["shop"]["by"] for i in D["items"] if i["shop"]} | {"green-prince"}:
        f = next((f for d in (f"{ART}/traders", f"{art}/traders") if os.path.exists(f := f"{d}/{v}.webp")), None)
        if f: D["traders"][v] = "data:image/webp;base64," + b64(f)
    D["givers"] = {g: "data:image/webp;base64," + b64(f) for g in {w["giver"] for w in D["wishes"]} if g for f in glob.glob(f"{ART}/traders/*.webp") if os.path.basename(f)[:-5] in slug(g)}
    D["sheet"] = "data:image/webp;base64," + b64(f"{art}/pieces-hd.webp")
    D["uses"], seen = [], {}                                 # the same few tables of ways stand in hundreds of steps: each once, and its number there
    for st in (st for i in D["items"] for l in i.get("route", {}).get("legs", []) for st in l["steps"] if st.get("uses")):
        for u in st["uses"]:
            if id(u) not in seen: seen[id(u)] = len(D["uses"]); D["uses"].append(u)
        st["uses"] = [seen[id(u)] for u in st["uses"]]
    js = "\n".join([txt(f"{HERE}/vendor/leaflet.js")] + [txt(f"{DATA}/js/{f}.js") for f in ("map", "graph", "rooms")])
    page = txt(f"{HERE}/page.html")
    for k, v in {"ICON": "data:image/png;base64," + b64(f"{HERE}/icon.png"), "/*CSS*/": txt(f"{HERE}/vendor/leaflet.css") + txt(f"{HERE}/page.css").replace("CINZEL", "data:font/woff2;base64," + b64(f"{HERE}/vendor/cinzel.woff2")),
                 "/*VENDOR*/": js.replace("</script", "<\\/script"), "/*DATA*/": "const D=" + json.dumps(D, separators=(",", ":")).replace("</", "<\\/"), "/*APP*/": txt(f"{HERE}/page.js")}.items():
        page = page.replace(k, v)
    out = sys.argv[1]; open(out, "w", encoding="utf-8").write(page)
    n = collections.Counter(i["c"] for i in D["items"])
    print(f"{out}: {os.path.getsize(out) / 1e6:.1f} MB, " + ", ".join(f"{v} {k}" for k, v in n.items()))
