#!/usr/bin/env python3
"""Sonitura — an open-source, screen-aware voice assistant for macOS.

Hold Ctrl+Option and talk: Sonitura screenshots your screen, transcribes your
speech locally, asks your existing Codex (ChatGPT-plan) or Claude subscription
through the official CLI, and speaks the answer — optionally pointing at the spot.

Hold Ctrl+Option+Cmd: screen-aware dictation, rewritten for the frontmost app.
Hold right-Cmd alone: fast raw dictation — local transcription typed instantly.
Say "agent, <task>": the model clicks and types on your screen to do it.
Say "code, <task>": a coding agent works inside its own workspace folder.
"""
import argparse
import os
import shutil
import subprocess
import sys
import threading
import time

import computer
import config
import prompts
import screen
import tts
import typist
from codex_client import BackendError, get_backend

BANNER = rf"""
  ─────────────────────────────────────────────────────────────
   S O N I T U R A · a voice assistant that sees your screen
   runs on the subscription you already pay for
  ─────────────────────────────────────────────────────────────

  hold fn+⌃ (or ⌃+⌥)     talk to your screen (spoken answer)
  hold fn+⌃+⌘ (or ⌃⌥⌘)   screen-aware dictation into the frontmost app
  hold right-⌘            fast raw dictation (no AI rewrite, sub-second)
  say "type …"/"write …"   it types into the app instead of talking back
  say "agent, …"           it clicks and types on your screen for you
  say "code, …"            coding agent sandboxed to {config.AGENT_WORKSPACE}
  Esc                      stop voice / cancel recording / abort the agent
"""


