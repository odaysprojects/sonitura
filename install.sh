#!/usr/bin/env bash
# Sonitura installer (terminal edition) — one command, no Xcode, no API key needed.
#
#   curl -fsSL https://raw.githubusercontent.com/SYFT8/sonitura/master/install.sh | bash
#
# Installs into ~/.sonitura/app with its own virtualenv and puts a `sonitura`
# command on your PATH. Re-running updates in place. Nothing is installed
# system-wide except the launcher symlink.
set -euo pipefail

REPO="${SONITURA_REPO:-https://github.com/SYFT8/sonitura}"
DIR="${SONITURA_HOME_APP:-$HOME/.sonitura/app}"

say() { printf '\033[1m%s\033[0m\n' "$*"; }

# --- python 3.11+ ---
PYBIN=""
for c in python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1; then
    v=$("$c" -c 'import sys; print(sys.version_info[0]*100+sys.version_info[1])')
    [ "$v" -ge 311 ] && [ "$v" -lt 400 ] && PYBIN=$(command -v "$c") && break
  fi
done
if [ -z "$PYBIN" ]; then
  echo "Sonitura needs Python 3.11+ — easiest fix:  brew install python@3.12"
  exit 1
fi

# --- fetch or update sources ---
SRC="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
mkdir -p "$DIR"
if [ -n "$SRC" ] && [ -f "$SRC/main.py" ] && [ "$SRC" != "$DIR" ]; then
  say "▸ installing from local checkout: $SRC"
  rsync -a --delete --exclude .venv --exclude .git --exclude .remember \
    --exclude __pycache__ --exclude build --exclude dist "$SRC/" "$DIR/"
elif [ -d "$DIR/.git" ]; then
  say "▸ updating existing install"
  git -C "$DIR" pull --ff-only
elif [ -f "$DIR/main.py" ]; then
  say "▸ existing install found (non-git) — leaving sources as-is"
else
  command -v git >/dev/null 2>&1 || { echo "needs git:  xcode-select --install"; exit 1; }
  say "▸ downloading Sonitura"
  git clone --depth 1 "$REPO" "$DIR"
fi

# --- virtualenv + deps ---
if [ ! -x "$DIR/.venv/bin/python" ]; then
  say "▸ creating virtualenv ($PYBIN)"
  "$PYBIN" -m venv "$DIR/.venv"
fi
say "▸ installing dependencies (first run downloads the speech model later)"
"$DIR/.venv/bin/pip" install -q --upgrade pip
"$DIR/.venv/bin/pip" install -q -r "$DIR/requirements.txt"

# --- launcher on PATH ---
BIN_DIR="/usr/local/bin"
[ -w "$BIN_DIR" ] || BIN_DIR="$HOME/.local/bin"
mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/sonitura" <<EOF
#!/bin/sh
# Sonitura launcher — installed by install.sh
DIR="$DIR"
cd "\$DIR" || exit 1
case "\${1:-}" in
  setup)    shift; exec "\$DIR/.venv/bin/python" -m memory setup "\$@" ;;
  memory)   shift; exec "\$DIR/.venv/bin/python" -m memory "\$@" ;;
  selftest) exec "\$DIR/.venv/bin/python" main.py --selftest ;;
  *)        exec "\$DIR/.venv/bin/python" main.py "\$@" ;;
esac
EOF
chmod +x "$BIN_DIR/sonitura"
case ":$PATH:" in *":$BIN_DIR:"*) PATH_OK=1 ;; *) PATH_OK=0 ;; esac

# --- the brain ---
BRAIN=""
command -v codex >/dev/null 2>&1 && [ -f "$HOME/.codex/auth.json" ] && BRAIN="codex (signed in)"
[ -z "$BRAIN" ] && command -v claude >/dev/null 2>&1 && BRAIN="claude CLI"

say ""
say "✅ Sonitura installed."
echo
if [ -z "$BRAIN" ]; then
  echo "   1. Give it a brain (the subscription you already pay for):"
  echo "        brew install codex && codex login     # sign in with your ChatGPT account"
else
  echo "   1. Brain detected: $BRAIN ✓"
fi
echo "   2. Let it get to know you (guided, ~2 minutes):"
echo "        sonitura setup"
echo "   3. Run it:"
echo "        sonitura"
echo
echo "   First launch: macOS will ask for Microphone, Screen Recording,"
echo "   Accessibility, and Input Monitoring — grant them to your terminal app."
[ "$PATH_OK" = 1 ] || echo "   NOTE: add $BIN_DIR to your PATH to use the 'sonitura' command."
