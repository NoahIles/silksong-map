#!/usr/bin/env python3
"""Pictures of the shopkeepers and wish givers, and icons of the abilities, wishes and journal entries, cut from the installed game's own sprites, for the page. Run once; ss-map.py picks them up.

  nix run nixpkgs#uv -- run -q --with UnityPy python -I ss-traders.py <Silksong_Data dir> [out dir]

They go to ~/.local/share/silksong-map/{traders,moves,quests,journal}, never into this repo. Without them the page falls back to the small
figures pharloom-calculator ships, with none of Grindle, Shakra or the wish givers, names the abilities without an icon, and gives all wishes the same one.
"""
import json, os, sys, warnings
import UnityPy
from PIL import Image, ImageDraw
warnings.filterwarnings("ignore")
UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.50f1"
SIZE = 192                                                   # shown at 96 px, so sharp on a phone too
FIGURES = {  # vendor, or words of a wish's `giver` in logic/wishes.json: bundle, sprite collection, frame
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
    "tipp-and-pill": ("tk2dcollections_assets_areabell", "Couriers Packless Cln", "short_packless_idle0000"),
    "caretaker": ("tk2dcollections_assets_areaenclave", "Enclave Pilgrims Cln", "caretaker_talk0000"),
    "seamstress": ("tk2dcollections_assets_areawilds", "Seamstress Cln", "talk0002"),
    "greyroot": ("tk2dcollections_assets_areashellwood", "Wood Witch Cln", "WW_idle0000"),
    "yarnaby": ("tk2dcollections_assets_areabell", "Doctor Fly Cln", "antic0000"),
    "zylotol": ("tk2dcollections_assets_areacrawl", "Blue Scientist Cln", "S_idle0000"),
    "crull-and-benjin": ("tk2dcollections_assets_areadust", "Dust Traders Cln", "dust_trader_small0000"),
    "huntress": ("tk2dcollections_assets_areaswamp", "Huntress Cln", "Huntress0006"),
    "mergwin": ("tk2dcollections_assets_areasong", "Great Gourmand Cln", "servant_idle0000"),
    "nuu": ("tk2dcollections_assets_areagreymoor", "Hunter Fan Inside Cln", "Hunter_fan_idle0003"),
    "green-prince": ("tk2dcollections_assets_areagreymoor", "Green Prince Stand Cln", "Prince_Stand0000"),
    "bell-beast": ("tk2dcollections_assets_areabellway", "Bone Beast NPC Cln", "BB_shake0000"),
}
BOARDS = {  # the same for wish boards: atlas, sprite. Songclave's has none of its own
    "bellhart-wish-board": ("bell", "belltown_quest_board_larger"), "bone-bottom-wish-board": ("bonetown", "bonebottom_quest_board"), "pharloom-bay-wish-board": ("bay", "Bay_wishwall_0000_1_boards"),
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


def journal(game, out):
    """The Hunter's Journal's icon of each enemy, by the save's name for it."""
    os.makedirs(out, exist_ok=True); aa = f"{game}/StreamingAssets/aa/StandaloneLinux64"
    env = UnityPy.load(f"{aa}/dataassets_assets_assets/dataassets/enemyjournal/journalrecords.bundle", *(f"{aa}/atlases_assets_assets/sprites/_atlases/journal_enemy_{b}.spriteatlas.bundle" for b in ("icons", "icons_patch", "images", "images_patch")))
    cabs, n = {f.name.lower(): f for f in env.assets}, 0
    for f in list(cabs.values()):
        for o in list(f.objects.values()):
            if o.type.name != "MonoBehaviour": continue
            t = o.read_typetree(); p = t["iconSprite"]; at = cabs.get(f.externals[p["m_FileID"] - 1].path.split("/")[-1].lower()) if p["m_FileID"] else f
            if not at or p["m_PathID"] not in at.objects: print("no icon:", t["m_Name"]); continue
            im = at.objects[p["m_PathID"]].read().image.convert("RGBA"); im.thumbnail((72, 72), Image.Resampling.LANCZOS)      # shown at 36 px
            im.save(f"{out}/{t['m_Name']}.webp", quality=85, method=6); n += 1
    print(n, "icons of the journal")


LOG = [f"dataassets_assets_assets/dataassets/{b}" for b in ("questsystem/quests", "questsystem/mainquests", "questsystem/types", "questsystem/proxies", "collectables/collectableitems",
       "collectables/fakecollectables", "collectables/relics", "enemyjournal/journalrecords", "tools/toolitems")] + [f"atlases_assets_assets/sprites/_atlases/{b}.spriteatlas" for b in ("inventory", "inventory_patch", "inventory_furniture_items", "journal_enemy_icons", "ui", "fleascoreboard")]


def quests(game, out):
    """The quest log's icons, and quests.json: {quest: {icon: its type's, asks: {what it counts: icon}}}, by the names the save uses."""
    os.makedirs(out, exist_ok=True)
    env = UnityPy.load(*(f"{game}/StreamingAssets/aa/StandaloneLinux64/{b}.bundle" for b in LOG))
    cabs = {f.name.lower(): f for f in env.assets}
    def ref(f, p):                                           # (file, object) a reference leads to, None if it is empty
        if not p or not p["m_PathID"]: return None
        f = f if not p["m_FileID"] else cabs.get(f.externals[p["m_FileID"] - 1].path.split("/")[-1].lower())
        return f and p["m_PathID"] in f.objects and (f, f.objects[p["m_PathID"]]) or None
    cut = {}
    def icon(f, *refs):
        o = next((r[1] for p in refs if (r := ref(f, p))), None)
        if o: cut[o.peek_name()] = o
        return o and o.peek_name()
    def counted(f, t): return icon(f, *(t.get(k) for k in ("icon", "questCounterSprite", "iconSprite", "inventorySprite", "counterSprite")))
    log = {}
    for f in list(cabs.values()):
        for o in f.objects.values():
            if o.type.name != "MonoBehaviour": continue
            try: t = o.read_typetree()
            except Exception: continue
            if t["m_Name"] == "Clover Heart": clover = counted(f, t)
            if "displayName" not in t or not ("questType" in t or "typeIcon" in t): continue
            kind, asks = ref(f, t.get("questType")), {}
            for g in t.get("targets", []) + [{"Counter": t.get("targetCounter")}]:
                c = ref(f, g["Counter"]); ct = c and c[1].read_typetree()
                if not c and not ref(f, g.get("AltSprite")): continue
                tests = [x["FieldName"] for a in g.get("AltTest", {}).get("TestGroups", []) for x in a["Tests"]]
                if i := icon(f, g.get("AltSprite"), t.get("counterIconOverride")) or (c and counted(c[0], ct)): asks[ct["m_Name"] if ct else " ".join(tests)] = i
            log[t["m_Name"]] = {"icon": icon(kind[0], kind[1].read_typetree()["icon"]) if kind else icon(f, t.get("typeIcon")), "asks": asks}
    log["Black Thread Pt5 Heart"]["asks"]["Clover Heart"] = clover      # the only one of the hearts without an entry of its own
    for name, o in cut.items():
        im = o.read().image.convert("RGBA"); im = im.crop(im.getbbox())
        if name == "Black Thread Core":                      # the journal's picture fills its square
            hole = Image.new("L", im.size); ImageDraw.Draw(hole).ellipse((0, 0, im.width - 1, im.height - 1), fill=255); im.putalpha(hole)
        im.thumbnail((96, 96), Image.Resampling.LANCZOS)     # shown at 40 px at most
        box = Image.new("RGBA", (96, 96)); box.paste(im, ((96 - im.width) // 2, (96 - im.height) // 2))
        box.save(f"{out}/{name}.webp", quality=90, method=6)
    json.dump(log, open(f"{out}/quests.json", "w"), indent=1)
    print(len(cut), "icons of", len(log), "quests")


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
    def board(atlas, sprite):
        env = UnityPy.load(f"{sys.argv[1]}/StreamingAssets/aa/StandaloneLinux64/atlases_assets_assets/sprites/_atlases/{atlas}.spriteatlas.bundle")
        im = next(o for o in env.objects if o.type.name == "Sprite" and o.peek_name() == sprite).read().image.convert("RGBA"); return im.crop(im.getbbox())
    for vendor, at in (FIGURES | BOARDS).items():
        im = board(*at) if vendor in BOARDS else sprites(sys.argv[1], *at[:2])[at[2]]()
        im.thumbnail((SIZE, SIZE), Image.Resampling.LANCZOS)
        im.save(f"{out}/{vendor}.webp", quality=90, method=6)
        print(vendor, im.size)
    moves(sys.argv[1], os.path.join(os.path.dirname(out.rstrip("/")), "moves"))
    quests(sys.argv[1], os.path.join(os.path.dirname(out.rstrip("/")), "quests"))
    journal(sys.argv[1], os.path.join(os.path.dirname(out.rstrip("/")), "journal"))
