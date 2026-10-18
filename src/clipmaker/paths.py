"""Default data locations, anchored to the project root instead of the current directory."""

from __future__ import annotations

import os
from pathlib import Path


def project_root() -> Path:
    """``$CLIPMAKER_HOME``, else the directory holding pyproject.toml, else the cwd."""
    env = os.environ.get("CLIPMAKER_HOME")
    if env:
        return Path(env).expanduser()
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    return Path.cwd()


def default_workdir() -> Path:
    return project_root() / "workdir"


def default_output() -> Path:
    return project_root() / "output"


def default_models_dir() -> Path:
    """AI models (whisper) kept inside the project so the folder stays portable."""
    env = os.environ.get("CLIPMAKER_MODELS_DIR")
    return Path(env).expanduser() if env else project_root() / "models"


def default_settings_file() -> Path:
    """Local, git-ignored settings (holds the OpenAI API key; written with 0600 permissions)."""
    return project_root() / ".clipmaker" / "settings.json"
