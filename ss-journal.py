#!/usr/bin/env python3
"""Rebuild logic/journal.json: the Hunter's Journal, from the installed game's files. Names, numbers and places only, no text or art.

  nix run nixpkgs#uv -- run -q --with UnityPy python -I ss-journal.py <Silksong_Data dir>      (about 2 minutes)

Each entry: id (the save's name for it), name, need (kills), optional (not asked for the full journal), with (entries the game
fills in once this one is full), rooms: {scene: [[how many, [conditions]]]}. A condition is in the language of wishes.json's `if`
(ss-check.py cond()), all must hold: what the room tests before it shows the enemy, and for one that stays dead or an arena
that is fought once, that it isn't over. A test the game does in another way (a quest, the door used) is left out.
"""
import collections, glob, itertools, json, multiprocessing, os, re, struct, sys, warnings
from concurrent.futures import ProcessPoolExecutor
warnings.filterwarnings("ignore")
import UnityPy
UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.50f1"
AA = f"{sys.argv[1]}/StreamingAssets/aa/StandaloneLinux64"
RECORDS = "dataassets_assets_assets/dataassets/enemyjournal/journalrecords.bundle"
SWITCHES = ("TestGameObjectActivator", "DeactivateIfPlayerdataTrue", "DeactivateIfPlayerdataFalse", "ActivateIfPlayerdataTrue", "ActivateIfPlayerdataFalse",
            "PlayerDataTestResponse", "BattleScene", "PersistentBoolItem", "SceneAdditiveLoadConditional")
HINTS = "Nuu"                                                # her talk mentions entries, in the Halfway Home
cab = lambda s: s.split("/")[-1].lower()
IDS, FILE, CLASS = {}, {}, {}                                # path id -> entry, where the entries are, script -> class name; filled before the workers fork


def atoms(t):
    """One test as conditions that must all hold, None if the language can't say it."""
    f, n = t["FieldName"], t["IntValue"]
    if t["Type"] == 0: return [("" if t["BoolValue"] else "!") + f"flag:{f}"]
    if t["Type"] != 1: return None
    return {0: [f"num:{f}>{n - 1}", f"!num:{f}>{n}"], 2: [f"!num:{f}>{n - 1}"], 3: [f"num:{f}>{n}"]}.get(t["NumType"])


neg = lambda a: a[1:] if a[0] == "!" else "!" + a
def holds(test):                                             # any group of tests -> clauses that must all hold
    groups = [[a for t in g["Tests"] for a in atoms(t) or []] for g in test["TestGroups"]]
    return [] if not groups or not all(groups) else ["|".join(dict.fromkeys(c)) for c in itertools.product(*groups)]
def fails(test):
    groups = [[atoms(t) for t in g["Tests"]] for g in test["TestGroups"]]
    return ["|".join(neg(a) for x in g for a in x) for g in groups if g and None not in g]


