"""Narration with OpenAI text-to-speech (isolated call) and small audio helpers."""

from __future__ import annotations

import os
import subprocess
import wave
from pathlib import Path

from ..selection import language_name

TTS_MODEL = "gpt-4o-mini-tts"
VOICES = ("alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer", "verse")
DEFAULT_VOICE = "coral"
MAX_TTS_CHARS = 4096  # API limit per request


def tts_instructions(language: str) -> str:
    lang = language_name(language) or "Spanish"
    return (
        f"Speak in {lang}. Energetic, clear short-form video narrator: confident, warm, "
        "slightly fast pace, natural pauses between sentences."
    )


def _client():
    from openai import OpenAI

    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set. Reels need OpenAI for the script and the voice.")
    return OpenAI()


def synthesize(
    text: str, voice: str, out_path: Path, language: str = "es", model: str = TTS_MODEL, client=None
) -> Path:
    """Write the narration of ``text`` as mp3 to ``out_path``."""
    if voice not in VOICES:
        raise ValueError(f"Unknown voice '{voice}'. Available: {', '.join(VOICES)}")
    text = " ".join(text.split())
    if not text:
        raise ValueError("Nothing to narrate.")
    if len(text) > MAX_TTS_CHARS:
        raise ValueError("The script is too long for one narration.")
    client = client or _client()
    response = client.audio.speech.create(
        model=model, voice=voice, input=text, instructions=tts_instructions(language), response_format="mp3"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(response.content)
    return out_path


def to_wav_command(ffmpeg: str, source: str, output: str) -> list[str]:
    """Decode to 48 kHz mono PCM: a clean header for duration probing and whisper."""
    return [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-nostats", "-y", "-i", source,
        "-vn", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", output,
    ]  # fmt: skip


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def synthesize_wav(text: str, voice: str, out_wav: Path, language: str = "es") -> Path:
    """Narrate with OpenAI and decode the mp3 to ``out_wav``."""
    from ..render import find_ffmpeg

    mp3 = out_wav.with_suffix(".mp3")
    synthesize(text, voice, mp3, language)
    subprocess.run(to_wav_command(find_ffmpeg(), str(mp3), str(out_wav)), check=True, capture_output=True)
    return out_wav
