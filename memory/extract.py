"""Stage-1 distillation: one structured record per archived session, extracted once.

Design rules from BLUEPRINT.md / RESEARCH.md:
- Preferences are kept near-verbatim (summaries silently lose exact user constraints).
- Secrets are redacted before anything reaches an engine or the database.
- Sessions are processed once and re-processed only if the file grows; active
  sessions (recent mtime) are deferred, mirroring Codex's idle gating.
"""
import json
import os
import re
import time

import config

from . import archiver, engines, parsers, settings, store

# Credential shapes worth catching in coding transcripts. Redaction is best-effort
# hygiene, not a security boundary — the archive itself never leaves the machine.
_REDACT = [re.compile(p) for p in (
    r"sk-[A-Za-z0-9_\-]{16,}",
    r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}",
    r"github_pat_[A-Za-z0-9_]{20,}",
    r"AKIA[0-9A-Z]{16}",
    r"xox[abpr]-[A-Za-z0-9\-]{10,}",
    r"eyJ[A-Za-z0-9_\-]{15,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----",
)]

PROMPT = """You are building a private, local long-term memory for the owner of a personal \
AI assistant. Below is one %(source)s session transcript (possibly truncated). Extract ONLY \
durable information that will still matter weeks from now — who the user is, how they like \
to work, what they are building, what was decided. Ignore one-off mechanics, tool noise, \
and anything ephemeral. Empty lists are fine; do not pad.

Return ONLY a JSON object (no markdown fences, no commentary) with exactly these keys:
{
  "title": "short descriptive title for this session",
  "summary": "2-4 sentences: what was worked on or discussed, and the outcome",
  "user_facts": ["durable facts about the user: role, expertise, environment, tools"],
  "preferences": ["rules or instructions the user stated, as close to verbatim as possible"],
  "projects": ["project name: one line on what it is and its current state"],
  "decisions": ["technical or product decisions made, with the why"],
  "entities": ["important tools, services, repos, or people"],
  "open_loops": ["unfinished work or explicitly stated next steps"]
}

Session metadata: project dir %(project)s · git branch %(branch)s · started %(started)s
Transcript:
%(transcript)s"""

_LIST_KEYS = ("user_facts", "preferences", "projects", "decisions", "entities",
              "open_loops")


def redact(text):
    for pat in _REDACT:
        text = pat.sub("[REDACTED]", text)
    return text


def render_transcript(session, max_chars):
    """Head-heavy head+tail clip: intent lives early, outcomes live late."""
    lines = ["%s: %s" % (r.upper(), redact(t)) for r, t in session.messages]
    total = sum(len(l) + 1 for l in lines)
    if total <= max_chars:
        return "\n".join(lines)
    head_budget, tail_budget = int(max_chars * 0.65), int(max_chars * 0.3)
    head, used = [], 0
    for l in lines:
        if used + len(l) > head_budget:
            break
        head.append(l)
        used += len(l) + 1
    tail, used = [], 0
    for l in reversed(lines[len(head):]):
        if used + len(l) > tail_budget:
            break
        tail.append(l)
        used += len(l) + 1
    omitted = len(lines) - len(head) - len(tail)
    return "\n".join(head + ["[… %d messages omitted …]" % omitted] + list(reversed(tail)))


