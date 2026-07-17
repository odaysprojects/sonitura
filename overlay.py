"""On-screen presence, in AppKit: the status card and the focus brackets.

One overlay engine serves the terminal edition and the menu-bar app alike —
the old tkinter pointer could never run inside the .app (menubar.py owns the
Cocoa run loop), which is why the packaged app never pointed at anything.

The status card answers "is it listening?" at a glance: a small ivory card
in a screen corner carrying the site's engine-turned rosette, which turns
under your voice exactly as the landing-page engraving does — pressure from
the live microphone level while listening, a synthetic voice while speaking,
a steady lathe while composing. GLANCE_INDICATOR / GLANCE_INDICATOR_POS
configure it away or to another corner.

Workers call status()/point() from any thread; every AppKit touch is
marshalled onto the main run loop. Both windows are excluded from screen
capture (sharingType none), so the assistant never sees its own furniture
in the screenshots it reasons over.
"""
import os
import threading
import time

import config
import rosette

try:
    import AppKit  # noqa: F401 — probe only; classes resolve lazily on use
    import Quartz  # noqa: F401 — registers CGContextRef with PyObjC up front
    _APPKIT = True
except Exception:
    _APPKIT = False

LABELS = {
    "listening": "LISTENING",
    "thinking": "COMPOSING",
    "speaking": "SPEAKING",
    "agent": "AT WORK",
}

CARD_H = 42.0
DISC_R = 15.0          # the turning plate's radius on the card, in points
MARGIN = 14.0
FLIGHT = 0.28          # bracket flight time (the site's 10 × 28 ms)
HOLD = 1.4             # how long the brackets frame the spot
LEVEL_FULL = 0.05      # microphone RMS that reads as full speaking pressure


def _label_font(size):
    from AppKit import NSFont
    for name in ("BigCaslon-Medium", "Big Caslon Medium", "Big Caslon",
                 "Georgia"):
        f = NSFont.fontWithName_size_(name, size)
        if f is not None:
            return f
    return NSFont.systemFontOfSize_(size)


def _attributed_label(text, size=9.5):
    from AppKit import (NSAttributedString, NSColor, NSFontAttributeName,
                        NSForegroundColorAttributeName, NSKernAttributeName)
    color = NSColor.colorWithSRGBRed_green_blue_alpha_(*rosette.INK, 0.92)
    return NSAttributedString.alloc().initWithString_attributes_(
        text, {NSFontAttributeName: _label_font(size),
               NSKernAttributeName: 1.7,
               NSForegroundColorAttributeName: color})


class _State:
    """Everything the animation timer reads. Written on the main thread only
    (workers post closures); *_fn closures read plain attributes elsewhere."""

    def __init__(self):
        self.state = None          # None | key of LABELS
        self.level_fn = None       # live mic RMS, when listening
        self.alive_fn = None       # False for a while -> the card excuses itself
        self.dead_since = None
        self.env = 0.0
        self.phase = 0.0
        self.alpha = 0.0
        self.speech = None         # synthetic voice for the speaking state
        # focus effect
        self.f_active = False
        self.f_t = 0.0             # 0..1 flight
        self.f_hold = 0.0
        self.f_alpha = 0.0
        self.f_target = (0.0, 0.0, 150.0, 100.0)   # x, y, w, h (view coords)
        self.f_point = (0.0, 0.0)


