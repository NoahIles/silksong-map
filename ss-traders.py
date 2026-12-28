#!/usr/bin/env python3
"""Pictures of the shopkeepers and icons of the abilities, cut from the installed game's own sprites, for the page. Run once; ss-map.py picks them up.

  nix run nixpkgs#uv -- run -q --with UnityPy python -I ss-traders.py <Silksong_Data dir> [out dir]

They go to ~/.local/share/silksong-map/{traders,moves}, never into this repo. Without them the page falls back to the small
figures pharloom-calculator ships, with none of Grindle or Shakra, and names the abilities without an icon.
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

CORE = "Inv_0029_spell_core_outer_icons_0000_1"
MOVES = {  # item in ss-check.py's HAVE: sprite in the inventory's atlas, or the tool items' own bundle
    "Cling Grip": CORE + "_wall_jump", "Clawline": CORE + "_harpoon_dash", "Swift Step": CORE + "_sprint", "Silk Soar": CORE + "_super_jump", "Needolin": CORE,
    "Drifter's Cloak": "I_spine_cloak", "Faydown Cloak": "I_spine_cloak_down",
    "Silkspear": "S_needle_throw", "Thread Storm": "S_thread_sphere", "Cross Stitch": "S_parry", "Sharpdart": "S_thread_dash", "Rune Rage": "S_bomb", "Pale Nails": "S_finger_blade",
    **{f"Crest: {c}": f"Hornet_Inv_crest_icon_small__{s}" for c, s in (("Architect", "0000_mechanist"), ("Beast", "0001_beast"), ("Hunter", "0002_hunter_01"),
       ("Wanderer", "0004_wanderer"), ("Reaper", "0005_reaper"), ("Witch", "0006_witch"), ("Shaman", "0007_shaman"))},
    "Scuttlebrace": "T_steel_spine", "Silkspeed Anklets": "T_icon_sprintmaster", "Flea Brew": "T_flea_brew", "Plasmium Phial": "T_syringe_lifeblood", "Voltvessels": "_0004_T_lightning__0000_1",
    "Straight Pin": "T_straight_pin", "Threefold Pin": "T_tri_pin", "Longpin": "T_claw_javelin", "Throwing Ring": "T_shakra_ring", "Curveclaw": "T_curve_claw", "Cogwork Wheel": "T_cogwork_saw",
    "Sting Shard": "T_sting_shard", "Pimpillo": "T_pimpilo", "Conchcutter": "T_Conch_Drill_Shot", "Delver's Drill": "T_Spine_head", "Flintslate": "Hornet_icon_0003_T_flintstone",
    "Rosary Cannon": "_0004_T_rosary_cannon_loaded", "Magma Bell": "Hornet_T_lava_charm", "Multibinder": "T_multi_bind", "Weavelight": "T_icon_white_ring", "Reserve Bind": "T_focus_spool",
    "Silkshot (Original)": "_0001_T_web_shot_forge_runes", "Silkshot (Forge Daughter)": "_0002_T_web_shot_forge", "Silkshot (Twelfth Architect)": "_0003_T_web_shot_architect",
}


def moves(game, out):
    os.makedirs(out, exist_ok=True)
    aa = f"{game}/StreamingAssets/aa/StandaloneLinux64"
    found = {o.peek_name(): o for b in ("atlases_assets_assets/sprites/_atlases/inventory", "dataassets_assets_assets/dataassets/tools/toolitems")
             for f in (f"{aa}/{b}.spriteatlas.bundle", f"{aa}/{b}.bundle") if os.path.exists(f) for o in UnityPy.load(f).objects if o.type.name == "Sprite"}
    for item, sprite in MOVES.items():
        im = found[sprite].read().image.convert("RGBA"); im = im.crop(im.getbbox())
        im.thumbnail((64, 64), Image.Resampling.LANCZOS)     # shown at 26 px
        im.save(f"{out}/{item.lower().replace(':', '').replace(chr(39), '').replace(' ', '-')}.webp", quality=90, method=6)
    print(len(MOVES), "icons of moves")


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
    moves(sys.argv[1], os.path.join(os.path.dirname(out.rstrip("/")), "moves"))
