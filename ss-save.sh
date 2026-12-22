#!/usr/bin/env bash
# Decode a Silksong save (userN.dat) to JSON on stdout. Read only.
# Usage: ss-save.sh [save.dat]   default: the newest userN.dat of the native Linux build
set -euo pipefail
dir="$(ls -d "${XDG_CONFIG_HOME:-$HOME/.config}/unity3d/Team Cherry/Hollow Knight Silksong"/*/ 2>/dev/null | head -1 || true)"   # none: CI, or a save passed by path
f="${1:-$(ls -t "$dir"/user[0-9].dat | head -1)}"
# Format: 22-byte .NET BinaryFormatter header, 7-bit length prefix, base64 text, trailing 0x0B;
# the base64 decodes to AES-256-ECB (PKCS7) ciphertext with Team Cherry's fixed key.
openssl=(openssl); command -v openssl >/dev/null || openssl=(nix shell nixpkgs#openssl -c openssl)
python3 -I -c '
import sys, base64
d = open(sys.argv[1], "rb").read()[22:-1]
i = 0
while d[i] >= 128: i += 1
sys.stdout.buffer.write(base64.b64decode(d[i + 1:]))' "$f" |
  "${openssl[@]}" enc -d -aes-256-ecb -K "$(printf %s UKu52ePUBwetZ9wNX88o54dnfKRu0T1l | od -An -tx1 | tr -d ' \n')"
