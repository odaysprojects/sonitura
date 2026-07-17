"""Persisted memory preferences (~/.glance/memory.json), written by `setup`.

Precedence: CLI flag > GLANCE_MEMORY_* env var > this file > config.py default.
The file is what makes the guided setup stick — a new user answers once and both
the CLI and Sonitura's background refresh honor it from then on.
"""
import json
import os

import config

PATH = os.path.join(config.STATE_DIR, "memory.json")

DEFAULTS = {
    "enabled": False,        # becomes True when setup completes
    "engine": None,          # auto|api|codex|claude
    "model": None,
    "workers": None,
    "auto_ingest": True,     # Glance refreshes memory in the background
    "auto_interval_min": 60,
    "setup_done": False,
}


def load():
    try:
        with open(PATH) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in data.items() if k in DEFAULTS})
    return merged


def save(**updates):
    current = load()
    current.update(updates)
    os.makedirs(config.STATE_DIR, exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(current, f, indent=2)
    os.replace(tmp, PATH)
    return current


def effective(key, cli_value, env_name, fallback):
    """Resolve one setting through the full precedence chain."""
    if cli_value not in (None, ""):
        return cli_value
    if env_name and env_name in os.environ:
        return os.environ[env_name]
    v = load().get(key)
    return v if v not in (None, "") else fallback
