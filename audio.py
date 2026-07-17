"""Microphone recording (sounddevice) and local speech-to-text (faster-whisper)."""
import threading
import time

import numpy as np
import sounddevice as sd

import config

# absolute floor for the adaptive speech threshold (quiet mics sit near this)
MIN_SPEECH_RMS = 0.004


def _fresh_stream(**kw):
    """Open + start an InputStream, resetting PortAudio once on failure.

    CoreAudio hiccups (interrupted playback, device switches, AirPods) can wedge
    PortAudio into paInternalError -9986, after which every mic open fails until
    the library is reinitialized — without this, only an app restart recovers."""
    try:
        stream = sd.InputStream(**kw)
        stream.start()
        return stream
    except Exception:
        try:
            sd._terminate()
            sd._initialize()
        except Exception:
            pass
        stream = sd.InputStream(**kw)
        stream.start()
        return stream


class Recorder:
    def __init__(self):
        self._stream = None
        self._chunks = []
        self._lock = threading.Lock()
        self.level = 0.0  # live RMS of the last chunk — drives the status card

    def start(self):
        with self._lock:
            if self._stream is not None:
                return
            self._chunks = []
            self.level = 0.0
            self._stream = _fresh_stream(
                samplerate=config.SAMPLE_RATE, channels=1, dtype="float32",
                callback=self._on_audio)

    def _on_audio(self, indata, frames, time_info, status):
        self._chunks.append(indata.copy())
        if len(indata):
            self.level = float(np.sqrt(np.mean(indata[:, 0] ** 2)))

    def stop(self):
        """Stop and return the captured audio (float32 mono @16k), or None if too short."""
        with self._lock:
            if self._stream is None:
                return None
            self._stream.stop()
            self._stream.close()
            self._stream = None
            self.level = 0.0
            chunks, self._chunks = self._chunks, []
        if not chunks:
            return None
        audio = np.concatenate(chunks)[:, 0]
        if len(audio) < config.MIN_SPEECH_SECONDS * config.SAMPLE_RATE:
            return None
        return audio

    def listen_until_silence(self, max_seconds=12.0, start_timeout=5.0,
                             trailing_silence=1.1, cancelled=None):
        """Open the mic and capture one utterance, hands-free.

        Returns the audio once the speaker goes quiet for `trailing_silence`
        seconds, or None if nothing is said within `start_timeout` / cancelled.
        Uses its own stream so a hotkey recording can still start concurrently.
        """
        sr = config.SAMPLE_RATE
        chunks = []
        stream = _fresh_stream(samplerate=sr, channels=1, dtype="float32",
                               callback=lambda d, f, t, s: chunks.append(d.copy()))
        speech = False
        quiet = 0.0
        elapsed = 0.0
        consumed = 0
        levels = []
        threshold = None  # set adaptively from the first ~0.4s of room noise
        try:
            while True:
                time.sleep(0.05)
                if cancelled and cancelled():
                    return None
                new, consumed = chunks[consumed:], len(chunks)
                for c in new:
                    dur = len(c) / sr
                    elapsed += dur
                    rms = float(np.sqrt(np.mean(c[:, 0] ** 2))) if len(c) else 0.0
                    self.level = rms
                    levels.append(rms)
                    if threshold is None:
                        if elapsed >= 0.4:
                            floor = float(np.median(levels))
                            threshold = max(MIN_SPEECH_RMS, floor * 3.0)
                        else:
                            continue
                    if rms >= threshold:
                        speech, quiet = True, 0.0
                    elif speech:
                        quiet += dur
                if speech and quiet >= trailing_silence:
                    break
                if not speech and elapsed >= start_timeout:
                    return None
                if elapsed >= max_seconds:
                    break
        finally:
            stream.stop()
            stream.close()
            self.level = 0.0
        if not speech or not chunks:
            return None
        audio = np.concatenate(chunks)[:, 0]
        if len(audio) < config.MIN_SPEECH_SECONDS * sr:
            return None
        return audio


class Transcriber:
    """Lazy-loaded faster-whisper model; the first load() downloads it (~75MB for base.en)."""

    def __init__(self, model_name=None):
        self._model = None
        self._model_name = model_name or config.WHISPER_MODEL
        self._lock = threading.Lock()

    @property
    def _language(self):
        return "en" if self._model_name.endswith(".en") else None

    def load(self):
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel
                self._model = WhisperModel(
                    self._model_name, device="cpu", compute_type="int8")
        return self

    def transcribe(self, audio):
        self.load()
        segments, _info = self._model.transcribe(
            audio, language=self._language, beam_size=1, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()

    def warm(self):
        """Run one dummy inference so the first real transcription isn't slow.

        vad_filter must be off here: on silence the VAD skips the model entirely
        and nothing would actually warm up.
        """
        self.load()
        segments, _info = self._model.transcribe(
            np.zeros(config.SAMPLE_RATE, dtype=np.float32),
            language=self._language, beam_size=1, vad_filter=False)
        list(segments)
