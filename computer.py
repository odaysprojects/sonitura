"""Screen-control agent: look at the screen, decide ONE action, perform it, repeat.

The model only ever sees screenshots and returns a single JSON action per turn
(shape enforced with codex's --output-schema); Sonitura posts the actual mouse and
keyboard events locally via Quartz. Esc aborts between steps. GLANCE_DRY_RUN=1
prints actions instead of performing them.
"""
import json
import os
import time

import config
import keys
import prompts
import screen
import typist

ACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {
            "type": "string",
            "enum": ["click", "double_click", "right_click", "move", "type",
                     "key", "scroll", "wait", "done", "fail"],
        },
        "x": {"type": "integer", "description": "pixel x for mouse actions, else 0"},
        "y": {"type": "integer", "description": "pixel y for mouse actions, else 0"},
        "text": {"type": "string", "description": "text to insert for 'type', else empty"},
        "keys": {"type": "string",
                 "description": "for 'key': combo like 'enter', 'tab', 'cmd+a', else empty"},
        "amount": {"type": "integer",
                   "description": "for 'scroll': lines, positive=up negative=down, else 0"},
        "say": {"type": "string",
                "description": "short present-tense narration, or the final summary for done/fail"},
    },
    "required": ["action", "x", "y", "text", "keys", "amount", "say"],
    "additionalProperties": False,
}

def _quartz():
    import Quartz
    return Quartz


def _post_click(x, y, button="left", clicks=1):
    q = _quartz()
    pt = (x, y)
    if button == "right":
        down, up, btn = (q.kCGEventRightMouseDown, q.kCGEventRightMouseUp,
                         q.kCGMouseButtonRight)
    else:
        down, up, btn = (q.kCGEventLeftMouseDown, q.kCGEventLeftMouseUp,
                         q.kCGMouseButtonLeft)
    move = q.CGEventCreateMouseEvent(None, q.kCGEventMouseMoved, pt, btn)
    q.CGEventPost(q.kCGHIDEventTap, move)
    time.sleep(0.08)
    for i in range(1, clicks + 1):
        for kind in (down, up):
            ev = q.CGEventCreateMouseEvent(None, kind, pt, btn)
            q.CGEventSetIntegerValueField(ev, q.kCGMouseEventClickState, i)
            q.CGEventPost(q.kCGHIDEventTap, ev)
            time.sleep(0.03)


def click(x, y):
    """Public single left-click at screen coordinates (used for field targeting)."""
    _post_click(x, y)


def _post_move(x, y):
    q = _quartz()
    ev = q.CGEventCreateMouseEvent(None, q.kCGEventMouseMoved, (x, y),
                                   q.kCGMouseButtonLeft)
    q.CGEventPost(q.kCGHIDEventTap, ev)


def _post_scroll(amount):
    q = _quartz()
    ev = q.CGEventCreateScrollWheelEvent(None, q.kCGScrollEventUnitLine, 1,
                                         int(amount))
    q.CGEventPost(q.kCGHIDEventTap, ev)


def _execute(act):
    a = act["action"]
    if config.DRY_RUN:
        return
    if a in ("click", "double_click", "right_click"):
        _post_click(act["x"], act["y"],
                    button="right" if a == "right_click" else "left",
                    clicks=2 if a == "double_click" else 1)
    elif a == "move":
        _post_move(act["x"], act["y"])
    elif a == "type":
        typist.insert_text(act["text"])
    elif a == "key":
        keys.post_combo(act["keys"])
    elif a == "scroll":
        _post_scroll(act["amount"])
    elif a == "wait":
        time.sleep(1.5)


def _parse_action(raw):
    """Parse the model reply; tolerate fenced/prefixed JSON from non-schema backends."""
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        start, end = raw.find("{"), raw.rfind("}")
        if start >= 0 and end > start:
            return json.loads(raw[start:end + 1])
        raise


def schema_file():
    os.makedirs(config.STATE_DIR, exist_ok=True)
    path = os.path.join(config.STATE_DIR, "action-schema.json")
    if not os.path.exists(path):
        with open(path, "w") as f:
            json.dump(ACTION_SCHEMA, f)
    return path


def _same(a, b):
    return (a is not None and b is not None and
            all(a.get(k) == b.get(k)
                for k in ("action", "x", "y", "text", "keys", "amount")))


def run_task(task, backend, is_cancelled, on_step):
    """Drive the screen until the task is done. Returns a spoken-style summary."""
    history = []
    last_act = None
    repeats = 0
    for step in range(1, config.AGENT_MAX_STEPS + 1):
        if is_cancelled():
            return "Stopped."
        shot = screen.capture()
        if shot is None:
            return ("I can't see the screen — grant Screen Recording to the "
                    "terminal and restart it.")
        path, (w, h) = shot
        lines = "\n".join(history[-8:]) or "(none yet)"
        prompt = prompts.COMPUTER.format(task=task, w=w, h=h, history=lines,
                                         step=step, max=config.AGENT_MAX_STEPS)
        raw = backend.ask(prompt, image=path, schema_file=schema_file())
        try:
            act = _parse_action(raw)
        except Exception:
            return f"I got a malformed action from the model and stopped: {raw[:120]}"
        on_step(step, act, (w, h))
        if act["action"] == "done":
            return act["say"] or "Done."
        if act["action"] == "fail":
            return act["say"] or "I couldn't do that."
        if _same(act, last_act):
            repeats += 1
            if repeats >= 2:
                return ("I kept repeating the same action without progress, "
                        "so I stopped. The screen is left as-is.")
        else:
            repeats = 0
        last_act = act
        if is_cancelled():
            return "Stopped."
        try:
            _execute(act)
        except Exception as e:
            history.append(f"{step}. {act['action']} FAILED locally: {e!r}")
            continue
        detail = ""
        if act["action"] in ("click", "double_click", "right_click", "move"):
            detail = f"({act['x']},{act['y']})"
        elif act["action"] == "type":
            detail = f"({act['text'][:60]!r})"
        elif act["action"] == "key":
            detail = f"({act['keys']})"
        elif act["action"] == "scroll":
            detail = f"({act['amount']})"
        history.append(f"{step}. {act['action']}{detail} — {act['say']}")
        if repeats == 1:
            history.append("note: you already performed that exact action — do not "
                           "repeat it; if the task is complete, reply with done.")
        time.sleep(0.7)
    return "I hit the step limit before finishing — the screen is left as-is."
