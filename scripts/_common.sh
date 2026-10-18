# Shared setup for scripts/*.sh (sourced, not executed).
# Resolves the project root from this file's location, so every script works from any cwd.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

HOST="${CLIPMAKER_HOST:-127.0.0.1}"
PORT="${CLIPMAKER_PORT:-8000}"

die() {
  echo "error: $*" >&2
  exit 1
}

require() {
  command -v "$1" >/dev/null 2>&1 || die "$1 is not installed. $2"
}

# The .venv stores absolute paths, so it breaks when the project folder is moved (e.g. to an
# external disk). Remember where it was built and rebuild it after a move.
ensure_venv() {
  local marker="$ROOT/.venv/.clipmaker-root"
  if [ -d "$ROOT/.venv" ] && [ "$(cat "$marker" 2>/dev/null)" != "$ROOT" ]; then
    echo "[setup] project folder moved: rebuilding the Python environment..."
    rm -rf "$ROOT/.venv"
  fi
  (cd "$ROOT" && uv sync --all-groups --quiet) && echo "$ROOT" > "$marker"
}

# Install the frontend dependencies when web/node_modules is missing.
ensure_web_deps() {
  if [ ! -d "$ROOT/web/node_modules" ]; then
    echo "[web] installing frontend dependencies..."
    (cd "$ROOT/web" && npm ci)
  fi
}
