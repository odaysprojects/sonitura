# Glance

An open-source, screen-aware voice assistant for macOS — hold a hotkey, talk to your
screen, get a spoken answer (with an on-screen pointer when it helps), dictate into
any app, or tell it to **click and type on your screen for you**. The intelligence
layer is **the subscription you already pay for**: your ChatGPT plan's Codex quota
via the official `codex` CLI (or, experimentally, a Claude subscription via the
Claude Code CLI).

All original code. Every layer that commercial screen-assistants buy from paid
third-party services is replaced with a local, free, or subscription-covered
alternative:

| Layer | Typical paid assistant stack | Glance |
|---|---|---|
| Speech-to-text | cloud STT service (metered) | faster-whisper, 100% local (~0.6s, `tiny.en` is faster) |
| Intelligence | metered LLM API behind a proxy | your ChatGPT plan's Codex quota, via the official `codex` CLI |
| Text-to-speech | cloud voice service (metered) | built-in macOS `say` |
| Computer use (clicks & types for you) | usually a paid add-on | built in: `"agent, …"` |
| Platform | closed-source app | open Python you can read and hack |

## Is using the subscription this way allowed?

Yes — **as long as everything goes through the official CLI**, which is exactly what
Glance does. The lines, as of July 2026:

- ✅ Codex is [included with ChatGPT plans](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan)
  (Free, Go, Plus, Pro, Business, Edu, Enterprise), authenticated with `codex login`.
