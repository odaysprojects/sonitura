# burnban.dev — Product Blueprint

*The product vision for shipping Glance as a consumer app. Evidence and citations behind every decision here live in [RESEARCH.md](RESEARCH.md). Status markers: ✅ built · 🚧 in progress · ⬜ planned.*

## The pitch

**An assistant that actually knows you — and keeps everything it knows on your Mac.**

You already talk to AI all day: Claude Code, Codex, ChatGPT. Those conversations contain who you are — your projects, your preferences, your decisions, how you like things done. Today that knowledge evaporates (Claude Code literally deletes it after 30 days). burnban.dev turns it into a living local memory, and puts a voice on top: hold a key, talk to your screen, and get answers from an agent that remembers every project you've worked on — powered by the AI subscription you already pay for, with every byte of memory staying on your machine.

## Who it's for

1. **Developers and power users** who live in AI CLIs and want their assistant to stop having amnesia.
2. **Non-technical Mac users** who can install a DMG, sign into ChatGPT, and want a personal assistant — no terminal, no API keys required (but fully supported for those who want them).

## Product pillars

1. **It knows you.** A persistent local profile — "the understanding graph of who you are" — distilled from your AI conversation history and your ongoing usage. It gets smarter about you every day.
2. **Local memory, forever.** Transcripts are archived and distilled on-device. Nothing about you is uploaded anywhere; the only thing that ever leaves the machine is the query you make to the model provider *you* chose.
3. **The subscription you already pay for is the brain.** Sign in with ChatGPT (`codex login`) or Claude — or bring any API key. No new AI bill.
4. **Open book on every component.** Model, voice, and speech-to-text are pluggable: ElevenLabs / xAI Grok voice / OpenAI / local Kokoro for TTS; Codex / Claude / any OpenAI-compatible API for intelligence; Parakeet / Whisper locally for STT.
5. **Installable by anyone.** A signed, notarized menu-bar app with a first-run wizard that handles permissions and setup with live checkmarks. Non-technical users never see a terminal.

## System overview

```
                        ┌──────────────────────────────────────────┐
  your AI history       │ ARCHIVER ✅                               │
  ~/.claude/projects ───┤ continuously copies transcripts into     │
  ~/.codex/sessions  ───┤ ~/.glance/archive/ before the CLIs       │
                        │ prune them (Claude Code: 30 days!)       │
                        └──────────────────┬───────────────────────┘
                                           │ background, idle-time
                        ┌──────────────────▼───────────────────────┐
                        │ INGESTION ✅  (stage 1 — once per session)│
                        │ parse → filter to human text → redact    │
                        │ secrets → LLM-distill into a structured  │
                        │ record (facts, preferences, projects,    │
                        │ decisions) → SQLite + full-text index    │
                        ├──────────────────────────────────────────┤
                        │ CONSOLIDATION ⬜ (stage 2)                │
                        │ TiMem-style rollups: session → day →     │
                        │ week → profile.md; bi-temporal facts so  │
                        │ new truths retire old ones               │
                        └──────────────────┬───────────────────────┘
                                           ▼
        MEMORY STORE: profile.md + topic files (human-editable) ⬜
                      distilled records + FTS in SQLite ✅
                      verbatim archive for exact recall ✅
                                           ▼
   VOICE LOOP ✅ (exists today): hotkey → screenshot + local STT →
   [⬜ + eager profile + retrieved memories] → Codex/Claude → spoken answer
```

**The two-layer law** (the single most important architectural rule, from the evidence in RESEARCH.md): *distilled memory augments verbatim history, it never replaces it.* Summaries route and personalize; exact wording ("use type hints everywhere") must always be recoverable from the archive. Memory is a rebuildable cache; the archive is the source of truth. `Rebuild memory` is always a safe button.

## The memory system

**Stage 1 — per-session distillation ✅.** Each archived session is processed exactly once (re-processed only if it grows). Filtering keeps only what humans said — tool dumps, snapshots, and command noise are dropped (~90% of bytes). The distiller produces one structured record per session: summary, durable user facts, near-verbatim preferences, projects touched, decisions made, open loops. Records land in SQLite with a full-text index.

**Distillation engines — user's choice ✅:**
| Engine | When to use | Guardrail |
|---|---|---|
| Any OpenAI-compatible API (default: gpt-5-nano) | The backlog: your entire history for **under a dollar** | cost preview before running |
| Local model (Ollama / MLX, same API shape) | Maximum privacy; ongoing incremental use | none needed — free |
| Your Codex / Claude subscription | No API key, no new account | **quota gate**: capped batch per run, idle-gated, off-switchable — background work must never eat the limits you need for real work |

**Stage 2 — consolidation ⬜.** Idle-time rollups merge session records into day/week summaries and one living `profile.md` — the ≤25 KB "who you are" document injected into every voice query. Facts carry valid/invalid timestamps so changed preferences retire gracefully. The profile is Markdown: users can open it, edit it, and delete lines — that transparency *is* the trust story.

