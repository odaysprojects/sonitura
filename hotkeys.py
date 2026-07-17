"""Global hold-to-talk hotkeys via pynput.

Hold Fn+Ctrl (or Ctrl+Option)         -> assistant (spoken; "type/agent/code …" route further)
Hold Fn+Ctrl+Cmd (or Ctrl+Option+Cmd) -> screen-aware dictation (typed into the app)
Hold right-Cmd alone                  -> fast raw dictation (no AI rewrite)
Esc                                   -> stop speaking / cancel / abort the agent

Fn quirk: pynput's macOS backend looks modifier keys up in a press/release flag
table that has no entry for Fn, so every Fn transition is delivered as a release.
Instead of trusting those events, the current hardware modifier state is polled
with CGEventSourceFlagsState on every key event — that reports the Fn (Globe) key
authoritatively. Arrow/function keys also raise the Fn flag while held, so the
combo only triggers when nothing but modifier keys is physically down.

Right-Cmd doubles as a normal modifier: if any other key is pressed while it is
held, the dictation attempt is cancelled and the shortcut passes through untouched.

Requires the terminal app to have Accessibility + Input Monitoring permissions.
"""
import time

from pynput import keyboard

CTRL = {keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r}
ALT = {keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.alt_gr}
CMD = {keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r}
SHIFT = {keyboard.Key.shift, keyboard.Key.shift_l, keyboard.Key.shift_r}
MODIFIERS = CTRL | ALT | CMD | SHIFT
FN_VK = 63  # kVK_Function
FAST_KEY = keyboard.Key.cmd_r


def _is_fn(key):
    return getattr(key, "vk", None) == FN_VK


def _fn_is_down():
    """The physical Fn/Globe state right now, straight from the HID system."""
    try:
        import Quartz
        flags = Quartz.CGEventSourceFlagsState(
            Quartz.kCGEventSourceStateHIDSystemState)
        return bool(flags & Quartz.kCGEventFlagMaskSecondaryFn)
    except Exception:
        return False


class HoldToTalk:
    def __init__(self, on_start, on_stop, on_cancel, on_escape, fast_min_hold=0.35):
        self._on_start = on_start      # on_start(mode): "assistant" | "fast"
        self._on_stop = on_stop        # on_stop(mode): "assistant" | "dictation" | "fast"
        self._on_cancel = on_cancel
        self._on_escape = on_escape
        self._fast_min_hold = fast_min_hold
        self._pressed = set()
        self._mode = None              # None | "combo" | "fast"
        self._dictation = False
        self._t0 = 0.0
        self._listener = None

    def start(self):
        self._listener = keyboard.Listener(
            on_press=self._press, on_release=self._release)
        self._listener.daemon = True
        self._listener.start()

    def _down(self, group):
        return any(k in self._pressed for k in group)

    def _combo_held(self):
        return self._down(CTRL) and (_fn_is_down() or self._down(ALT))

    def _only_modifiers(self):
        return all(k in MODIFIERS or _is_fn(k) for k in self._pressed)

    def _maybe_start(self):
        # arrow/function keys also raise the Fn flag, so a combo may only begin
        # while nothing but modifier keys is physically down
        if self._mode is None and self._combo_held() and self._only_modifiers():
            self._mode = "combo"
            self._dictation = self._down(CMD)
            self._on_start("assistant")

    def _maybe_stop(self):
        if self._mode != "combo":
            return
        if self._down(CMD):
            self._dictation = True
        if not self._combo_held():
            mode = "dictation" if self._dictation else "assistant"
            self._mode = None
            self._dictation = False
            self._on_stop(mode)

    def _press(self, key):
        if key == keyboard.Key.esc:
            self._on_escape()
            return
        if _is_fn(key):
            self._maybe_start()
            return
        was_empty = not self._pressed
        self._pressed.add(key)

        if self._mode == "fast" and key != FAST_KEY:
            # another key joined right-Cmd: it's a keyboard shortcut, not dictation
            self._mode = None
            self._on_cancel()

        if self._mode is None and key == FAST_KEY and was_empty and not _fn_is_down():
            self._mode = "fast"
            self._t0 = time.time()
            self._on_start("fast")
            return
        if key in MODIFIERS:
            self._maybe_start()
        if self._mode == "combo" and self._down(CMD):
            self._dictation = True

    def _release(self, key):
        self._pressed.discard(key)
        if _is_fn(key):
            # pynput reports BOTH Fn transitions as releases; _fn_is_down() tells
            # the truth, so this may genuinely start (Fn pressed second) or stop
            self._maybe_start()
            self._maybe_stop()
            return
        if self._mode == "fast" and key == FAST_KEY:
            self._mode = None
            if time.time() - self._t0 >= self._fast_min_hold:
                self._on_stop("fast")
            else:
                self._on_cancel()
            return
        self._maybe_stop()
