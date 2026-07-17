"""Voice output. Default engine: Kokoro-82M running locally on Apple Silicon
(MLX) — near-premium quality, ~6x realtime, fully offline. Falls back to the
best installed macOS `say` voice while the model warms up or when MLX/mlx-audio
isn't available (Intel Macs, missing optional deps).

Engine selection: GLANCE_TTS = auto (default) | kokoro | say.
Kokoro voice: GLANCE_TTS_VOICE (default af_heart), speed: GLANCE_TTS_SPEED.
"""
import re
import subprocess
import threading
import time

import config

_POINT_RE = re.compile(r"\[POINT:\s*(\d+)\s*,\s*(\d+)\s*\]")
_TYPE_RE = re.compile(r"\[TYPE\](.*?)\[/TYPE\]", re.S)
_FIELD_RE = re.compile(r"\[FIELD:\s*(\d+)\s*,\s*(\d+)\s*\]")
_SENT_RE = re.compile(r"(?<=[.!?…])\s+")

KOKORO_SR = 24000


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
    """Best installed English `say` voice: Premium > Enhanced > Samantha > default."""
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


def _split_sentences(text, min_len=25):
    parts, buf = [], ""
    for s in _SENT_RE.split(text):
        buf = (buf + " " + s).strip()
        if len(buf) >= min_len:
            parts.append(buf)
            buf = ""
    if buf:
        parts.append(buf)
    return parts or [text]


class _Kokoro:
    """Lazy, thread-safe wrapper around the MLX Kokoro model."""

    def __init__(self):
        self.model = None
        self.failed = False
        self._lock = threading.Lock()

    def load(self):
        with self._lock:
            if self.model is not None or self.failed:
                return self.model is not None
            try:
                t0 = time.time()
                from mlx_audio.tts.utils import load_model
                model = load_model(config.KOKORO_MODEL)
                # first generate builds the G2P pipeline — do it now, not mid-answer
                for _ in model.generate(text="Ready.", voice=config.TTS_VOICE,
                                        lang_code="a"):
                    pass
                self.model = model
                print("   ✅ voice ready: Kokoro %s (%.1fs load, local)"
                      % (config.TTS_VOICE, time.time() - t0))
                return True
            except Exception as e:
                self.failed = True
                print("   ➖ Kokoro voice unavailable (%r) — using macOS voice"
                      % (e,))
                return False

    def synth(self, text):
        import numpy as np
        chunks = [np.array(r.audio, copy=False) for r in self.model.generate(
            text=text, voice=config.TTS_VOICE, speed=config.TTS_SPEED,
            lang_code="a")]
        return np.concatenate(chunks) if chunks else None


class Speaker:
    def __init__(self):
        self._proc = None          # say-engine process
        self._gen = 0              # interruption token
        self._busy = False
        self._kokoro = _Kokoro()
        if config.TTS_ENGINE in ("auto", "kokoro"):
            threading.Thread(target=self._kokoro.load, daemon=True).start()

    def speak(self, text):
        self.stop()
        text = self._speakable(text)
        if not text:
            return
        use_kokoro = (config.TTS_ENGINE in ("auto", "kokoro")
                      and self._kokoro.model is not None)
        if use_kokoro:
            self._gen += 1
            self._busy = True
            threading.Thread(target=self._speak_kokoro,
                             args=(text, self._gen), daemon=True).start()
        else:
            self._speak_say(text)

    def _speak_kokoro(self, text, token):
        # Playback goes through afplay in its own process ON PURPOSE: sharing
        # PortAudio between playback and the microphone lets one interrupted
        # clip wedge the library (paInternalError -9986) and kill all recording
        # until restart.
        import os
        import tempfile
        import wave

        import numpy as np

        made = []

        def to_wav(audio):
            os.makedirs(config.STATE_DIR, exist_ok=True)
            f = tempfile.NamedTemporaryFile(dir=config.STATE_DIR, prefix="tts-",
                                            suffix=".wav", delete=False)
            with wave.open(f, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(KOKORO_SR)
                w.writeframes((np.clip(audio, -1.0, 1.0) * 32767.0)
                              .astype("<i2").tobytes())
            f.close()
            made.append(f.name)
            return f.name

        try:
            sents = _split_sentences(text)
            pending = self._kokoro.synth(sents[0])
            for i in range(len(sents)):
                if token != self._gen or pending is None:
                    return
                proc = subprocess.Popen(["afplay", to_wav(pending)])
                self._proc = proc
                # overlap: synthesize the next sentence while this one plays
                pending = (self._kokoro.synth(sents[i + 1])
                           if i + 1 < len(sents) else None)
                proc.wait()
        except Exception as e:
            print("   ⚠️  kokoro playback failed (%r) — falling back to say" % (e,))
            if token == self._gen:
                self._speak_say(text)
        finally:
            if token == self._gen:
                self._busy = False
            for path in made:
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _speak_say(self, text):
        cmd = ["say"]
        voice = pick_voice()
        if voice:
            cmd += ["-v", voice]
        if config.SPEECH_RATE:
            cmd += ["-r", config.SPEECH_RATE]
        cmd.append(text)
        self._proc = subprocess.Popen(cmd)

    def stop(self):
        self._gen += 1
        self._busy = False
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
        self._proc = None

    def is_talking(self):
        """True while an utterance is being synthesized or played."""
        return self._busy or (self._proc is not None
                              and self._proc.poll() is None)

    def wait(self, timeout=90):
        """Block until the current utterance finishes playing (or timeout)."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            say_active = self._proc is not None and self._proc.poll() is None
            if not say_active and not self._busy:
                return
            time.sleep(0.1)

    @staticmethod
    def _speakable(text):
        text = re.sub(r"```.*?```", " code block omitted ", text, flags=re.S)
        text = re.sub(r"[`*_#>|]", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:2000]