def chime(name):
    subprocess.Popen(["afplay", f"/System/Library/Sounds/{name}.aiff"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class App:
    def __init__(self):
        from audio import Recorder, Transcriber
        from ui import UI
        self.ui = UI()
        self.recorder = Recorder()
        self.transcriber = Transcriber()
        self.fast_transcriber = (
            self.transcriber
            if config.FAST_WHISPER_MODEL == config.WHISPER_MODEL
            else Transcriber(config.FAST_WHISPER_MODEL))
        self.speaker = tts.Speaker()
        self.backend = get_backend()
        self.busy = False
        self.recording = False
        self.followup = False
        self.cancelled = False
        self.agent_cancel = False
        self.shot = None  # (path, (w, h)) grabbed the moment the hotkey goes down
        self.convo = []   # (timestamp, "User"/"You", text) — short-term memory

    # --- hotkey callbacks (listener thread) ---

    def on_start(self, mode):
        if self.busy:
            chime("Basso")
            return
        self.speaker.stop()
        self.recording = True
        self.cancelled = False
        self.shot = None
        chime("Tink")
        if mode == "fast":
            print("\n🎤  dictating… (release right-⌘ to type it)")
        else:
            print("\n🎤  listening… (release the keys to send, Esc to cancel)")
            threading.Thread(target=self._snap, daemon=True).start()
        try:
            self.recorder.start()
            self.ui.status("listening", level=lambda: self.recorder.level,
                           alive=lambda: self.recording)
        except Exception as e:
            self.recording = False
            self.ui.status(None)
            print(f"   ❌ microphone failed: {e!r} (grant Microphone permission?)")

    def _snap(self):
        self.shot = screen.capture()

    def on_stop(self, mode):
        if not self.recording:
            return
        self.recording = False
        audio = self.recorder.stop()
        if self.cancelled:
            self.ui.status(None)
            print("   cancelled.")
            return
        if audio is None:
            self.ui.status(None)
            print("   (too short — ignored)")
            return
        chime("Pop")
        self.busy = True
        self.ui.status("thinking", alive=lambda: self.busy)
        threading.Thread(target=self._process, args=(audio, mode),
                         daemon=True).start()

    def on_cancel(self):
        """A fast-dictation hold turned out to be a keyboard shortcut — discard."""
        if self.recording:
            self.recording = False
            self.cancelled = True
            self.recorder.stop()
            self.ui.status(None)

    def on_escape(self):
        self.cancelled = True
        self.agent_cancel = True
        self.speaker.stop()
        self.ui.status(None)

    # --- pipeline (worker thread) ---

    def _process(self, audio, mode):
        try:
            t0 = time.time()
            tr = self.fast_transcriber if mode == "fast" else self.transcriber
            text = tr.transcribe(audio)
            stt_ms = (time.time() - t0) * 1000
            if not text:
                self.ui.status(None)
                print("   (heard nothing)")
                return
            print(f"🗣️   you ({stt_ms:.0f}ms stt): {text}")

            if mode == "fast":
                if typist.insert_text(text):
                    print(f"⌨️   typed in {(time.time() - t0) * 1000:.0f}ms total")
                else:
                    print("📋  couldn't synthesize Cmd+V (grant Accessibility) — "
                          "it's on your clipboard")
                self.ui.status(None)
                return

            image, size = self.shot if self.shot else (None, None)
            if image is None:
                print("   ⚠️  no screenshot — grant Screen Recording to your "
                      "terminal; answering without screen context")

            if mode == "dictation":
                reply = self.backend.ask(
                    prompts.DICTATION.format(text=text), image=image)
                final = self._insert(reply, size)
                self._remember(text, f"[typed into the app] {final[:150]}")
                self.ui.status(None)
                return

            agent_task = self._match(text, config.AGENT_TRIGGERS)
            code_task = self._match(text, config.CODE_TRIGGERS)
            if agent_task:
                self._run_computer(agent_task)
            elif code_task:
                self._run_coder(code_task, image)
            elif self._match(text, config.TYPE_TRIGGERS):
                # spoken "type …"/"write …" means: put words in the app, don't talk.
                # The full transcript goes through so the dictation engine can treat
                # it as a compose instruction.
                reply = self.backend.ask(
                    prompts.DICTATION.format(text=text), image=image)
                final = self._insert(reply, size)
                self._remember(text, f"[typed into the app] {final[:150]}")
                self.ui.status(None)
            else:
                self._converse(text, image, size)
        except BackendError as e:
            self.ui.status(None)
            print(f"   ❌ {e}")
            chime("Basso")
        except Exception as e:
            self.ui.status(None)
            print(f"   ❌ unexpected error: {e!r}")
        finally:
            self.busy = False

    def _insert(self, raw, size):
        """Click the model-chosen text field (if tagged), then paste the text."""
        text, field = tts.extract_field(raw)
        if field and size:
            sx, sy = screen.to_screen(field[0], field[1], size)
            self.ui.point(field[0], field[1], size)
            print(f"   (clicking the target field at {sx},{sy})")
            try:
                computer.click(sx, sy)
                time.sleep(0.35)
            except Exception as e:
                print(f"   ⚠️  field click failed: {e!r}")
        if typist.insert_text(text):
            shown = text if len(text) <= 200 else text[:200] + "…"
            print(f"⌨️   typed: {shown}")
        else:
            print("📋  couldn't synthesize Cmd+V (grant Accessibility) — "
                  "the text is on your clipboard, paste it yourself")
        return text

    # --- conversation ---

    def _converse(self, text, image, size):
        """Assistant exchange; when the reply ends in a question, listen hands-free."""
        for _turn in range(3):
            reply = self._assistant_turn(text, image, size)
            if not reply or not reply.rstrip().endswith("?"):
                return
            answer = self._await_followup()
            if not answer:
                return
            print(f"🗣️   you: {answer}")
            fresh = screen.capture()
            if fresh:
                image, size = fresh
            text = answer

    def _assistant_turn(self, text, image, size):
        """One exchange. Returns the spoken reply, or None when it typed instead."""
        self.ui.status("thinking", alive=lambda: self.busy)
        reply = self.backend.ask(
            prompts.ASSISTANT.format(app=config.APP_NAME, text=text,
                                     history=self._history_block()),
            image=image)
        typed = tts.extract_type_block(reply)
        if typed is not None:
            final = self._insert(typed, size)
            chime("Pop")
            self._remember(text, f"[typed into the app] {final[:150]}")
            self.ui.status(None)
            return None
        clean, point = tts.extract_point(reply)
        print(f"💬  {clean}")
        if point and size:
            self.ui.point(point[0], point[1], size)
        self.speaker.speak(clean)
        self.ui.status("speaking", alive=self.speaker.is_talking)
        self._remember(text, clean)
        return clean

    def _await_followup(self):
        """It asked a question — keep the mic open for the answer, no hotkey needed."""
        self.speaker.wait()
        if self.cancelled:
            return None
        chime("Tink")
        print("🎤  listening for your answer… (just talk — silence or Esc skips)")
        self.followup = True
        self.ui.status("listening", level=lambda: self.recorder.level,
                       alive=lambda: self.followup)
        try:
            audio = self.recorder.listen_until_silence(
                cancelled=lambda: self.cancelled)
        except Exception as e:
            print(f"   ❌ follow-up mic failed: {e!r}")
            return None
        finally:
            self.followup = False
        if audio is None:
            self.ui.status(None)
            print("   (no answer heard)")
            return None
        return self.transcriber.transcribe(audio)

    def _remember(self, user_text, reply_text):
        now = time.time()
        self.convo.append((now, "User", user_text))
        self.convo.append((now, "You", reply_text))
        self.convo = self.convo[-12:]

    def _history_block(self):
        cutoff = time.time() - 300
        lines = [f"{who}: {what}" for t, who, what in self.convo if t >= cutoff]
        return "\n".join(lines) if lines else "(none)"

    def _run_computer(self, task):
        self.agent_cancel = False
        dry = " (DRY RUN)" if config.DRY_RUN else ""
        print(f"🖱️   screen agent{dry}: {task}   — press Esc to abort")
        chime("Submarine")
        self.ui.status("agent",
                       alive=lambda: self.busy and not self.agent_cancel)

        def on_step(step, act, size):
            print(f"    {step}. {act['action']:<12} {act['say']}")
            if act["action"] in ("click", "double_click", "right_click", "move") and size:
                self.ui.point(act["x"], act["y"], size)

        summary = computer.run_task(task, self.backend,
                                    is_cancelled=lambda: self.agent_cancel,
                                    on_step=on_step)
        print(f"🖱️   {summary}")
        self.speaker.speak(summary)
        self.ui.status("speaking", alive=self.speaker.is_talking)
        self._remember(f"agent, {task}", f"[screen agent] {summary}")

    def _run_coder(self, task, image):
        print(f"🧑‍💻  coding agent in {config.AGENT_WORKSPACE}: {task}")
        chime("Submarine")
        os.makedirs(config.AGENT_WORKSPACE, exist_ok=True)
        reply = self.backend.ask(prompts.AGENT.format(text=task), image=image,
                                 agent_dir=config.AGENT_WORKSPACE)
        clean, _ = tts.extract_point(reply)
        print(f"🧑‍💻  {clean}")
        self.speaker.speak(clean)
        self.ui.status("speaking", alive=self.speaker.is_talking)
        self._remember(f"code, {task}", f"[coding agent] {clean}")

    @staticmethod
    def _match(text, triggers):
        lowered = text.lower().lstrip()
        for trigger in triggers:
            if lowered.startswith(trigger):
                task = text.lstrip()[len(trigger):].lstrip(" ,.:;—-")
                return task or None
        return None

    # --- startup ---

    def start(self):
        """Bring every subsystem up without blocking — shared by terminal mode
        (run) and the menu-bar .app (menubar.py), which owns its own event loop."""
        from hotkeys import HoldToTalk
        self._preflight()
        threading.Thread(target=self._warm_whisper, daemon=True).start()
        threading.Thread(target=self._memory_loop, daemon=True).start()
        HoldToTalk(self.on_start, self.on_stop, self.on_cancel, self.on_escape,
                   fast_min_hold=config.FAST_MIN_HOLD_SECONDS).start()

    def run(self):
        print(BANNER)
        self.start()
        print("\nready — hold ⌃ Control + ⌥ Option and talk. Ctrl+C here to quit.")
        self.ui.run()

    def _memory_loop(self):
        """Keeps long-term memory fresh while the app runs: archives new transcripts
        and distills a capped batch, only when the app is idle. Enabled by
        `python -m memory setup`; sessions still being written are skipped there."""
        try:
            from memory import extract as mem_extract, settings as mem_settings
        except ImportError:
            return
        prefs = mem_settings.load()
        if not (prefs["enabled"] and prefs["auto_ingest"]):
            return
        interval = max(15, int(prefs.get("auto_interval_min") or 60)) * 60
        last = time.time() - interval + 120  # first pass ~2 min after launch
        while True:
            time.sleep(60)
            if time.time() - last < interval or self.busy or self.recording:
                continue
            last = time.time()
            try:
                _code, st = mem_extract.ingest(verbose=False, workers=2)
                if st["done"]:
                    print(f"\n🧠  memory: learned from {st['done']} new "
                          f"session(s) in the background")
            except Exception as e:
                print(f"\n   ⚠️  memory refresh failed: {e!r}")

    def _warm_whisper(self):
        print(f"   loading whisper model '{config.WHISPER_MODEL}' "
              "(downloads on first run)…")
        try:
            self.transcriber.load()
            self.transcriber.warm()
            if self.fast_transcriber is not self.transcriber:
                self.fast_transcriber.load()
                self.fast_transcriber.warm()
            print("   ✅ speech-to-text ready and warmed up")
        except Exception as e:
            print(f"   ❌ whisper failed to load: {e!r}")

    def _preflight(self):
        b = self.backend
        if not b.available():
            print(f"   ❌ '{b.binary}' not found — install the {b.name} CLI first")
        elif not b.logged_in():
            print("   ❌ codex is not logged in — run: codex login "
                  "(sign in with your ChatGPT account)")
        else:
            print(f"   ✅ backend: {b.name} ({shutil.which(b.binary)})")
        overlay_bits = []
        if self.ui.indicator_enabled:
            overlay_bits.append(f"status card ({config.INDICATOR_POS})")
        if self.ui.pointer_enabled:
            overlay_bits.append("focus pointer")
        if overlay_bits:
            print("   ✅ overlay: " + " · ".join(overlay_bits))
        else:
            print("   ➖ overlay disabled (GLANCE_INDICATOR=0, GLANCE_POINTER=0)")
        try:
            from ApplicationServices import (AXIsProcessTrustedWithOptions,
                                             kAXTrustedCheckOptionPrompt)
            if AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True}):
                print("   ✅ accessibility trusted — clicking & typing enabled")
            else:
                print("   ❗ macOS is showing the Accessibility request now (or it was "
                      "denied earlier).\n     Enable your terminal in System Settings → "
                      "Privacy & Security → Accessibility,\n     then restart Sonitura — "
                      "clicks and typing are silently ignored until then.")
        except Exception:
            pass
        if config.DRY_RUN:
            print("   🧪 GLANCE_DRY_RUN=1 — screen-agent actions are printed, not performed")
        try:
            from memory import settings as mem_settings, store as mem_store
            prefs = mem_settings.load()
            if prefs["setup_done"] and prefs["enabled"]:
                st = mem_store.status(mem_store.connect())
                learned = sum(n for (_s, stat), n in st["stage1"].items()
                              if stat == "ok")
                print("   🧠 memory: %d sessions distilled · auto-refresh %s" %
                      (learned, "on" if prefs["auto_ingest"] else "off"))
            else:
                print("   🧠 memory: not set up — run `python -m memory setup` "
                      "to give Sonitura long-term memory")
        except Exception:
            pass