class Overlay:
    def __init__(self):
        self.available = _APPKIT
        self._st = _State()
        self._runner = None
        self._card = None          # NSWindow
        self._card_view = None
        self._focus = None         # NSWindow
        self._focus_view = None
        self._timer = None
        self._labels = {}
        self._seed = int.from_bytes(os.urandom(4), "big")
        self._bands = None
        self._max_n = None
        self._last_tick = None
        self._lock = threading.Lock()
        self._pending = []

    # ---- worker-side API (any thread) ----

    def status(self, state, level=None, alive=None):
        """Show/replace/clear the status card. `level` is a callable giving
        live mic RMS; `alive` a callable that turns False when the state has
        genuinely ended (the card then folds itself away — a safety net for
        paths that forget to clear)."""
        if not (self.available and config.INDICATOR):
            return
        self._post(lambda: self._apply_status(state, level, alive))

    def point(self, sx, sy):
        """Fly the focus brackets to screen point (sx, sy) — Quartz top-left
        coordinates, as screen.to_screen hands them out."""
        if not (self.available and config.POINTER):
            return
        self._post(lambda: self._apply_point(sx, sy))

    # ---- main-thread plumbing ----

    def _post(self, fn):
        if self._runner is None:
            with self._lock:
                if self._runner is None:
                    runner = _runner_class().alloc().init()
                    runner._overlay = self
                    self._runner = runner
        self._runner.performSelectorOnMainThread_withObject_waitUntilDone_(
            "exec:", fn, False)

    def _ensure_timer(self):
        from Foundation import NSTimer
        if self._timer is None:
            self._last_tick = time.monotonic()
            self._timer = (NSTimer.
                scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                    1 / 28.0, self._runner, "tick:", None, True))

    def _idle_stop(self):
        st = self._st
        if (self._timer is not None and st.state is None and st.alpha <= 0.01
                and not st.f_active and st.f_alpha <= 0.01):
            self._timer.invalidate()
            self._timer = None
            if self._card is not None:
                self._card.orderOut_(None)
            if self._focus is not None:
                self._focus.orderOut_(None)

    @staticmethod
    def _bare_window(rect):
        from AppKit import (NSBackingStoreBuffered, NSColor, NSWindow,
                            NSWindowCollectionBehaviorCanJoinAllSpaces,
                            NSWindowCollectionBehaviorFullScreenAuxiliary,
                            NSWindowCollectionBehaviorStationary,
                            NSWindowSharingNone, NSWindowStyleMaskBorderless)
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            rect, NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False)
        win.setReleasedWhenClosed_(False)
        win.setOpaque_(False)
        win.setBackgroundColor_(NSColor.clearColor())
        win.setIgnoresMouseEvents_(True)
        win.setLevel_(25)  # NSStatusWindowLevel — above windows, below screensaver
        win.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorFullScreenAuxiliary
            | NSWindowCollectionBehaviorStationary)
        win.setSharingType_(NSWindowSharingNone)
        win.setHasShadow_(False)
        return win

    # ---- the status card ----

    def _apply_status(self, state, level_fn, alive_fn):
        st = self._st
        st.state = state if state in LABELS else None
        st.level_fn = level_fn
        st.alive_fn = alive_fn
        st.dead_since = None
        if st.state is None:
            return  # the timer fades what remains
        if st.state == "speaking":
            st.speech = rosette.Speech()
        if self._bands is None:
            self._bands, self._max_n = rosette.compose_seal(self._seed)
        self._ensure_card(st.state)
        self._ensure_timer()

    def _ensure_card(self, state):
        from AppKit import NSScreen
        from Foundation import NSMakeRect

        if state not in self._labels:
            self._labels[state] = _attributed_label(LABELS[state])
        label = self._labels[state]
        tw = label.size().width
        w = 12 + 2 * DISC_R + 10 + tw + 15

        screen = NSScreen.mainScreen()
        vis = screen.visibleFrame()
        pos = config.INDICATOR_POS
        x = (vis.origin.x + MARGIN if "left" in pos
             else vis.origin.x + vis.size.width - w - MARGIN)
        y = (vis.origin.y + MARGIN if "bottom" in pos
             else vis.origin.y + vis.size.height - CARD_H - MARGIN)
        rect = NSMakeRect(x, y, w, CARD_H)

        if self._card is None:
            self._card = self._bare_window(rect)
            self._card.setHasShadow_(True)
            self._card_view = _make_card_view(self)
            self._card.setContentView_(self._card_view)
            self._card.setAlphaValue_(0.0)
            self._st.alpha = 0.0
        else:
            self._card.setFrame_display_(rect, True)
        self._card.orderFrontRegardless()
        self._card_view.setNeedsDisplay_(True)

    # ---- the focus brackets ----

    def _apply_point(self, sx, sy):
        from AppKit import NSScreen
        st = self._st
        screen = NSScreen.mainScreen()
        frame = screen.frame()
        # Quartz speaks top-left, window views bottom-left
        vy = frame.size.height - sy
        box_w, box_h = 150.0, 100.0
        tx = max(0.0, min(sx - box_w / 2, frame.size.width - box_w))
        ty = max(0.0, min(vy - box_h / 2, frame.size.height - box_h))
        st.f_target = (tx, ty, box_w, box_h)
        st.f_point = (max(0.0, min(sx, frame.size.width - 1)),
                      max(0.0, min(vy, frame.size.height - 1)))
        st.f_active = True
        st.f_t = 0.0
        st.f_hold = 0.0
        st.f_alpha = 1.0

        if self._focus is None:
            self._focus = self._bare_window(frame)
            self._focus_view = _make_focus_view(self)
            self._focus.setContentView_(self._focus_view)
        else:
            self._focus.setFrame_display_(frame, False)
        self._focus.setAlphaValue_(1.0)
        self._focus.orderFrontRegardless()
        self._focus_view.setNeedsDisplay_(True)
        self._ensure_timer()

    # ---- animation ----

    def _tick(self):
        st = self._st
        now = time.monotonic()
        dt = min(0.05, now - (self._last_tick or now))
        self._last_tick = now

        # the card
        if self._card is not None:
            if st.state is not None and st.alive_fn is not None:
                try:
                    alive = bool(st.alive_fn())
                except Exception:
                    alive = False
                if alive:
                    st.dead_since = None
                else:
                    st.dead_since = st.dead_since or now
                    if now - st.dead_since > 0.5:
                        st.state = None
            if st.state == "listening":
                target = 0.0
                if st.level_fn is not None:
                    try:
                        target = max(0.0, min(1.0, st.level_fn() / LEVEL_FULL))
                    except Exception:
                        target = 0.0
                st.env += (target - st.env) * min(1.0, dt * (14 if target > st.env else 5))
                st.phase += dt * (0.12 + st.env * 0.5)
            elif st.state == "speaking":
                target = st.speech.tick(dt) if st.speech else 0.3
                st.env += (target - st.env) * min(1.0, dt * 14)
                st.phase += dt * (0.12 + st.env * 0.5)
            elif st.state in ("thinking", "agent"):
                st.env += (0.0 - st.env) * min(1.0, dt * 5)
                st.phase += dt * 0.55          # the lathe turns, steadily
            else:
                st.env += (0.0 - st.env) * min(1.0, dt * 5)

            a_target = 1.0 if st.state is not None else 0.0
            st.alpha += (a_target - st.alpha) * min(1.0, dt * 9)
            if st.alpha < 0.015 and st.state is None:
                st.alpha = 0.0
            self._card.setAlphaValue_(st.alpha)
            if st.alpha > 0:
                self._card_view.setNeedsDisplay_(True)

        # the brackets
        if st.f_active and self._focus is not None:
            if st.f_t < 1.0:
                st.f_t = min(1.0, st.f_t + dt / FLIGHT)
            else:
                st.f_hold += dt
                if st.f_hold > HOLD:
                    st.f_alpha -= dt / 0.25
                    if st.f_alpha <= 0:
                        st.f_alpha = 0.0
                        st.f_active = False
            self._focus.setAlphaValue_(max(0.0, st.f_alpha))
            self._focus_view.setNeedsDisplay_(True)

        self._idle_stop()


