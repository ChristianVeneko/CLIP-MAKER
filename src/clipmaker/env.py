"""A tiny ``.env`` loader (stdlib only).

Precedence, highest first: the API key saved from the web UI (applied later by the keystore), real
environment variables, then ``.env``. Loading never overrides a variable that is already set and
never prints values.
"""

from __future__ import annotations

import os
import re
from collections.abc import MutableMapping
from pathlib import Path

from .paths import default_models_dir, project_root

_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


def default_env_file() -> Path:
    """``<project root>/.env`` (the root honours a real ``$CLIPMAKER_HOME``)."""
    return project_root() / ".env"


def _value(raw: str) -> str:
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    # unquoted: a " #" starts a trailing comment
    return re.split(r"\s+#", raw, maxsplit=1)[0].strip()


def parse_env(text: str) -> dict[str, str]:
    """``KEY=VALUE`` pairs; blank lines, comments and malformed lines are skipped."""
    result: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _LINE.match(line)
        if match:
            result[match.group(1)] = _value(match.group(2))
    return result


def load_env_file(
    path: Path | None = None, environ: MutableMapping[str, str] | None = None
) -> list[str]:
    """Set variables from ``path`` that are not already set; return their names (never values)."""
    path = path or default_env_file()
    target = os.environ if environ is None else environ
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return []
    loaded = []
    for key, value in parse_env(text).items():
        if key not in target:
            target[key] = value
            loaded.append(key)
    return loaded


def configure_model_cache(environ: MutableMapping[str, str] | None = None) -> Path:
    """Point the Hugging Face cache at ``<models dir>/huggingface`` so whisper models are downloaded
    into (and loaded from) the project, never a global cache. Must run before mlx_whisper is imported."""
    target = os.environ if environ is None else environ
    cache = default_models_dir() / "huggingface"
    target["HF_HOME"] = str(cache)
    return cache
