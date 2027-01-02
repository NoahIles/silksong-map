# silksong-map

An interactive map of Pharloom drawn from your Hollow Knight: Silksong save. It pins everything the game's 100% counts
that you're still missing, says whether you can get each one now, and draws a numbered route from your last bench.

The Completion tab suggests one to three trips: the areas where one visit gets the most done for the rooms it crosses, with what the
way there passes. They count the Hunter's Journal, which has a page of its own: every entry, its kills, and where to hunt the rest.

The output is one self-contained HTML file: no server, nothing fetched when you open it. If you do serve it, the journal's address is
`/hunters-journal`: have the server answer that with the same file.

## Run it

Needs Nix with flakes, and the native Linux build of the game (saves under `~/.config/unity3d/Team Cherry/`).

```bash
nix run github:NoahIles/silksong-map -- --show                    # draw the newest save and open it
nix run github:NoahIles/silksong-map -- --show "Silk Heart"       # open on one location
```

From a checkout, `./ss-map.sh` does the same (it builds the map data with `nix build .#data`; it needs `python3`
and `jq` on PATH, and uses `openssl` or fetches it).

| Variable | Default | Effect |
|---|---|---|
| `SSMAP_SAVE` | newest `userN.dat` | Save file to read (e.g. a Windows or Proton save) |
| `SSMAP_OUT` | `~/.cache/silksong-map.html` | Where the page is written |
| `SSMAP_PUBLISH` | unset | With `--publish`: a shell command that reads the page on stdin, e.g. `ssh host 'cat > /srv/www/index.html'` |
| `SSMAP_URL` | the file | Link printed after `--publish` |
| `SSMAP_BROWSER` | `xdg-open` | Browser for `--show` |
| `SSMAP_CLAUDE_CWD` | unset | Shows an "Improve this map" button that opens a Claude Code session in this checkout with your note and what's on screen. On a page you serve, it needs `silksong-map-improve` behind `/improve` |

## How it works

| File | Responsibility |
|---|---|
| `package.nix` | Fetches the two upstreams at pinned commits, builds the map data, wraps `ss-map.sh` |
| `ss-map/ss-map-build.py` | Build time: places every room, door and location of the logic on the game's map, marked `exact`, `door` or `room` |
| `logic/ss_graph.json.gz` | The room logic: rooms, connections, events, items and what each needs |
| `logic/wishes.json` | Every wish: who gives it, what the game wants first, what it asks for and where that is, and for some the steps that get it offered (`first`). Sea of Sorrow's places end in `#sea`: the logic has no rooms there, so they get a pin but no route |
| `logic/journal.json` | The Hunter's Journal: each entry's kills, its rooms with how many are there and what the save must say for that, and which fights fill other entries |
| `ss-journal.py` | Rebuilds that from the installed game's files (usage in its docstring) |
| `logic/gates.json` | Walls and gates that open from one side only, and what Act 3 puts in the way: which doors of the room they keep apart, and from which side they open |
| `ss-gates.py` | Rebuilds that from the installed game's files (usage in its docstring) |
| `ss-build-logic.py` | Rebuilds that graph from the randomizer and the installed game's files (usage in its docstring) |
| `ss-save.sh` | Decrypts a save to JSON, read only |
| `ss-check.py` | Checks the logic against the save: REACHABLE, TRICKY (needs precise movement), AFTER x (get x first), ACCEPT FIRST (a wish on offer), BLOCKED. Also a CLI: `./ss-save.sh \| ./ss-check.py Whiteward` |
| `ss-map/ss-map.py` | Builds the route for each missing item and writes the page |
| `ss-map/ss-text.py` | Item descriptions, read from your installed game when the page is drawn (`SSMAP_GAME` if it isn't in a Steam library) |
| `ss-traders.py` | Optional, run once: cuts the pictures of the shopkeepers and wish givers, the ability icons, the quest log's icons and the journal's from your installed game (usage in its docstring). Without it the page shows smaller shopkeepers, a wish's icon for who gives it, an icon for Grindle and Shakra, abilities by name only, and the same icon for every wish and every journal entry |
| `ss-map/page.*` | The page itself, on Leaflet |
| `ss-improve.py` | Optional: starts the button's session when the page is served, so it works from a phone (setup in its docstring) |
| `ss-map.sh` | Runs it all: decrypt, draw, publish, open |
| `ss-assets.py` | Research tool: looks up names, text and scenes in the game's files |

Fights are assumed winnable and shop prices affordable: a REACHABLE ware may cost more than you carry, which its page says. A step drawn as a guess has no exact position.

## Checking a change

```bash
nix flake check -L                   # what CI runs: verdicts on made-up saves, and one of them through to a clicked-through page
nix run .#test-silksong              # the verdicts again, plus every kept save: all it holds is reachable, and its routes are sound
nix run .#test-silksong -- souls sea # only these groups of tests, while you work on something (a wrong name lists them)
python3 tests/snapshot.py            # keep copies of your saves and restore points in ~/.local/share/silksong-map/saves
```

Run one group while you work and `nix flake check` once at the end. Nix remembers a check that passed: it runs again only
if a file it reads has changed, so a second run, or one after an edit to this README, is over at once.
`tests/run.py` and `ss-map/ui-check.py` run their groups at the same time, so a group must not lean on another.

The selftests only catch a pickup you have being called unreachable. A pickup wrongly called reachable is caught only if
`tests/run.py` expects otherwise, so add a line there for each one found in game.

## Credits

- Room logic and location data: [silksong-archipelago-randomizer](https://github.com/Batatvideogames/silksong-archipelago-randomizer) (MIT)
- Map art, room boxes and doors: [pharloom-calculator](https://github.com/betorzdev/pharloom-calculator) (MIT)
- [Leaflet](https://leafletjs.com) (BSD-2-Clause), [Cinzel](https://github.com/NDISCOVER/Cinzel) (OFL)

The game's art is fetched from those projects at build time and is never part of this repo. Hollow Knight: Silksong is
by Team Cherry; this project isn't affiliated with them.
