#!/usr/bin/env python3
"""Sonitura — Console: a desktop window in the house manner.

A pywebview (WKWebView) shell around site/console.html. It does not replace
the assistant; it attends to it: shows whether Sonitura is running, keeps a
readable log of what was heard / spoken / typed (parsed from the state dir's
glance.log), and offers the small courtesies — start it, open the log,
memory status, quit.

Run:  .venv/bin/python desktop.py
"""
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import config  # noqa: E402  (reads env only)

LOG_PATH = os.path.join(config.STATE_DIR, "glance.log")

# lines the app narrates, mapped to ledger entries
_PATTERNS = [
    (re.compile(r"^(\d\d:\d\d:\d\d) =+ session start (\d{4}-\d\d-\d\d \d\d:\d\d):\d\d"),
     "session", 2),
    (re.compile(r"^(\d\d:\d\d:\d\d) 🗣️?\s+you(?: \(\d+ms stt\))?: (.+)"), "heard", 2),
    (re.compile(r"^(\d\d:\d\d:\d\d) 💬\s+(.+)"), "spoken", 2),
    (re.compile(r"^(\d\d:\d\d:\d\d) ⌨️?\s+typed: (.+)"), "typed", 2),
    (re.compile(r"^(\d\d:\d\d:\d\d) ⌨️?\s+typed in (\d+ms) total"), "typed", 2),
    (re.compile(r"^(\d\d:\d\d:\d\d) 🖱️?\s+(.+)"), "agent", 2),
    (re.compile(r"^(\d\d:\d\d:\d\d) 🧑‍💻\s+(.+)"), "coder", 2),
    (re.compile(r"^(\d\d:\d\d:\d\d) 🧠\s+(.+)"), "noted", 2),
]
_LISTENING = re.compile(r"^(\d\d:\d\d:\d\d) 🎤")


def _memory_line():
    try:
        from memory import settings as mem_settings, store as mem_store
        prefs = mem_settings.load()
        if not prefs["setup_done"]:
            return "memory — not yet set up"
        st = mem_store.status(mem_store.connect())
        learned = sum(n for (_s, stat), n in st["stage1"].items() if stat == "ok")
        return "memory — %d sessions distilled · auto-refresh %s" % (
            learned, "on" if prefs["auto_ingest"] else "off")
    except Exception:
        return "memory — unavailable"


def _other_instance_pids():
    """Sonitura processes that are not us (terminal main.py, menubar, the .app)."""
    pids = set()
    for pattern in ("main.py", "menubar.py", "Sonitura.app/Contents/MacOS/Sonitura",
                    "Glance.app/Contents/MacOS/Glance"):
        try:
            out = subprocess.run(["pgrep", "-f", pattern], capture_output=True,
                                 text=True, timeout=3).stdout.split()
            pids.update(int(p) for p in out)
        except Exception:
            pass
    pids.discard(os.getpid())
    # pgrep -f main.py can catch unrelated tools; keep only ones mentioning glance
    confirmed = set()
    for pid in pids:
        try:
            args = subprocess.run(["ps", "-o", "command=", "-p", str(pid)],
                                  capture_output=True, text=True, timeout=3).stdout
            if "glance" in args.lower():
                confirmed.add(pid)
        except Exception:
            pass
    return confirmed


def _tail(path, max_bytes=120_000):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            return f.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []


class Api:
    def __init__(self):
        self._child = None

    # ---- state ----
    def status(self):
        running = bool(self._child and self._child.poll() is None) or bool(_other_instance_pids())
        listening = False
        lines = _tail(LOG_PATH, 4000)
        if running and lines:
            try:
                fresh = (time.time() - os.path.getmtime(LOG_PATH)) < 20
            except OSError:
                fresh = False
            if fresh:
                for line in reversed(lines[-6:]):
                    if _LISTENING.match(line):
                        listening = True
                        break
                    if any(p.match(line) for p, _k, _g in _PATTERNS):
                        break
        return {
            "running": running,
            "listening": listening,
            "version": config.APP_VERSION,
            "backend": config.BACKEND,
            "memory": _memory_line(),
        }

    def ledger(self, limit=60):
        rows, count = [], 0
        for line in _tail(LOG_PATH):
            for pat, kind, group in _PATTERNS:
                m = pat.match(line)
                if not m:
                    continue
                text = m.group(group).strip()
                if kind != "session":
                    count += 1
                rows.append({"t": m.group(1), "kind": kind, "text": text})
                break
        rows = rows[-limit:]
        rows.reverse()  # newest first
        return {"rows": rows, "count": count}

    # ---- courtesies ----
    def begin(self):
        if self._child and self._child.poll() is None:
            return True
        if _other_instance_pids():
            return True
        py = os.path.join(HERE, ".venv", "bin", "python")
        if not os.path.exists(py):
            py = sys.executable
        self._child = subprocess.Popen(
            [py, os.path.join(HERE, "main.py")], cwd=HERE,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
        return True

    def end(self):
        if self._child and self._child.poll() is None:
            self._child.terminate()
        self._child = None
        return True

    def open_log(self):
        subprocess.Popen(["open", LOG_PATH])

    def memory(self):
        script = ('tell application "Terminal" to do script '
                  '"cd %s && %s -m memory setup"' %
                  (HERE.replace('"', '\\"'),
                   os.path.join(HERE, ".venv", "bin", "python")))
        subprocess.Popen(["osascript", "-e", script])
        subprocess.Popen(["osascript", "-e", 'tell application "Terminal" to activate'])

    def open_source(self):
        subprocess.Popen(["open", "https://github.com/SYFT8/sonitura"])

    def quit(self):
        import webview
        for w in list(webview.windows):
            w.destroy()


def main():
    import webview
    api = Api()
    webview.create_window(
        "Sonitura",
        "file://" + os.path.join(HERE, "site", "console.html"),
        js_api=api,
        width=1080, height=740, min_size=(880, 620),
        background_color="#F4EFE3",
    )
    webview.start()
    # window closed: leave any attendant we started running — it serves the user,
    # not this window. (End attendance explicitly from the console to stop it.)


if __name__ == "__main__":
    main()
