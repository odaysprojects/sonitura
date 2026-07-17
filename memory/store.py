"""SQLite store for the memory pipeline — manifest of archived files + distilled records.

Layout mirrors Codex CLI's own memories design: transcripts are the durable source of
truth, everything in this DB is a rebuildable cache (see BLUEPRINT.md, "two-layer law").
"""
import os
import sqlite3
import time

import config

DB_PATH = os.path.join(config.STATE_DIR, "memory.sqlite")
ARCHIVE_DIR = os.path.join(config.STATE_DIR, "archive")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS archived_files (
    source      TEXT NOT NULL,          -- claude | codex
    rel_path    TEXT NOT NULL,          -- path under the source root / archive root
    src_path    TEXT NOT NULL,
    size        INTEGER NOT NULL,
    mtime_ns    INTEGER NOT NULL,
    archived_at INTEGER NOT NULL,
    PRIMARY KEY (source, rel_path)
);
CREATE TABLE IF NOT EXISTS stage1_outputs (
    session_id        TEXT PRIMARY KEY, -- "<source>:<file stem>"
    source            TEXT NOT NULL,
    rel_path          TEXT NOT NULL,
    source_updated_ns INTEGER NOT NULL, -- archive-file mtime when extracted
    project           TEXT,
    git_branch        TEXT,
    title             TEXT,
    started_at        TEXT,
    ended_at          TEXT,
    n_messages        INTEGER,
    n_chars           INTEGER,
    status            TEXT NOT NULL,    -- ok | trivial | error
    raw_memory        TEXT,             -- JSON record from the distiller
    summary           TEXT,
    engine            TEXT,
    model             TEXT,
    generated_at      INTEGER NOT NULL,
    error             TEXT
);
CREATE INDEX IF NOT EXISTS idx_stage1_source_status ON stage1_outputs(source, status);
CREATE VIRTUAL TABLE IF NOT EXISTS stage1_fts USING fts5(
    session_id UNINDEXED, title, summary, facts
);
"""


def connect():
    os.makedirs(config.STATE_DIR, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript(_SCHEMA)
    return db


# --- archive manifest ---

def archived_entry(db, source, rel_path):
    return db.execute(
        "SELECT * FROM archived_files WHERE source=? AND rel_path=?",
        (source, rel_path)).fetchone()


def record_archived(db, source, rel_path, src_path, size, mtime_ns):
    db.execute(
        "INSERT INTO archived_files (source, rel_path, src_path, size, mtime_ns, archived_at)"
        " VALUES (?,?,?,?,?,?)"
        " ON CONFLICT(source, rel_path) DO UPDATE SET"
        "   src_path=excluded.src_path, size=excluded.size,"
        "   mtime_ns=excluded.mtime_ns, archived_at=excluded.archived_at",
        (source, rel_path, src_path, size, mtime_ns, int(time.time())))


# --- stage-1 records ---

def get_stage1(db, session_id):
    return db.execute(
        "SELECT * FROM stage1_outputs WHERE session_id=?", (session_id,)).fetchone()


def upsert_stage1(db, rec, facts_text=""):
    cols = ("session_id", "source", "rel_path", "source_updated_ns", "project",
            "git_branch", "title", "started_at", "ended_at", "n_messages",
            "n_chars", "status", "raw_memory", "summary", "engine", "model",
            "generated_at", "error")
    row = {c: rec.get(c) for c in cols}
    row["generated_at"] = int(time.time())
    db.execute(
        "INSERT INTO stage1_outputs (%s) VALUES (%s)"
        " ON CONFLICT(session_id) DO UPDATE SET %s" % (
            ",".join(cols),
            ",".join("?" * len(cols)),
            ",".join("%s=excluded.%s" % (c, c) for c in cols if c != "session_id")),
        tuple(row[c] for c in cols))
    db.execute("DELETE FROM stage1_fts WHERE session_id=?", (row["session_id"],))
    if row["status"] == "ok":
        db.execute(
            "INSERT INTO stage1_fts (session_id, title, summary, facts) VALUES (?,?,?,?)",
            (row["session_id"], row.get("title") or "", row.get("summary") or "",
             facts_text or ""))
    db.commit()


def search(db, query, limit=8):
    terms = " ".join('"%s"' % t.replace('"', "") for t in query.split() if t)
    if not terms:
        return []
    return db.execute(
        "SELECT s.*, snippet(stage1_fts, 3, '>>', '<<', ' … ', 18) AS hit"
        " FROM stage1_fts f JOIN stage1_outputs s ON s.session_id = f.session_id"
        " WHERE stage1_fts MATCH ? ORDER BY bm25(stage1_fts) LIMIT ?",
        (terms, limit)).fetchall()


def status(db):
    out = {"archived": {}, "stage1": {}, "db_bytes": 0}
    for r in db.execute(
            "SELECT source, COUNT(*) n, SUM(size) bytes FROM archived_files GROUP BY source"):
        out["archived"][r["source"]] = (r["n"], r["bytes"] or 0)
    for r in db.execute(
            "SELECT source, status, COUNT(*) n FROM stage1_outputs GROUP BY source, status"):
        out["stage1"][(r["source"], r["status"])] = r["n"]
    try:
        out["db_bytes"] = os.path.getsize(DB_PATH)
    except OSError:
        pass
    return out
