"""LLM backends driven through official CLIs, so usage rides your existing subscriptions.

Primary backend: the OpenAI Codex CLI (`codex exec`), authenticated with `codex login`
(ChatGPT account). Every request goes through the official binary exactly as OpenAI
ships it — this app never reads or replays the raw token in ~/.codex/auth.json.

Experimental backend: the Claude Code CLI (`claude -p`) for Claude subscriptions.
"""
import os
import shutil
import subprocess

import config


class BackendError(RuntimeError):
    pass


def get_backend():
    if config.BACKEND == "claude":
        return ClaudeBackend()
    return CodexBackend()


class CodexBackend:
    name = "codex"

    def __init__(self):
        self.binary = config.CODEX_BIN
        self._empty_cwd = os.path.join(config.STATE_DIR, "empty")
        self._out_file = os.path.join(config.STATE_DIR, "last-message.txt")
        os.makedirs(self._empty_cwd, exist_ok=True)

    def available(self):
        return shutil.which(self.binary) is not None

    def logged_in(self):
        return os.path.exists(os.path.expanduser("~/.codex/auth.json"))

    def ask(self, prompt, image=None, agent_dir=None, schema_file=None):
        """One-shot request. Read-only sandbox unless agent_dir grants write access there."""
        cmd = [self.binary, "exec", "--skip-git-repo-check", "--ephemeral",
               "--color", "never", "-o", self._out_file,
               # codex's bundled browser/computer plugins inject a ~20k-token skill
               # prompt per call and can't act in headless exec mode anyway
               "--disable", "browser_use", "--disable", "computer_use"]
        if not config.CODEX_USER_CONFIG:
            cmd.append("--ignore-user-config")
        if schema_file:
            cmd += ["--output-schema", schema_file]
        if agent_dir:
            cmd += ["-C", agent_dir, "-s", "workspace-write"]
        else:
            cmd += ["-C", self._empty_cwd, "-s", "read-only"]
        if config.MODEL:
            cmd += ["-m", config.MODEL]
        if config.REASONING_EFFORT:
            cmd += ["-c", f"model_reasoning_effort={config.REASONING_EFFORT}"]
        if image:
            cmd += ["-i", image]
        # "--" ends flag parsing: --image is variadic and would swallow the prompt.
        cmd += ["--", prompt]

        try:
            os.remove(self._out_file)
        except FileNotFoundError:
            pass
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               timeout=config.LLM_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise BackendError(f"codex timed out after {config.LLM_TIMEOUT}s")
        if r.returncode != 0:
            detail = (r.stderr or r.stdout or "").strip().splitlines()
            raise BackendError(
                "codex failed: " + (detail[-1] if detail else f"exit {r.returncode}"))
        text = ""
        try:
            with open(self._out_file) as f:
                text = f.read().strip()
        except FileNotFoundError:
            pass
        return text or r.stdout.strip()


class ClaudeBackend:
    """Experimental: rides a Claude subscription through the official Claude Code CLI."""

    name = "claude"

    def __init__(self):
        self.binary = config.CLAUDE_BIN
        self._empty_cwd = os.path.join(config.STATE_DIR, "empty")
        os.makedirs(self._empty_cwd, exist_ok=True)

    def available(self):
        return shutil.which(self.binary) is not None

    def logged_in(self):
        return True  # the claude CLI reports auth problems itself

    def ask(self, prompt, image=None, agent_dir=None, schema_file=None):
        if schema_file:
            with open(schema_file) as f:
                prompt += ("\n\nReply with ONLY a raw JSON object matching this "
                           "schema, no code fences:\n" + f.read())
        cmd = [self.binary, "-p", "--output-format", "text"]
        if agent_dir:
            cmd += ["--allowedTools", "Read,Edit,Write,Bash",
                    "--permission-mode", "acceptEdits"]
        else:
            cmd += ["--allowedTools", "Read"]
        if config.MODEL:
            cmd += ["--model", config.MODEL]
        if image:
            prompt = (f"First use the Read tool on {image} — a screenshot of my "
                      f"screen — then follow the instructions below.\n\n{prompt}")
        cmd.append(prompt)
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               timeout=config.LLM_TIMEOUT,
                               cwd=agent_dir or self._empty_cwd)
        except subprocess.TimeoutExpired:
            raise BackendError(f"claude timed out after {config.LLM_TIMEOUT}s")
        if r.returncode != 0:
            detail = (r.stderr or r.stdout or "").strip().splitlines()
            raise BackendError(
                "claude failed: " + (detail[-1] if detail else f"exit {r.returncode}"))
        return r.stdout.strip()
