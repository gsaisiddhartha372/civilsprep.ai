#!/usr/bin/env bash
# Builds an AppImage and a .deb for 64-bit Linux.
# Usage from the repository root:  bash packaging/build_linux.sh
# Needs: python3-venv, and for the window: libxcb-cursor0 (Qt) on the build machine.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements-dev.txt
if [ -z "${SKIP_TESTS:-}" ]; then ./.venv/bin/python -m pytest -q tests; fi
./.venv/bin/pyinstaller packaging/civilsprep.spec --noconfirm --clean
VERSION=$(./.venv/bin/python -c "import civilsprep; print(civilsprep.__version__)")

# ---- AppImage ----
APPDIR=dist/AppDir
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib/civilsprep" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -R dist/CivilsPrep.ai/. "$APPDIR/usr/lib/civilsprep/"
cp assets/civilsprep.png "$APPDIR/civilsprep.png"
cp assets/civilsprep.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/civilsprep.png"
cp packaging/linux/civilsprep.desktop "$APPDIR/civilsprep.desktop"
cp packaging/linux/civilsprep.desktop "$APPDIR/usr/share/applications/"
cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/civilsprep/CivilsPrep.ai" "$@"
RUN
chmod +x "$APPDIR/AppRun"
if [ ! -x tools/appimagetool ]; then
  mkdir -p tools
  curl -L -o tools/appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x tools/appimagetool
fi
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 tools/appimagetool "$APPDIR" "dist/CivilsPrep.ai-${VERSION}-x86_64.AppImage"

# ---- .deb ----
DEB=dist/deb
rm -rf "$DEB"
mkdir -p "$DEB/DEBIAN" "$DEB/opt/civilsprep" "$DEB/usr/bin" "$DEB/usr/share/applications" "$DEB/usr/share/icons/hicolor/256x256/apps"
cp -R dist/CivilsPrep.ai/. "$DEB/opt/civilsprep/"
ln -s /opt/civilsprep/CivilsPrep.ai "$DEB/usr/bin/civilsprep"
cp assets/civilsprep.png "$DEB/usr/share/icons/hicolor/256x256/apps/civilsprep.png"
sed 's|^Exec=.*|Exec=/opt/civilsprep/CivilsPrep.ai|' packaging/linux/civilsprep.desktop > "$DEB/usr/share/applications/civilsprep.desktop"
cat > "$DEB/DEBIAN/control" <<CTRL
Package: civilsprep
Version: ${VERSION}
Section: education
Priority: optional
Architecture: amd64
Maintainer: CivilsPrep.ai contributors
Depends: libxcb-cursor0, libegl1, libxkbcommon-x11-0
Description: Offline AI study assistant for UPSC aspirants
 Ask questions over your own notes with citations, summarise documents,
 practise MCQs and answer writing. Runs fully offline with Ollama.
CTRL
dpkg-deb --build --root-owner-group "$DEB" "dist/civilsprep_${VERSION}_amd64.deb"
echo "Done: dist/CivilsPrep.ai-${VERSION}-x86_64.AppImage and dist/civilsprep_${VERSION}_amd64.deb"
