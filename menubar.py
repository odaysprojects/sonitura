#!/usr/bin/env python3
"""Glance as a macOS menu-bar app — the entry point of the packaged Glance.app.

Same core as `python main.py`, minus the terminal: answers are spoken and typed,
console output lands in ~/.glance/glance.log (menu → Open Log). The pointer
overlay is tkinter-based and can't share a process with the AppKit run loop the
menu bar needs, so it's disabled in this mode.
"""
import os

os.environ.setdefault("GLANCE_POINTER", "0")
# Finder launches apps with a bare PATH (/usr/bin:/bin:…) — the official CLIs
# live in Homebrew/npm land, so extend it or the .app can't find `codex`.
os.environ["PATH"] = ":".join(
    [p for p in ("/opt/homebrew/bin", "/usr/local/bin",
                 os.path.expanduser("~/.local/bin"),
                 os.path.expanduser("~/.npm-global/bin"))
     if os.path.isdir(p)] + [os.environ.get("PATH", "")])

import subprocess
import sys


def _memory_line():
    try:
        from memory import settings as mem_settings, store as mem_store
        prefs = mem_settings.load()
        if not prefs["setup_done"]:
            return "Memory: not set up — click to begin"
        st = mem_store.status(mem_store.connect())
        learned = sum(n for (_s, stat), n in st["stage1"].items() if stat == "ok")
        return "Memory: %d sessions · auto-refresh %s" % (
            learned, "on" if prefs["auto_ingest"] else "off")
    except Exception:
        return "Memory: unavailable"


def _self_command(*args):
    """A shell command that re-runs this program (frozen .app or dev checkout)."""
    if getattr(sys, "frozen", False):
        exe = [sys.executable]
    else:
        exe = [sys.executable, os.path.abspath(__file__)]
    return " ".join("'%s'" % p for p in exe + list(args))


def run_menubar():
    import rumps

    import config
    import log

    log.setup()
    from main import App

    core = App()
    core.start()  # non-blocking: hotkeys + whisper + memory loop

    class GlanceApp(rumps.App):
        def __init__(self):
            super().__init__("👁", quit_button=rumps.MenuItem("Quit Glance"))
            self.hint = rumps.MenuItem(
                "Hold ⌃ Control + ⌥ Option and talk · right-⌘ to dictate")
            self.hint.set_callback(None)  # informational, not clickable
            self.mem_item = rumps.MenuItem(_memory_line(), callback=self.memory_setup)
            self.menu = [self.hint, None, self.mem_item, None,
                         rumps.MenuItem("Open Log", callback=self.open_log),
                         rumps.MenuItem("About Glance %s" % config.APP_VERSION,
                                        callback=self.about)]
            rumps.Timer(self.refresh, 120).start()

        def refresh(self, _timer):
            self.mem_item.title = _memory_line()

        def memory_setup(self, _item):
            # The guided setup is interactive — hand it a real terminal.
            script = 'tell application "Terminal" to do script "%s"' % (
                _self_command("--memory-setup").replace('"', '\\"'))
            subprocess.Popen(["osascript", "-e", script])
            subprocess.Popen(["osascript", "-e",
                              'tell application "Terminal" to activate'])

        def open_log(self, _item):
            subprocess.Popen(["open", os.path.join(config.STATE_DIR, "glance.log")])

        def about(self, _item):
            subprocess.Popen(["open", "https://github.com/burnban/glance"])

    GlanceApp().run()


def main():
    if "--memory-setup" in sys.argv:
        from memory import setup as memory_setup
        sys.exit(memory_setup.run())
    if "--selftest" in sys.argv:
        from main import selftest
        sys.exit(selftest())
    run_menubar()


if __name__ == "__main__":
    # In the frozen .app, multiprocessing children re-exec this binary; without
    # freeze_support() each child boots the whole app again (respawn loop).
    import multiprocessing
    multiprocessing.freeze_support()
    main()
