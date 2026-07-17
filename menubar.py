#!/usr/bin/env python3
"""Glance as a macOS menu-bar app — the entry point of the packaged Glance.app.

First launch runs a sequential permission wizard: one System Settings pane at a
time with live polling, then a self-relaunch to activate the grants (macOS only
applies Input Monitoring / Screen Recording after a restart — and usually kills
the app the moment you flip a toggle, so the wizard is state-derived and simply
resumes at the next missing permission when you reopen it).

Once permissions are in place the voice core starts immediately: answers are
spoken and typed, console output lands in ~/.glance/glance.log. The tkinter
pointer overlay can't share a process with the AppKit run loop, so it's off here.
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
import threading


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


def _bundle_path():
    if getattr(sys, "frozen", False):
        # …/Glance.app/Contents/MacOS/Glance → …/Glance.app
        return os.path.abspath(os.path.join(sys.executable, "..", "..", ".."))
    return None


def _self_command(*args):
    if getattr(sys, "frozen", False):
        exe = [sys.executable]
    else:
        exe = [sys.executable, os.path.abspath(__file__)]
    return " ".join("'%s'" % p for p in exe + list(args))


def _relaunch():
    app = _bundle_path()
    if app:
        subprocess.Popen(["/bin/sh", "-c", "sleep 0.8; open -n '%s'" % app])
    else:
        subprocess.Popen(["/bin/sh", "-c",
                          "sleep 0.8; %s" % _self_command()])
    import rumps
    rumps.quit_application()


def run_menubar():
    import rumps

    import config
    import log
    import perms

    log.setup()

    # (name, label, is-granted, nudge-the-system, settings pane)
    STEPS = [
        ("input_monitoring", "Input Monitoring — the talk hotkey",
         perms.input_monitoring_ok, perms.input_monitoring_request),
        ("accessibility", "Accessibility — typing & screen control",
         perms.accessibility_ok, lambda: perms.open_settings("accessibility")),
        ("screen_recording", "Screen Recording — seeing your screen",
         perms.screen_ok, perms.screen_request),
    ]

    class GlanceApp(rumps.App):
        def __init__(self):
            # quit_button=None: both menu layouts add their own Quit item
            super().__init__("👁", quit_button=None)
            self.core = None
            self.step_items = {}
            self.current = None
            self.mic_poked = False
            if all(ok() for _n, _l, ok, _req in STEPS):
                self._go_live()
            else:
                self._start_wizard()

        # ---- normal operation ----
        def _go_live(self):
            self.title = "👁"
            hint = rumps.MenuItem(
                "Hold ⌃ Control + ⌥ Option and talk · right-⌘ to dictate")
            hint.set_callback(None)
            self.mem_item = rumps.MenuItem(_memory_line(),
                                           callback=self.memory_setup)
            self.menu.clear()
            self.menu = [hint, None, self.mem_item, None,
                         rumps.MenuItem("Open Log", callback=self.open_log),
                         rumps.MenuItem("About Glance %s" % config.APP_VERSION,
                                        callback=self.about),
                         rumps.MenuItem("Quit Glance",
                                        callback=lambda _i: rumps.quit_application())]
            rumps.Timer(self._refresh_mem, 120).start()
            threading.Thread(target=self._start_core, daemon=True).start()

        def _start_core(self):
            from main import App
            self.core = App()
            self.core.start()

        def _refresh_mem(self, _t):
            self.mem_item.title = _memory_line()

        # ---- first-run permission wizard ----
        def _start_wizard(self):
            self.title = "👁 ⚠"
            head = rumps.MenuItem("Finish setup — grant the permissions below")
            head.set_callback(None)
            self.menu.clear()
            items = [head, None]
            for name, label, ok, _req in STEPS:
                item = rumps.MenuItem("", callback=self._make_opener(name))
                self.step_items[name] = item
                items.append(item)
            items += [None,
                      rumps.MenuItem("Open Log", callback=self.open_log),
                      rumps.MenuItem("Quit Glance",
                                     callback=lambda _i: rumps.quit_application())]
            self.menu = items
            self._paint_steps()
            rumps.Timer(self._tick, 2).start()
            # mic first: its consent dialog is native and needs no settings trip
            if not self.mic_poked:
                self.mic_poked = True
                threading.Thread(target=perms.microphone_poke,
                                 daemon=True).start()
            rumps.alert(
                title="Let's finish setting up Glance",
                message="Glance needs a few macOS permissions to see your "
                        "screen, hear you, and type for you.\n\nI'll open the "
                        "right System Settings pane for each one — just flip "
                        "the Glance toggle ON.\n\nmacOS may quit the app when "
                        "you flip a switch; that's normal. Reopen Glance and "
                        "it continues where you left off.",
                ok="Start")
            self._advance()

        def _make_opener(self, name):
            def cb(_item):
                import perms as p
                p.open_settings(name)
            return cb

        def _paint_steps(self):
            for name, label, ok, _req in STEPS:
                mark = "✅" if ok() else ("👉" if name == self.current else "⚪")
                self.step_items[name].title = "%s  %s" % (mark, label)

        def _advance(self):
            import perms as p
            for name, label, ok, req in STEPS:
                if not ok():
                    if self.current != name:
                        self.current = name
                        try:
                            req()          # system prompt / registers in pane
                        except Exception:
                            pass
                        p.open_settings(name)
                    self._paint_steps()
                    return
            self.current = None
            self._paint_steps()
            self._finish()

        def _tick(self, _timer):
            if self.current is None:
                return
            _n, _l, ok, _r = next(s for s in STEPS if s[0] == self.current)
            if ok():
                self._advance()

        def _finish(self):
            rumps.alert(
                title="Permissions complete",
                message="One restart and Glance is live: hold ⌃ Control + "
                        "⌥ Option and talk to your screen.",
                ok="Restart Glance")
            _relaunch()

        # ---- shared menu actions ----
        def memory_setup(self, _item):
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
