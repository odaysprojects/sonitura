"""Runtime configuration — everything is overridable via GLANCE_* environment variables."""
import os
import sys

APP_NAME = "Sonitura"


def _version():
    # VERSION sits next to the sources in dev, in the bundle root when frozen.
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(base, "VERSION")) as f:
            return f.read().strip()
    except OSError:
        return "0.0.0-dev"


APP_VERSION = _version()


def _bool(name, default):
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() not in ("0", "false", "no", "off")


# --- Speech-to-text (local, faster-whisper) ---
# "base.en" is fast and accurate for English; try "small" or "large-v3-turbo" for other
# languages or higher accuracy (bigger download, slower).
WHISPER_MODEL = os.environ.get("GLANCE_WHISPER_MODEL", "base.en")
# fast raw dictation has no LLM cleanup pass but speed IS the feature; tiny.en
# measured ~390ms for a 3s utterance vs ~750ms for base.en
FAST_WHISPER_MODEL = os.environ.get("GLANCE_FAST_WHISPER_MODEL", "tiny.en")
SAMPLE_RATE = 16000
MIN_SPEECH_SECONDS = 0.4

# --- LLM backend ---
# "codex"  -> OpenAI Codex CLI, rides your ChatGPT-plan Codex quota (codex login)
# "claude" -> Claude Code CLI, rides your Claude subscription (experimental)
BACKEND = os.environ.get("GLANCE_BACKEND", "codex")
CODEX_BIN = os.environ.get("GLANCE_CODEX_BIN", "codex")
CLAUDE_BIN = os.environ.get("GLANCE_CLAUDE_BIN", "claude")
MODEL = os.environ.get("GLANCE_MODEL")  # None -> backend/account default
REASONING_EFFORT = os.environ.get("GLANCE_REASONING", "low")  # low = snappy voice answers
LLM_TIMEOUT = int(os.environ.get("GLANCE_TIMEOUT", "240"))
# Set GLANCE_CODEX_USER_CONFIG=1 to load your ~/.codex/config.toml (MCP servers, profiles…)
# into every voice query. Off by default: personal MCP servers can add seconds per call.
CODEX_USER_CONFIG = _bool("GLANCE_CODEX_USER_CONFIG", False)

# --- Text-to-speech ---
# "auto" (default): local Kokoro-82M via MLX when available — near-premium
# quality, fully offline; falls back to the best installed `say` voice while
# the model warms or on machines without MLX. "say" forces the old engine.
TTS_ENGINE = os.environ.get("GLANCE_TTS", "auto")  # auto | kokoro | say
TTS_VOICE = os.environ.get("GLANCE_TTS_VOICE", "af_heart")  # kokoro voice
TTS_SPEED = float(os.environ.get("GLANCE_TTS_SPEED", "1.05"))
KOKORO_MODEL = os.environ.get("GLANCE_KOKORO_MODEL", "prince-canuma/Kokoro-82M")
VOICE = os.environ.get("GLANCE_VOICE")  # `say` voice; None -> best installed
SPEECH_RATE = os.environ.get("GLANCE_SPEECH_RATE")  # say words/min, e.g. "200"

# --- Pointer overlay ---
POINTER = _bool("GLANCE_POINTER", True)

# --- Status card (the "is it listening?" indicator) ---
# A small card with the turning rosette appears while Sonitura listens,
# composes, speaks, or works the screen. GLANCE_INDICATOR=0 hides it;
# GLANCE_INDICATOR_POS picks the corner: top-right (default), top-left,
# bottom-right, bottom-left (tr/tl/br/bl also accepted).
INDICATOR = _bool("GLANCE_INDICATOR", True)
_POS_ALIASES = {"tr": "top-right", "tl": "top-left",
                "br": "bottom-right", "bl": "bottom-left"}
_pos = os.environ.get("GLANCE_INDICATOR_POS", "top-right").strip().lower()
INDICATOR_POS = _POS_ALIASES.get(_pos, _pos)
if INDICATOR_POS not in _POS_ALIASES.values():
    INDICATOR_POS = "top-right"

# --- Voice-intent routing in assistant mode ---
# "agent, <task>"  -> screen-control agent: clicks and types on your actual screen
# "code, <task>"   -> coding agent with write access limited to AGENT_WORKSPACE
# "type/write …"   -> typed into the frontmost app instead of spoken back
AGENT_TRIGGERS = ("hey agent", "agent")
CODE_TRIGGERS = ("hey coder", "coder", "code")
TYPE_TRIGGERS = ("type", "dictate", "write")
AGENT_MAX_STEPS = int(os.environ.get("GLANCE_AGENT_MAX_STEPS", "8"))
DRY_RUN = _bool("GLANCE_DRY_RUN", False)  # print screen-control actions, don't do them
_ws_env = os.environ.get("GLANCE_AGENT_WORKSPACE")
_ws_old = os.path.expanduser("~/GlanceWorkspace")   # pre-rename installs keep theirs
AGENT_WORKSPACE = os.path.expanduser(
    _ws_env if _ws_env else (_ws_old if os.path.isdir(_ws_old) else "~/SonituraWorkspace"))

# --- Fast dictation (hold right-Cmd) ---
FAST_MIN_HOLD_SECONDS = 0.35

# --- Internal state (screenshots, backend output files) ---
# New installs live in ~/.sonitura; existing ~/.glance installs keep their data.
def _default_state_dir():
    new = os.path.expanduser("~/.sonitura")
    old = os.path.expanduser("~/.glance")
    return old if (os.path.isdir(old) and not os.path.isdir(new)) else new


STATE_DIR = _default_state_dir()

# --- Memory / personalization (preview: archiver + stage-1 ingestion) ---
# Verbatim transcript archive + distilled per-session records live under STATE_DIR:
#   ~/.glance/archive/{claude,codex}/...   and   ~/.glance/memory.sqlite
# Engine for distillation: "auto" picks api-key > codex login > claude CLI.
MEMORY_ENGINE = os.environ.get("GLANCE_MEMORY_ENGINE", "auto")  # auto|api|codex|claude
MEMORY_MODEL = os.environ.get("GLANCE_MEMORY_MODEL")  # None -> engine default
MEMORY_API_BASE = os.environ.get("GLANCE_MEMORY_API_BASE", "https://api.openai.com/v1")
MEMORY_API_KEY = os.environ.get("GLANCE_MEMORY_API_KEY") or os.environ.get("OPENAI_API_KEY")
MEMORY_MAX_CHARS = int(os.environ.get("GLANCE_MEMORY_MAX_CHARS", "32000"))
# Sessions touched more recently than this are considered still active and skipped.
MEMORY_MIN_IDLE_HOURS = float(os.environ.get("GLANCE_MEMORY_MIN_IDLE_HOURS", "2"))
# Per-run cap when distilling on a subscription (codex/claude) so background work
# never eats the rate limits you need for real work. API/local engines: uncapped.
# Override per run with --limit N (0 = unlimited).
MEMORY_SUBSCRIPTION_LIMIT = int(os.environ.get("GLANCE_MEMORY_SUBSCRIPTION_LIMIT", "25"))
MEMORY_REASONING = os.environ.get("GLANCE_MEMORY_REASONING", "low")
MEMORY_WORKERS = int(os.environ.get("GLANCE_MEMORY_WORKERS", "4"))
