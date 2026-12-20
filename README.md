# clice-io/nix

Prebuilt Nix flake packages and overlay for the [clice-io](https://github.com/clice-io) ecosystem.

## Packages

| Package | Description | Upstream |
| --- | --- | --- |
| `clice` (`default`) | Latest stable `clice` C/C++ language server | [clice-io/clice](https://github.com/clice-io/clice) |
| `clice-nightly` | Latest nightly `clice` build | [clice-io/clice](https://github.com/clice-io/clice) |
| `xclang` | Self-contained cross-compiling Clang/LLVM toolchain | [clice-io/xclang](https://github.com/clice-io/xclang) |

Supported platforms: `x86_64-linux`, `aarch64-linux`, `aarch64-darwin`, `x86_64-darwin`.

Linux packages use the official statically linked `musl` release binaries, so they run on NixOS and generic Linux without `patchelf` or glibc coupling. macOS packages use the official Darwin release binaries with their bundled resource directory and code signatures intact.

## Quick Start

Run directly:

```sh
nix run github:clice-io/nix -- --version
nix run github:clice-io/nix#clice-nightly -- --version
nix run github:clice-io/nix#xclang -- --version
```

Enter a temporary shell:

```sh
nix shell github:clice-io/nix
nix shell github:clice-io/nix#clice github:clice-io/nix#xclang
```

## Use in a Flake

### As a direct input (`devShell`)

```nix
{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    clice.url = "github:clice-io/nix";
  };

  outputs = { nixpkgs, clice, ... }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
    in {
      devShells.${system}.default = pkgs.mkShell {
        packages = [
          clice.packages.${system}.clice
          # clice.packages.${system}.clice-nightly
          # clice.packages.${system}.xclang
        ];
      };
    };
}
```

### With `overlays.default`

```nix
{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    clice.url = "github:clice-io/nix";
  };

  outputs = { nixpkgs, clice, ... }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs {
        inherit system;
        overlays = [ clice.overlays.default ];
      };
    in {
      devShells.${system}.default = pkgs.mkShell {
        packages = [ pkgs.clice pkgs.xclang ];
      };
    };
}
```

## How It Works

- `sources/<name>.json` pins each package's version, tag, and per-platform archive URL and SRI SHA-256 hash.
- `.github/workflows/update.yml` runs daily (and on manual dispatch), queries the public GitHub Releases API via `scripts/update.py`, verifies every updated package on all four platforms with `nix flake check`, and pushes to `main` only after all four platforms pass.
- `.github/workflows/ci.yml` runs `nix build` and `nix flake check` on all four platforms for every push and pull request.

```
flake.nix            packages, overlay, checks, formatter
pkgs/                package derivations (clice.nix, xclang.nix)
sources/             pinned release URLs and SHA-256 hashes per package
scripts/update.py    zero-dependency updater for GitHub Releases
```

## License

Apache-2.0 — see [LICENSE](LICENSE).
