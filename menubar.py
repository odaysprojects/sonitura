#!/usr/bin/env python3
"""Sonitura as a macOS menu-bar app — the entry point of the packaged Sonitura.app.

Built directly on AppKit (no rumps — it fails to materialize status items on
macOS 26). Hard-won design rules encoded here:

- No NSAlert/runModal anywhere: on macOS 26 a background (LSUIElement) app's
  modal alerts can fail to present and return immediately. All user guidance
  goes through notification banners + the voice itself, and the wizard is
  driven purely by polling permission state.
- No TCC request calls on the main thread: IOHIDRequestAccess and friends can
  block on tccd, freezing the run loop (the "app runs but does nothing" bug).
- On a notch Mac with a crowded menu bar, macOS can allocate the status icon
  ZERO pixels: the app must remain fully usable with an invisible icon, and we
  detect that case and tell the user instead of leaving them staring.
- macOS applies Input Monitoring / Screen Recording only after a relaunch and
  usually kills the app when a toggle flips; the wizard resumes at the next
  missing permission on reopen.
"""
import os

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

BUNDLE_ID = "com.syft8.sonitura"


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
        return os.path.abspath(os.path.join(sys.executable, "..", "..", ".."))
    return os.environ.get("SONITURA_BUNDLE")  # set by the dev launcher


def _self_command(*args):
    if getattr(sys, "frozen", False):
        exe = [sys.executable]
    else:
        exe = [sys.executable, os.path.abspath(__file__)]
    return " ".join("'%s'" % p for p in exe + list(args))


def _esc(text):
    return text.replace("\\", "").replace('"', "'")


def notify(text, title="Sonitura"):
    subprocess.Popen(["osascript", "-e",
                      'display notification "%s" with title "%s"'
                      % (_esc(text), _esc(title))])


def dialog(text, title="Sonitura"):
    """Non-blocking floating dialog via osascript (renders reliably where
    NSAlert from a background app does not)."""
    subprocess.Popen(["osascript", "-e",
                      'display dialog "%s" with title "%s" buttons {"OK"} '
                      'default button "OK" with icon note giving up after 120'
                      % (_esc(text), _esc(title))])


def speak(text):
    subprocess.Popen(["say", text])


