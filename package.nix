# `silksong-map [--publish] [--show] [location]`: draws the Silksong route map
# from the newest save. The game's art and room outlines come from pinned
# upstreams at build time, so this repo never holds them.
{
  lib,
  runCommand,
  fetchFromGitHub,
  writeShellApplication,
  bash,
  coreutils,
  gnused,
  jq,
  libnotify,
  openssl,
  procps,
  python3,
  symlinkJoin,
  systemd,
}: let
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [./ss-save.sh ./logic/ss_graph.json.gz ./logic/wishes.json ./logic/journal.json ./logic/gates.json ./ss-check.py ./ss-map.sh ./ss-map];
  };

  # Deleted upstream: builds only where the copy is already in the Nix store. CI adds it from the private
  # NoahIles/silksong-map-art; its README has the command.
  pharloom = fetchFromGitHub {
    owner = "betorzdev";
    repo = "pharloom-calculator";
    rev = "aad18023b2032249d4b61d228c71371fcb1f3eb3";
    sparseCheckout = ["assets/map" "js" "kb/data/game"];
    hash = "sha256-gVaapn/iGKEH+AKGfKe2qHbGG6VT2UfSPw86gRWHtDo=";
  };

  # Keep at the commit logic/ss_graph.json.gz was built from (ss-build-logic.py).
  randomizer = fetchFromGitHub {
    owner = "Batatvideogames";
    repo = "silksong-archipelago-randomizer";
    rev = "d6881555db871340e2f94659fc135ab4e9c354c0";
    sparseCheckout = ["APWorld/silksong" "src/SilksongRandomizer/Assets/MapPins"];
    hash = "sha256-bm1i5E++w+nJrjRgMRl12hPN9XgRXIINLWk04OEg3lM=";
  };

  data = runCommand "silksong-map-data" {nativeBuildInputs = [python3];} ''
    mkdir -p $out/art/traders $out/js
    cp ${pharloom}/assets/map/pieces-hd.webp $out/art/
    cp -r ${randomizer}/src/SilksongRandomizer/Assets/MapPins $out/art/pins
    for t in forge-daughter:forgedaughter frey:bellhart-shopkeep jubilana:city-merchant mort:pilgrim-rest-shop \
      mottled-skarr:ant-merchant pebb:bb-shopkeep plinney:pinsmith twelfth-architect:architect; do
      cp ${pharloom}/assets/map/people/''${t#*:}.webp $out/art/traders/''${t%:*}.webp
    done
    cp ${pharloom}/assets/map/people/fleamaster.webp $out/art/
    cp ${pharloom}/js/{map,graph,rooms}.js $out/js/
    python3 -I ${./ss-map/ss-map-build.py} ${randomizer}/APWorld/silksong/tracker \
      ${randomizer}/APWorld/silksong/room_graph_data.json ${pharloom} ${./logic/wishes.json} $out/geo.json.gz
  '';
  # The button's server half. `claude` and `rex` come from the PATH it is run with.
  improve = writeShellApplication {
    name = "silksong-map-improve";
    runtimeInputs = [python3];
    text = ''exec python3 -I ${./ss-improve.py}'';
  };

  map = writeShellApplication {
    name = "silksong-map";
    runtimeInputs = [bash coreutils gnused jq libnotify openssl procps python3 systemd];
    runtimeEnv.SSMAP_DATA = data;
    text = ''exec bash ${src}/ss-map.sh "$@"'';
  };
in
  symlinkJoin {
    name = "silksong-map";
    paths = [map improve];
    passthru = {inherit data;};
    meta = {
      mainProgram = "silksong-map";
      license = lib.licenses.mit;
    };
  }