# ---- ObjC classes (created once — PyObjC registers class names globally) ----

_RUNNER_CLS = None
_CARD_VIEW_CLS = None
_FOCUS_VIEW_CLS = None


def _runner_class():
    global _RUNNER_CLS
    from Foundation import NSObject

    if _RUNNER_CLS is None:
        class _Runner(NSObject):
            def exec_(self, payload):
                try:
                    payload()
                except Exception:
                    import traceback
                    traceback.print_exc()

            def tick_(self, _timer):
                self._overlay._tick()

        _RUNNER_CLS = _Runner
    return _RUNNER_CLS


def _make_card_view(overlay):
    global _CARD_VIEW_CLS
    from AppKit import NSBezierPath, NSColor, NSGraphicsContext, NSView
    from Foundation import NSInsetRect, NSMakePoint

    if _CARD_VIEW_CLS is None:
        class _CardView(NSView):
            def drawRect_(self, _rect):
                o = self._overlay
                st = o._st
                state = st.state or self._last_state
                if state is None:
                    return
                self._last_state = state
                b = self.bounds()

                card = NSInsetRect(b, 0.5, 0.5)
                path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    card, 3.0, 3.0)
                NSColor.colorWithSRGBRed_green_blue_alpha_(
                    *rosette.PAPER_HIGH, 1.0).setFill()
                path.fill()
                NSColor.colorWithSRGBRed_green_blue_alpha_(
                    *rosette.RULE, 1.0).setStroke()
                path.setLineWidth_(0.75)
                path.stroke()

                ctx = NSGraphicsContext.currentContext().CGContext()
                rosette.paint(ctx, o._bands, o._max_n,
                              12 + DISC_R, b.size.height / 2.0,
                              (DISC_R - 0.5) / 186.0,
                              phase=st.phase, env=st.env, hairline=0.5)

                label = o._labels.get(state)
                if label is not None:
                    ts = label.size()
                    label.drawAtPoint_(NSMakePoint(
                        12 + 2 * DISC_R + 10,
                        (b.size.height - ts.height) / 2.0 + 0.5))

        _CARD_VIEW_CLS = _CardView

    view = _CARD_VIEW_CLS.alloc().init()
    view._overlay = overlay
    view._last_state = None
    return view


