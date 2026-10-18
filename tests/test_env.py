import os
from pathlib import Path

import pytest

from clipmaker import cli
from clipmaker.env import default_env_file, load_env_file, parse_env
from clipmaker.web import keystore


def _clear(monkeypatch, *names):
    """Unset ``names`` and make monkeypatch restore their original values afterwards."""
    for name in names:
        monkeypatch.setenv(name, "placeholder")
        monkeypatch.delenv(name)


def test_parse_env_handles_comments_quotes_and_export():
    text = (
        "# comment\n"
        "\n"
        "PLAIN=value\n"
        "export EXPORTED=yes\n"
        "DOUBLE=\"with spaces # not a comment\"\n"
        "SINGLE='single'\n"
        "INLINE=abc # trailing comment\n"
        "EMPTY=\n"
        "  SPACED  =  padded  \n"
        "not a valid line\n"
        "1BAD=ignored\n"
    )
    assert parse_env(text) == {
        "PLAIN": "value",
        "EXPORTED": "yes",
        "DOUBLE": "with spaces # not a comment",
        "SINGLE": "single",
        "INLINE": "abc",
        "EMPTY": "",
        "SPACED": "padded",
    }


def test_load_env_file_never_overrides_existing_variables(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("A=from-file\nB=from-file\n", encoding="utf-8")
    environ = {"A": "real"}
    loaded = load_env_file(env_file, environ)
    assert environ == {"A": "real", "B": "from-file"}
    assert loaded == ["B"]  # names only, never values


def test_load_env_file_missing_file_is_a_no_op(tmp_path):
    environ: dict[str, str] = {}
    assert load_env_file(tmp_path / "nope.env", environ) == []
    assert environ == {}


def test_default_env_file_lives_in_the_project_root():
    assert default_env_file() == Path(os.environ["CLIPMAKER_HOME"]) / ".env"


def test_saved_key_takes_precedence_over_dotenv(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("OPENAI_API_KEY=sk-from-dotenv\n", encoding="utf-8")
    settings = tmp_path / "settings.json"
    keystore.write_saved_key(settings, "sk-saved")
    load_env_file(env_file)
    assert os.environ["OPENAI_API_KEY"] == "sk-from-dotenv"
    keystore.apply_saved_key(settings)  # what create_app does at startup
    assert os.environ["OPENAI_API_KEY"] == "sk-saved"


def test_cli_loads_dotenv_at_startup_without_overriding_real_env(monkeypatch, capsys):
    _clear(monkeypatch, "PEXELS_API_KEY", "CLIPMAKER_TEST_REAL")
    monkeypatch.setenv("CLIPMAKER_TEST_REAL", "real")
    (Path(os.environ["CLIPMAKER_HOME"]) / ".env").write_text(
        "PEXELS_API_KEY=px-secret-value\nCLIPMAKER_TEST_REAL=from-dotenv\n", encoding="utf-8"
    )

    def fake_download(*_args, **_kwargs):
        raise RuntimeError("stop here")

    monkeypatch.setattr(cli, "download_video", fake_download)
    assert cli.main(["download", "https://youtu.be/abc"]) == 1
    assert os.environ["PEXELS_API_KEY"] == "px-secret-value"
    assert os.environ["CLIPMAKER_TEST_REAL"] == "real"
    out = capsys.readouterr()
    assert "px-secret-value" not in out.out + out.err


@pytest.mark.parametrize("name", ["OPENAI_API_KEY", "PEXELS_API_KEY", "CLIPMAKER_HOME"])
def test_env_example_documents_every_variable(name):
    example = Path(__file__).resolve().parents[1] / ".env.example"
    assert f"{name}=" in example.read_text(encoding="utf-8")


def test_dotenv_is_gitignored():
    gitignore = Path(__file__).resolve().parents[1] / ".gitignore"
    assert ".env" in gitignore.read_text(encoding="utf-8").split()


def test_model_cache_points_hugging_face_into_the_project(tmp_path, monkeypatch):
    from clipmaker.env import configure_model_cache

    monkeypatch.setenv("CLIPMAKER_HOME", str(tmp_path))
    monkeypatch.delenv("CLIPMAKER_MODELS_DIR", raising=False)
    environ = {"HF_HOME": "/Users/someone/.cache/huggingface"}  # a global cache must not win
    assert configure_model_cache(environ) == tmp_path / "models" / "huggingface"
    assert environ["HF_HOME"] == str(tmp_path / "models" / "huggingface")


def test_main_configures_the_model_cache_before_running(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPMAKER_HOME", str(tmp_path))
    monkeypatch.delenv("CLIPMAKER_MODELS_DIR", raising=False)
    monkeypatch.setenv("HF_HOME", "placeholder")  # restored by monkeypatch afterwards
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert os.environ["HF_HOME"] == str(tmp_path / "models" / "huggingface")
