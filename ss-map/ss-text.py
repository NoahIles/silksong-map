#!/usr/bin/env python3
"""{item name: the game's own description} from the installed game, for the page. Prints {} without the game.

  ss-text.py   (SSMAP_GAME: the install folder, default: looked for in every Steam library)

The text stays on your machine and in your page; none of it is in this repo.
"""
import base64, glob, html, json, os, re, shutil, subprocess

KEY = "UKu52ePUBwetZ9wNX88o54dnfKRu0T1l".encode().hex()      # the save's key (ss-save.sh)
GAME = "steamapps/common/Hollow Knight Silksong/Hollow Knight Silksong_Data/resources.assets"


def openssl():
    """Its path, fetched if missing as in ss-save.sh, but looked up once: `nix shell` takes 0.3 s and there are 30 sheets."""
    return shutil.which("openssl") or subprocess.check_output(["nix", "shell", "nixpkgs#openssl", "-c", "sh", "-c", "command -v openssl"], text=True).strip()


def assets():
    if d := os.environ.get("SSMAP_GAME"): return glob.glob(os.path.join(glob.escape(d), "*_Data/resources.assets"))
    home = os.path.expanduser("~/.local/share/Steam")
    try: libs = [home, *re.findall(r'"path"\s+"([^"]+)"', open(f"{home}/steamapps/libraryfolders.vdf").read())]
    except OSError: libs = [home]
    return [p for l in libs if os.path.exists(p := os.path.join(l, GAME))]


def sheets(data, only=None):
    """A TextAsset is: name length, name, padding to 4, text length, base64 of the encrypted XML."""
    exe = openssl()
    for m in re.finditer(rb"EN_[A-Za-z_]+", data):
        at = m.start() + (len(m[0]) + 3) // 4 * 4
        if int.from_bytes(data[m.start() - 4:m.start()], "little") != len(m[0]) or only not in (None, m[0].decode()): continue
        raw = base64.b64decode(data[at + 4:at + 4 + int.from_bytes(data[at:at + 4], "little")])
        yield subprocess.run([exe, "enc", "-d", "-aes-256-ecb", "-K", KEY], input=raw, capture_output=True, check=True).stdout.decode()


def text(s):
    s = re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(s)))  # sheets escape their own markup
    return " ".join(s.split())


def entries(xml): return dict(re.findall(r'<entry name="([^"]+)">(.*?)</entry>', xml, re.S))


def names(data, sheet):
    """{key: text} of one sheet, for ss-journal.py."""
    return {k: text(v).replace("’", "'") for xml in sheets(data, f"EN_{sheet}") for k, v in entries(xml).items()}


def descriptions(data):
    out = {}
    for xml in sheets(data):
        e = entries(xml)
        for k, v in e.items():                                # NAME_X / X_NAME pairs with DESC_X / X_DESC
            d = e.get(k.replace("NAME", "DESC"))
            if "NAME" in k and d: out.setdefault(text(v).replace("’", "'"), text(d))
    return out


if __name__ == "__main__":
    found = assets()
    print(json.dumps(descriptions(open(found[0], "rb").read()) if found else {}))
