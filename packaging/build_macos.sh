#!/usr/bin/env bash
# Builds CivilsPrep.ai.app and a .dmg for the Mac you run it on (Apple Silicon or Intel).
# Usage from the repository root:  bash packaging/build_macos.sh
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements-dev.txt
if [ -z "${SKIP_TESTS:-}" ]; then ./.venv/bin/python -m pytest -q tests; fi
./.venv/bin/pyinstaller packaging/civilsprep.spec --noconfirm --clean
ARCH=$(uname -m)   # arm64 or x86_64
VERSION=$(./.venv/bin/python -c "import civilsprep; print(civilsprep.__version__)")
mkdir -p dist/dmg
rm -rf dist/dmg/*
cp -R "dist/CivilsPrep.ai.app" dist/dmg/
ln -s /Applications dist/dmg/Applications
hdiutil create -volname "CivilsPrep.ai" -srcfolder dist/dmg -ov -format UDZO "dist/CivilsPrep.ai-${VERSION}-macOS-${ARCH}.dmg"
echo "Done: dist/CivilsPrep.ai-${VERSION}-macOS-${ARCH}.dmg"
