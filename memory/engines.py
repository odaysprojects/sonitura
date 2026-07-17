"""Distillation engines — the same bring-your-own-intelligence rule as the voice loop.

"api"    any OpenAI-compatible chat endpoint (OpenAI, Ollama, LM Studio, OpenRouter…).
         Cheapest path for the backlog (gpt-5-nano batch ≈ <$1 for a year of history).
"codex"  official Codex CLI on the user's ChatGPT plan. Shares the plan's rate limits,
         so runs are capped (config.MEMORY_SUBSCRIPTION_LIMIT) — same reason OpenAI
         quota-gates its own native memories feature.
"claude" official Claude Code CLI on the user's Claude subscription. Same cap.

Never reads tokens or auth files; subscription engines only shell out to the
unmodified official binaries under the user's own login.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

import config


class EngineError(RuntimeError):
    pass


class ApiEngine:
    kind = "api"

    def __init__(self, model=None):
        self.base = config.MEMORY_API_BASE.rstrip("/")
        self.key = config.MEMORY_API_KEY
        self.model = model or config.MEMORY_MODEL or "gpt-5-nano"

    def describe(self):
        return "api %s (%s)" % (self.model, self.base)

    def ask(self, prompt):
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
        }).encode()
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        last = None
        for attempt in (1, 2):
            req = urllib.request.Request(
                self.base + "/chat/completions", data=body, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=config.LLM_TIMEOUT) as resp:
                    data = json.loads(resp.read().decode())
                return data["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")[:300]
                last = "HTTP %s: %s" % (e.code, detail)
                if e.code in (429, 500, 502, 503) and attempt == 1:
                    time.sleep(5)
                    continue
                break
            except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
                last = repr(e)
                if attempt == 1:
                    time.sleep(5)
        raise EngineError("api call failed: %s" % last)


class CodexEngine:
    kind = "codex"

    def __init__(self, model=None):
        self.binary = config.CODEX_BIN
        self.model = model or config.MEMORY_MODEL
        self._cwd = os.path.join(config.STATE_DIR, "empty")
        os.makedirs(self._cwd, exist_ok=True)

    def describe(self):
        return "codex exec (%s)" % (self.model or "account default")

    def ask(self, prompt):
        out = tempfile.NamedTemporaryFile(
            dir=config.STATE_DIR, suffix=".txt", delete=False)
        out.close()
        cmd = [self.binary, "exec", "--skip-git-repo-check", "--ephemeral",
               "--ignore-user-config", "--color", "never",
               "-C", self._cwd, "-s", "read-only", "-o", out.name,
               "-c", "model_reasoning_effort=%s" % config.MEMORY_REASONING]
        if self.model:
            cmd += ["-m", self.model]
        cmd.append("-")  # prompt on stdin: transcripts overflow argv limits
        try:
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                               timeout=config.LLM_TIMEOUT)
            if r.returncode != 0:
                detail = (r.stderr or r.stdout or "").strip().splitlines()
                raise EngineError("codex failed: " +
                                  (detail[-1] if detail else "exit %d" % r.returncode))
            with open(out.name) as f:
                text = f.read().strip()
            return text or r.stdout.strip()
        except subprocess.TimeoutExpired:
            raise EngineError("codex timed out after %ss" % config.LLM_TIMEOUT)
        finally:
            try:
                os.remove(out.name)
            except OSError:
                pass


class ClaudeEngine:
    kind = "claude"

    def __init__(self, model=None):
        self.binary = config.CLAUDE_BIN
        self.model = model or config.MEMORY_MODEL or "haiku"

    def describe(self):
        return "claude -p (%s)" % self.model

    def ask(self, prompt):
        cmd = [self.binary, "-p", "--output-format", "text",
               "--model", self.model, "--allowedTools", "Read"]
        try:
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                               timeout=config.LLM_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise EngineError("claude timed out after %ss" % config.LLM_TIMEOUT)
        if r.returncode != 0:
            detail = (r.stderr or r.stdout or "").strip().splitlines()
            raise EngineError("claude failed: " +
                              (detail[-1] if detail else "exit %d" % r.returncode))
        return r.stdout.strip()


def pick(name=None, model=None):
    name = name or config.MEMORY_ENGINE
    if name == "api":
        return ApiEngine(model)
    if name == "codex":
        return CodexEngine(model)
    if name == "claude":
        return ClaudeEngine(model)
    if name == "auto":
        if config.MEMORY_API_KEY:
            return ApiEngine(model)
        if os.path.exists(os.path.expanduser("~/.codex/auth.json")):
            return CodexEngine(model)
        if shutil.which(config.CLAUDE_BIN):
            return ClaudeEngine(model)
        raise EngineError(
            "no distillation engine available — set GLANCE_MEMORY_API_KEY / "
            "OPENAI_API_KEY, or run `codex login`, or install the claude CLI")
    raise EngineError("unknown engine %r (use auto|api|codex|claude)" % name)
