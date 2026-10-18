#!/usr/bin/env bash
# Production-style local run: one process serves the built UI and the API at
# http://$CLIPMAKER_HOST:$CLIPMAKER_PORT (default http://127.0.0.1:8000).
# Builds web/dist first when it is missing; pass --rebuild to force a fresh build.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

require uv "See https://docs.astral.sh/uv/"
ensure_venv

if [ "${1:-}" = "--rebuild" ] || [ ! -f "$ROOT/web/dist/index.html" ]; then
  "$ROOT/scripts/build.sh"
fi

echo "Clip Maker running at http://$HOST:$PORT (Ctrl+C to stop)"
cd "$ROOT"
exec uv run clipmaker serve --host "$HOST" --port "$PORT"
