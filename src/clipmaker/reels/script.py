"""Reel scripts: schema, validation, prompt and the (isolated) OpenAI call."""

from __future__ import annotations

import os
import re

from pydantic import BaseModel, Field, model_validator

from ..selection import language_name

MIN_BEATS, MAX_BEATS = 3, 5
MIN_SECONDS, MAX_SECONDS = 25, 40
WORDS_PER_SECOND = 2.5  # typical TTS narration pace
DURATION_TOLERANCE = 0.2  # the estimate is rough: accept +-20% around the target window
TOPIC_MIN, TOPIC_MAX = 3, 200
MAX_ATTEMPTS = 2


class Beat(BaseModel):
    text: str = Field(description="One or two spoken sentences for this beat")
    keyword: str = Field(description="2-4 English words describing the visual scene (stock footage search)")
    video_query: str = Field(description="YouTube search for one concrete moment of this beat (who, what, when)")
    photo_query: str = Field(description="Wikimedia Commons search for the beat's main subject")

    @model_validator(mode="before")
    @classmethod
    def _legacy(cls, data):
        """Scripts cached before the web queries existed have no queries: search nothing for them."""
        if isinstance(data, dict):
            data = {"video_query": "", "photo_query": "", **data}
        return data


class ReelScript(BaseModel):
    title: str = Field(description="Short catchy title")
    hook: str = Field(description="Opening line that grabs attention in the first 2 seconds")
    beats: list[Beat] = Field(description=f"{MIN_BEATS}-{MAX_BEATS} beats that develop the topic")
    closing: str = Field(description="Closing line: a payoff or a call to follow")
    hook_video_query: str = Field(description="YouTube search for an iconic moment that opens the video")
    closing_video_query: str = Field(description="YouTube search for a moment that closes the video")

    @model_validator(mode="before")
    @classmethod
    def _legacy(cls, data):
        """Scripts cached before the hook/closing searches existed: use the neighbour beat's search."""
        if isinstance(data, dict):
            data = {"hook_video_query": "", "closing_video_query": "", **data}
        return data


class ScriptBatch(BaseModel):
    scripts: list[ReelScript]


def validate_topic(topic: str) -> str:
    """Collapse whitespace and check the length; raises ``ValueError`` with a readable message."""
    clean = " ".join((topic or "").split())
    if len(clean) < TOPIC_MIN:
        raise ValueError(f"The topic must have at least {TOPIC_MIN} characters.")
    if len(clean) > TOPIC_MAX:
        raise ValueError(f"The topic must have at most {TOPIC_MAX} characters.")
    return clean


def spoken_parts(script: ReelScript) -> list[str]:
    """Spoken segments in order: hook, every beat, closing."""
    return [script.hook, *(b.text for b in script.beats), script.closing]


def spoken_text(script: ReelScript) -> str:
    return " ".join(p.strip() for p in spoken_parts(script) if p.strip())


def word_count(text: str) -> int:
    return len(re.findall(r"\S+", text))


def estimate_seconds(script: ReelScript) -> float:
    return word_count(spoken_text(script)) / WORDS_PER_SECOND


def segment_keywords(script: ReelScript) -> list[str]:
    """Footage keyword per spoken segment; the hook and closing borrow their neighbour beat's."""
    beats = [b.keyword.strip() for b in script.beats]
    if not beats:
        return [script.title] * 2
    return [beats[0], *beats, beats[-1]]


def segment_queries(script: ReelScript) -> list[tuple[str, str]]:
    """(video_query, photo_query) per spoken segment, mapped like :func:`segment_keywords`."""
    beats = [(b.video_query.strip(), b.photo_query.strip()) for b in script.beats]
    if not beats:
        return [(script.title, script.title)] * 2
    hook = (script.hook_video_query.strip() or beats[0][0], beats[0][1])
    closing = (script.closing_video_query.strip() or beats[-1][0], beats[-1][1])
    return [hook, *beats, closing]


