"""Guided memory setup — `python -m memory setup`.

The terminal version of the first-run wizard in BLUEPRINT.md ("Import your history").
A new user answers a few plain-language questions and ends up exactly where a manual
run of archive/ingest would: history rescued, an engine chosen, the backlog distilled
(or scheduled), and background refresh enabled inside Glance. In M4 this same flow
becomes the GUI wizard; the steps and copy are designed to transfer 1:1.
"""
import json
import os
import shutil
import sys
import time

import config

from . import archiver, engines, extract, settings, store

CLAUDE_SETTINGS = os.path.expanduser("~/.claude/settings.json")


def _ask(question, default=None, choices=None):
    hint = ""
    if choices:
        hint = " [%s]" % "/".join(c.upper() if c == default else c for c in choices)
    elif default is not None:
        hint = " [%s]" % default
    while True:
        answer = input("%s%s " % (question, hint)).strip().lower()
        if not answer and default is not None:
            return default
        if not choices:
            return answer
        if answer in choices:
            return answer
        print("   please answer one of: %s" % ", ".join(choices))


def _yes(question, default=True):
    return _ask(question, "y" if default else "n", ["y", "n"]) == "y"


def _scan():
    """What's on this machine, per source: (files, bytes, oldest_ts, newest_ts)."""
    found = {}
    for source, root in archiver.SOURCES:
        files = bytes_ = 0
        oldest = newest = None
        if os.path.isdir(root):
            for path in archiver._iter_jsonl(root):
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                files += 1
                bytes_ += st.st_size
                oldest = st.st_mtime if oldest is None else min(oldest, st.st_mtime)
                newest = st.st_mtime if newest is None else max(newest, st.st_mtime)
        found[source] = (files, bytes_, oldest, newest)
    return found


def _day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else "?"


def _protect_claude_transcripts(assume_defaults=False):
    """Offer to raise Claude Code's cleanupPeriodDays (default 30 — it deletes
    transcripts!). Only ever raises the value, only with consent, never touches
    a file it can't parse."""
    data, existed = {}, os.path.exists(CLAUDE_SETTINGS)
    if existed:
        try:
            with open(CLAUDE_SETTINGS) as f:
                data = json.load(f)
        except (OSError, ValueError):
            print("   ⚠️  couldn't parse ~/.claude/settings.json — skipping this step.")
            print("      add \"cleanupPeriodDays\": 3650 to it yourself to stop the deletion.")
            return
    current = data.get("cleanupPeriodDays")
    if isinstance(current, (int, float)) and current >= 365:
        print("   ✅ already protected (cleanupPeriodDays=%d)" % current)
        return
    print("   Claude Code deletes conversation transcripts older than %s days."
          % (current if current is not None else "30 (its default)"))
    if not (assume_defaults or
            _yes("   Stop it from deleting your history (sets cleanupPeriodDays=3650)?")):
        print("   ok — Glance's archive still keeps a copy of whatever exists today.")
        return
    data["cleanupPeriodDays"] = 3650
    tmp = CLAUDE_SETTINGS + ".tmp"
    os.makedirs(os.path.dirname(CLAUDE_SETTINGS), exist_ok=True)
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, CLAUDE_SETTINGS)
    print("   ✅ done — transcripts are kept for 10 years now.")


def _detect_engines():
    have_key = bool(config.MEMORY_API_KEY)
    codex_ok = shutil.which(config.CODEX_BIN) and os.path.exists(
        os.path.expanduser("~/.codex/auth.json"))
    claude_ok = bool(shutil.which(config.CLAUDE_BIN))
    return have_key, codex_ok, claude_ok


def _choose_engine(assume_defaults):
    have_key, codex_ok, claude_ok = _detect_engines()
    print("""
Every part of Glance is bring-your-own intelligence. Pick what turns your history
into memory (you can change this anytime in ~/.glance/memory.json):

  1. ChatGPT/Codex subscription %s
     Uses the plan you already pay for — no API key, no extra bill. Runs in
     throttled batches so it never eats the limits you need for real work.
     Setup guide: install the CLI (brew install codex), then run: codex login

  2. Claude subscription %s
     Same idea, through the official Claude Code CLI.
     Setup guide: install claude (https://claude.com/claude-code), sign in once.

  3. API key (OpenAI-compatible: OpenAI, xAI, OpenRouter, or local Ollama/LM Studio) %s
     Cheapest for big backlogs — a year of history costs well under $1 on
     gpt-5-nano — and the only path that costs $0 of your plan's quota.
     Setup guide: export GLANCE_MEMORY_API_KEY=...  (and GLANCE_MEMORY_API_BASE
     for Ollama, e.g. http://localhost:11434/v1 — fully local, fully private).
""" % ("— ✅ detected, signed in" if codex_ok else "— not detected",
       "— ✅ detected" if claude_ok else "— not detected",
       "— ✅ key found" if have_key else "— no key set"))
    default = "1" if codex_ok else ("3" if have_key else ("2" if claude_ok else "1"))
    if assume_defaults:
        choice = default
        print("   (using default: option %s)" % choice)
    else:
        choice = _ask("Which engine?", default, ["1", "2", "3"])
    engine = {"1": "codex", "2": "claude", "3": "api"}[choice]
    if engine == "codex" and not codex_ok:
        print("   ⚠️  finish `codex login` first, then re-run setup — continuing anyway.")
    if engine == "api" and not have_key:
        print("   ⚠️  no key found — set GLANCE_MEMORY_API_KEY before ingesting.")
    return engine


