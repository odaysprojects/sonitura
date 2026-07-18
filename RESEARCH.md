# Sonitura — memory layer & productization research

*2026-07-15. Deep-research run: 5 search angles, 24 sources fetched, 120 claims extracted, 25 adversarially verified (3-vote), 0 refuted; plus 3 targeted follow-up agents for packaging, ToS/auth, and voice. Facts below marked ✅ survived 3-0 verification; unmarked facts are from the follow-up agents (single-pass, sourced).*

## Verdict

**Build the memory layer yourself — prompts + SQLite + Markdown + embeddings — and copy the shapes OpenAI and Anthropic already shipped. Do not embed a third-party memory framework.** Between Feb and May 2026, OpenAI shipped *exactly* the architecture Sonitura needs inside Codex CLI (local two-stage background distillation, quota-gated), and Claude Code ships on-by-default Markdown auto-memory. The peer-reviewed and ablation evidence says distilled profiles must sit **on top of** retained verbatim transcripts, never replace them. Every needed component is embeddable-license or self-written.

---

## 1. What exists on this machine today (the raw material)

| Corpus | Size | Format | Retention |
|---|---|---|---|
| `~/.claude/projects/**.jsonl` | 608 MB, 1,455 files | Typed JSONL (`user`/`assistant` + `cwd`, `gitBranch`, `aiTitle`, `lastPrompt` metadata) | ⚠️ **30 days** — auto-deleted on startup (`cleanupPeriodDays`, default 30) ✅ |
| `~/.codex/sessions/**.jsonl` | 628 MB, 227 files | Rollout JSONL (`session_meta`, `response_item`, `event_msg`) | Not aggressively pruned (oldest here: 2025-11-03) |
| `~/.claude/projects/<proj>/memory/` | 15 dirs | Markdown MEMORY.md + topic files (Claude Code auto-memory) | persistent |
| `~/.codex/memories_1.sqlite` | schema only, 0 rows | Codex native memory pipeline state (feature off by default) | rebuildable cache |

**Confirmed live 2026-07-15:** oldest surviving Claude transcript is 2026-06-15 — exactly the 30-day horizon; cleanup ran tonight. Months of earlier history are already gone. ✅ (Also reported: The Register 2026-06-30; Anthropic confirmed the 30-day default.)

**Mitigations applied/required:**
- `"cleanupPeriodDays": 3650` added to `~/.claude/settings.json` on this machine (2026-07-15).
- The product must ship an **archiver** on day one: copy verbatim JSONL into a Sonitura-owned archive outside the pruning path. The corpus is a wasting asset on every user's machine.
- Native Codex memories **do not capture `codex exec` sessions** (only interactive), are experimental and off by default (codex-cli 0.144.x) — so Sonitura cannot delegate memory to it and must run its own extraction over `~/.codex/sessions`. ✅

## 2. Landscape — who does what, what to copy, what to skip

### First-party (the designs to copy)