def script_problems(script: ReelScript) -> list[str]:
    """Human-readable reasons why a script is unusable (empty list when it is fine)."""
    problems = []
    if not script.title.strip():
        problems.append("empty title")
    if not script.hook.strip():
        problems.append("empty hook")
    if not script.closing.strip():
        problems.append("empty closing")
    if not MIN_BEATS <= len(script.beats) <= MAX_BEATS:
        problems.append(f"needs {MIN_BEATS}-{MAX_BEATS} beats, got {len(script.beats)}")
    if any(not b.text.strip() for b in script.beats):
        problems.append("empty beat text")
    if any(not b.keyword.strip() for b in script.beats):
        problems.append("empty beat keyword")
    seconds = estimate_seconds(script)
    if seconds < MIN_SECONDS * (1 - DURATION_TOLERANCE):
        problems.append(f"too short (~{seconds:.0f} s)")
    if seconds > MAX_SECONDS * (1 + DURATION_TOLERANCE):
        problems.append(f"too long (~{seconds:.0f} s)")
    return problems


def build_script_prompt(count: int, language: str) -> str:
    lang = language_name(language) or "Spanish"
    lo, hi = round(MIN_SECONDS * WORDS_PER_SECOND), round(MAX_SECONDS * WORDS_PER_SECOND)
    return (
        "You write scripts for faceless short-form vertical videos (TikTok, Reels, Shorts) narrated by "
        f"a text-to-speech voice. Write {count} different scripts about the user's topic.\n"
        "Rules:\n"
        f"- Spoken language: {lang}. Write title, hook, beats and closing in {lang}.\n"
        f"- Each script is spoken in {MIN_SECONDS}-{MAX_SECONDS} seconds: {lo}-{hi} words in total.\n"
        "- `hook`: one punchy opening line (a bold claim, a question or a surprising fact).\n"
        f"- `beats`: {MIN_BEATS} to {MAX_BEATS} short beats that deliver concrete, accurate facts.\n"
        "- Footage: every beat is illustrated with REAL video found on YouTube, so think like a video editor "
        "and name the people, teams, brands, places, events and dates involved.\n"
        "- `video_query` of each beat: a short YouTube search (3-8 words) for ONE concrete moment that shows the "
        "beat: who, doing what, where or against whom, and the year when it matters. Prefer moments that exist "
        "as short clips (a goal, a celebration, a launch, a famous scene, a reaction), which are often vertical. "
        "Examples: 'Joselu celebración gol Bayern 2024', 'Apollo 11 launch 1969', 'Bad Bunny Coachella 2023 "
        "live', 'orca hunting seal'. Write it in the language the best videos are likely titled in.\n"
        "- `hook_video_query` and `closing_video_query`: the same kind of search for an iconic moment of the "
        "whole topic that opens the video (the most recognisable image) and one that closes it (the payoff, "
        "e.g. a celebration, a trophy lift, a final scene).\n"
        "- `photo_query` of each beat: 1-4 words for a Wikimedia Commons photo of the main subject (a person, "
        "place or object), e.g. 'Joselu', 'Wembley Stadium', 'Saturn V'.\n"
        "- `keyword` of each beat: 2-4 English words describing the visual scene, used for stock footage "
        "(e.g. 'stadium crowd celebrating', 'rocket launch night').\n"
        "- `closing`: a satisfying payoff or a short call to follow.\n"
        "- Plain spoken text only: no emojis, hashtags, stage directions or markdown.\n"
        "- The scripts must not repeat each other's angle."
    )


def _client():
    from openai import OpenAI  # imported lazily so the rest works without a key

    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set. Reels need OpenAI for the script and the voice.")
    return OpenAI()


def generate_scripts(topic: str, count: int, language: str, model: str, client=None) -> list[ReelScript]:
    """Ask OpenAI (Structured Outputs) for ``count`` valid scripts, retrying once for missing ones."""
    client = client or _client()
    topic = validate_topic(topic)
    valid: list[ReelScript] = []
    for _ in range(MAX_ATTEMPTS):
        missing = count - len(valid)
        if missing <= 0:
            break
        response = client.responses.parse(
            model=model,
            input=[
                {"role": "system", "content": build_script_prompt(missing, language)},
                {"role": "user", "content": f"Topic: {topic}"},
            ],
            text_format=ScriptBatch,
        )
        parsed = response.output_parsed
        if parsed is None:
            continue
        valid.extend(s for s in parsed.scripts if not script_problems(s))
    if len(valid) < count:
        raise RuntimeError(f"OpenAI returned only {len(valid)} valid script(s) out of {count}; try again.")
    return valid[:count]
