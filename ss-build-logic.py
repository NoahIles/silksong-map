#!/usr/bin/env python3
"""Rebuild logic/ss_graph.json.gz: Silksong room logic for ss-check.py.

Source: github.com/Batatvideogames/silksong-archipelago-randomizer (MIT, (c) 2026 Moriko), read at a pinned commit,
plus pickup object names from the installed game's scene bundles (needed to match the save's persistentBools).

  nix run nixpkgs#uv -- run -q --with UnityPy python -I ss-build-logic.py <Silksong_Data dir> <commit sha> <download dir>
"""
import ast, glob, gzip, json, os, re, sys, urllib.request, warnings
from concurrent.futures import ProcessPoolExecutor
warnings.filterwarnings("ignore")
RAW = "https://raw.githubusercontent.com/Batatvideogames/silksong-archipelago-randomizer"
FILES = {"room_graph_data.json": "APWorld/silksong", "location_display_names.py": "APWorld/silksong",
         "CheckMapMarkerManifest.cs": "src/SilksongRandomizer", "CoreLocationManifest.cs": "src/SilksongRandomizer",
         "LocationSet.cs": "src/SilksongRandomizer"}
PICK = re.compile(r"^(Heart Piece|Silk Spool|Collectable Item Pickup|.*[Pp]ickup|.*[Cc]ocoon|.*Chest)")


def pickups(args):
    """[(name, x, y)] of pickup-like objects in one scene bundle."""
    scene, path = args
    import UnityPy
    UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.50f1"
    name, tr, out = {}, {}, []
    for o in UnityPy.load(path).objects:
        if o.type.name == "GameObject":
            name[o.path_id] = o.peek_name() or ""
        elif o.type.name in ("Transform", "RectTransform"):
            t = o.read(); p = t.m_LocalPosition
            tr[o.path_id] = (t.m_GameObject.path_id, t.m_Father.path_id, p.x, p.y)
    for g, f, x, y in tr.values():
        if PICK.match(name.get(g, "")):
            while f in tr:  # ponytail: ignores parent scale/rotation, the 3-unit match radius absorbs most of it
                _, f, a, b = tr[f]; x += a; y += b
            out.append((name[g], x, y))
    return scene, out


def main(data, sha, dl):
    os.makedirs(dl, exist_ok=True)
    for f, d in FILES.items():
        if not os.path.exists(f"{dl}/{f}"):
            urllib.request.urlretrieve(f"{RAW}/{sha}/{d}/{f}", f"{dl}/{f}")
    read = lambda f: open(f"{dl}/{f}", encoding="utf-8").read()
    src = json.loads(read("room_graph_data.json"))

    # the mod says "Mask Shard: Bilewater", the graph says "Bilewater - Mask Shard", with a table of exceptions
    ren = {}
    for n in ast.walk(ast.parse(read("location_display_names.py"))):
        if isinstance(n, ast.Dict):
            ren.update({k.value: v.value for k, v in zip(n.keys, n.values)
                        if isinstance(k, ast.Constant) and isinstance(v, ast.Constant)})
    def names(n):
        a, sep, b = n.partition(": ")
        out = [n, ren.get(n)]
        if sep:
            area, num, k = b.rpartition(" #")
            out += [b, f"{area} - {a} #{k}" if num and k.isdigit() else f"{b} - {a}"]
        return [x for x in out + [ren.get(x) for x in out if x] if x]

    checks = {c["canonical_location"] for r in src["rooms"] for c in r["checks"] if c["canonical_location"]}
    loc = {}
    for n, s, x, y in re.findall(r'new MapCheckPosition\("([^"]+)", "([^"]+)", ([-\d.]+)f, ([-\d.]+)f', read("CheckMapMarkerManifest.cs")):
        for c in names(n):
            if c in checks: loc.setdefault(c, {"scene": s, "x": float(x), "y": float(y)})
    for n, flag in re.findall(r'new NativeShopLocation\(\s*"[^"]+",\s*"([^"]+)",\s*"([^"]+)"', read("CoreLocationManifest.cs")):
        for c in names(n):
            if c in checks: loc.setdefault(c, {})["flag"] = flag

    for flag, n in re.findall(r'"Boss Completion: (\w+)",\s*"(Boss: [^"]+)"', read("LocationSet.cs")):
        loc.setdefault(n, {})["flag"] = flag

    files = {os.path.basename(p)[:-7]: p for p in glob.glob(f"{data}/StreamingAssets/aa/StandaloneLinux64/scenes_scenes_scenes/*.bundle")}
    want = sorted({l["scene"] for l in loc.values() if "scene" in l and l["scene"].lower() in files})
    with ProcessPoolExecutor(6) as ex:
        found = dict(ex.map(pickups, [(s, files[s.lower()]) for s in want]))
    for l in loc.values():
        near = sorted((abs(x - l["x"]) + abs(y - l["y"]), n) for n, x, y in found.get(l.get("scene"), []))
        if near and near[0][0] < 3: l["id"] = near[0][1]
        l.pop("x", None); l.pop("y", None)

    req = lambda x: {"raw": re.sub(r"\s*\n\s*", " ", x["requirement"]["raw"] or "").strip(), "dnf": x["requirement"]["dnf"] if x["logic_status"] == "active" else []}
    port = {t["id"]: t["source_node_id"] for r in src["rooms"] for t in r["transitions"]}
    out = {"source": f"{RAW} @ {sha} (MIT, (c) 2026 Moriko)", "start": src["assumptions"]["starting_nodes"],
           "arrivals": src["assumptions"]["story_arrivals"], "locations": loc, "rooms": {}, "edges": [], "events": [], "checks": []}
    for r in src["rooms"]:
        out["rooms"][r["id"]] = r["name"]
        for t in r["transitions"]:
            to = port.get(t["target"]["port_id"])
            if to: out["edges"].append([t["source_node_id"], to, req(t)])
        out["edges"] += [[c["source_node_id"], c["target_node_id"], req(c)] for c in r["connections"]]
        out["events"] += [[e["id"], e["label"], e["kind"], e["node_id"], req(e)] for e in r["events"]]
        out["checks"] += [[c["canonical_location"] or c["label"], c["node_id"], req(c)] for c in r["checks"]]
    dest = os.path.join(os.path.dirname(os.path.realpath(__file__)), "logic", "ss_graph.json.gz")
    with open(dest, "wb") as f:  # mtime=0: same input, same bytes
        f.write(gzip.compress(json.dumps(out, separators=(",", ":")).encode(), mtime=0))
    print(f"{dest}: {len(out['rooms'])} rooms, {len(out['edges'])} edges, {len(checks)} locations, "
          f"{sum('scene' in l for l in loc.values())} with a scene, {sum('id' in l for l in loc.values())} with a pickup id, {sum('flag' in l for l in loc.values())} with a shop flag")


if __name__ == "__main__":
    main(*sys.argv[1:4])
