"""Parse Claude Code and Codex CLI transcript JSONL into a normalized Session.

Both formats drift between CLI versions, so parsing is deliberately lenient: unknown
record types are ignored, bad lines are counted rather than fatal, and only what
humans actually said (user/assistant text) is kept — tool calls, tool results,
snapshots, sidechains, and injected environment blocks are dropped. That filtering
is what makes distillation cheap: it discards ~90% of transcript bytes.
"""
import json
import os
import re


class Session:
    def __init__(self, source, rel_path):
        self.source = source
        self.rel_path = rel_path
        stem = os.path.splitext(os.path.basename(rel_path))[0]
        self.session_id = "%s:%s" % (source, stem)
        self.project = None
        self.git_branch = None
        self.title = None
        self.started_at = None
        self.ended_at = None
        self.messages = []  # [(role, text)]
        self.parse_errors = 0

    @property
    def user_chars(self):
        return sum(len(t) for r, t in self.messages if r == "user")

    @property
    def user_messages(self):
        return sum(1 for r, t in self.messages if r == "user")

    @property
    def total_chars(self):
        return sum(len(t) for _r, t in self.messages)


_CLAUDE_USER_NOISE = ("caveat:", "<command-name>", "<local-command-", "<system-reminder>",
                      "[request interrupted")
_CODEX_NOISE = ("<user_instructions>", "<environment_context>", "<permissions",
                "<turn_context", "# agents.md", "<system-", "<user_shell")


def _text_from_blocks(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            b.get("text", "") for b in content
            if isinstance(b, dict) and b.get("type") == "text").strip()
    return ""


def parse_claude(path, rel_path):
    s = Session("claude", rel_path)
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                s.parse_errors += 1
                continue
            t = obj.get("type")
            if t == "ai-title":
                s.title = obj.get("aiTitle") or s.title
                continue
            if t not in ("user", "assistant"):
                continue
            if obj.get("isMeta") or obj.get("isSidechain"):
                continue
            s.project = obj.get("cwd") or s.project
            s.git_branch = obj.get("gitBranch") or s.git_branch
            ts = obj.get("timestamp")
            if ts:
                s.started_at = s.started_at or ts
                s.ended_at = ts
            text = _text_from_blocks((obj.get("message") or {}).get("content"))
            text = text.strip()
            if not text:
                continue
            if t == "user":
                low = text.lower()
                if any(low.startswith(n) or n in low[:400] for n in _CLAUDE_USER_NOISE):
                    continue
            s.messages.append((t, text))
    return s


def parse_codex(path, rel_path):
    s = Session("codex", rel_path)
    resp, events = [], []

    def clean(text):
        text = (text or "").strip()
        if not text:
            return None
        if any(text.lower().startswith(n) for n in _CODEX_NOISE):
            return None
        return text

    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                s.parse_errors += 1
                continue
            t = obj.get("type")
            p = obj.get("payload") or {}
            if t == "session_meta":
                s.started_at = p.get("timestamp") or s.started_at
                s.project = p.get("cwd") or s.project
                git = p.get("git") or {}
                s.git_branch = git.get("branch") or s.git_branch
            elif t == "response_item" and p.get("type") == "message":
                role = p.get("role")
                if role not in ("user", "assistant"):
                    continue
                parts = p.get("content") or []
                text = clean("\n".join(
                    c.get("text", "") for c in parts
                    if isinstance(c, dict)
                    and c.get("type") in ("input_text", "output_text", "text")))
                if text:
                    resp.append((role, text))
            elif t == "event_msg" and p.get("type") in ("user_message", "agent_message"):
                role = "user" if p["type"] == "user_message" else "assistant"
                text = clean(p.get("message"))
                if text:
                    events.append((role, text))
    # response_item is the canonical stream; event_msg duplicates it on newer CLIs,
    # but very old rollouts only have events.
    s.messages = resp if resp else events
    if not s.ended_at:
        m = re.match(r"rollout-(\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2})", os.path.basename(path))
        if m:
            s.ended_at = m.group(1)
    return s


def parse(source, path, rel_path):
    return parse_claude(path, rel_path) if source == "claude" else parse_codex(path, rel_path)


def ingestible(source, rel_path):
    """Top-level session transcripts only — subagent/tool spill files are archived
    for drill-down but not individually distilled."""
    parts = rel_path.split(os.sep)
    return not any(p in ("subagents", "tool-results") for p in parts)