def parse_reply(text):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-z]*\s*|\s*```$", "", text, flags=re.S).strip()
    try:
        return json.loads(text), False
    except ValueError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        try:
            return json.loads(text[start:end + 1]), False
        except ValueError:
            pass
    return {"title": "", "summary": text[:800], "_parse_error": True}, True


def facts_text(mem):
    parts = []
    for key in _LIST_KEYS:
        for item in mem.get(key) or []:
            parts.append(item if isinstance(item, str) else json.dumps(item))
    return "\n".join(parts)


def _pending(db, min_idle_hours, retry_errors):
    """Archived, ingestible sessions that still need (re-)extraction."""
    todo, deferred = [], 0
    idle_ns = int(min_idle_hours * 3600 * 1e9)
    now_ns = time.time_ns()
    for source in ("claude", "codex"):
        root = os.path.join(store.ARCHIVE_DIR, source)
        if not os.path.isdir(root):
            continue
        for dirpath, _d, files in os.walk(root):
            for name in files:
                if not name.endswith(".jsonl"):
                    continue
                path = os.path.join(dirpath, name)
                rel = os.path.relpath(path, root)
                if not parsers.ingestible(source, rel):
                    continue
                sid = "%s:%s" % (source, os.path.splitext(name)[0])
                mtime_ns = os.stat(path).st_mtime_ns
                row = store.get_stage1(db, sid)
                if row is not None:
                    grown = mtime_ns > row["source_updated_ns"]
                    if not grown and not (retry_errors and row["status"] == "error"):
                        continue
                if now_ns - mtime_ns < idle_ns:
                    deferred += 1
                    continue
                todo.append((mtime_ns, source, sid, path, rel))
    todo.sort()  # oldest first: the backlog is the wasting asset
    return todo, deferred


def _estimate(todo):
    """Rough cost preview so 'import my history' is never a surprise."""
    chars = 0
    for _m, source, _sid, path, rel in todo:
        try:
            chars += min(os.path.getsize(path) // 3, config.MEMORY_MAX_CHARS)
        except OSError:
            pass
    in_tokens = chars / 4 + 700 * len(todo)
    out_tokens = 350 * len(todo)
    return in_tokens, out_tokens, {
        "gpt-5-nano ($0.05/$0.40 per M)": (in_tokens * .05 + out_tokens * .40) / 1e6,
        "haiku 4.5 ($1/$5 per M)": (in_tokens * 1.0 + out_tokens * 5.0) / 1e6,
    }


def _distill_one(engine, mtime_ns, source, sid, path, rel):
    """Worker-thread unit: parse + LLM call. Returns (record, facts) — no DB access;
    all SQLite writes happen on the main thread."""
    base = dict(session_id=sid, source=source, rel_path=rel,
                source_updated_ns=mtime_ns)
    t0 = time.time()
    try:
        s = parsers.parse(source, path, rel)
        base.update(project=s.project, git_branch=s.git_branch,
                    started_at=s.started_at, ended_at=s.ended_at,
                    n_messages=len(s.messages), n_chars=s.total_chars)
        if s.user_messages < 2 or s.user_chars < 200:
            first = next((t for r, t in s.messages if r == "user"), "")
            base.update(status="trivial", summary=redact(first[:300]))
            return base, "", 0.0
        transcript = render_transcript(s, config.MEMORY_MAX_CHARS)
        prompt = PROMPT % dict(source=source, project=s.project or "?",
                               branch=s.git_branch or "?",
                               started=s.started_at or "?",
                               transcript=transcript)
        mem, parse_err = parse_reply(engine.ask(prompt))
        base.update(status="ok", raw_memory=json.dumps(mem, ensure_ascii=False),
                    summary=mem.get("summary") or "",
                    title=(mem.get("title") or s.title or "")[:200],
                    engine=engine.kind, model=getattr(engine, "model", None),
                    error="reply was not clean JSON" if parse_err else None)
        return base, facts_text(mem), time.time() - t0
    except Exception as e:  # long unattended runs must survive any single bad file
        base.update(status="error", error=str(e)[:500] or repr(e)[:500])
        return base, "", time.time() - t0


def ingest(engine_name=None, model=None, limit=None, min_idle_hours=None,
           dry_run=False, retry_errors=False, no_archive=False, workers=None,
           verbose=True):
    """Archive + distill pending sessions. Returns (exit_code, stats dict).

    verbose=False is the background mode used inside the Glance app: no per-session
    chatter, caller decides what (if anything) to tell the user.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def say(*a):
        if verbose:
            print(*a)

    engine_name = settings.effective("engine", engine_name, "GLANCE_MEMORY_ENGINE",
                                     config.MEMORY_ENGINE)
    model = settings.effective("model", model, "GLANCE_MEMORY_MODEL",
                               config.MEMORY_MODEL)
    workers = int(settings.effective("workers", workers, "GLANCE_MEMORY_WORKERS",
                                     config.MEMORY_WORKERS))

    db = store.connect()
    if not no_archive:
        say("📥 archiving new transcripts…")
        stats = archiver.run(db, quiet=not verbose)
        say(archiver.report(stats))
    todo, deferred = _pending(
        db, config.MEMORY_MIN_IDLE_HOURS if min_idle_hours is None else min_idle_hours,
        retry_errors)
    stats = dict(done=0, trivial=0, errors=0, deferred=deferred, aborted=False,
                 pending=len(todo))
    if deferred:
        say("   (%d active session(s) deferred — still being written)" % deferred)
    if not todo:
        say("✅ memory is up to date — nothing to distill.")
        return 0, stats

    if dry_run:
        in_tok, out_tok, costs = _estimate(todo)
        say("🔎 %d session(s) pending, ~%.1fM prompt tokens" % (len(todo), in_tok / 1e6))
        for label, usd in costs.items():
            say("   est. %-28s $%.2f" % (label, usd))
        say("   (subscription engines: capped at %d/run, uses your plan's quota)"
            % config.MEMORY_SUBSCRIPTION_LIMIT)
        return 0, stats

    engine = engines.pick(engine_name, model)
    if engine.kind in ("codex", "claude") and limit is None:
        limit = config.MEMORY_SUBSCRIPTION_LIMIT
        say("⚠️  distilling on your %s subscription — capped at %d sessions/run "
            "(--limit N to override, 0 = everything)" % (engine.kind, limit))
    if limit:
        todo = todo[:limit]
    say("🧠 distilling %d session(s) via %s · %d worker(s)" %
        (len(todo), engine.describe(), workers))

    done = trivial = errors = consecutive = 0
    aborted = False
    pool = ThreadPoolExecutor(max_workers=workers)
    futures = [pool.submit(_distill_one, engine, *t) for t in todo]
    try:
        for i, fut in enumerate(as_completed(futures), 1):
            base, facts, secs = fut.result()
            store.upsert_stage1(db, base, facts)
            status = base["status"]
            if status == "ok":
                done += 1
                consecutive = 0
                say("   [%d/%d] %s %s — ok (%.1fs) %s" % (
                    i, len(todo), base["source"], (base.get("started_at") or "")[:10],
                    secs, (base.get("title") or "")[:60]))
            elif status == "trivial":
                trivial += 1
                consecutive = 0
            else:
                errors += 1
                consecutive += 1
                say("   [%d/%d] %s — ❌ %s" % (i, len(todo), base["session_id"],
                                               (base.get("error") or "")[:160]))
                # Circuit breaker: a burst of consecutive failures almost always
                # means the subscription window is exhausted — stop burning it.
                if consecutive >= 8:
                    aborted = True
                    say("🛑 %d consecutive failures (rate limit?) — stopping; "
                        "resume later with: python -m memory ingest --retry-errors"
                        % consecutive)
                    pool.shutdown(wait=False, cancel_futures=True)
                    break
            if i % 25 == 0:
                say("   — progress: %d/%d (ok %d · trivial %d · errors %d)" %
                    (i, len(todo), done, trivial, errors))
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    say("%s distilled %d · trivial %d · errors %d · deferred %d" %
        ("🛑" if aborted else "✅", done, trivial, errors, deferred))
    stats.update(done=done, trivial=trivial, errors=errors, aborted=aborted)
    return (1 if (aborted or errors) else 0), stats