**Codex CLI memories** ✅ — announced 2026-02-23 (OpenAI engineer jif-oai), fully local. Artifacts in `~/.codex/memories/` (summaries, durable entries, recent inputs, supporting evidence); pipeline state in `memories_1.sqlite` (PR #24591, merged 2026-05-26). Architecture:
- **Phase 1** per session thread → one structured record (`stage1_outputs`: `raw_memory`, `rollout_summary`, `selected_for_phase2`).
- **Phase 2** global consolidation across selected records.
- Background `jobs` table with lease/retry semantics; **idle-gated** (skips active/short-lived sessions); **secret redaction**; separately configurable cheap models per stage (`memories.extract_model`, `memories.consolidation_model`); **quota gate** `memories.min_rate_limit_remaining_percent` skips passes when subscription rate-limit headroom is low.
- Transcripts are the durable source of truth; memory rows are a **rebuildable cache** (`codex debug clear-memories`). ✅

**Claude Code auto-memory** ✅ — on by default. Plain Markdown per project: `MEMORY.md` index loaded eagerly at session start (first 200 lines / 25 KB), topic files (e.g. `debugging.md`) read on demand. User-editable, toggleable (`/memory`, `autoMemoryEnabled`). This is the storage/retrieval pattern for the eager layer: human-legible, no database required for the profile itself.

### Frameworks & research (evidence-ranked)

1. **TiMem** (ACL 2026 Findings — the only *peer-reviewed* benchmark result in this set) ✅ — five-level temporal hierarchy (segment → session → day → week → profile), consolidation via level-specific prompts only, no fine-tuning. SOTA under a consistent setup: 75.30% LoCoMo, 76.88% LongMemEval-S; beats Mem0, MemoryBank, A-MEM, MemoryOS, MemOS; recalled-memory length −52%. Prompt-only → implementable with any engine. **Copy this hierarchy.**
2. **Graphiti** (Zep's OSS engine, Apache-2.0) ✅ — three-tier temporal graph (episodic → semantic entities → communities) with a bi-temporal model (4 timestamps) and LLM-driven **edge invalidation when new facts contradict old ones**. The reference design for "user preferences change over time." Zep's own numbers (vendor, non-peer-reviewed): ~1.6k tokens retrieved vs ~115k full-context, ~3s vs ~29–31s latency, up to +18.5% accuracy on LongMemEval ✅ — the best published latency story for a *voice* product, but treat magnitudes skeptically (Zep has a benchmark-correction history). **Copy the bi-temporal invalidation idea; embedding the library is optional.**
3. **Letta / sleep-time compute** ✅ (Letta-affiliated preprint, math benchmarks) — offline "thinking" about context before queries: ~5× less test-time compute for equal accuracy, 2.5× lower average cost when amortized over related queries. Validates idle-time consolidation economics.
4. **Mem0-class extraction-only memory: skip.** ✅ In a controlled ablation (retriever/reranker/backbone/judge held constant): verbatim chunks beat extracted artifacts by **15.9 pts** (LoCoMo 43.9% vs 28.0%) and **22.0 pts** (LongMemEval-S 67.4% vs 45.4%); a 1-hop semantic graph didn't close the gap; compressive summarization lost exact user constraints catastrophically (**14% vs 91%** exact match — "use type hints everywhere" dropped by turn 3 of 50). Extraction-only never beat naive RAG. TiMem also beats Mem0 under controlled setup.
5. **Not assessed** (no claims survived verification; treat as unvetted, not refuted): Khoj, Pieces, Honcho, Rewind/Limitless, Personal.ai, supermemory, memU/MIRIX, LangMem, Cognee, OpenMemory MCP, ChatGPT consumer memory internals.

### The convergent conclusion (three independent sources) ✅

**Distilled structure must augment verbatim text, never replace it.** (a) Ablation: chunks∪artifacts union matches chunks-only; artifacts alone forfeit accuracy. (b) Distillation study: best retrieval = verbatim BM25 + distilled vector fusion. (c) OpenAI's shipped design: rollouts durable, memory a rebuildable cache. → Two-layer store.

### End-to-end precedent for Sonitura's exact pipeline ✅

A real 4,182-conversation / 14,340-exchange `~/.claude/projects` corpus was distilled by **Claude Haiku 4.5 via `claude --print --model haiku`** (also as a stop hook) into four-field structured records (exchange_core, specific_context, room_assignments, files_touched): 371 → 38 tokens/exchange, **11× compression**, 12,427 objects. Retrieval: all vector-search configs statistically undegraded after compression; **all BM25 configs degraded**; best overall = verbatim-BM25 + distilled-vector fusion (MRR 0.759 > 0.745 best verbatim). (Single-author preprint, n=1 corpus — but it is literally this use case.)

## 3. Recommended architecture (build, don't embed)

```
                    ┌────────────────────────────────────────────┐
 ~/.claude/projects │  ARCHIVER (day one): copy JSONL out of     │
 ~/.codex/sessions ─┤  the 30-day pruning path → ~/.sonitura/    │
                    │  archive/ (verbatim source of truth)       │
                    └───────────────┬────────────────────────────┘
                                    │ idle-time daemon (jobs table w/ lease+retry)
                    ┌───────────────▼────────────────────────────┐
                    │  STAGE 1 — per-session extraction (once):  │
                    │  filter to user/assistant text → structured │
                    │  record (summary, facts, prefs, entities,  │
                    │  files/projects) → SQLite                  │
                    ├────────────────────────────────────────────┤
                    │  STAGE 2 — TiMem-style consolidation:      │
                    │  session → day → week → PROFILE rollups;   │
                    │  Graphiti-style bi-temporal stamps on facts │
                    │  (valid/invalid) for conflict resolution;  │
                    │  secret redaction; quota gate if using     │
                    │  subscription engine                       │
                    └───────────────┬────────────────────────────┘
                                    ▼
   STORAGE: profile.md + topic .md files (human-editable, shown in config UI)
            SQLite (pipeline state + distilled records)
            vector index over distilled records (e.g. sqlite-vec + local embeddings)
            FTS5/BM25 over verbatim archive
                                    ▼
   QUERY TIME (voice, latency-critical): inject ≤25KB profile eagerly
            + ~1–2k tokens vector-retrieved distilled records  (~Zep-class ~3s)
            + verbatim drill-down exposed as an on-demand tool call
```

**Distillation engine — user-selectable (config screen):**
| Engine | Cost for ~15M-token backlog | Notes |
|---|---|---|
| **gpt-5-nano Batch API** (default for backlog) | **≈ $0.40–1.00** ($0.05/M in, −50% batch) | Trivial; fall back to gpt-5-mini (~$2–3) or Haiku 4.5 batch (~$5–10) if quality disappoints |
| Gemini 2.5 Flash-Lite | ~$1–2 | alternative |
| **Local Qwen3-30B-A3B (MLX)** / 8B Q4 on 16 GB | free, private | ~40–70 tok/s gen on M-series, but 50k-token prefills make the *backlog* a multi-day job — use for **ongoing** per-session extraction, not the backlog |
| User's subscription (`codex exec` / `claude -p`) | "free" but shares the 5-h/weekly pool | **Must replicate Codex's guards**: idle gating + remaining-quota threshold + batch caps. Codex's own dev warned "do not… the rate limits would consume all your tokens"; a contributor advised against enabling on Plus; one user burned ~40% of a weekly limit ✅ |

## 4. Packaging (ship to non-technical users)

**Now (1–2 months), keep Python — copy Buzz's recipe:** PyInstaller onedir `.app` (arm64-only — ctranslate2 has no universal2 wheels), rumps menu-bar + existing tkinter overlay, Developer ID ($99/yr) + hardened runtime, entitlements: `com.apple.security.device.audio-input` + `allow-unsigned-executable-memory` (ctypes needs W+X; sometimes `disable-library-validation`), `NSMicrophoneUsageDescription`, then `notarytool submit --wait` → `stapler staple` → DMG + Homebrew cask. Auto-update: **Sparkle 2 via pyobjc** (fman precedent).

**Permissions UX is the product:** copy Highlight/Granola's first-run wizard — request mic natively, deep-link each System Settings pane, poll `AXIsProcessTrusted` / `CGPreflightScreenCaptureAccess` / `IOHIDCheckAccess` and tick items live. Screen recording has **no** usage-string prompt (manual grant only); pynput needs Accessibility (inject) *and* Input Monitoring (listen). macOS Tahoe still re-prompts screen recording ~monthly — set expectations in the wizard. A stable Developer ID signature preserves TCC grants across updates.

**Skip the Mac App Store** — sandbox forbids the Accessibility API; all 8 comparable apps (Msty, Jan, LM Studio, AnythingLLM, Claude Desktop, Highlight, Granola, BoltAI) ship Developer-ID direct; 7/8 are Electron (Jan = Tauri; BoltAI = native Swift).

**Long term:** Electron (or Tauri once sidecar-notarization bug tauri#11992 is fixed) UI with the Python core as a signed PyInstaller **sidecar** — the month-one artifact becomes the permanent backend; adds a real settings UI, electron-updater, and a Windows path. Settings UI in-app webview, **not** a localhost web page (dev-tool ergonomics + CSRF/DNS-rebinding surface).

## 5. Onboarding, auth & ToS (as of mid-2026)

- **OpenAI: affirmatively permissive.** Codex CLI is Apache-2.0 (bundlable with attribution); docs sanction programmatic `codex exec`; maintainer (@etraut-openai, discussion #8338) blessed forks/wrappers with user-supplied subscriptions, citing OpenCode; no enforcement history. `codex exec` draws from the shared 5-h/weekly agentic pool; OpenAI suggests API keys for CI-style automation.
- **Anthropic: local shell-out OK, token reuse banned.** The Feb 2026 clarification bans **OAuth-token extraction/reuse** in third-party products (the `setup-token` controversy; enforcement from ~2026-01-09, e.g. OpenCode dropping Pro/Max) — *not* tools that execute the genuine `claude` binary under the user's own login ("ordinary use of Claude Code… and the Agent SDK" draws from subscription limits). ⚠️ May–June 2026 wobble: separate metered "Agent SDK credits" were announced (2026-05-14) then **paused on the effective day** (2026-06-15/16) — Anthropic can reclassify `claude -p` billing at any time. `anthropics/claude-code` is **proprietary** — never bundle; user installs it.
- **Design rules:** never read `auth.json`/tokens or spoof headers; user installs + logs into each CLI themselves (`codex login`, `claude` login); always offer the API-key path; background distillation batched, rate-capped, quota-gated, off-switchable — indistinguishable from one human's ordinary use.

## 6. Voice & STT pluggability

| Provider | What | Price | Notes |
|---|---|---|---|
| **ElevenLabs Flash v2.5** | premium TTS, ~75 ms | $0.05/1k chars (0.5 credit/char API) | BYO-key in third-party apps explicitly supported; v3/Multilingual $0.10/1k |
| **xAI (Grok) — public API exists** | `POST /v1/tts`; realtime speech-to-speech `wss://api.x.ai/v1/realtime` (`grok-voice-latest`, OpenAI-Realtime-compatible); `/v1/stt`; voice cloning ≤120 s | TTS **$15/1M chars**; realtime **$0.05/min** + $0.004/msg; STT $0.10/hr batch | ~3× cheaper than ElevenLabs Flash; launched STT Apr 2026 |
| OpenAI | gpt-4o-mini-tts | ≈ $0.015/min ($0.60/M text-in + $12/M audio-out) | gpt-realtime-2.1-mini $10/$20 per M audio tokens; gpt-4o-transcribe $0.006/min |
| **Kokoro-82M (local, bundle it)** | Apache-2.0 incl. weights, ~355 MB MLX | free | 12–79× realtime across M-series (~14× on M1 Mini) via mlx-audio — replaces `say` as default |
| Chatterbox (Resemble) | local, MIT, 0.5B, cloning, 23 langs | free | blind tests: 63–65% preferred vs ~25% ElevenLabs; near-realtime on recent M-series only |
| STT upgrades | Parakeet-MLX (TDT 0.6B) ~6.3% WER, ~10× faster than Whisper-large, ~80 ms-class; WhisperKit (CoreML/ANE); Moonshine (streaming, 245M ≈ large-v3 English) | free | Parakeet is the short-command sweet spot; keep faster-whisper as compatibility fallback |

## 7. Config screen (v1 contents)

- **Intelligence:** engine = Codex subscription (`codex login` status + guide) | Claude subscription (guide) | API key (OpenAI / Anthropic / xAI / custom base-URL); model override; reasoning effort.
- **Memory:** master toggle; distillation engine (cheap API key | local model | my subscription w/ quota-headroom slider, default skip below 50% remaining); "Import my history" (backlog run w/ cost preview); view/edit profile (it's Markdown — render + edit in place); archive location + retention; Rebuild / Clear memory (Codex-style: cache is disposable, archive is truth).
- **Voice:** TTS provider (Kokoro local default | ElevenLabs key | xAI key | OpenAI key | macOS say) + voice picker + rate; STT model (Parakeet | faster-whisper size).
- **Behavior:** hotkeys, pointer overlay, agent workspace dir, dictation style.
- **Privacy:** what leaves the machine (screenshots → chosen provider; memory/profile never leaves; archive is local-only), per-feature toggles.

## 8. Risks & open questions

1. **Anthropic reclassifies `claude -p` billing** (paused, not cancelled). Mitigation: engine pluggability; Codex/API/local paths unaffected.
2. **Codex memories evolve weekly** (experimental; docs lag the SQLite implementation; injection/retrieval prompt format undocumented — worth reverse-engineering `codex-rs/memories` before copying). Re-verify at build time.
3. **Evidence quality asymmetry:** Zep numbers are vendor self-reported; the two load-bearing distillation/ablation papers are single-author preprints (one n=1, judge κ=0.175; one with a verbatim-favoring probe); only TiMem is peer-reviewed. Direction is consistent across all of them + OpenAI's shipped design — magnitudes are the uncertain part.
4. **Tahoe monthly screen-recording re-prompt** — UX tax, unavoidable (entitlement escape hatch is remote-desktop-only).
5. **LoCoMo/LongMemEval themselves face validity critiques** — don't over-index on benchmark deltas; ship with an internal eval on real user corpora.

## 9. Suggested build order

1. **Archiver** (protect the wasting asset) + `cleanupPeriodDays` bump. ← *do first, it's days of work and every day loses data*
2. Stage-1 ingestion: parse both JSONL formats → filter to user/assistant text (drops ~90% of bytes) → per-session structured extraction → SQLite. Backlog via gpt-5-nano batch (<$1).
3. Stage-2 consolidation: TiMem rollups (session→day→week→profile.md) + bi-temporal fact stamps; idle-time jobs loop.
4. Retrieval into Sonitura's voice pipeline: eager profile injection + sqlite-vec over distilled records + FTS5 drill-down tool.
5. Menu-bar .app: PyInstaller + Developer ID + notarize + Sparkle; first-run permissions wizard; config screen (native window or webview).
6. Provider abstraction: TTS/STT/engine registries per §6–7; Kokoro bundled default.
7. Later: Electron/Tauri shell (Python sidecar), Windows port, richer graph memory if evals demand it.

## Key sources

- Codex memories: developers.openai.com/codex/memories · github.com/openai/codex PR #24591, discussions #12567, issue #19105
- Claude Code: code.claude.com/docs/en/claude-directory · /docs/en/memory · /docs/en/legal-and-compliance · The Register 2026-06-30 (transcript wipes) & 2026-02-20 (third-party access)
- Papers: TiMem arXiv:2601.02845 (ACL 2026 Findings) · distillation study arXiv:2603.13017 · verbatim-vs-artifacts ablation arXiv:2601.00821 · Zep arXiv:2501.13956 · sleep-time compute arXiv:2504.13171 · github.com/getzep/graphiti
- Packaging: Buzz Makefile (github.com/chidiwilliams/buzz) · briefcase.beeware.org · tauri#11992 · fman.io Sparkle-for-Python · Apple notarization docs
- Voice: docs.x.ai (voice/pricing) · elevenlabs.io/pricing/api · developers.openai.com/api/docs/pricing · github.com/Blaizzy/mlx-audio
