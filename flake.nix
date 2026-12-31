{
  description = "Interactive Hollow Knight: Silksong route map drawn from your save";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = {
    self,
    nixpkgs,
  }: let
    forAll = f: nixpkgs.lib.genAttrs ["x86_64-linux" "aarch64-linux"] (s: f nixpkgs.legacyPackages.${s});
  in {
    packages = forAll (pkgs: rec {
      default = pkgs.callPackage ./package.nix {};
      data = default.data;
      # the checkout's tests, uncommitted edits included; the kept saves are read from your home
      test-silksong = pkgs.writeShellApplication {
        name = "test-silksong";
        runtimeInputs = [pkgs.python3 pkgs.git];
        runtimeEnv.SSMAP_DATA = data;
        text = ''exec python3 "$(git rev-parse --show-toplevel)/tests/run.py" "$@"'';
      };
    });

    # `nix flake check`: the verdict tests, the improve button's server, and a made-up save all the way to a clicked-through page. Each gets only the
    # files it reads, so Nix runs again just what a change can break, and nothing for one in the README.
    checks = forAll (pkgs: let
      fs = pkgs.lib.fileset;
      verdictFiles = [./logic ./ss-check.py ./ss-map/ss-map.py ./tests/run.py ./tests/snapshot.py];
      check = name: files: tools: script:
        pkgs.runCommand "silksong-map-${name}" {
          nativeBuildInputs = tools;
          SSMAP_DATA = self.packages.${pkgs.stdenv.hostPlatform.system}.data;
          FONTCONFIG_FILE = pkgs.makeFontsConf {fontDirectories = [pkgs.dejavu_fonts];};
        } ''
          cp -r ${fs.toSource {
            root = ./.;
            fileset = fs.unions files;
          }} src && chmod -R u+w src && patchShebangs src
          export HOME=$TMPDIR
          ${script}
          touch $out
        '';
    in {
      verdicts = check "verdicts" verdictFiles [pkgs.python3] "python3 src/tests/run.py";
      improve = check "improve" [./ss-improve.py ./tests/improve.py] [pkgs.python3] "python3 src/tests/improve.py";
      page =
        check "page" (verdictFiles ++ [./ss-map ./ss-map.sh ./ss-save.sh ./tests/improve.py])
        [(pkgs.python3.withPackages (p: [p.playwright])) pkgs.jq pkgs.openssl]
        ''
          python3 src/tests/run.py --page ${pkgs.lib.getExe pkgs.chromium} $TMPDIR/page
          python3 src/tests/improve.py --page ${pkgs.lib.getExe pkgs.chromium} $TMPDIR/page/page.html $TMPDIR/page
        '';
    });
  };
}
