#!/bin/bash
# Launcher: builds the web UI if needed, starts the server and opens the browser.
# Double-click in Finder, or drag it to the Dock / Desktop as a shortcut.

cd "$(dirname "$0")" || exit 1
source scripts/_common.sh

HOST="127.0.0.1"
PORT="8000"
URL="http://$HOST:$PORT"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is not installed. See https://docs.astral.sh/uv/" >&2
  read -r -p "Press Enter to close..."
  exit 1
fi

ensure_venv || { read -r -p "Python setup failed. Press Enter to close..."; exit 1; }

if [ ! -f web/dist/index.html ]; then
  echo "Building the web UI (first run)..."
  (cd web && npm install && npm run build) || {
    echo "Frontend build failed." >&2
    read -r -p "Press Enter to close..."
    exit 1
  }
fi

# Open the browser once the server answers.
(
  for _ in $(seq 1 60); do
    if curl -s -o /dev/null "$URL"; then
      open "$URL"
      exit 0
    fi
    sleep 0.5
  done
) &

echo "Clip Maker running at $URL (Ctrl+C to stop)"
exec uv run clipmaker serve --host "$HOST" --port "$PORT"
