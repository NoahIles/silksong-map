#!/usr/bin/env python3
"""Where the logic's rooms, doors and locations are on the game's map. Run by the Nix build.

  python3 -I ss-map-build.py <randomizer files dir> <room_graph_data.json> <pharloom-calculator dir> <wishes.json> <out geo.json.gz>

Sources, all MIT: Batatvideogames/silksong-archipelago-randomizer (room -> scene, port -> gate, location x/y) and
betorzdev/pharloom-calculator (js/map.js room boxes, kb/data/game doors, scene sizes, benches, js/shop.js prices, read from the game).
A point of a scene goes where the game puts Hornet's compass: x/width across the room's box, y/height up it
(GameMap.GetMapPosition). Every position carries how it was found:
  exact  the game's own coordinates in a room the map draws
  door   inside a room the map doesn't draw: put at the door that leads to it
  room   only the room is known: its middle

The output holds outlines of the game's own map, so it is built by package.nix (which pins both
sources) and never committed to this public repo.
"""
import ast, base64, collections, gzip, json, re, sys, zlib

# Where the Green Prince is, by the save's GreenPrinceLocation (DustCage, Song04, CogDancers, Clover): his object in each scene (1.1.33502).
PRINCE = [("Dust_02", 19.0, 25.5), ("Song_04", 60.7, 5.2), ("Cog_Dancers", 20.1, 9.4), ("Clover_01", 116.4, 10.2)]