def _make_focus_view(overlay):
    global _FOCUS_VIEW_CLS
    from AppKit import NSBezierPath, NSColor, NSView
    from Foundation import NSMakeRect

    if _FOCUS_VIEW_CLS is None:
        class _FocusView(NSView):
            def drawRect_(self, _rect):
                o = self._overlay
                st = o._st
                if not st.f_active:
                    return
                b = self.bounds()
                sw, sh = b.size.width, b.size.height
                tx, ty, bw, bh = st.f_target
                size, arm, th = 28.0, 18.0, 5.0

                t = min(1.0, st.f_t)
                ease = 1 - (1 - t) ** 3

                ox = NSColor.colorWithSRGBRed_green_blue_alpha_(
                    *rosette.OXBLOOD, 1.0)
                rim = NSColor.colorWithSRGBRed_green_blue_alpha_(
                    *rosette.PAPER_HIGH, 0.9)

                # (start corner) -> (final corner), with the L arms of each
                corners = [
                    ((0, sh - size), (tx, ty + bh - size), "nw"),
                    ((sw - size, sh - size), (tx + bw - size, ty + bh - size), "ne"),
                    ((0, 0), (tx, ty), "sw"),
                    ((sw - size, 0), (tx + bw - size, ty), "se"),
                ]
                for (sx0, sy0), (fx, fy), kind in corners:
                    cx = sx0 + (fx - sx0) * ease
                    cy = sy0 + (fy - sy0) * ease
                    # arms hug the corner they mark; view coords, y up
                    if kind == "nw":
                        rects = [(cx, cy + size - th, arm, th),
                                 (cx, cy + size - arm, th, arm)]
                    elif kind == "ne":
                        rects = [(cx + size - arm, cy + size - th, arm, th),
                                 (cx + size - th, cy + size - arm, th, arm)]
                    elif kind == "sw":
                        rects = [(cx, cy, arm, th), (cx, cy, th, arm)]
                    else:
                        rects = [(cx + size - arm, cy, arm, th),
                                 (cx + size - th, cy, th, arm)]
                    for rx, ry, rw, rh in rects:
                        rect = NSMakeRect(rx, ry, rw, rh)
                        p = NSBezierPath.bezierPathWithRect_(rect)
                        ox.setFill()
                        p.fill()
                        rim.setStroke()
                        p.setLineWidth_(0.75)
                        p.stroke()

                px, py = st.f_point
                dot = NSBezierPath.bezierPathWithOvalInRect_(
                    NSMakeRect(px - 7, py - 7, 14, 14))
                ox.setFill()
                dot.fill()
                rim.setStroke()
                dot.setLineWidth_(2.0)
                dot.stroke()

        _FOCUS_VIEW_CLS = _FocusView

    view = _FOCUS_VIEW_CLS.alloc().init()
    view._overlay = overlay
    return view
