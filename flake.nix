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
    });

    # `nix flake check`: the verdict tests, then a made-up save all the way to a clicked-through page
    checks = forAll (pkgs: {
      default =
        pkgs.runCommand "silksong-map-tests" {
          nativeBuildInputs = [(pkgs.python3.withPackages (p: [p.playwright])) pkgs.bash pkgs.coreutils pkgs.gnused pkgs.jq pkgs.openssl];
          SSMAP_DATA = self.packages.${pkgs.stdenv.hostPlatform.system}.data;
          FONTCONFIG_FILE = pkgs.makeFontsConf {fontDirectories = [pkgs.dejavu_fonts];};
        } ''
          cp -r ${self} src && chmod -R u+w src && patchShebangs src
          export HOME=$TMPDIR
          python3 src/tests/run.py
          python3 src/tests/improve.py
          python3 src/tests/run.py --page ${pkgs.lib.getExe pkgs.chromium} $TMPDIR/page
          python3 src/tests/improve.py --page ${pkgs.lib.getExe pkgs.chromium} $TMPDIR/page/page.html $TMPDIR/page
          touch $out
        '';
    });
  };
}
