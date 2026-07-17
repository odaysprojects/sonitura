"""Mirror all console output to STATE_DIR/glance.log with timestamps.

The app narrates everything it does via print(); tee-ing stdout/stderr gives a
reviewable session log (including tracebacks) without touching call sites.
"""
import faulthandler
import os
import sys
import time

import config

MAX_BYTES = 2_000_000


class _Tee:
    def __init__(self, stream, logfile):
        # windowed (.app) builds can have no real stdout/stderr at all
        self._stream = stream if stream is not None else open(os.devnull, "w")
        self._log = logfile

    def write(self, data):
        self._stream.write(data)
        try:
            for line in data.splitlines(True):
                if line.strip():
                    self._log.write(time.strftime("%H:%M:%S ") + line
                                    if line.endswith("\n")
                                    else time.strftime("%H:%M:%S ") + line + "\n")
            self._log.flush()
        except Exception:
            pass

    def flush(self):
        self._stream.flush()

    def isatty(self):
        return self._stream.isatty()

    def fileno(self):
        return self._stream.fileno()


def setup():
    """Start tee-ing stdout/stderr. Returns the log file path."""
    os.makedirs(config.STATE_DIR, exist_ok=True)
    path = os.path.join(config.STATE_DIR, "glance.log")
    mode = "a"
    if os.path.exists(path) and os.path.getsize(path) > MAX_BYTES:
        mode = "w"
    logfile = open(path, mode, encoding="utf-8", errors="replace")
    logfile.write(f"\n===== session start {time.strftime('%Y-%m-%d %H:%M:%S')} "
                  f"pid={os.getpid()} =====\n")
    logfile.flush()
    faulthandler.enable(file=logfile)
    sys.stdout = _Tee(sys.stdout, logfile)
    sys.stderr = _Tee(sys.stderr, logfile)
    return path
