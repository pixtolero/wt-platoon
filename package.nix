{
  lib,
  python3,
  gtk4,
  libadwaita,
  gobject-introspection,
  wrapGAppsHook4,
  makeWrapper,
}:

let
  pythonEnv = python3.withPackages (
    ps: with ps; [
      pygobject3
      pycairo
      requests
      beautifulsoup4
    ]
  );
in
python3.pkgs.buildPythonApplication rec {
  pname = "wt-platoon";
  version =
    let
      lines = lib.filter (
        line: lib.strings.hasPrefix "__version__" line
      ) (lib.strings.splitString "\n" (builtins.readFile ./wt-platoon.py));
    in
    builtins.head (builtins.match "__version__ = \"(.*)\"" (builtins.head lines));

  format = "other";

  src = lib.cleanSource ./.;

  nativeBuildInputs = [
    wrapGAppsHook4
    gobject-introspection
    makeWrapper
  ];
  buildInputs = [
    gtk4
    libadwaita
  ];

  installPhase = ''
    runHook preInstall
    make install PREFIX=$out
    rm $out/bin/wt-platoon
    makeWrapper ${pythonEnv}/bin/python $out/bin/wt-platoon \
      --add-flags "$out/share/wt-platoon/wt-platoon.py" \
      --set WT_PLATOON_LAUNCHER "$out/bin/wt-platoon" \
      --prefix GI_TYPELIB_PATH : "$GI_TYPELIB_PATH" \
      --suffix XDG_DATA_DIRS : "$out/share"
    runHook postInstall
  '';

  doCheck = false;

  meta = {
    description = "War Thunder squadron manager";
    homepage = "https://github.com/pixtolero/wt-platoon";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "wt-platoon";
  };
}
