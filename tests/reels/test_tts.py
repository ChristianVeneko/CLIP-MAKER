import wave
from types import SimpleNamespace

import pytest

from clipmaker.reels import tts


class FakeSpeech:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(content=b"ID3fake-mp3")


def test_synthesize_calls_openai_tts_and_writes_audio(tmp_path):
    speech = FakeSpeech()
    client = SimpleNamespace(audio=SimpleNamespace(speech=speech))
    out = tts.synthesize("Hola mundo", "coral", tmp_path / "voice.mp3", language="es", client=client)
    assert out.read_bytes() == b"ID3fake-mp3"
    call = speech.calls[0]
    assert call["model"] == tts.TTS_MODEL and call["voice"] == "coral" and call["input"] == "Hola mundo"
    assert call["response_format"] == "mp3" and "Spanish" in call["instructions"]


def test_synthesize_rejects_unknown_voice_and_empty_text(tmp_path):
    client = SimpleNamespace(audio=SimpleNamespace(speech=FakeSpeech()))
    with pytest.raises(ValueError):
        tts.synthesize("hola", "darth", tmp_path / "v.mp3", client=client)
    with pytest.raises(ValueError):
        tts.synthesize("  ", "coral", tmp_path / "v.mp3", client=client)


def test_synthesize_without_key_is_explicit(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        tts.synthesize("hola", "coral", tmp_path / "v.mp3")


def test_to_wav_command():
    cmd = tts.to_wav_command("ffmpeg", "in.mp3", "out.wav")
    assert cmd[0] == "ffmpeg" and cmd[-1] == "out.wav"
    assert ["-ac", "1"] == cmd[cmd.index("-ac") : cmd.index("-ac") + 2]
    assert "pcm_s16le" in cmd and "48000" in cmd


def test_wav_duration(tmp_path):
    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)  # noqa: B018
        w.writeframes(b"\x00\x00" * 12000)
    assert tts.wav_duration(path) == pytest.approx(1.5)
