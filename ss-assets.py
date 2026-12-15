
# Silksong asset lookups. Usage: ss-assets.py <Silksong_Data dir> items <regex> | lang <regex> | scenes <path_id,...>
# Run: nix run nixpkgs#uv -- run -q --with UnityPy --with pycryptodome python -I ss-assets.py ...
import UnityPy, sys, re, glob, struct, os
UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.50f1"
import warnings; warnings.filterwarnings("ignore")
G = sys.argv[1]; AA = G + "/StreamingAssets/aa/StandaloneLinux64"
mode = sys.argv[2]
if mode == "items":
    env = UnityPy.load(AA + "/dataassets_assets_assets/dataassets/collectables/collectableitems.bundle")
    for obj in env.objects:
        if obj.type.name == "MonoBehaviour":
            try: n = obj.peek_name()
            except Exception: continue
            if n and re.search(sys.argv[3], n, re.I):
                print(obj.path_id, n, [s.decode() for s in re.findall(rb"[\x20-\x7e]{4,}", obj.get_raw_data())][:10])
elif mode == "lang":
    from Crypto.Cipher import AES
    key = b"UKu52ePUBwetZ9wNX88o54dnfKRu0T1l"
    pat = re.compile(sys.argv[3].encode())
    files = [G + "/resources.assets"] + glob.glob(AA + "/**/*lang*.bundle", recursive=True) + glob.glob(AA + "/**/*local*.bundle", recursive=True)
    for fp in files:
        try: env = UnityPy.load(fp)
        except Exception as e: print("ERR", fp, e); continue
        for obj in env.objects:
            if obj.type.name != "TextAsset": continue
            ta = obj.read(); name = ta.m_Name
            if not name.startswith("EN_"): continue
            data = ta.m_Script
            data = data.encode("utf-8", "surrogateescape") if isinstance(data, str) else bytes(data)
            txt = data
            if b"<entry" not in data[:200]:
                try:
                    import base64
                    txt = AES.new(key, AES.MODE_ECB).decrypt(base64.b64decode(data))
                except Exception:
                    try: txt = AES.new(key, AES.MODE_ECB).decrypt(data[:len(data)//16*16])
                    except Exception: pass
            for m in re.finditer(rb'<entry name="([^"]+)">([^<]*)</entry>', txt):
                if pat.search(m.group(1)) or pat.search(m.group(2)):
                    print(name, m.group(1).decode(), "=", m.group(2).decode(errors="replace")[:300])
elif mode == "scenes":
    ids = {int(x): x for x in sys.argv[3].split(",")}
    needles = {struct.pack("<q", i): i for i in ids}
    for fp in sorted(glob.glob(AA + "/scenes_scenes_scenes/*.bundle")):
        try: env = UnityPy.load(fp)
        except Exception: continue
        for f in env.files.values():
            pass
        for obj in env.objects:
            if obj.type.name != "MonoBehaviour": continue
            raw = obj.get_raw_data()
            for nb, i in needles.items():
                if nb in raw:
                    go = "?"
                    try:
                        fid, pid = struct.unpack("<iq", raw[:12])
                        go = obj.assets_file.objects[pid].peek_name()
                    except Exception as e: go = "?" + str(e)[:40]
                    print(os.path.basename(fp), i, go, flush=True)
