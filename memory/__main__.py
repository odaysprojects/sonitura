"""CLI for the Glance memory pipeline. Run from the repo root:

  python -m memory setup                guided first-run setup (start here)
  python -m memory archive              copy new transcripts into ~/.glance/archive
  python -m memory ingest [--dry-run]   archive + distill pending sessions
  python -m memory status               corpus / pipeline counts
  python -m memory search "query"       full-text search over distilled memory
  python -m memory show <session_id>    dump one distilled record
"""
import argparse
import json
import sys

from . import archiver, extract, setup, store


def cmd_setup(args):
    return setup.run(assume_defaults=args.defaults)


def cmd_archive(_args):
    db = store.connect()
    print("📥 archiving new transcripts…")
    print(archiver.report(archiver.run(db)))
    return 0


def cmd_ingest(args):
    code, _stats = extract.ingest(engine_name=args.engine, model=args.model,
                                  limit=args.limit, min_idle_hours=args.min_idle_hours,
                                  dry_run=args.dry_run, retry_errors=args.retry_errors,
                                  no_archive=args.no_archive, workers=args.workers)
    return code


def cmd_status(_args):
    db = store.connect()
    st = store.status(db)
    print("archive:")
    for source, (n, size) in sorted(st["archived"].items()):
        print("   %-6s %5d files  %7.1f MB" % (source, n, size / 1e6))
    if not st["archived"]:
        print("   (empty — run: python -m memory archive)")
    print("distilled (stage 1):")
    total = 0
    for (source, status), n in sorted(st["stage1"].items()):
        print("   %-6s %-8s %5d" % (source, status, n))
        total += n
    if not total:
        print("   (none yet — run: python -m memory ingest)")
    print("db: %.1f MB at %s" % (st["db_bytes"] / 1e6, store.DB_PATH))
    return 0


def cmd_search(args):
    db = store.connect()
    rows = store.search(db, " ".join(args.query), limit=args.limit)
    if not rows:
        print("no matches.")
        return 1
    for r in rows:
        print("• [%s] %s — %s" % ((r["started_at"] or "")[:10],
                                  r["title"] or r["session_id"],
                                  r["project"] or ""))
        print("  %s" % (r["summary"] or "")[:300])
        if r["hit"]:
            print("  ↳ %s" % r["hit"])
    return 0


def cmd_show(args):
    db = store.connect()
    row = store.get_stage1(db, args.session_id)
    if row is None:
        print("no such session id: %s" % args.session_id)
        return 1
    rec = dict(row)
    if rec.get("raw_memory"):
        rec["raw_memory"] = json.loads(rec["raw_memory"])
    print(json.dumps(rec, indent=2, ensure_ascii=False))
    return 0


def main():
    p = argparse.ArgumentParser(prog="python -m memory", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    pu = sub.add_parser("setup", help="guided first-run setup (recommended)")
    pu.add_argument("--defaults", action="store_true",
                    help="non-interactive: accept every default")

    sub.add_parser("archive", help="copy new transcripts into the archive")

    pi = sub.add_parser("ingest", help="archive + distill pending sessions")
    pi.add_argument("--engine", choices=("auto", "api", "codex", "claude"),
                    help="distillation engine (default: GLANCE_MEMORY_ENGINE)")
    pi.add_argument("--model", help="model override for the engine")
    pi.add_argument("--limit", type=int, help="max sessions this run (0 = everything)")
    pi.add_argument("--workers", type=int,
                    help="concurrent distillation calls (default: GLANCE_MEMORY_WORKERS)")
    pi.add_argument("--min-idle-hours", type=float,
                    help="skip sessions touched more recently than this")
    pi.add_argument("--dry-run", action="store_true",
                    help="show pending work and cost estimate, make no LLM calls")
    pi.add_argument("--retry-errors", action="store_true",
                    help="retry sessions that previously failed")
    pi.add_argument("--no-archive", action="store_true",
                    help="skip the archive pass")

    sub.add_parser("status", help="corpus / pipeline counts")

    ps = sub.add_parser("search", help="full-text search over distilled memory")
    ps.add_argument("query", nargs="+")
    ps.add_argument("--limit", type=int, default=8)

    pw = sub.add_parser("show", help="dump one distilled record as JSON")
    pw.add_argument("session_id")

    args = p.parse_args()
    return {"setup": cmd_setup, "archive": cmd_archive, "ingest": cmd_ingest,
            "status": cmd_status, "search": cmd_search, "show": cmd_show}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
