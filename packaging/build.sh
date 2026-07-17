#!/usr/bin/env bash
# Build Sonitura.app and a distributable DMG. Unsigned by default; export
# SONITURA_SIGN_IDENTITY (Developer ID Application cert name) to sign, and
# SONITURA_NOTARY_PROFILE (notarytool keychain profile) to notarize + staple.
# See RELEASING.md for the one-time Apple setup.
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION=$(cat VERSION)
PY=.venv/bin/python
[ -x "$PY" ] || { echo "run from a checkout with .venv (see install.sh / README)"; exit 1; }

$PY -m PyInstaller --version >/dev/null 2>&1 || $PY -m pip install -q pyinstaller

if [ ! -f packaging/Sonitura.icns ]; then
  echo "▸ generating app icon"
  $PY -c "import PIL" 2>/dev/null || $PY -m pip install -q pillow
  $PY packaging/make_icon.py
fi

echo "▸ building Sonitura.app v$VERSION ($(uname -m))"
rm -rf build dist
$PY -m PyInstaller packaging/sonitura.spec --noconfirm --log-level WARN
APP=dist/Sonitura.app
[ -d "$APP" ] || { echo "build failed: $APP missing"; exit 1; }

if [ -n "${SONITURA_SIGN_IDENTITY:-}" ]; then
  echo "▸ signing with: $SONITURA_SIGN_IDENTITY"
  # inside-out: nested dylibs/binaries first, then the bundle
  find "$APP" \( -name '*.dylib' -o -name '*.so' \) -exec \
    codesign --force --timestamp --options runtime -s "$SONITURA_SIGN_IDENTITY" {} +
  codesign --force --timestamp --options runtime \
    --entitlements packaging/entitlements.plist -s "$SONITURA_SIGN_IDENTITY" \
    "$APP/Contents/MacOS/Sonitura"
  codesign --force --timestamp --options runtime \
    --entitlements packaging/entitlements.plist -s "$SONITURA_SIGN_IDENTITY" "$APP"
  codesign --verify --deep --strict "$APP" && echo "  signature OK"
else
  echo "▸ skipping codesign (set SONITURA_SIGN_IDENTITY to sign)"
fi

echo "▸ packaging DMG"
rm -rf dist/dmg && mkdir -p dist/dmg
cp -R "$APP" dist/dmg/
ln -s /Applications dist/dmg/Applications
DMG="dist/Sonitura-$VERSION-$(uname -m).dmg"
hdiutil create -volname "Sonitura" -srcfolder dist/dmg -ov -format UDZO "$DMG" >/dev/null
echo "  $DMG"

if [ -n "${SONITURA_NOTARY_PROFILE:-}" ]; then
  echo "▸ notarizing (this waits on Apple)…"
  xcrun notarytool submit "$DMG" --keychain-profile "$SONITURA_NOTARY_PROFILE" --wait
  xcrun stapler staple "$DMG"
  echo "  notarized + stapled"
else
  echo "▸ skipping notarization (set SONITURA_NOTARY_PROFILE) — unsigned builds"
  echo "  show a Gatekeeper warning; right-click → Open still works for testing."
fi
echo "✅ done"
