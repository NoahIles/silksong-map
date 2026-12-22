#!/usr/bin/env python3
"""Pictures of the shopkeepers, cut from the installed game's own sprites, for the page. Run once; ss-map.py picks them up.

  nix run nixpkgs#uv -- run -q --with UnityPy python -I ss-traders.py <Silksong_Data dir> [out dir]

They go to ~/.local/share/silksong-map/traders, never into this repo. Without them the page falls back to the small
figures pharloom-calculator ships, with none of Grindle or Shakra.
"""
import os, sys, warnings
import UnityPy
from PIL import Image
warnings.filterwarnings("ignore")
UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.50f1"
SIZE = 192                                                   # shown at 96 px, so sharp on a phone too
FIGURES = {  # vendor: bundle, sprite collection, frame
    "grindle": ("thief_assets_all", "Thief Cln", "Thief_idle0000"),
    "forge-daughter": ("tk2dcollections_assets_areadocks", "Forge Daughter Cln", "idle_look_right_loop0000"),
    "frey": ("tk2dcollections_assets_areabell", "Belltown Shop Cln", "belltown_shop_standard0000"),
    "jubilana": ("tk2dcollections_assets_areasong", "City Merchant Cln", "idle0002"),
    "mort": ("tk2dcollections_assets_areabone", "Pilgrims Rest Shop Cln", "Pilgrims_Rest_Shop0000"),
    "mottled-skarr": ("tk2dcollections_assets_areaant", "Ant Merchant Cln", "AM_idle000"),
    "pebb": ("tk2dcollections_assets_areamoss", "Bonechurch Shopkeep Cln", "Bonechurch_shopkeep0008"),
    "twelfth-architect": ("tk2dcollections_assets_areaunderstore", "Architect Cln", "talk_left0002"),
    "shakra": ("tk2dcollections_assets_mapper", "Mapper Cln", "Mapper_talk_listen_loop0000"),
    "plinney": ("tk2dcollections_assets_areabell", "Plinney Inside Cln", "plinney_inside0001"),
}


def sprites(game, bundle, collection):
    """{frame name: function that cuts it out}"""
    by = {o.path_id: o for o in UnityPy.load(f"{game}/StreamingAssets/aa/StandaloneLinux64/{bundle}.bundle").objects}
    for o in by.values():
        if o.type.name != "MonoBehaviour": continue
        try: t = o.read_typetree()
        except Exception: continue
        if t.get("spriteCollectionName") == collection: break
    else: sys.exit(f"{bundle}: no collection {collection}")
    sheets = {}
    def cut(d):
        ref = t["textures"][d["materialId"]]["m_PathID"]
        im = sheets.get(ref) or sheets.setdefault(ref, by[ref].read().image.convert("RGBA"))
        us, vs = [p["x"] for p in d["uvs"]], [1 - p["y"] for p in d["uvs"]]
        im = im.crop((round(min(us) * im.width), round(min(vs) * im.height), round(max(us) * im.width), round(max(vs) * im.height)))
        if d["flipped"]: im = im.transpose(Image.Transpose.TRANSVERSE)
        return im.crop(im.getbbox())
    return {d["name"]: lambda d=d: cut(d) for d in t["spriteDefinitions"] if d["name"]}


if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/.local/share/silksong-map/traders")
    os.makedirs(out, exist_ok=True)
    for vendor, (bundle, collection, frame) in FIGURES.items():
        im = sprites(sys.argv[1], bundle, collection)[frame]()
        im.thumbnail((SIZE, SIZE), Image.Resampling.LANCZOS)
        im.save(f"{out}/{vendor}.webp", quality=90, method=6)
        print(vendor, im.size)