def run_menubar():
    import objc
    from AppKit import (NSApplication, NSApplicationActivationPolicyAccessory,
                        NSImageLeft, NSImageOnly, NSMenu, NSMenuItem,
                        NSStatusBar, NSWorkspace)
    from Foundation import NSObject, NSTimer

    import config
    import log
    import perms
    import rosette

    log.setup()

    nsapp = NSApplication.sharedApplication()
    nsapp.setActivationPolicy_(NSApplicationActivationPolicyAccessory)

    # single instance: the respawn/duplicate class of bugs ends here
    if getattr(sys, "frozen", False) or os.environ.get("SONITURA_BUNDLE"):
        own = (os.getpid(), os.getppid())  # the dev launcher is our parent
        mine = [a for a in NSWorkspace.sharedWorkspace().runningApplications()
                if a.bundleIdentifier() == BUNDLE_ID
                and a.processIdentifier() not in own]
        if mine:
            print("another Sonitura instance is running — exiting this one")
            return

    STEPS = [
        ("input_monitoring", "Input Monitoring", "the talk hotkey",
         perms.input_monitoring_ok, perms.input_monitoring_request),
        ("accessibility", "Accessibility", "typing and screen control",
         perms.accessibility_ok, lambda: None),
        ("screen_recording", "Screen Recording", "seeing your screen",
         perms.screen_ok, perms.screen_request),
    ]

    def relaunch():
        app = _bundle_path()
        cmd = "open -n '%s'" % app if app else _self_command()
        subprocess.Popen(["/bin/sh", "-c", "sleep 1.2; %s" % cmd])
        nsapp.terminate_(None)

    class Delegate(NSObject):
        def applicationDidFinishLaunching_(self, _note):
            self.core = None
            self.current = None
            self.mic_poked = False
            self.step_items = {}
            self.actions = {}
            self.announced_hidden = False
            self.bar = NSStatusBar.systemStatusBar()
            self.item = self.bar.statusItemWithLength_(-1.0)
            self.item.setVisible_(True)
            # the half-risen sun from the landing page, cut for the menu bar
            self.item.button().setImage_(rosette.icon_image())
            self.item.button().setImagePosition_(NSImageOnly)
            self._menu([("Starting…", None)])
            print("menu bar item created; booting…")
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                0.3, self, "boot:", None, False)

        # ---- plumbing ----
        @objc.python_method
        def _menu(self, entries):
            menu = NSMenu.alloc().init()
            menu.setAutoenablesItems_(False)
            self.actions = {}
            for entry in entries:
                if entry is None:
                    menu.addItem_(NSMenuItem.separatorItem())
                    continue
                title, cb = entry[0], entry[1]
                step_name = entry[2] if len(entry) > 2 else None
                mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                    title, "dispatch:" if cb else None, "")
                if cb:
                    mi.setTarget_(self)
                    key = "a%d" % len(self.actions)
                    mi.setRepresentedObject_(key)
                    self.actions[key] = cb
                else:
                    mi.setEnabled_(False)
                if step_name:
                    self.step_items[step_name] = mi
                menu.addItem_(mi)
            self.item.setMenu_(menu)
            self.menu = menu

        def dispatch_(self, sender):
            cb = self.actions.get(sender.representedObject())
            if cb:
                try:
                    cb()
                except Exception:
                    import traceback
                    traceback.print_exc()

        def boot_(self, _timer):
            try:
                print("boot: permissions — " + ", ".join(
                    "%s=%s" % (n, "ok" if ok() else "MISSING")
                    for n, _t, _w, ok, _r in STEPS))
                if all(ok() for _n, _t, _w, ok, _r in STEPS):
                    self.go_live()
                else:
                    self.start_wizard()
            except Exception:
                import traceback
                traceback.print_exc()
                dialog("Sonitura hit an unexpected error. "
                       "Details: %s/glance.log" % config.STATE_DIR)

        # ---- normal operation ----
        @objc.python_method
        def go_live(self):
            print("go_live: starting voice core")
            self.item.button().setTitle_("")
            self.item.button().setImagePosition_(NSImageOnly)
            self._menu([
                ("Hold ⌃ Control + ⌥ Option and talk · right-⌘ to dictate", None),
                None,
                (_memory_line(), self.open_memory_setup),
                None,
                ("Open Log", self.open_log),
                ("About Sonitura %s" % config.APP_VERSION, self.open_about),
                None,
                ("Quit Sonitura", lambda: nsapp.terminate_(None)),
            ])
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                120.0, self, "refreshMemory:", None, True)
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                2.0, self, "checkCrowding:", None, False)
            threading.Thread(target=self._start_core, daemon=True).start()

        @objc.python_method
        def _start_core(self):
            from main import App
            self.core = App()
            self.core.start()
            speak("Sonitura is ready. Hold control option and talk.")
            notify("Ready — hold ⌃ Control + ⌥ Option and talk.")

        def refreshMemory_(self, _timer):
            self.menu.itemAtIndex_(2).setTitle_(_memory_line())

        def checkCrowding_(self, _timer):
            """A full menu bar (notch Macs especially) gets new items ZERO
            pixels — the app runs but the icon is invisible. Say so, once."""
            if self.announced_hidden:
                return
            try:
                win = self.item.button().window()
                hidden = (win is None) or win.frame().size.width < 4
            except Exception:
                hidden = False
            if hidden:
                self.announced_hidden = True
                print("status icon got zero width — menu bar is full")
                dialog("Sonitura is running, but your menu bar is too full to "
                       "show its icon (the notch plus existing icons).\n\n"
                       "Everything still works: hold ⌃ Control + ⌥ Option and "
                       "talk.\n\nTo see the icon, ⌘-drag some other icons off "
                       "the menu bar, or remove Control Center modules in "
                       "System Settings → Control Center.",
                       title="Sonitura is running (icon hidden)")

        # ---- first-run wizard: poll-driven, no modals, main thread clean ----
        @objc.python_method
        def start_wizard(self):
            print("wizard: starting")
            self.item.button().setTitle_("⚠")
            self.item.button().setImagePosition_(NSImageLeft)
            entries = [("Finish setup — grant the permissions below", None), None]
            for name, title, _why, _ok, _req in STEPS:
                entries.append(("⚪  " + title, (lambda n=name: perms.open_settings(n)),
                                name))
            entries += [None, ("Open Log", self.open_log),
                        ("Quit Sonitura", lambda: nsapp.terminate_(None))]
            self._menu(entries)
            if not self.mic_poked:
                self.mic_poked = True
                threading.Thread(target=perms.microphone_poke, daemon=True).start()
            dialog("Sonitura needs a few macOS permissions to see your screen, "
                   "hear you, and type for you.\n\nI'll open the right System "
                   "Settings pane for each one — flip the Sonitura toggle ON.\n\n"
                   "macOS may quit Sonitura when you flip a switch; that's "
                   "normal. Reopen Sonitura and setup continues where you left "
                   "off.", title="Let's finish setting up Sonitura")
            speak("Let's finish setting up Sonitura. I'll open System Settings "
                  "for each permission. Turn each Sonitura toggle on.")
            self.advance()
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                2.0, self, "tick:", None, True)

        @objc.python_method
        def paint_steps(self):
            for name, title, _why, ok, _req in STEPS:
                mi = self.step_items.get(name)
                if mi is None:
                    continue
                mark = "✅" if ok() else ("👉" if name == self.current else "⚪")
                mi.setTitle_("%s  %s" % (mark, title))

        @objc.python_method
        def advance(self):
            for name, title, why, ok, req in STEPS:
                if not ok():
                    if self.current != name:
                        self.current = name
                        print("wizard: waiting on %s" % name)
                        # TCC requests can block on tccd — never on main thread
                        threading.Thread(target=req, daemon=True).start()
                        threading.Thread(
                            target=lambda n=name: perms.open_settings(n),
                            daemon=True).start()
                        notify("Turn ON '%s' for Sonitura — %s." % (title, why))
                        speak("Please turn on %s for Sonitura." % title)
                    self.paint_steps()
                    return
            self.current = None
            self.paint_steps()
            print("wizard: all permissions granted — relaunching")
            notify("Permissions complete — restarting Sonitura…")
            speak("All set. Restarting Sonitura.")
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1.5, self, "doRelaunch:", None, False)

        def tick_(self, _timer):
            if self.current is None:
                return
            step = next(s for s in STEPS if s[0] == self.current)
            if step[3]():
                print("wizard: %s granted" % self.current)
                self.advance()

        def doRelaunch_(self, _timer):
            relaunch()

        # ---- menu actions ----
        @objc.python_method
        def open_memory_setup(self):
            script = 'tell application "Terminal" to do script "%s"' % (
                _self_command("--memory-setup").replace('"', '\\"'))
            subprocess.Popen(["osascript", "-e", script])
            subprocess.Popen(["osascript", "-e",
                              'tell application "Terminal" to activate'])

        @objc.python_method
        def open_log(self):
            subprocess.Popen(["open", os.path.join(config.STATE_DIR, "glance.log")])

        @objc.python_method
        def open_about(self):
            subprocess.Popen(["open", "https://github.com/SYFT8/sonitura"])

    delegate = Delegate.alloc().init()
    nsapp.setDelegate_(delegate)
    nsapp.run()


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
