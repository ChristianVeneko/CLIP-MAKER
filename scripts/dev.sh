#!/usr/bin/env bash
# Development: API on $CLIPMAKER_PORT (default 8000) plus the Vite dev server with hot reload
# (http://localhost:5173, proxies /api to the backend). Ctrl+C stops both.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

require uv "See https://docs.astral.sh/uv/"
ensure_venv
require npm "Install Node.js 20+ (e.g. brew install node)."
ensure_web_deps

(cd "$ROOT" && exec uv run clipmaker serve --host "$HOST" --port "$PORT") &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM

export CLIPMAKER_API="http://$HOST:$PORT"
cd "$ROOT/web"
npm run dev