def scan(path):
    """(scene, [(entry, [conditions])], {scene it loads on top: [conditions]}, [(file, path id) of each prefab it refers to])"""
    scene, found, loads, prefabs = os.path.basename(path)[:-7], [], {}, set()
    for f in UnityPy.load(path).assets:
        ext = [cab(e.path) for e in f.externals]; fid = ext.index(FILE["cab"]) + 1 if FILE["cab"] in ext else None
        parent, go_of, mine, kills = {}, {}, collections.defaultdict(list), []
        for o in f.objects.values():
            if o.type.name in ("Transform", "RectTransform"):
                t = o.read(); go_of[o.path_id] = t.m_GameObject.path_id; parent[t.m_GameObject.path_id] = t.m_Father.path_id
        live = lambda g: f.objects[g].read().m_IsActive
        for o in f.objects.values():
            if o.type.name != "MonoBehaviour": continue
            raw = o.get_raw_data(); go, cls = struct.unpack("<q", raw[4:12])[0], CLASS.get(struct.unpack("<q", raw[20:28])[0], "")
            if fid and FILE["any"].search(raw) and not (go in f.objects and f.objects[go].read().m_Name == HINTS):
                kills += [(go, n) for n in {IDS[struct.unpack("<q", m[0])[0]] for m in FILE["any"].finditer(raw) if struct.unpack("<i", raw[m.start() - 4:m.start()])[0] == fid}]
            for m in FILE["spawn"].finditer(raw) if FILE.get("spawn") else ():
                k = struct.unpack("<i", raw[m.start() - 4:m.start()])[0]
                if 0 < k <= len(ext): prefabs.add((go, ext[k - 1], struct.unpack("<q", m[0])[0]))
            if cls not in SWITCHES: continue
            t = o.read_typetree(); to = lambda k: t[k]["m_PathID"] or go
            if cls == "TestGameObjectActivator":
                if a := t["activateGameObject"]["m_PathID"]: mine[a] += holds(t["playerDataTest"])
                if (a := t["deactivateGameObject"]["m_PathID"]) and not t["questTests"] and not t["equipTests"]: mine[a] += fails(t["playerDataTest"])
            elif cls == "DeactivateIfPlayerdataTrue": mine[to("objectToDeactivate")].append(f"!flag:{t['boolName']}")
            elif cls == "DeactivateIfPlayerdataFalse": mine[to("objectToDeactivate")].append(f"flag:{t['boolName']}")
            elif cls.startswith("ActivateIf"):
                a = to("objectToActivate")
                if a in f.objects and not live(a): mine[a].append(("" if cls.endswith("True") else "!") + f"flag:{t['boolName']}")
            elif cls == "PlayerDataTestResponse":
                for k, v in t.items():
                    if not isinstance(v, dict) or "m_PersistentCalls" not in v: continue
                    yes = "not" not in k.lower()
                    for c in v["m_PersistentCalls"]["m_Calls"]:
                        if c["m_MethodName"] == "SetActive":
                            a, want = c["m_Target"]["m_PathID"], bool(c["m_Arguments"]["m_BoolArgument"])
                            if a in f.objects and f.objects[a].type.name == "GameObject" and (not want or not live(a)): mine[a] += holds(t["test"]) if yes == want else fails(t["test"])
            elif cls == "BattleScene" and t["setPDBoolOnEnd"]: mine[go].append(f"!flag:{t['setPDBoolOnEnd']}")
            elif cls == "SceneAdditiveLoadConditional":
                for k in ("sceneNameToLoad", "altSceneNameToLoad"):
                    if t.get(k): loads[t[k].lower()] = holds(t["tests"]) if k[0] == "s" else fails(t["tests"])
            elif cls == "PersistentBoolItem" and not t["itemData"]["IsSemiPersistent"]: mine[go].append(("once", f"!open:{scene}/{t['itemData']['ID'] or f.objects[go].read().m_Name}"))
        arenas = {struct.unpack("<q", o.get_raw_data()[4:12])[0] for o in f.objects.values() if o.type.name == "MonoBehaviour" and CLASS.get(struct.unpack("<q", o.get_raw_data()[20:28])[0]) == "BattleScene"}
        def conds(g):
            out, at = [], g
            while at in parent:                              # `once` of a thing above it is only about the enemy if that is its arena
                out += [c[1] if isinstance(c, tuple) else c for c in mine.get(at, ()) if not isinstance(c, tuple) or at == g or at in arenas]; at = go_of.get(parent[at])
            return sorted(set(out))
        found += [(n, conds(g)) for g, n in sorted(set(kills))]
        prefabs = {(FILE["spawns"][c, p], tuple(conds(g))) for g, c, p in prefabs if (c, p) in FILE["spawns"]} if FILE.get("spawn") else prefabs
    return scene, found, loads, sorted(prefabs)


