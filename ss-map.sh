#!/usr/bin/env bash
# ss-map.sh [--publish] [--show] [location]: draws the interactive Silksong map from the newest save (read only) and prints its link.
# --publish pipes the page into $SSMAP_PUBLISH (a shell command, e.g. an ssh upload) and prints $SSMAP_URL instead of the file.
# --show opens it; if a Steam game is running it sends a notification with an Open button instead.
set -euo pipefail
here=$(dirname "$(realpath "$0")"); out=${SSMAP_OUT:-${XDG_CACHE_HOME:-$HOME/.cache}/silksong-map.html}
show='' publish=''
while [[ "${1:-}" == --* ]]; do
  case $1 in --show) show=1 ;; --publish) publish=1 ;; *) sed -n '2,4s/^# //p' "$0"; exit 2 ;; esac; shift
done
# set by the package; run from a checkout, build it
[ -n "${SSMAP_DATA:-}" ] || SSMAP_DATA=$(nix build --no-link --print-out-paths "$here#data")
export SSMAP_DATA
"$here/ss-save.sh" ${SSMAP_SAVE:+"$SSMAP_SAVE"} | python3 -I "$here/ss-map/ss-map.py" "$out"
url="file://$out"
if [ -n "$publish" ]; then
  : "${SSMAP_PUBLISH:?--publish needs SSMAP_PUBLISH, a command that reads the page on stdin}"
  bash -c "$SSMAP_PUBLISH" < "$out"
  url=${SSMAP_URL:-$url}
fi
url+="${1:+#$(jq -rn --arg t "$1" '$t|@uri')}"; echo "$url"
[ -n "$show" ] || exit 0
browser=$(command -v "${SSMAP_BROWSER:-xdg-open}")   # xdg-open may drop the #location from file links; set SSMAP_BROWSER to a browser
if pgrep -f 'reaper SteamLaunch AppId' >/dev/null; then
  # shellcheck disable=SC2016
  systemd-run --user --quiet --collect --expand-environment=no -- "$(command -v bash)" -c \
    '[ "$("$1" -a "Silksong map" -u critical -w -A open="Open map" "Silksong map is ready" "$2")" = open ] && exec "$3" "$4"' \
    _ "$(command -v notify-send)" "${1:-Overview}" "$browser" "$url"
  echo "A game is running: sent a notification with an Open map button."
else
  systemd-run --user --quiet --collect --expand-environment=no -- "$browser" "$url"
fi
