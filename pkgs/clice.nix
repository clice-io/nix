{
  lib,
  stdenvNoCC,
  fetchurl,
  makeBinaryWrapper,
  pname ? "clice",
  source,
}:
let
  system = stdenvNoCC.hostPlatform.system;
  platform =
    source.platforms.${system} or (throw "${pname}: unsupported system ${system}");
in
stdenvNoCC.mkDerivation {
  inherit pname;
  inherit (source) version;

  src = fetchurl {
    inherit (platform) url hash;
  };

  sourceRoot = "clice";

  nativeBuildInputs = [ makeBinaryWrapper ];

  dontConfigure = true;
  dontBuild = true;
  dontStrip = true;
  dontPatchELF = true;
  dontPatchShebangs = true;

  installPhase = ''
    runHook preInstall

    mkdir -p "$out/bin" "$out/lib" "$out/share/licenses/${pname}" "$out/share/examples/${pname}"
    cp bin/clice "$out/bin/clice"
    chmod +x "$out/bin/clice"
    cp -a lib/clang "$out/lib/"
    if [ -f LICENSE ]; then
      cp LICENSE "$out/share/licenses/${pname}/"
    fi
    if [ -f clice.toml ]; then
      cp clice.toml "$out/share/examples/${pname}/"
    fi

    runHook postInstall
  '';

  postFixup = ''
    # cc-wrapper's Bash %q misquotes UTF-8 paths under the C locale used for compiler queries.
    wrapProgram "$out/bin/clice" --set-default NIX_CC_USE_RESPONSE_FILE 0
  '';

  meta = {
    description = "C/C++ language server for modern C++";
    homepage = "https://github.com/clice-io/clice";
    changelog = "https://github.com/clice-io/clice/releases/tag/${source.tag}";
    license = lib.licenses.asl20;
    mainProgram = "clice";
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = builtins.attrNames source.platforms;
  };
}
