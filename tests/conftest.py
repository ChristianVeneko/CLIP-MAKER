import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path_factory, monkeypatch):
    """Keep tests away from the real saved settings and restore OPENAI_API_KEY afterwards."""
    monkeypatch.setenv("CLIPMAKER_HOME", str(tmp_path_factory.mktemp("home")))
    monkeypatch.setenv("OPENAI_API_KEY", "placeholder")  # records the original value for restoration
    monkeypatch.delenv("OPENAI_API_KEY")
