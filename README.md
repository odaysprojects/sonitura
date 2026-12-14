<div align="center">

<img src="site/assets/og.png" alt="Sonitura — a voice assistant that sees your screen" width="860">

Hold a key and ask. It looks at your screen as you speak, answers out loud,
types where your cursor waits, and points at the spot that matters.
Open source, for macOS — and the mind is the ChatGPT plan you already pay for.

**[sonitura.com](https://sonitura.com)** &nbsp;·&nbsp; **[Install](#install)** &nbsp;·&nbsp; **[Releases](https://github.com/odaysprojects/sonitura/releases/latest)** &nbsp;·&nbsp; MIT

</div>

---

## What it does

| You | It |
|---|---|
| hold **fn + ⌃** and ask about what's on screen | answers out loud in ~6 seconds, and marks the exact spot on screen when one matters |
| hold **fn + ⌃ + ⌘** and ramble | types your words back **rewritten for the app you're in** — a reply in Mail, a command in Terminal, a prompt in your editor — at your cursor |
| hold **right ⌘** and talk | types you verbatim in ~0.4s — local transcription, no AI rewrite, no round-trip |
| say **"type …"** / **"write …"** | composes it and types it into the app instead of talking back |
| say **"agent, …"** | clicks and types on your actual screen, one visible step at a time — it is instructed to pause before sensitive actions. Supervise it and use **Esc** to stop |
| say **"code, …"** | hands the task to an autonomous coding agent confined to its own workspace folder, then reads you the result |
| press **Esc** | cancels listening or speech and requests that the screen agent stop |

**Before you grant access.** The [v0.1.0 release source](https://github.com/odaysprojects/sonitura/blob/v0.1.0/main.py)
and [terminal source](https://github.com/odaysprojects/sonitura/blob/c448058ca0486e9c81844ad4bc4acc5a1fb95cfd/main.py)
both allow hands-free replies. When Sonitura asks a question, the microphone can
reopen after you release the keys. Press Esc to skip the reply. If you answer,
Sonitura can take a fresh screenshot. The [mode guide](#what-leaves-your-machine)
describes these source versions. The packaged Mac app has not been independently tested here.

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
> **Terminal edition for Intel and Apple Silicon.** Review the installer and
> [capture modes](#what-leaves-your-machine) before granting your terminal
> microphone, screen recording, accessibility or input monitoring access.

```bash
curl -fsSL https://raw.githubusercontent.com/odaysprojects/sonitura/main/install.sh | bash
sonitura setup   # guided, ~2 min: rescue your AI history, pick an engine, build memory
sonitura
```

Installs to `~/.sonitura/app` with its own virtualenv and puts a `sonitura`
command on your PATH; re-run the same line to update.

<details>
<summary><b>Prefer a Mac app?</b> — the DMG (Apple Silicon)</summary>

<br>

The [v0.1.0 release](https://github.com/odaysprojects/sonitura/releases/tag/v0.1.0)
includes a disk image for macOS 13+ on Apple Silicon.

> [!NOTE]
> The v0.1.0 disk image is described as unnotarized. Review the
> [mode guide](#what-leaves-your-machine) and the release source before installing.
> The terminal installer follows the repository and may differ from the disk image.

</details>

**The brain** (either edition) — the official Codex CLI, signed in with your
ChatGPT account:

```bash
brew install codex && codex login
```

> [!IMPORTANT]
> macOS can prompt for **Microphone**, **Screen Recording**,
> **Accessibility**, and **Input Monitoring** (System Settings → Privacy &
> Security). Review the permissions for the app that runs Sonitura. For the
> terminal edition, this can be your terminal app.

## From a checkout

```bash
git clone https://github.com/odaysprojects/sonitura && cd sonitura
python3.12 -m venv .venv                      # 3.11–3.12
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py --selftest
.venv/bin/python main.py
```

## How it works

```
hold fn+⌃ (+⌘ = smart dictation) · ⌃⌥ also works · hold right-⌘ = raw dictation
        │
        ├── screencapture …                   initial screen capture for screen-aware modes
        └── mic recording (sounddevice)       initial recording while held, then possible hands-free replies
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

Speech is transcribed on this Mac. Close private windows before using screen-aware modes.

| Mode | What the model can receive |
| --- | --- |
| Right Command alone | Local verbatim dictation with no screenshot or model request. Text goes to the active app via the clipboard. |
| Ask or rewrite | Transcribed text and a main-display screenshot. Questions can also include recent conversation. |
| Hands-free replies | Following a spoken question, the microphone can reopen. An answer can send new text and a fresh image. Esc cancels listening. |
| Screen agent | The task, action history and fresh screenshots on successive steps. Esc requests a stop. |
| Coding agent | The spoken task and screen context. Review access to its working directory before use. |

The selected provider processes model requests under your login. The state directory
(`~/.sonitura` or the older `~/.glance`) can retain the last screenshot (`screen.png`),
model output and logs containing dictated text. Quitting stops capture and leaves
those files in place. Memory setup stores an archive locally and can process
transcript content through the engine you select.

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
