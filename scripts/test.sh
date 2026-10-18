#!/usr/bin/env bash
# Run every test suite: backend (pytest, extra args are passed through) and frontend (vitest + tsc).
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

require uv "See https://docs.astral.sh/uv/"
ensure_venv
require npm "Install Node.js 20+ (e.g. brew install node)."

echo "[test] backend: pytest"
(cd "$ROOT" && uv run pytest -q "$@")

ensure_web_deps
echo "[test] frontend: vitest"
(cd "$ROOT/web" && npx vitest run)
echo "[test] frontend: tsc"
(cd "$ROOT/web" && npx tsc --noEmit)
echo "[test] all suites passed."
