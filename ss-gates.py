#!/usr/bin/env python3
"""Rebuild logic/gates.json: the walls and gates between the doors of a room that open from one side only, from the installed game's files.

  nix run nixpkgs#uv -- run -q --with UnityPy --with scipy python -I ss-gates.py <Silksong_Data dir> <geo.json.gz>      (under a minute; the second is in `nix build .#data`)

Each row: scene, ids (what the save calls it, any of them true means open; `flag:x` for one in playerData, `Scene/x` if it's saved under another room; none: there for good), act (3: only there
in Act 3, 2: only before it, 0: always), sides: the ways of the logic (from, to) out of the room on each side of it, and from: the sides it opens from.
How: the room's solid colliders are drawn on a grid, with one barrier standing and all the others gone, and filled from every door.
Those that open from every side are left out, and so are a room's other locks (keys, tolls, arenas, bell shrines): the logic knows those.
"""
import collections, glob, gzip, json, math, multiprocessing, os, re, struct, sys, warnings
from concurrent.futures import ProcessPoolExecutor
warnings.filterwarnings("ignore")
import numpy as np, UnityPy
from scipy import ndimage
UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.50f1"
AA = f"{sys.argv[1]}/StreamingAssets/aa/StandaloneLinux64"
CLASS = {}
# Walls that are broken in the next room, which sets the flag: open from the side of that room's door.
NEXT = {("bone_06", "explodeWallMosstown3"): "left1", ("bone_east_04", "Bone_East_04b_ExplodeWall"): "left1", ("bone_east_09", "openedCauldronShortcut"): "top1", ("bone_east_10", "explodeWallBoneEast18c"): "right1",
        ("hang_03", "hang_10_oneWay"): "right2", ("library_04", "libraryRoofShortcut"): "right1", ("shellwood_01b", "shellwoodTwigShortcut"): "right3", ("song_05", "song_27_opened"): "right4", ("under_01", "sethShortcut"): "left3",
        ("crawl_02", "crawl03_oneWayWall"): "left1", ("bonetown", "bonegraveOpen"): "left2"}
# Not in the way after all: the logic has Trobbio's stage open to the right once he is beaten, and this ceiling also breaks from the room above.
OPEN = {("library_13", "Song_lever_side"), ("song_01c", "Song_01/Breakable Floor_basic Song_01")}
CELL = 0.5
TOL = 2                                                      # cells from what is hit to the open space it is hit from; twice that for walls that are not one-way by name
NOT = {"HealthManager", "BattleScene", "Remasker", "Unmasker", "CollectableItemPickup", "SilkcatcherPlant", "GeoControl", "ObjectBounce"}   # saved, but no wall


