#!/usr/bin/env python3
"""Copies every save and restore point the game holds into ~/.local/share/silksong-map/saves as decoded JSON, so the game
can't rotate them away. Never overwrites; a save already there is skipped. These are personal: keep them out of the repo."""
import base64, glob, hashlib, json, os, subprocess, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
GAME = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "unity3d/Team Cherry/Hollow Knight Silksong")
SAVES = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "silksong-map/saves")


def decode(path):
    return json.loads(subprocess.run([f"{ROOT}/ss-save.sh", path], capture_output=True, check=True).stdout)


def unwrap(path):
    """A restore point is an encrypted record holding an encrypted save, or the save itself once decrypted."""
    d = decode(path)
    if "playerData" in d: return d
    if d.get("saveGameData"): return d["saveGameData"]
    with tempfile.NamedTemporaryFile() as f:
        f.write(base64.b64decode(d["data"])); f.flush()
        return unwrap(f.name)


def main():
    os.makedirs(SAVES, exist_ok=True)
    have = {f.rsplit("-", 1)[-1] for f in os.listdir(SAVES)}
    new = 0
    for path in sorted(glob.glob(f"{glob.escape(GAME)}/*/user[0-9]*.dat*") + glob.glob(f"{glob.escape(GAME)}/*/Restore_Points*/*.dat")):
        try:
            save = unwrap(path)
            p = save["playerData"]
        except Exception as e:  # one broken file must not stop the rest
            print(f"skipped {path}: {type(e).__name__}"); continue
        text = json.dumps(save, sort_keys=True)
        tag = hashlib.sha256(text.encode()).hexdigest()[:12] + ".json"
        if tag in have: continue
        slot = os.path.basename(os.path.dirname(path))[len("Restore_Points"):] if "Restore_Points" in path else os.path.basename(path)[4]
        act = 3 if p.get("act3_wokeUp") or p.get("blackThreadWorld") else 2 if p.get("act2Started") else 1
        with open(f"{SAVES}/slot{slot}-act{act}-{round(p.get('completionPercentage', 0)):03}pct-{tag}", "x") as f: f.write(text)
        have.add(tag); new += 1
    print(f"{new} new, {len(have)} kept in {SAVES}")


if __name__ == "__main__":
    main()
