"""Local persistence of the OpenAI API key (single-user app).

The key is stored in a JSON settings file with owner-only permissions and mirrored into
``os.environ["OPENAI_API_KEY"]`` so the pipeline picks it up without a restart. Nothing here logs
or returns the full key.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

ENV_VAR = "OPENAI_API_KEY"
_FIELD = "openai_api_key"
_FORMAT = re.compile(r"^sk-[^\s]+$")


def validate_key(raw: str) -> str:
    """Return the trimmed key or raise ``ValueError`` with a message that never echoes the input."""
    key = (raw or "").strip()
    if not key:
        raise ValueError("The API key is empty.")
    if not _FORMAT.match(key):
        raise ValueError("The API key must start with 'sk-' and contain no spaces.")
    return key


def mask_key(key: str | None) -> str:
    """A hint safe to display: only the last four characters."""
    if not key:
        return ""
    return "…" + key[-4:]


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _store(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def read_saved_key(path: Path) -> str | None:
    value = _load(path).get(_FIELD)
    return value if isinstance(value, str) and value else None


def write_saved_key(path: Path, key: str) -> None:
    _store(path, {**_load(path), _FIELD: key})


def clear_saved_key(path: Path) -> None:
    if not path.exists():
        return
    data = _load(path)
    data.pop(_FIELD, None)
    _store(path, data)


def apply_saved_key(path: Path) -> None:
    """Startup hook: a saved key overrides any ``OPENAI_API_KEY`` already in the environment."""
    key = read_saved_key(path)
    if key:
        os.environ[ENV_VAR] = key
