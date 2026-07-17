#!/bin/zsh
# Install /Applications/Glance.app as a stable dev launcher that runs from source.
#
# Why: ad-hoc PyInstaller rebuilds change the app's code signature, and macOS
# ties permission grants (TCC) to that signature — so every rebuild silently
# voids Screen Recording / Accessibility / Input Monitoring. This launcher is
# signed once and never rebuilt; code changes apply on relaunch and grants
# persist. Distribution builds must instead be signed with a Developer ID
# certificate (stable identity) — see RELEASING.md.
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
APP="/Applications/Glance.app"
mkdir -p "$APP/Contents/MacOS"
if [ ! -f "$APP/Contents/Info.plist" ]; then
  cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>dev.burnban.glance</string>
  <key>CFBundleName</key><string>Glance</string>
  <key>CFBundleExecutable</key><string>Glance</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSUIElement</key><true/>
  <key>NSMicrophoneUsageDescription</key>
  <string>Glance listens while you hold the hotkey so you can talk to your screen.</string>
  <key>NSAppleEventsUsageDescription</key>
  <string>Glance opens Terminal for the guided memory setup.</string>
</dict></plist>
PLIST
fi
cat > "$APP/Contents/MacOS/Glance" <<LAUNCH
#!/bin/zsh
cd $SRC
exec $SRC/.venv/bin/python menubar.py "\$@"
LAUNCH
chmod +x "$APP/Contents/MacOS/Glance"
codesign --force -s - "$APP"
echo "Installed $APP as a stable source launcher."
echo "Grant permissions once — they now persist across all source edits."
