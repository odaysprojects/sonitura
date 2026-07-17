"""Insert text into the frontmost app: clipboard + synthesized Cmd+V, then restore.

The paste keystroke goes through Quartz (Accessibility permission only); the old
AppleScript System Events route is kept as a fallback because it needs the extra
Automation permission that macOS silently blocks if it was ever declined.
"""
import subprocess
import time

import keys


def frontmost_app():
    try:
        from AppKit import NSWorkspace
        return NSWorkspace.sharedWorkspace().frontmostApplication().localizedName()
    except Exception:
        return "unknown"


def _paste_keystroke():
    try:
        from ApplicationServices import AXIsProcessTrusted
        if not AXIsProcessTrusted():
            print("   ⚠️  Accessibility is NOT granted to this terminal — synthesized "
                  "keystrokes are silently ignored by macOS. System Settings → "
                  "Privacy & Security → Accessibility → add your terminal, then "
                  "restart it.")
    except Exception:
        pass
    try:
        keys.post_combo("cmd+v")
        return True, "quartz"
    except Exception:
        r = subprocess.run(
            ["osascript", "-e",
             'tell application "System Events" to keystroke "v" using command down'],
            capture_output=True, text=True)
        if r.returncode != 0:
            print(f"   paste keystroke failed: {(r.stderr or '').strip()[:120]}")
        return r.returncode == 0, "osascript"


def insert_text(text):
    print(f"   (pasting into: {frontmost_app()})")
    old = subprocess.run(["pbpaste"], capture_output=True).stdout
    subprocess.run(["pbcopy"], input=text.encode("utf-8"))
    time.sleep(0.15)
    ok, via = _paste_keystroke()
    time.sleep(0.4)
    if ok:
        subprocess.run(["pbcopy"], input=old)
    else:
        # leave the dictated text on the clipboard so the user can Cmd+V it themselves
        subprocess.run(["pbcopy"], input=text.encode("utf-8"))
    return ok
