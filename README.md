<div align="center">

<img src="site/assets/og.png" alt="Sonitura — a voice assistant that sees your screen" width="860">

Hold a key and ask. It looks at your screen as you speak, answers out loud,
types where your cursor waits, and points at the spot that matters.
Open source, for macOS — and the mind is the ChatGPT plan you already pay for.

**[sonitura.com](https://sonitura.com)** &nbsp;·&nbsp; **[Install](#install)** &nbsp;·&nbsp; **[Releases](https://github.com/SYFT8/sonitura/releases/latest)** &nbsp;·&nbsp; MIT

</div>

---

## What it does

| You | It |
|---|---|
| hold **fn + ⌃** and ask about what's on screen | answers out loud in ~6 seconds, and marks the exact spot on screen when one matters |
| hold **fn + ⌃ + ⌘** and ramble | types your words back **rewritten for the app you're in** — a reply in Mail, a command in Terminal, a prompt in your editor — at your cursor |
| hold **right ⌘** and talk | types you verbatim in ~0.4s — local transcription, no AI rewrite, no round-trip |
| say **"type …"** / **"write …"** | composes it and types it into the app instead of talking back |
| say **"agent, …"** | clicks and types on your actual screen, one visible step at a time — it never presses Send, Submit, or Delete on its own, and **Esc** stops it |
| say **"code, …"** | hands the task to an autonomous coding agent confined to its own workspace folder, then reads you the result |
| press **Esc** | stops the voice, cancels the recording, aborts the agent |

It listens **only while the keys are held**. There is no wake word.
While it listens, a small card in a screen corner carries the engraving from
the landing page, turning under your voice — then *composing*, *speaking*,
*at work* — so you never wonder whether the keys registered. (`GLANCE_INDICATOR=0`
hides it; it never appears in the screenshots the assistant reads.)

## The stack

All original code. Every layer that commercial screen-assistants rent from
metered services is local, free, or covered by the subscription you already have:

| Layer | Typical paid assistant | Sonitura |
|---|---|---|
| Speech-to-text | cloud STT (metered) | faster-whisper, 100% local (~0.6s; `tiny.en` for ~0.4s dictation) |
| Intelligence | metered LLM API behind a proxy | your ChatGPT plan's Codex quota, via the official `codex` CLI |
| Text-to-speech | cloud voice (metered) | Kokoro-82M running locally on Apple Silicon (MLX) — near-premium quality, ~6× realtime, fully offline; falls back to macOS `say` |
| Computer use | usually a paid add-on | built in: `"agent, …"` |
| Memory | a cloud profile you can't read | plain local Markdown + SQLite you can open, edit, delete |
| Platform | closed-source app | open Python you can read and hack |

## Install

> [!TIP]
> **Recommended — the terminal edition.** One line. No Xcode, no unsigned-app
> warning, works on Intel *and* Apple Silicon, and updates in place. Permissions
> go to a tool you already trust (your terminal) rather than a fresh app macOS
> has never seen.

```bash
curl -fsSL https://raw.githubusercontent.com/SYFT8/sonitura/master/install.sh | bash
sonitura setup   # guided, ~2 min: rescue your AI history, pick an engine, build memory
sonitura
```

Installs to `~/.sonitura/app` with its own virtualenv and puts a `sonitura`
command on your PATH; re-run the same line to update.

<details>
<summary><b>Prefer a Mac app?</b> — the DMG (Apple Silicon)</summary>

<br>

Download the latest DMG from
[releases](https://github.com/SYFT8/sonitura/releases/latest) and drag it to
Applications. macOS 13+, Apple Silicon.

> [!NOTE]
> The app isn't notarized yet, so macOS Gatekeeper blocks the first launch.
> Open it via **System Settings → Privacy & Security → "Open Anyway."**
> (On macOS 15+, right-click → Open no longer bypasses this.) The terminal
> edition avoids the warning entirely.

</details>

**The brain** (either edition) — the official Codex CLI, signed in with your
ChatGPT account:

```bash
brew install codex && codex login
```

> [!IMPORTANT]
> On first run macOS asks once each for **Microphone**, **Screen Recording**,
> **Accessibility**, and **Input Monitoring** (System Settings → Privacy &
> Security). Sonitura walks you through them; grant them to your terminal app
> if you use the terminal edition.

## From a checkout

```bash
git clone https://github.com/SYFT8/sonitura && cd sonitura
python3.12 -m venv .venv                      # 3.11–3.12
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py --selftest
.venv/bin/python main.py
```

## How it works

```
hold fn+⌃ (+⌘ = smart dictation) · ⌃⌥ also works · hold right-⌘ = raw dictation
        │
        ├── screencapture …                   one screenshot, at the moment you ask
        └── mic recording (sounddevice)       until you release the keys
                    │
        faster-whisper (local, private)       speech → text  (~0.6s)
                    │
   raw dictation? ──┴── type it, done (no LLM, no screenshot)
                    │
        codex exec --ephemeral --ignore-user-config -s read-only \
          -i screen.png -c model_reasoning_effort=low -- "<prompt>"
                    │                         your ChatGPT-plan quota, official CLI
    ┌───────────────┼────────────────┬─────────────────┐
 assistant       dictation        "agent, …"        "code, …"
 local neural    rewritten for    look→act loop:    codex exec
 voice +         the app you're   one JSON action   -s workspace-write,
 on-screen       in, typed at     per turn, real    confined to its
 pointer         your cursor      clicks & keys     workspace folder
```

The screen agent loops screenshot → one schema-enforced action
(`click / type / key / scroll / wait / done / fail`) → a real mouse or
keyboard event → screenshot again. Guardrails: it is instructed never to
press Send/Post/Submit/Delete unless you explicitly asked, a step cap
(default 8), an anti-repeat stop, **Esc aborts**, and `GLANCE_DRY_RUN=1`
prints actions instead of performing them so you can watch what it *would* do.

## What leaves your machine

- **Your question** — transcribed locally first; the text goes to the model
  provider you chose, through their official CLI, under your own login.
- **One screenshot** — taken at the moment you ask, never before, never after.
  That is the entire point of a screen-aware assistant; be conscious of what's
  on screen when you trigger it.
- **Nothing else.** Voice audio is transcribed on-device. The memory, the
  transcript archive, the logs — all local. No account, no telemetry.

## Memory

Sonitura keeps a private profile of you, distilled at idle hours from the
transcripts your other AI tools leave behind (Claude Code deletes them after
30 days — Sonitura rescues them first). It learns your projects, your
preferences, the way you like things done, and brings that context to every
answer.

```bash
python -m memory setup             # guided: scan → protect → pick engine → import → auto-refresh
python -m memory search "query"    # full-text search over what it learned
python -m memory status            # pipeline counts
```

Everything lives in the state dir (`~/.sonitura`, or `~/.glance` on
pre-rename installs): the rescued archive, `memory.sqlite`, and a
`profile.md` you can open, edit, or delete line by line. Distillation runs
in throttled background batches so it never eats the plan limits you need
for real work; a year of history costs under $1 on a cheap API key, or $0
extra on your plan.

## Is riding my subscription allowed?

Yes — **as long as everything goes through the official CLI**, which is
exactly what Sonitura does:

- Codex is [included with ChatGPT plans](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan),
  authenticated with `codex login`.
- Non-interactive [`codex exec`](https://developers.openai.com/codex/cli) is an
  officially documented workflow; usage draws from your plan's agentic pool
  ([pricing & limits](https://developers.openai.com/codex/pricing)). Sonitura
  only ever shells out to the unmodified `codex` binary.
- What's **not** allowed (and what Sonitura never does): extracting OAuth
  tokens from `~/.codex/auth.json`, spoofing clients, or reselling your
  account's access. Every user signs in with their own account.
- A Claude subscription works too, experimentally, via the official
  Claude Code CLI — same rules, same reasoning.

## Configuration

Environment variables (the `GLANCE_` prefix is the project's original name,
kept for compatibility):

| Variable | Default | Meaning |
|---|---|---|
| `GLANCE_BACKEND` | `codex` | `codex` or `claude` (experimental) |
| `GLANCE_MODEL` | account default | model override passed to the CLI |
| `GLANCE_REASONING` | `low` | codex reasoning effort; `low` keeps answers snappy |
| `GLANCE_WHISPER_MODEL` | `base.en` | STT for the smart modes; `small` / `large-v3-turbo` for accuracy or other languages |
| `GLANCE_FAST_WHISPER_MODEL` | `tiny.en` | STT for raw dictation (~0.4s) |
| `GLANCE_TTS` | `auto` | `auto` / `kokoro` / `say` |
| `GLANCE_TTS_VOICE` | `af_heart` | Kokoro voice |
| `GLANCE_TTS_SPEED` | `1.05` | speech speed |
| `GLANCE_POINTER` | `1` | `0` disables the on-screen pointer |
| `GLANCE_INDICATOR` | `1` | `0` hides the status card (the listening indicator) |
| `GLANCE_INDICATOR_POS` | `top-right` | card corner: `top-right` / `top-left` / `bottom-right` / `bottom-left` |
| `GLANCE_AGENT_MAX_STEPS` | `8` | step cap for the screen agent |
| `GLANCE_DRY_RUN` | `0` | `1` = agent prints actions instead of performing them |
| `GLANCE_TIMEOUT` | `240` | seconds before a model call is abandoned |

## Speed & cost

Nothing beyond what you already pay. Measured on an Apple Silicon Mac:
**~0.4s** raw dictation, **~0.7s** transcription in the smart modes, **~6s**
for a spoken screen answer, **~5s per step** for the screen agent.

## Notes & limits

- The Mac app is Apple Silicon only (ctranslate2 ships no universal2 wheels);
  Intel Macs use the terminal install.
- Screen-agent accuracy depends on the model's visual grounding — start with
  `GLANCE_DRY_RUN=1` to build trust.
- Main display only for now (pointer and status card float above full-screen
  apps on the main screen).
- macOS re-confirms Screen Recording permission periodically (OS-wide
  behavior, one click when it appears).

## Colophon

Formerly known as *Glance*. The landing page at
[sonitura.com](https://sonitura.com) is engraved by algorithm, fresh for
every visitor — the source for it lives in [`site/`](site/).
Product vision: [BLUEPRINT.md](BLUEPRINT.md) · research behind the memory
design: [RESEARCH.md](RESEARCH.md) · packaging: [RELEASING.md](RELEASING.md).

MIT — see [LICENSE](LICENSE). A [Syft8](https://syft8.com) work.
Not affiliated with OpenAI or Anthropic.
