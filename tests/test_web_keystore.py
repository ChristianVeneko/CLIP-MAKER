import json
import os
import stat

import pytest

from clipmaker.web import keystore

KEY = "sk-test-1234567890abcd"


def test_validate_trims_and_accepts():
    assert keystore.validate_key(f"  {KEY}\n") == KEY


@pytest.mark.parametrize("bad", ["", "   ", "abc123", "sk-", "sk- with space", "sk-a\nb"])
def test_validate_rejects(bad):
    with pytest.raises(ValueError):
        keystore.validate_key(bad)


def test_mask_never_contains_full_key():
    hint = keystore.mask_key(KEY)
    assert hint.endswith("abcd") and KEY not in hint
    assert keystore.mask_key("") == ""


def test_write_read_clear_roundtrip_with_private_permissions(tmp_path):
    path = tmp_path / ".clipmaker" / "settings.json"
    assert keystore.read_saved_key(path) is None
    keystore.write_saved_key(path, KEY)
    assert keystore.read_saved_key(path) == KEY
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    keystore.clear_saved_key(path)
    assert keystore.read_saved_key(path) is None
    keystore.clear_saved_key(path)  # idempotent


def test_write_preserves_other_settings(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"other": 1}))
    keystore.write_saved_key(path, KEY)
    keystore.clear_saved_key(path)
    assert json.loads(path.read_text()) == {"other": 1}


def test_read_tolerates_corrupt_file(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json")
    assert keystore.read_saved_key(path) is None


def test_apply_saved_key_sets_env(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setenv("OPENAI_API_KEY", "sk-from-env")
    keystore.apply_saved_key(path)
    assert os.environ["OPENAI_API_KEY"] == "sk-from-env"  # nothing saved: env untouched
    keystore.write_saved_key(path, KEY)
    keystore.apply_saved_key(path)
    assert os.environ["OPENAI_API_KEY"] == KEY  # saved key overrides
