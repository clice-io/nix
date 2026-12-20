{
  description = "Prebuilt Nix packages for the clice-io ecosystem (clice, xclang)";

  # nixpkgs 26.11+ dropped x86_64-darwin; pin 26.05 so all four platforms stay evaluable.
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-26.05-darwin";

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "aarch64-darwin"
        "x86_64-darwin"
      ];
      forAllSystems = nixpkgs.lib.genAttrs systems;

      sources = {
        clice = builtins.fromJSON (builtins.readFile ./sources/clice.json);
        clice-nightly = builtins.fromJSON (builtins.readFile ./sources/clice-nightly.json);
        xclang = builtins.fromJSON (builtins.readFile ./sources/xclang.json);
      };

      mkPackages = pkgs: {
        clice = pkgs.callPackage ./pkgs/clice.nix {
          pname = "clice";
          source = sources.clice;
        };
        clice-nightly = pkgs.callPackage ./pkgs/clice.nix {
          pname = "clice-nightly";
          source = sources.clice-nightly;
        };
        xclang = pkgs.callPackage ./pkgs/xclang.nix {
          source = sources.xclang;
        };
      };
    in
    {
      packages = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          built = mkPackages pkgs;
        in
        built // { default = built.clice; }
      );

      overlays.default = final: _prev: mkPackages final;

      checks = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          built = self.packages.${system};

          mkCliceCheck =
            name: clicePkg:
            pkgs.runCommandCC "check-${name}"
              {
                nativeBuildInputs = [ clicePkg ];
              }
              ''
                clice --version

                proj="$TMPDIR/proj"
                mkdir -p "$proj"
                cat > "$proj/main.cpp" <<'EOF'
                #include <vector>

                int add(int a, int b) {
                  return a + b;
                }

                int main() {
                  std::vector<int> v{1, 2};
                  return add(v[0], v[1]) - 3;
                }
                EOF

                cxx="$(command -v c++)"
                cat > "$proj/compile_commands.json" <<EOF
                [
                  {
                    "directory": "$proj",
                    "file": "$proj/main.cpp",
                    "arguments": ["$cxx", "-std=c++20", "-c", "main.cpp"]
                  }
                ]
                EOF

                clice lint --workspace "$proj" -j 1
                touch "$out"
              '';
        in
        {
          clice = mkCliceCheck "clice" built.clice;
          clice-nightly = mkCliceCheck "clice-nightly" built.clice-nightly;

          xclang =
            pkgs.runCommand "check-xclang"
              {
                nativeBuildInputs = [ built.xclang ];
                buildInputs = pkgs.lib.optionals pkgs.stdenv.hostPlatform.isDarwin [ pkgs.apple-sdk ];
              }
              ''
                xclang --version
                clang++ --version

                work="$TMPDIR/work"
                mkdir -p "$work"
                cat > "$work/main.cpp" <<'EOF'
                #include <iostream>

                int main() {
                  std::cout << "xclang ok\n";
                  return 0;
                }
                EOF

                clang++ -std=c++23 "$work/main.cpp" -o "$work/main"
                output="$("$work/main")"
                test "$output" = "xclang ok"
                touch "$out"
              '';
        }
      );

      formatter = forAllSystems (system: nixpkgs.legacyPackages.${system}.nixfmt-tree);
    };
}
