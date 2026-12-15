{
  description = "Interactive Hollow Knight: Silksong route map drawn from your save";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = {nixpkgs, ...}: let
    forAll = f: nixpkgs.lib.genAttrs ["x86_64-linux" "aarch64-linux"] (s: f nixpkgs.legacyPackages.${s});
  in {
    packages = forAll (pkgs: rec {
      default = pkgs.callPackage ./package.nix {};
      data = default.data;
    });
  };
}