def prefab(path):
    """[(file, path id, entry)] of every object under the root of a prefab that counts for an entry."""
    out = []
    for f in UnityPy.load(path).assets:
        ext = [cab(e.path) for e in f.externals]
        if FILE["cab"] not in ext: continue
        fid, parent, go_of = ext.index(FILE["cab"]) + 1, {}, {}
        for o in f.objects.values():
            if o.type.name in ("Transform", "RectTransform"): t = o.read(); go_of[o.path_id] = t.m_GameObject.path_id; parent[t.m_GameObject.path_id] = t.m_Father.path_id
        for o in f.objects.values():
            if o.type.name != "MonoBehaviour": continue
            raw = o.get_raw_data()
            for m in FILE["any"].finditer(raw):
                if struct.unpack("<i", raw[m.start() - 4:m.start()])[0] != fid: continue
                g = struct.unpack("<q", raw[4:12])[0]
                while go_of.get(parent.get(g)): g = go_of[parent[g]]
                out.append((cab(f.name), g, IDS[struct.unpack("<q", m[0])[0]]))
    return out


def pool(f, paths):
    with ProcessPoolExecutor(6, mp_context=multiprocessing.get_context("fork")) as ex: return list(ex.map(f, paths, chunksize=2))


def main():
    for o in UnityPy.load(glob.glob(f"{AA}/*monoscripts.bundle")[0]).objects:
        if o.type.name == "MonoScript": CLASS[o.path_id] = o.read().m_ClassName
    env = UnityPy.load(f"{AA}/{RECORDS}"); recs = {}
    for o in env.objects:
        if o.type.name == "MonoBehaviour": t = o.read_typetree(); recs[t["m_Name"]] = t; IDS[o.path_id] = t["m_Name"]; FILE["cab"] = cab(o.assets_file.name)
    either = lambda ids: re.compile(b"|".join(re.escape(struct.pack("<q", i)) for i in ids), re.S)
    FILE["any"] = either(IDS)
    order = max(([IDS[i] for m in FILE["any"].finditer(raw) for i in struct.unpack("<q", m[0])] for o in UnityPy.load(f"{AA}/dataassetsmasterlists_assets_all.bundle").objects
                 if o.type.name == "MonoBehaviour" for raw in [o.get_raw_data()]), key=len)      # as the journal lists them
    assert set(order) == set(recs), set(order) ^ set(recs)
    spawns = {(c, p): n for l in pool(prefab, glob.glob(f"{AA}/localpoolprefabs*.bundle")) for c, p, n in l}
    FILE["spawns"], FILE["spawn"] = spawns, either({p for _, p in spawns})
    rooms, loads, late = collections.defaultdict(lambda: collections.defaultdict(collections.Counter)), {}, collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for scene, found, on_top, prefabs in pool(scan, sorted(glob.glob(f"{AA}/scenes_scenes_scenes/*.bundle"))):
        for s, c in on_top.items(): loads[s] = (scene, c)
        for n, c in found: rooms[n][scene][tuple(c)] += 1
        for n, c in prefabs: late[n][scene][c] += 1
    for n in order:                                          # only ever spawned: where its spawner is
        if not rooms[n]: rooms[n] = late[n]
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)) + "/ss-map")
    text = __import__("ss-text"); names = text.names(open(f"{sys.argv[1]}/resources.assets", "rb").read(), "Journal")
    out = []
    for n in order:
        t, at = recs[n], {}
        for scene, l in sorted(rooms[n].items()):
            base, more = loads.get(scene, (scene, []))       # a boss's arena is often a scene loaded on top of the room
            at.setdefault(base, []).extend([k, sorted({*c, *more})] for c, k in sorted(l.items()))
        out.append({"id": n, "name": names[t["displayName"]["Key"]], "need": t["killsRequired"]} | ({"optional": True} if t["requiredType"] != 1 else {})
                   | ({"with": [IDS[x["m_PathID"]] for x in t["completeOthers"]]} if t["completeOthers"] else {}) | {"rooms": at})
    dest = os.path.join(os.path.dirname(os.path.realpath(__file__)), "logic", "journal.json")
    with open(dest, "w") as f: f.write("[\n" + ",\n".join(json.dumps(e, separators=(",", ":"), ensure_ascii=False) for e in out) + "\n]\n")
    print(f"{dest}: {len(out)} entries, no place for: {[e['name'] for e in out if not e['rooms']]}")


if __name__ == "__main__": main()
