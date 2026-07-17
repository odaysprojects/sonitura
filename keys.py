"""Synthesized keyboard combos via Quartz.

CGEventPost only needs the Accessibility permission — unlike AppleScript
System Events, which needs the separate Automation permission that macOS
prompts for once and silently blocks forever if declined.
"""
import time

# US-layout virtual keycodes
KEYCODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8,
    "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
    "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25,
    "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33,
    "i": 34, "p": 35, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42,
    ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "`": 50,
    "enter": 36, "return": 36, "tab": 48, "space": 49, "delete": 51,
    "backspace": 51, "esc": 53, "escape": 53, "home": 115, "end": 119,
    "pageup": 116, "pagedown": 121, "left": 123, "right": 124, "down": 125,
    "up": 126,
}


def post_combo(combo):
    """Press and release a combo like "cmd+v", "enter", "cmd+shift+t"."""
    import Quartz
    parts = [p.strip().lower() for p in combo.replace(" ", "+").split("+")
             if p.strip()]
    flags = 0
    key = None
    for p in parts:
        if p in ("cmd", "command", "meta"):
            flags |= Quartz.kCGEventFlagMaskCommand
        elif p == "shift":
            flags |= Quartz.kCGEventFlagMaskShift
        elif p in ("alt", "option", "opt"):
            flags |= Quartz.kCGEventFlagMaskAlternate
        elif p in ("ctrl", "control"):
            flags |= Quartz.kCGEventFlagMaskControl
        else:
            key = p
    if key is None or key not in KEYCODES:
        raise ValueError(f"unsupported key combo: {combo!r}")
    code = KEYCODES[key]
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(None, code, down)
        if flags:
            Quartz.CGEventSetFlags(ev, flags)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
        time.sleep(0.03)
