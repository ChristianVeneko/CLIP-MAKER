#!/usr/bin/env bash
# Install backend (uv) and frontend (npm) dependencies.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

require uv "See https://docs.astral.sh/uv/"
require npm "Install Node.js 20+ (e.g. brew install node)."
command -v ffmpeg >/dev/null 2>&1 || echo "warning: ffmpeg is not on PATH (needed to decode audio): brew install ffmpeg" >&2

echo "[install] Python dependencies (uv sync --all-groups)..."
(cd "$ROOT" && uv sync --all-groups)

echo "[install] frontend dependencies (npm ci)..."
(cd "$ROOT/web" && npm ci)

if [ ! -f "$ROOT/.env" ]; then
  echo "[install] optional: cp .env.example .env and fill in your API keys (or set the OpenAI key from the web UI)."
fi
echo "[install] done."
