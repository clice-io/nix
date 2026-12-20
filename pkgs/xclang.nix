{
  lib,
  stdenvNoCC,
  fetchurl,
  source,
}:
let
  system = stdenvNoCC.hostPlatform.system;
  platform =
    source.platforms.${system} or (throw "xclang: unsupported system ${system}");
in
stdenvNoCC.mkDerivation {
  pname = "xclang";
  inherit (source) version;

  src = fetchurl {
    inherit (platform) url hash;
  };

  sourceRoot = "xclang";

  dontConfigure = true;
  dontBuild = true;
  # Preserve bundled cross-target sysroots, symlinks, and macOS code signatures verbatim.
  dontFixup = true;

  installPhase = ''
    runHook preInstall

    mkdir -p "$out"
    cp -a . "$out/"

    runHook postInstall
  '';

  meta = {
    description = "Self-contained cross-compiling Clang/LLVM toolchain";
    homepage = "https://github.com/clice-io/xclang";
    changelog = "https://github.com/clice-io/xclang/releases/tag/${source.tag}";
    license = lib.licenses.asl20;
    mainProgram = "xclang";
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = builtins.attrNames source.platforms;
  };
}