- ✅ Non-interactive/programmatic use via [`codex exec`](https://developers.openai.com/codex/cli)
  is an officially documented workflow, and usage draws from your plan's agentic
  usage pool ([pricing & limits](https://developers.openai.com/codex/pricing)).
  Glance only ever shells out to the unmodified `codex` binary.
- ❌ What is **not** allowed ([OpenAI Terms of Use](https://openai.com/policies/)):
  extracting the OAuth token from `~/.codex/auth.json` and calling backend endpoints
  from your own code, sharing account credentials, or using your account to power a
  service for other people (reselling access). Glance never reads that file.
- 🔁 If you share or publish this app, every user signs in with **their own** account
  (`codex login`) — bring-your-own-subscription, the same model the Codex CLI
  ecosystem uses.

## How it works

```
hold fn+⌃ (+⌘ = smart dictation) · ⌃⌥ also works · hold right-⌘ = fast dictation
        │
        ├── screencapture …                   screenshot at logical resolution
        └── mic recording (sounddevice)       until you release the keys
                    │
        faster-whisper (local, private)       speech → text  (~0.6s)
                    │
   fast dictation? ─┴── type it, done (no LLM, no screenshot)
                    │
        codex exec --ephemeral --ignore-user-config -s read-only \
          -i screen.png -c model_reasoning_effort=low -- "<prompt>"
                    │                         your ChatGPT-plan quota, official CLI
    ┌───────────────┼────────────────┬─────────────────┐
 assistant       dictation        "agent, …"        "code, …"
 say(1) +        rewritten for    look→act loop:    codex exec
 [POINT:x,y]     the app you're   JSON action per   -s workspace-write
 overlay         in, Cmd+V'd      turn (--output-   sandboxed to
                                  schema), Quartz   ~/GlanceWorkspace
                                  clicks & types
```

The screen agent ("agent, reply to this tweet") loops: screenshot → the model returns
ONE structured action (`click/double_click/right_click/type/key/scroll/wait/done/fail`,
schema-enforced) → Glance posts the real mouse/keyboard event → screenshot again.
Guardrails: it is instructed to **never press send/post/submit/delete unless you
explicitly asked**, a step cap (default 8), an anti-repeat stop, **Esc aborts**, and
`GLANCE_DRY_RUN=1` prints actions instead of performing them so you can watch what it
*would* do.

Everything except the model call is local. Screenshots go to OpenAI (that is the point
of a screen-aware assistant) — be conscious of what's on screen when you trigger it.

## Install

**One command (terminal edition):**

```bash
curl -fsSL https://raw.githubusercontent.com/burnban/glance/main/install.sh | bash
glance setup   # guided: rescue your AI history, pick an engine, build memory
glance
```

**Menu-bar app:** download `Glance.app` from the
[latest release](https://github.com/burnban/glance/releases/latest)
(macOS 13+, Apple Silicon), drag to Applications. Landing page: `site/index.html`.
Building/signing your own DMG: [RELEASING.md](RELEASING.md).

## Quick start (from a checkout)

```bash
# 1. the brain: official Codex CLI, signed in with your ChatGPT account
brew install codex        # or: npm i -g @openai/codex
codex login

# 2. this app (Python 3.11–3.12 recommended; needs tkinter for the pointer)
cd glance
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 3. verify, then run
.venv/bin/python main.py --selftest
.venv/bin/python main.py
```

First run: macOS will prompt to grant your terminal app **Microphone**,
**Screen Recording**, **Accessibility**, and **Input Monitoring** (System Settings →
Privacy & Security). Restart the terminal app after granting Screen Recording.
The first transcription also downloads the whisper model (~75 MB for `base.en`).

## Using it

| Action | What happens |
|---|---|
| hold **fn + ⌃ Control** (or ⌃+⌥), talk, release | screenshot + your words → spoken answer; a pulsing blue dot points at the spot on screen when the model includes `[POINT:x,y]` |
| hold **fn + ⌃ + ⌘ Cmd** (or ⌃⌥⌘), talk, release | screen-aware dictation: your rambling is rewritten for the app you're in (Gmail → a reply in your voice, Claude Code → a proper prompt, terminal → a command) and typed into it |
| hold **right-⌘** alone, talk, release | fast raw dictation: exactly what you said, typed in ~0.4s, no AI rewrite, no screenshot. If you press another key while holding it, it's treated as a normal shortcut |
| say **"type ‹…›"** or **"write ‹…›"** (talk hotkey) | typed into the frontmost app instead of spoken back — "type an apology for the delay" composes it and inserts it |
| say **"agent, ‹task›"** (normal hotkey) | the model operates your screen — clicks the reply box, types the reply — one verified action at a time; it stops *before* pressing Send unless you told it to send. **Esc aborts** |
| say **"code, ‹task›"** (normal hotkey) | an autonomous Codex coding agent works with write access *only* inside `~/GlanceWorkspace`; the result is read aloud |
| **Esc** | stop the voice / cancel the recording / abort the screen agent |

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `GLANCE_BACKEND` | `codex` | `codex` or `claude` (experimental: rides a Claude subscription via `claude -p`) |
| `GLANCE_MODEL` | account default | model override passed to the CLI (`-m` / `--model`) |
| `GLANCE_REASONING` | `low` | codex reasoning effort; `low` keeps voice answers snappy |
| `GLANCE_WHISPER_MODEL` | `base.en` | STT for the screen-aware modes; `small`/`large-v3-turbo` = more accurate/multilingual |
| `GLANCE_FAST_WHISPER_MODEL` | `tiny.en` | STT for fast raw dictation (~390ms); set to `base.en` if you see typos |
| `GLANCE_VOICE` | system voice | any `say -v ?` voice, e.g. `Samantha` |
| `GLANCE_SPEECH_RATE` | system rate | words per minute, e.g. `200` |
| `GLANCE_POINTER` | `1` | set `0` to disable the overlay |
| `GLANCE_AGENT_MAX_STEPS` | `8` | step cap for the screen-control agent |
| `GLANCE_DRY_RUN` | `0` | `1` = screen agent prints actions instead of performing them |
| `GLANCE_AGENT_WORKSPACE` | `~/GlanceWorkspace` | the only directory the coding agent may write to |
| `GLANCE_CODEX_USER_CONFIG` | `0` | `1` = load your `~/.codex/config.toml` (MCP servers etc.) into every query — slower |
| `GLANCE_TIMEOUT` | `240` | seconds before a model call is abandoned |

## What it costs & measured speed

Nothing beyond what you already pay: every query draws from your ChatGPT plan's
Codex/agentic usage allowance. STT and TTS are local and free. Measured on an Apple
Silicon Mac: **~0.4s** fast dictation (`tiny.en`, warmed at startup), **~0.7s**
transcription in the smart modes (`base.en`), **~6s** for a spoken screen answer,
**~5s per step** for the screen agent (a click-and-done task ran in 9s).

## Notes & limits

- Your codex CLI may ship native `computer_use` / `browser_use` features — they only
  engage in interactive sessions today, not `codex exec`, which is why Glance drives
  the loop itself. For heavy browser automation, interactive `codex` is a good companion.
- Screen-agent accuracy depends on the model's visual grounding; in testing it clicked
  a described target dead-center, but start with `GLANCE_DRY_RUN=1` to build trust.
- Main display only for now; the overlay may not float above full-screen apps.

## Memory (preview)

Glance is growing a local, persistent memory of you, distilled from your existing AI
conversation history (`~/.claude/projects`, `~/.codex/sessions`). Product vision:
[BLUEPRINT.md](BLUEPRINT.md) · evidence behind the design: [RESEARCH.md](RESEARCH.md).

```bash
python -m memory setup             # guided setup: scan → protect → pick engine → import → auto-refresh
python -m memory search "query"    # full-text search over what it learned
python -m memory status            # pipeline counts
# power users / scripting:
python -m memory archive           # rescue transcripts (Claude Code deletes them after 30 days!)
python -m memory ingest --dry-run  # pending sessions + cost estimate, no LLM calls
python -m memory ingest            # distill sessions into ~/.glance/memory.sqlite
```

After setup, the main app keeps memory fresh on its own: `main.py` runs an hourly
idle-time pass (archive + a capped distillation batch) and shows a `🧠 memory:` status
line at startup. Choices persist in `~/.glance/memory.json`.

Distillation engine: `GLANCE_MEMORY_ENGINE` = `auto` (default) · `api` · `codex` · `claude`.
`api` talks to any OpenAI-compatible endpoint (`GLANCE_MEMORY_API_KEY` /
`GLANCE_MEMORY_API_BASE` / `GLANCE_MEMORY_MODEL`, default `gpt-5-nano` — a year's backlog
costs well under $1; point the base at Ollama or LM Studio for a fully local path).
Subscription engines are capped per run (`GLANCE_MEMORY_SUBSCRIPTION_LIMIT`, default 25)
so background distillation never eats the plan limits you need for real work. Transcripts,
archive, and memory never leave your machine.

## Roadmap / ideas

- menu-bar app (rumps) instead of a terminal process
- persistent `codex app-server` session for multi-turn memory and lower latency
- nicer voices via Piper/Kokoro TTS, active-window-only capture, multi-monitor
- delegate browser tasks to codex's native browser_use once it works headless

## License

MIT — see [LICENSE](LICENSE). Not affiliated with OpenAI or Anthropic.