def main(ap, graph, pc, wishes, out):
    rd = lambda p: open(p, encoding="utf-8").read()
    js = rd(f"{pc}/js/map.js"); i = js.index("SS.map = ") + 9; M = json.loads(js[i:js.index(";\n", i)])
    kb = lambda f: json.loads(rd(f"{pc}/kb/data/game/{f}.json"))
    pick, doors, drawn = kb("pickups"), kb("entrances")["doors"], kb("map-drawn")["rooms"]
    size, BOX = pick["sizes"], {k.lower(): v for k, v in M["ROOMS"].items()}

    gate, into = {}, collections.defaultdict(list)          # (scene, gate) -> x, y ; scene -> doors that lead into it
    for target, ds in doors.items():
        for scene, g, x, y in ds:
            gate[scene, g] = (x, y); into[target].append((scene, g, x, y))

    def place(scene, x=None, y=None, seen=()):
        """(map x, map y, how) or None."""
        s = scene.lower(); b, z = BOX.get(s), size.get(s)
        if b and b[2] and z and x is not None: return round(b[0] + x / z[0] * b[2], 1), round(b[1] + (1 - y / z[1]) * b[3], 1), "exact"
        if b: return round(b[0] + b[2] / 2, 1), round(b[1] + b[3] / 2, 1), "room"
        for s2, g, dx, dy in into.get(s, ()):               # not drawn: the door that leads in
            if s2 not in seen and s2 in BOX and (p := place(s2, dx, dy, (*seen, s))): return p[0], p[1], "door"
        return None

    # logic room -> scene: mapping.py gives scene -> index into maps.json, whose names are the logic's room names
    idx = dict((int(n), s) for s, n in re.findall(r'"([^"]+)":\s*(\d+)', rd(f"{ap}/mapping.py").split("mapping = {")[1].split("}")[0]))
    byname = {m["name"]: idx[n] for n, m in enumerate(json.loads(rd(f"{ap}/maps.json"))) if n in idx}
    R = json.loads(rd(graph))["rooms"]
    rooms = {r["id"]: byname.get(r["name"]) for r in R}

    anchors = json.loads(rd(f"{ap}/entrance_anchors.json"))  # its x/y are off for 1 door in 5: only scene and gate are used
    port = {t["id"]: t for r in R for t in r["transitions"]}
    side = collections.Counter((s, re.sub(r"\d.*", "", g)) for s, g in gate)
    P = {}
    for pid, a in anchors.items():
        xy = gate.get((a["scene"].lower(), a["gate"]))
        if xy: P[pid] = [a["scene"], a["gate"], *(place(a["scene"], *xy) or (None, None, None)), round(xy[0] / size[a["scene"].lower()][0], 2), round(xy[1] / size[a["scene"].lower()][1], 2)]
    edges = collections.defaultdict(list)                    # "node>node" -> [port out, port in]
    for pid, t in port.items():
        to = port.get(t["target"]["port_id"])
        if not to: continue
        a, b = rooms.get(pid.split("@")[0]), rooms.get(to["id"].split("@")[0])
        for p, s, o in ((pid, a, b), (to["id"], b, a)):      # no anchor, but the two scenes share a single door
            if p not in P and s and o:
                ds = [d for d in into.get(o.lower(), ()) if d[0] == s.lower()]
                if len(ds) == 1 and (q := place(s, *ds[0][2:])): P[p] = [s, ds[0][1], *q, round(ds[0][2] / size[s.lower()][0], 2), round(ds[0][3] / size[s.lower()][1], 2)]
        edges[t["source_node_id"] + ">" + to["source_node_id"]].append([pid, to["id"]])

    for p in P.values(): p.append(side[p[0].lower(), re.sub(r"\d.*", "", p[1])])   # how many exits on that side
    pos = next(ast.literal_eval(n.value) for n in ast.parse(rd(f"{ap}/location_positions.py")).body if isinstance(n, ast.Assign))
    W = json.loads(rd(wishes))                               # not in the randomizer: read from the game's scenes (1.1.33502)
    pos = [*pos, *({"name": p["n"], "scene": p["at"][0], "x": p["at"][1], "y": p["at"][2]} for w in W["wishes"] for p in w["parts"] + w.get("first", []) if "at" in p)]
    for w in W["wishes"]:
        for k, v in (("Accept", w.get("giver")), ("Hand in", w.get("hand") or w.get("giver"))):
            v = W["givers"].get(v, v) if isinstance(v, str) else v
            if v: pos.append({"name": f"{k}: {w['name']}", "scene": v[1], "x": v[2], "y": v[3]})
    loc = {}
    for p in pos:
        if p["name"] in loc: continue
        q = place(p["scene"], p["x"], p["y"])
        if q: loc[p["name"]] = [p["scene"], *q]
    for r in R:                                              # nothing better: the middle of the check's room
        for c in r["checks"]:
            n = c["canonical_location"] or c["label"]
            if n not in loc and rooms[r["id"]] and (q := place(rooms[r["id"]])): loc[n] = [rooms[r["id"]], q[0], q[1], "room"]

    stations = {}                                            # scene -> station name, from the station checks
    for n, (s, *_) in loc.items():
        if m := re.fullmatch(r"(.+?) - (?:Ventrica|Bellway)", n): stations[s] = m[1]
    pins = [[p[0], p[1], p[2], p[3]] for p in M["PINS"]]
    benches = {s: place(s, *xy[:2]) for s, xy in pick["benches"].items()}
    opened = {r[0].lower(): r[2:4] for r in kb("gating")["receptacles"] if r[2] or r[3]}   # what the save sets once it's open: a scene bool's id, or a playerData flag
    locks = {s: [*place(s, *v[0][1:3]), s, *opened.get(s, (None, None))] for s, v in pick["locks"].items() if len(v) == 1 and place(s, *v[0][1:3])}   # several in one room: which is which isn't known
    masks = {s: [x, y, w, h, base64.b64encode(zlib.decompress(base64.b64decode(b))).decode()] for s, (x, y, w, h, b) in drawn.items()}
    for l in loc.values():                                  # the game has it well outside the shape the map draws for its room
        x, y, w, h, b = masks.get(l[0].lower(), (0, 0, 0, 0, "")); raw, row = base64.b64decode(b), (w + 7) >> 3
        if w and l[3] == "exact" and not any(raw[j * row + (i >> 3)] >> (7 - (i & 7)) & 1 for j in range(h) for i in range(w) if (x + i - l[1]) ** 2 + (y + j - l[2]) ** 2 < 144): l[3] = "off"
    boxes = {k: v[:4] for k, v in M["ROOMS"].items() if v[2]}
    js = rd(f"{pc}/js/shop.js")                              # generated there, one JSON row a line
    rows = lambda name: re.search(rf"const {name} = [\[{{]\n(.*?)\n  [\]}}];", js, re.S)[1].splitlines()
    scenes = json.loads("{" + "".join(rows("VENDORS")).rstrip(",") + "}")
    needle = {k: int(v) for k, v in re.findall(r'"(\w+)": (\d+)', re.search(r"const NEEDLE = (.*)", js)[1])}
    shop = [{k: r[k] for k in ("vendor", "tool", "name", "price", "craftmetal") if k in r} | {"scenes": scenes[r["vendor"]]} for r in (json.loads(l.strip().rstrip(",")) for l in rows("SHOP"))]
    stalls = {v: p for v, s in scenes.items() if (p := place(s[0]))}
    geo = {"rooms": rooms, "ports": P, "edges": edges, "loc": loc, "stations": stations, "pins": pins, "benches": benches, "locks": locks, "masks": masks, "boxes": boxes, "shop": shop, "stalls": stalls, "prince": [place(*p) for p in PRINCE], "needle": needle}
    with open(out, "wb") as f: f.write(gzip.compress(json.dumps(geo, separators=(",", ":")).encode(), mtime=0))
    how = collections.Counter(v[3] for v in loc.values()); ph = collections.Counter(p[4] for p in P.values())
    print(f"{out}: {sum(bool(v) for v in rooms.values())}/{len(rooms)} rooms with a scene, {len(P)}/{len(port)} ports placed {dict(ph)}, {len(loc)} locations {dict(how)}")


if __name__ == "__main__":
    main(*sys.argv[1:6])