**Retrieval ⬜.** Voice queries get the eager profile plus ~1–2k tokens of vector-retrieved session records (≈3 s answers), with exact-wording drill-down into the verbatim archive as an on-demand tool.

## Onboarding (the 5-minute path)

1. Download DMG → drag to Applications → open.
2. Wizard: mic permission (native prompt) → screen recording & accessibility (deep-links + live checkmarks) — with honest copy about macOS's monthly screen-capture re-confirmation.
3. **Pick your brain:** "Sign in with ChatGPT" (guided `codex login`) · "Use Claude" (guided) · "Paste an API key" — each with a 60-second guide.
4. **Import your history:** shows what it found (e.g. "1,455 Claude sessions, 227 Codex sessions"), the cost estimate per engine, and a progress bar. Skippable — memory also builds up from zero.
5. Talk to your screen.

## Configuration screen (v1 spec)

- **Intelligence** — engine picker w/ login status; model override; reasoning effort.
- **Memory** — master toggle · distillation engine picker w/ quota-headroom slider for subscription engines · Import history (cost preview) · **View/edit my profile** (rendered Markdown) · archive location & retention · Rebuild / Clear memory.
- **Voice** — TTS: Kokoro (local, default) / ElevenLabs key / xAI key / OpenAI key / macOS say · voice & rate pickers · STT: Parakeet / Whisper model size.
- **Behavior** — hotkeys, pointer overlay, agent workspace directory, dictation style.
- **Privacy** — plain-language data-flow panel: what leaves the machine (your query + screenshot, to the provider you chose), what never does (archive, memory, profile) · per-feature kill switches.

## Distribution plan

- **v1 (now):** Python app → PyInstaller `.app` (arm64), Developer ID + notarization, DMG + Homebrew cask, Sparkle auto-update, rumps menu bar. The Buzz app proves this exact stack notarizes cleanly.
- **v2:** Electron (or Tauri) shell with the Python core as a signed sidecar — real settings UI, Windows path. The v1 artifact becomes the permanent backend.
- **Never:** Mac App Store (sandbox forbids the Accessibility API our dictation needs — every comparable app ships Developer-ID direct).

## Non-negotiable guardrails

1. **Never touch credentials.** No reading `auth.json`, no token extraction, no header spoofing. Users sign into official CLIs themselves. (This is the line Anthropic enforces; OpenAI blesses wrappers that respect it.)
2. **Never bundle Claude Code** (proprietary). Codex CLI is Apache-2.0 and may be bundled with attribution; default is user-installed for both.
3. **Background work stays human-scale.** Batched, rate-capped, idle-gated, one click to stop. Subscription quota is the user's, not ours.
4. **Local means local.** Memory, archive, and profile never leave the device. No telemetry on memory contents, ever.
5. **Everything embeddable is Apache-2.0/MIT** (Kokoro weights included) — the app stays MIT.

## Roadmap

| Milestone | Scope | Status |
|---|---|---|
| **M0 — Save the data** | Archiver rescuing transcripts from the 30-day purge; SQLite manifest | ✅ |
| **M1 — Understand the data** | Ingestion: parsers for both corpora, secret redaction, stage-1 distillation via pluggable engines, FTS search CLI | ✅ |
| **M1.5 — Guided setup** | `python -m memory setup`: scan → protect transcripts (consent) → engine pick w/ quick guides → cost/quota preview → import → auto-refresh opt-in; choices persist in `~/.glance/memory.json`; the app refreshes hourly at idle. Terminal version of the M4 GUI wizard — steps and copy transfer 1:1 | ✅ |
| **M2 — Know the user** | Stage-2 consolidation → `profile.md` + day/week rollups; bi-temporal facts; embedding index | ⬜ |
| **M3 — Use it live** | Profile + retrieved memories injected into the voice loop; "remember this" voice command; verbatim drill-down tool | ⬜ |
| **M4 — Ship it** | 🚧 Shipped: menu-bar Glance.app (menubar.py + PyInstaller, `packaging/build.sh` builds/signs/notarizes a DMG), one-command `install.sh`, landing page (`site/index.html`), RELEASING.md. Remaining: Developer-ID signing + notarization (needs Apple account), Sparkle auto-update, GUI config screen, Kokoro TTS + ElevenLabs/xAI voice plugins, Parakeet STT | 🚧 |
| **M5 — Grow** | Electron/Tauri shell, Windows, ChatGPT-export importer, richer graph memory if evals demand it | ⬜ |

## What success looks like

- A brand-new user goes from DMG to a working, personalized voice assistant in under 5 minutes without a terminal.
- "What was I working on last month?" gets a correct, specific spoken answer in ~3 seconds.
- The memory system never costs a visible amount: backlog < $1 on an API key, ongoing distillation invisible inside idle quota or a local model.
- A user can read every word the app knows about them in one Markdown file — and edit it.