def run(assume_defaults=False):
    if not assume_defaults and not sys.stdin.isatty():
        print("setup is interactive — run it in a terminal "
              "(or use --defaults to accept every default).")
        return 1

    print("""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 🧠  Glance memory setup — an assistant that actually knows you
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Glance can learn who you are from the AI conversations already on this Mac —
your projects, your preferences, how you like to work. Everything it learns
stays on this machine. The only thing that ever leaves is what you choose to
send to the model provider you pick.
""")

    # 1. what's here
    print("Step 1/5 · Scanning this Mac for AI history…")
    found = _scan()
    total_files = sum(f for f, _b, _o, _n in found.values())
    for source, (files, bytes_, oldest, newest) in found.items():
        if files:
            print("   %-6s %5d conversations · %5.0f MB · %s → %s" %
                  (source, files, bytes_ / 1e6, _day(oldest), _day(newest)))
        else:
            print("   %-6s none found" % source)
    if not total_files:
        print("   No history yet — that's fine. Memory will build up as you use "
              "Glance and your AI tools.")

    # 2. stop the bleeding, then rescue what exists
    if found.get("claude", (0,))[0]:
        print("\nStep 2/5 · Protecting your history")
        _protect_claude_transcripts(assume_defaults)
    else:
        print("\nStep 2/5 · Protecting your history — nothing to protect yet, skipping.")
    db = store.connect()
    if total_files:
        print("   Rescuing a private copy into ~/.glance/archive/ …")
        print(archiver.report(archiver.run(db)))

    # 3. engine
    print("\nStep 3/5 · Choose the engine that builds your memory")
    engine = _choose_engine(assume_defaults)
    settings.save(engine=engine)

    # 4. the backlog
    print("\nStep 4/5 · Turn your history into memory")
    code = 0
    if total_files:
        _code, preview = extract.ingest(engine_name=engine, dry_run=True,
                                        no_archive=True, verbose=False)
        pending = preview["pending"]
        if pending:
            print("   %d conversation(s) ready to distill." % pending)
            if engine == "api":
                print("   Estimated cost: well under $1 on gpt-5-nano; a few dollars "
                      "on premium models.")
            else:
                print("   This uses your subscription's normal usage allowance, in "
                      "batches of %d with an automatic stop if limits run low. "
                      "Overnight is a great time for big backlogs."
                      % config.MEMORY_SUBSCRIPTION_LIMIT)
            how = "b" if assume_defaults else _ask(
                "   Distill [a]ll now, a first [b]atch now, or [l]ater?", "b",
                ["a", "b", "l"])
            if how != "l":
                code, _stats = extract.ingest(
                    engine_name=engine, no_archive=True,
                    limit=0 if how == "a" else config.MEMORY_SUBSCRIPTION_LIMIT)
        else:
            print("   Nothing pending — memory is already up to date.")
    else:
        print("   Skipped — no history to import yet.")

    # 5. keep it fresh + show off
    print("\nStep 5/5 · Keep it fresh")
    auto = True if assume_defaults else _yes(
        "   Refresh memory automatically in the background while Glance runs?")
    settings.save(enabled=True, auto_ingest=auto, setup_done=True)

    st = store.status(db)
    learned = sum(n for (_s, status), n in st["stage1"].items() if status == "ok")
    print("""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 ✅ Setup complete — %d conversation(s) distilled into memory so far.
    %s
    Try:   python -m memory search <something you worked on>
    Later: python -m memory ingest      (catch up manually anytime)
           python -m memory status
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━""" % (
        learned,
        "Glance will keep learning quietly in the background." if auto else
        "Background refresh is off — run `python -m memory ingest` when you like."))
    return code
