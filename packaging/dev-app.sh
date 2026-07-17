#!/bin/zsh
# Install /Applications/Sonitura.app as a stable dev launcher that runs from source.
#
# Two hard-won rules live here:
# 1. TCC (permission) grants are tied to the app's code signature — so the
#    launcher binary is compiled and signed ONCE and never rebuilt; source
#    edits apply on relaunch and grants persist. (Distribution builds instead
#    get a stable Developer ID signature — see RELEASING.md.)
# 2. The launcher must SPAWN python as a child, not exec it: exec replaces the
#    process image and macOS then attributes permissions to "python3.12"
#    instead of Sonitura in every System Settings pane.
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
APP="/Applications/Sonitura Dev.app"
BIN="$APP/Contents/MacOS/Sonitura"
PY="$SRC/.venv/bin/python"

mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

if [ ! -f "$APP/Contents/Info.plist" ]; then
  cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>com.syft8.sonitura</string>
  <key>CFBundleName</key><string>Sonitura</string>
  <key>CFBundleDisplayName</key><string>Sonitura</string>
  <key>CFBundleExecutable</key><string>Sonitura</string>
  <key>CFBundleIconFile</key><string>Sonitura</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key>
  <string>Sonitura listens while you hold the hotkey so you can talk to your screen.</string>
  <key>NSAppleEventsUsageDescription</key>
  <string>Sonitura opens Terminal for the guided memory setup.</string>
</dict></plist>
PLIST
fi

[ -f "$SRC/packaging/Sonitura.icns" ] && [ ! -f "$APP/Contents/Resources/Sonitura.icns" ] \
  && cp "$SRC/packaging/Sonitura.icns" "$APP/Contents/Resources/Sonitura.icns"

if [ ! -x "$BIN" ]; then
  echo "▸ compiling launcher (one-time — its signature is the app's identity)"
  cat > /tmp/sonitura-launcher.c <<CODE
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;
static pid_t child = 0;
static void forward(int sig) { if (child > 0) kill(child, sig); }
int main(int argc, char *argv[]) {
    /* tell the python child which bundle wraps it (relaunch + branding) */
    char bundle[1024]; strncpy(bundle, argv[0], sizeof(bundle) - 1);
    for (int up = 0; up < 3; up++) { char *s = strrchr(bundle, '/'); if (s) *s = 0; }
    setenv("SONITURA_BUNDLE", bundle, 1);
    if (chdir(SRC_DIR) != 0) { perror("chdir"); return 1; }
    char *args[argc + 3];
    args[0] = PYTHON; args[1] = "menubar.py";
    for (int i = 1; i < argc; i++) args[i + 1] = argv[i];
    args[argc + 1] = NULL;
    if (posix_spawn(&child, PYTHON, NULL, NULL, args, environ) != 0) {
        perror("spawn"); return 1;
    }
    signal(SIGTERM, forward); signal(SIGINT, forward); signal(SIGHUP, forward);
    int status = 0;
    while (waitpid(child, &status, 0) < 0) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
CODE
  cc -O2 -DSRC_DIR="\"$SRC\"" -DPYTHON="\"$PY\"" \
     -o "$BIN" /tmp/sonitura-launcher.c
  codesign --force -s - "$APP"
  echo "▸ signed once — grant permissions once, they persist across source edits"
else
  echo "▸ launcher already installed (not touching it — that would void TCC grants)"
fi

# retire the old identity so two apps never fight over the hotkeys
[ -d "/Applications/Glance.app" ] && rm -rf "/Applications/Glance.app" \
  && echo "▸ removed old /Applications/Glance.app"

echo "✅ $APP runs the live source tree. Open it from Applications or:  open '$APP'"
