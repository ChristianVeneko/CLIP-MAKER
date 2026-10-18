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

# Install the frontend dependencies when web/node_modules is missing.
ensure_web_deps() {
  if [ ! -d "$ROOT/web/node_modules" ]; then
    echo "[web] installing frontend dependencies..."
    (cd "$ROOT/web" && npm ci)
  fi
}