def selftest():
    results = []

    def check(label, fn):
        try:
            ok, note = fn()
        except Exception as e:
            ok, note = False, repr(e)
        results.append((ok, label, note))

    def which(binary):
        p = shutil.which(binary)
        return p is not None, p or "not on PATH"

    check("codex CLI", lambda: which(config.CODEX_BIN))
    check("codex login", lambda: (
        os.path.exists(os.path.expanduser("~/.codex/auth.json")),
        "~/.codex/auth.json"))
    check("claude CLI (optional backend)", lambda: which(config.CLAUDE_BIN))
    for tool in ("screencapture", "sips", "say", "afplay", "osascript", "pbcopy"):
        check(f"macOS tool: {tool}", lambda t=tool: which(t))

    def mic():
        import sounddevice as sd
        inputs = [d for d in sd.query_devices()
                  if d.get("max_input_channels", 0) > 0]
        return len(inputs) > 0, f"{len(inputs)} input device(s)"
    check("sounddevice / microphone list", mic)

    def whisper():
        import faster_whisper
        return True, f"faster-whisper {faster_whisper.__version__}"
    check("faster-whisper import", whisper)

    def keys():
        import pynput
        return True, f"pynput {getattr(pynput, '__version__', '?')}"
    check("pynput import", keys)

    def quartz():
        size = screen.logical_size()
        return size is not None, f"main display {size[0]}x{size[1]} pt" if size else "unavailable"
    check("Quartz screen size", quartz)

    def quartz_events():
        import Quartz
        ev = Quartz.CGEventCreateMouseEvent(
            None, Quartz.kCGEventMouseMoved, (10, 10), Quartz.kCGMouseButtonLeft)
        return ev is not None, "mouse/keyboard event synthesis available"
    check("Quartz event synthesis", quartz_events)

    def appkit():
        from AppKit import NSScreen
        f = NSScreen.mainScreen().frame()
        return True, "main display %dx%d pt" % (f.size.width, f.size.height)
    check("AppKit (overlay & status card)", appkit)

    print(f"\n{config.APP_NAME} selftest\n" + "-" * 46)
    for ok, label, note in results:
        print(f" {'✅' if ok else '❌'}  {label:<34} {note}")
    print("-" * 46)
    print(" Interactive permissions (macOS asks on first real use):\n"
          "   Screen Recording, Microphone, Accessibility, Input Monitoring\n"
          "   → System Settings → Privacy & Security → grant to your terminal app")
    optional = ("claude CLI (optional backend)",)
    failures = [label for ok, label, _note in results
                if not ok and label not in optional]
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true",
                        help="check dependencies and exit")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    import log
    path = log.setup()
    print(f"   session log: {path}")
    App().run()


if __name__ == "__main__":
    main()
