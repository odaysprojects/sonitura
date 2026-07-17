"""Rescue AI-CLI transcripts into a Sonitura-owned archive before the CLIs prune them.

Claude Code deletes transcripts older than cleanupPeriodDays (default: 30 days!) on
startup, so ~/.claude/projects is a wasting asset. Codex keeps ~/.codex/sessions, but
the copy makes us independent of either CLI's retention policy.

Copies are incremental (size + mtime comparison) and strictly one-way: source trees
are opened read-only and never modified. Growing files (active sessions) are re-copied
whole on the next run.
"""
import os
import shutil

from . import store

SOURCES = (
    ("claude", os.path.expanduser("~/.claude/projects")),
    ("codex", os.path.expanduser("~/.codex/sessions")),
)


def _iter_jsonl(root):
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            if name.endswith(".jsonl"):
                yield os.path.join(dirpath, name)


def run(db, quiet=False):
    """Copy new/changed .jsonl transcripts into the state dir's archive/<source>/…"""
    stats = {}
    for source, root in SOURCES:
        copied = skipped = failed = bytes_copied = 0
        if not os.path.isdir(root):
            stats[source] = dict(copied=0, skipped=0, failed=0, bytes=0, missing=True)
            continue
        for src in _iter_jsonl(root):
            rel = os.path.relpath(src, root)
            try:
                st = os.stat(src)
            except OSError:
                failed += 1
                continue
            row = store.archived_entry(db, source, rel)
            if row and row["mtime_ns"] == st.st_mtime_ns and row["size"] == st.st_size:
                skipped += 1
                continue
            dest = os.path.join(store.ARCHIVE_DIR, source, rel)
            try:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                tmp = dest + ".tmp"
                shutil.copy2(src, tmp)
                os.replace(tmp, dest)  # atomic: readers never see a partial file
                store.record_archived(db, source, rel, src, st.st_size, st.st_mtime_ns)
                copied += 1
                bytes_copied += st.st_size
            except OSError as e:
                failed += 1
                if not quiet:
                    print("   ⚠️  %s: %s" % (rel, e))
        db.commit()
        stats[source] = dict(copied=copied, skipped=skipped, failed=failed,
                             bytes=bytes_copied)
    return stats


def report(stats):
    lines = []
    for source, s in stats.items():
        if s.get("missing"):
            lines.append("   %s: source directory not found (CLI not installed?)" % source)
        else:
            lines.append("   %s: %d copied (%.1f MB), %d unchanged%s" % (
                source, s["copied"], s["bytes"] / 1e6, s["skipped"],
                ", %d failed" % s["failed"] if s["failed"] else ""))
    return "\n".join(lines)