def scan(path):
    rows, scene = [], os.path.basename(path)[:-7]
    for f in UnityPy.load(path).assets:
        T, tf = {}, {}                                       # GameObject -> (parent, position, angle, scale); transform -> GameObject
        for o in f.objects.values():
            if o.type.name in ("Transform", "RectTransform"):
                t = o.read(); g, r = t.m_GameObject.path_id, t.m_LocalRotation
                tf[o.path_id] = g; T[g] = (t.m_Father.path_id, (t.m_LocalPosition.x, t.m_LocalPosition.y), math.atan2(2 * (r.w * r.z + r.x * r.y), 1 - 2 * (r.y ** 2 + r.z ** 2)), (t.m_LocalScale.x, t.m_LocalScale.y))
        if not T: continue
        obj = {g: f.objects[g].read() for g in T}; up = {g: tf.get(v[0]) for g, v in T.items()}
        def chain(g):
            while g: yield g; g = up[g]
        def world(g, x, y):
            for a in chain(g):
                _, p, r, s = T[a]; x, y = x * s[0], y * s[1]
                x, y = p[0] + x * math.cos(r) - y * math.sin(r), p[1] + x * math.sin(r) + y * math.cos(r)
            return x, y

        comps, act, flags, saved, levers, size = collections.defaultdict(set), {}, {}, {}, [], None
        for o in f.objects.values():
            if o.type.name != "MonoBehaviour": continue
            raw = o.get_raw_data(); g, c = struct.unpack("<q", raw[4:12])[0], CLASS.get(struct.unpack("<q", raw[20:28])[0], "")
            if g not in T: continue
            comps[g].add(c)
            if c == "tk2dTileMap": t = o.read_typetree(); size = t["width"], t["height"]
            elif c == "TestGameObjectActivator":
                t = o.read_typetree(); tests = [x for q in t["playerDataTest"]["TestGroups"] for x in q["Tests"]]
                if len(tests) == 1 and tests[0]["FieldName"] == "blackThreadWorld" and not t["questTests"] and not t["equipTests"]:
                    for k, v in (("activateGameObject", True), ("deactivateGameObject", False)): act[t[k]["m_PathID"]] = v == bool(tests[0]["BoolValue"])
            elif c in ("DeactivateIfPlayerdataTrue", "DeactivateIfPlayerdataFalse"):
                t = o.read_typetree(); a = t["objectToDeactivate"]["m_PathID"] or g
                if t["boolName"] == "blackThreadWorld": act[a] = c.endswith("False")
                elif c.endswith("True"): flags[a] = t["boolName"]
            elif c == "PersistentBoolItem":
                t = o.read_typetree()["itemData"]
                if not t["IsSemiPersistent"]: n, r = t["ID"] or obj[g].m_Name, t["SceneName"]; saved[o.path_id] = g, n if (r or scene).lower() == scene else f"{r}/{n}"
            elif c in ("Lever", "Lever_tk2d", "PersistentPressurePlate"): levers.append((g, o.read_typetree()))

        on = lambda g, late: all((act[a] == late) if a in act else obj[a].m_IsActive for a in chain(g))
        arena = lambda g: any("BattleScene" in comps[a] or obj[a].m_Name.startswith("Battle Gate") for a in chain(g))      # its gates are open until the fight is on
        solid, touch = {}, collections.defaultdict(list)     # GameObject -> outlines in the world; the triggers of walls
        for o in f.objects.values():
            if o.type.name not in ("BoxCollider2D", "PolygonCollider2D", "EdgeCollider2D"): continue
            c = o.read(); g = c.m_GameObject.path_id
            if g not in T or not c.m_Enabled: continue
            x, y = c.m_Offset.x, c.m_Offset.y
            if o.type.name == "BoxCollider2D":
                w, h = c.m_Size.x / 2, c.m_Size.y / 2; loops = [[(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h), (x - w, y - h)]]
            elif o.type.name == "EdgeCollider2D": loops = [[(p.x + x, p.y + y) for p in c.m_Points]]
            else: loops = [[(p.x + x, p.y + y) for p in q] + [(q[0].x + x, q[0].y + y)] for q in c.m_Points.m_Paths if q]
            loops = [[world(g, *p) for p in l] for l in loops]
            if c.m_IsTrigger: touch[g] += loops
            elif obj[g].m_Layer == 8 and not arena(g): solid.setdefault(g, []).extend(loops)
        if not size: continue
        W, H = (int(v / CELL) for v in size)
        doors = {obj[g].m_Name: world(g, 0, 0) for g in T if re.fullmatch(r"(left|right|top|bot|door)\d+", obj[g].m_Name) and "TransitionPoint" in comps[g]}
        if len(doors) < 2: continue

        def cells(loops):
            out = set()
            for l in loops:
                for (x0, y0), (x1, y1) in zip(l, l[1:]):
                    n = int(max(abs(x1 - x0), abs(y1 - y0)) / CELL * 2) + 1
                    for i in range(n + 1): out.add((int((x0 + (x1 - x0) * i / n) // CELL), int((y0 + (y1 - y0) * i / n) // CELL)))
            return {(x, y) for x, y in out if 0 <= x < W and 0 <= y < H}
        drawn = {g: cells(l) for g, l in solid.items()}

        # barrier: save's name -> [its objects, those it is opened from]
        lever = {g for g, _ in levers}
        under = lambda g: {s for s in solid if g in chain(s)}
        bars = {}
        gates_of, lever_of = set(), set()
        for g, t in levers:
            ids, todo = set(), [v for k, v in t.items() if k not in ("m_GameObject", "persistent", "m_Script")]
            while todo:
                v = todo.pop()
                if isinstance(v, dict):
                    if "m_PathID" in v and not v.get("m_FileID"): ids.add(v["m_PathID"])
                    todo += v.values()
                elif isinstance(v, list): todo += v
            hit = set()
            for i in ids - {0}:
                if i not in f.objects: continue
                o = f.objects[i]; a = i if i in T else None
                if a is None and o.type.name in ("MonoBehaviour", "Animator", "BoxCollider2D", "Transform"): a = struct.unpack("<q", o.get_raw_data()[4:12])[0]
                if a in T and g not in chain(a) and a not in chain(g): hit |= under(a)
            own = saved.get((t.get("persistent") or {}).get("m_PathID")) or next((v for v in saved.values() if v[0] == g), None)
            name = f"flag:{t['playerDataBool']}" if t.get("playerDataBool") else own and own[1]
            if hit and name: b = bars.setdefault(name, [set(), []]); b[0] |= hit; b[1].append(g); gates_of |= hit; lever_of.add(name)
        for g, name in saved.values():
            if comps[g] & NOT or any(g == l for l, _ in levers) or not (s := under(g) - gates_of): continue
            b = bars.setdefault(name, [set(), []]); b[0] |= s
            if "Gate" not in comps[g] and not name in lever_of: b[1].append(g)      # a gate opens by its lever only, here or in another room
        for g, name in flags.items():
            if g in T and (s := under(g) - gates_of) and not comps[g] & NOT: bars.setdefault("flag:" + name, [set(), []])[0].update(s)

        ids = {n: [n] for n in bars}
        for n in [n for n in bars if n.startswith("flag:")]:             # a flag that takes away what can be broken here too
            for m in bars:
                if m != n and not m.startswith("flag:") and bars[n][0] & bars[m][0]: ids[m].append(n); bars[m][0] |= bars[n][0]; ids.pop(n, None)
        bars = {n: b for n, b in bars.items() if n in ids}
        every = set().union(*(b[0] for b in bars.values())) if bars else set()
        def rooms(late, standing):
            grid = np.zeros((W, H), bool)
            for g, c in drawn.items():
                if (g in standing or g not in every) and on(g, late):
                    for p in c: grid[p] = True
            return ndimage.label(~ndimage.binary_dilation(grid, iterations=1))[0]
        def at(lab, x, y, reach=8):                          # the open space nearest to a point
            x, y, best = int(x // CELL), int(y // CELL), None
            for i in range(max(0, x - reach), min(W, x + reach + 1)):
                for j in range(max(0, y - reach), min(H, y + reach + 1)):
                    if lab[i, j] and (best is None or (i - x) ** 2 + (j - y) ** 2 < best[0]): best = (i - x) ** 2 + (j - y) ** 2, int(lab[i, j])
            return best and best[1]
        def sides(lab): return {d: at(lab, *p) for d, p in doors.items()}
        def split(free, cut):                                # the doors together in free that are apart in cut: [(label in cut, [doors])] for each such group
            out = []
            for l in {v for v in free.values() if v}:
                by = collections.defaultdict(list)
                for d in doors:
                    if free[d] == l and cut[d]: by[cut[d]].append(d)
                if len(by) > 1: out.append(sorted((k, sorted(v)) for k, v in by.items()))
            return out

        free = {late: sides(rooms(late, ())) for late in (False, True)}
        for a, b, n in ((False, True, 3), (True, False, 2)):
            for s in split(free[a], free[b]): rows.append({"scene": scene, "ids": [], "act": n, "sides": [d for _, d in s], "from": []})
        for name, (objs, by) in bars.items():
            got = {}
            for late in (False, True):
                if not any(on(g, late) for g in objs): continue
                lab = rooms(late, objs)
                for s in split(free[late], sides(lab)):
                    reach = set()
                    for g in by:
                        if not on(g, late): continue
                        if g in solid or not touch[g]: spots = [world(g, 0, 0)] if not under(g) else [(x * CELL, y * CELL) for a in under(g) for x, y in drawn[a]]
                        else: spots = [(x * CELL, y * CELL) for x, y in cells(touch[g])]
                        for x, y in spots:
                            i, j = int(x // CELL), int(y // CELL); n = TOL if g in lever or "One Way" in obj[g].m_Name or "OneWay" in obj[g].m_Name else 2 * TOL; reach |= set(np.unique(lab[max(0, i - n):i + n + 1, max(0, j - n):j + n + 1]).tolist())
                    got[late] = got.get(late, []) + [([d for _, d in s], [n for n, (k, _) in enumerate(s) if k in reach])]
            if got.get(False) == got.get(True): todo = [(0, got.get(True) or [])]
            else: todo = [(2, got.get(False) or []), (3, got.get(True) or [])]
            for n, l in todo:
                for s, o in l: rows.append({"scene": scene, "ids": ids[name], "act": n, "sides": s, "from": o})
    return rows


def main():
    for o in UnityPy.load(glob.glob(f"{AA}/*monoscripts.bundle")[0]).objects:
        if o.type.name == "MonoScript": CLASS[o.path_id] = o.read().m_ClassName
    with ProcessPoolExecutor(8, mp_context=multiprocessing.get_context("fork")) as ex:
        rows = [r for l in ex.map(scan, sorted(glob.glob(f"{AA}/scenes_scenes_scenes/*.bundle")), chunksize=4) for r in l]
    geo = json.load(gzip.open(sys.argv[2])); ways = collections.defaultdict(list)
    for e, l in geo["edges"].items():
        for out, _ in l:
            if p := geo["ports"].get(out): ways[p[0].lower(), p[1]].append(e.split(">"))
    keep = []
    for r in rows:
        for i in r["ids"] if len(r["ids"]) == 1 else ():
            if d := NEXT.get((r["scene"], i.removeprefix("flag:"))): r["from"] = [n for n, s in enumerate(r["sides"]) if d in s]
        if not r["from"] and r["ids"] and all(i.startswith("flag:") for i in r["ids"]): print("by a flag, not from any side:", r["scene"], r["ids"], r["act"], r["sides"])
        if OPEN & {(r["scene"], i) for i in r["ids"]}: continue
        if (r["from"] or (r["act"] == 3 and not r["ids"])) and len(r["from"]) < len(r["sides"]):
            r["doors"] = r["sides"]; r["sides"] = [[w for d in s for w in ways[r["scene"], d]] for s in r["sides"]]
            if sum(map(bool, r["sides"])) > 1: keep.append(r)
            else: print("not in the logic:", r["scene"], r["ids"], r["doors"])
    dest = os.path.join(os.path.dirname(os.path.realpath(__file__)), "logic", "gates.json")
    with open(dest, "w") as f: f.write("[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in keep) + "\n]\n")
    print(f"{dest}: {len(keep)} of {len(rows)} in {len({r['scene'] for r in keep})} rooms")


if __name__ == "__main__": main()
