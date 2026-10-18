#!/usr/bin/env bash
# Build the web UI into web/dist (served by `clipmaker serve`).
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

require npm "Install Node.js 20+ (e.g. brew install node)."
ensure_web_deps
(cd "$ROOT/web" && npm run build)
echo "[build] web UI built in web/dist."
