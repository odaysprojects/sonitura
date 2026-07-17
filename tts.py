"""Voice output via the built-in macOS `say` command."""
import re
import subprocess
import time

import config

_POINT_RE = re.compile(r"\[POINT:\s*(\d+)\s*,\s*(\d+)\s*\]")
_TYPE_RE = re.compile(r"\[TYPE\](.*?)\[/TYPE\]", re.S)
_FIELD_RE = re.compile(r"\[FIELD:\s*(\d+)\s*,\s*(\d+)\s*\]")


def extract_field(text):
    """Split an optional [FIELD:x,y] click-target tag from text to insert."""
    field = None
    m = _FIELD_RE.search(text or "")
    if m:
        field = (int(m.group(1)), int(m.group(2)))
        text = _FIELD_RE.sub("", text, count=1)
    return (text or "").strip(), field


def extract_type_block(text):
    """Return the [TYPE]…[/TYPE] payload when the reply wants text inserted, else None."""
    m = _TYPE_RE.search(text or "")
    return m.group(1).strip() if m else None


def extract_point(text):
    """Pull an optional [POINT:x,y] tag out of a reply -> (clean_text, (x, y) or None)."""
    point = None
    m = _POINT_RE.search(text)
    if m:
        point = (int(m.group(1)), int(m.group(2)))
        text = _POINT_RE.sub("", text)
    return text.strip(), point


_voice_cache = {"resolved": False, "voice": None}


def pick_voice():
    """Best installed English voice: Premium > Enhanced > Samantha > system default."""
    if config.VOICE:
        return config.VOICE
    if _voice_cache["resolved"]:
        return _voice_cache["voice"]
    voice = None
    try:
        out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True,
                             timeout=5).stdout
        lines = [l for l in out.splitlines() if " en_US" in l or " en_GB" in l]

        def name_of(line):
            return line.split("#")[0].rsplit(None, 1)[0].strip()

        for marker in ("(Premium)", "(Enhanced)"):
            for l in lines:
                if marker in l:
                    voice = name_of(l)
                    break
            if voice:
                break
        if voice is None and any(l.startswith("Samantha") for l in lines):
            voice = "Samantha"
    except Exception:
        pass
    _voice_cache["resolved"] = True
    _voice_cache["voice"] = voice
    return voice


class Speaker:
    def __init__(self):
        self._proc = None

    def speak(self, text):
        self.stop()
        text = self._speakable(text)
        if not text:
            return
        cmd = ["say"]
        voice = pick_voice()
        if voice:
            cmd += ["-v", voice]
        if config.SPEECH_RATE:
            cmd += ["-r", config.SPEECH_RATE]
        cmd.append(text)
        self._proc = subprocess.Popen(cmd)

    def stop(self):
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
        self._proc = None

    def wait(self, timeout=90):
        """Block until the current utterance finishes playing (or timeout)."""
        t0 = time.time()
        while (self._proc is not None and self._proc.poll() is None
               and time.time() - t0 < timeout):
            time.sleep(0.1)

    @staticmethod
    def _speakable(text):
        text = re.sub(r"```.*?```", " code block omitted ", text, flags=re.S)
        text = re.sub(r"[`*_#>|]", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:2000]
