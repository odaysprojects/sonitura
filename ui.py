"""Main-thread event loop and the on-screen presence.

The overlay itself (status card + focus brackets) lives in overlay.py, in
AppKit — which means it works identically in the terminal edition and inside
the menu-bar .app. This module owns the terminal edition's main loop (the
.app's loop belongs to menubar.py) and adapts image-pixel coordinates onto
the screen before handing them to the overlay.
"""
import signal
import threading

import config
import overlay
import screen


class UI:
    def __init__(self):
        self._overlay = overlay.Overlay()

    @property
    def pointer_enabled(self):
        return self._overlay.available and config.POINTER

    @property
    def indicator_enabled(self):
        return self._overlay.available and config.INDICATOR

    def point(self, x, y, image_size):
        """Show the focus effect at image-pixel (x, y), mapped onto the screen."""
        if not self.pointer_enabled:
            return
        sx, sy = screen.to_screen(x, y, image_size)
        self._overlay.point(sx, sy)

    def status(self, state, level=None, alive=None):
        """Set the presence card: "listening" | "thinking" | "speaking" |
        "agent" | None. `level` feeds the plate live mic pressure; `alive`
        lets the card fold itself away when its state quietly ends."""
        self._overlay.status(state, level=level, alive=alive)

    def run(self):
        """Block the main thread until Ctrl+C (terminal edition only)."""
        if not self._overlay.available:
            try:
                threading.Event().wait()
            except KeyboardInterrupt:
                pass
            return

        from AppKit import (NSApplication,
                            NSApplicationActivationPolicyAccessory)
        from Foundation import NSObject, NSTimer

        nsapp = NSApplication.sharedApplication()
        nsapp.setActivationPolicy_(NSApplicationActivationPolicyAccessory)

        stop = {"flag": False}
        signal.signal(signal.SIGINT, lambda *_: stop.update(flag=True))

        class _Sentinel(NSObject):
            def tick_(self, _timer):
                if stop["flag"]:
                    nsapp.terminate_(None)

        sentinel = _Sentinel.alloc().init()
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.1, sentinel, "tick:", None, True)
        nsapp.run()
