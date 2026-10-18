"""AI curation of web footage: keep only the candidates that really show each beat.

Searches return look-alikes (another year, a namesake, a talk show about the event); one Structured
Outputs call per reel filters and ranks them. Any failure keeps the uncurated lists, so a reel never
breaks because of the curator.
"""

from __future__ import annotations

import json
import urllib.parse

from pydantic import BaseModel, Field

from .webmedia import WebPhoto, WebVideo


class BeatPick(BaseModel):
    beat: int = Field(description="Beat number, as given")
    videos: list[str] = Field(description="Ids of the video candidates that show this beat, best first")
    photos: list[str] = Field(description="Ids of the photo candidates that show this beat, best first")


class Curation(BaseModel):
    beats: list[BeatPick]


CURATE_PROMPT = (
    "You are the footage researcher of a video editor making a short vertical video about the user's topic. "
    "For each beat you get its narration and candidate YouTube videos (v*) and Wikimedia Commons photos (p*) "
    "found by a search. Keep only the candidates that really show what the beat says: the same people, the "
    "same event and the same year or edition. Reject candidates about another event, edition or year, a "
    "different person with a similar name, whole-season or career compilations, talk shows, podcasts, "
    "reaction videos and news desks with people talking, tutorials, and photos of unrelated people or "
    "places. Rank the kept ones best first: short clips of the exact moment, then official highlights of "
    "the exact event, then other footage of the same subject. Return empty lists when nothing fits; never "
    "invent ids."
)


def photo_title(photo: WebPhoto) -> str:
    name = urllib.parse.unquote(photo.page_url.rsplit("File:", 1)[-1]) if "File:" in photo.page_url else photo.id
    return name.replace("_", " ")


def build_curation_input(
    topic: str, texts: list[str], videos: list[list[WebVideo]], photos: list[list[WebPhoto]]
) -> str:
    beats = []
    for i, text in enumerate(texts):
        beats.append({
            "beat": i, "narration": text,
            "videos": [{"id": f"v{k}", "title": v.title, "channel": v.channel, "seconds": round(v.duration)}
                       for k, v in enumerate(videos[i])],
            "photos": [{"id": f"p{k}", "title": photo_title(p)} for k, p in enumerate(photos[i])],
        })  # fmt: skip
    return json.dumps({"topic": topic, "beats": beats}, ensure_ascii=False)


def apply_curation(
    curation: Curation, videos: list[list[WebVideo]], photos: list[list[WebPhoto]]
) -> tuple[list[list[WebVideo]], list[list[WebPhoto]]]:
    """Filter and reorder each beat's candidates; unknown or repeated ids are ignored."""
    picks = {p.beat: p for p in curation.beats}

    def pick(ids: list[str], prefix: str, pool: list) -> list:
        out, seen = [], set()
        for cid in ids:
            if not cid.startswith(prefix) or not cid[1:].isdigit() or cid in seen:
                continue
            k = int(cid[1:])
            if k < len(pool):
                seen.add(cid)
                out.append(pool[k])
        return out

    kept_videos = [pick(picks[i].videos, "v", vs) if i in picks else [] for i, vs in enumerate(videos)]
    kept_photos = [pick(picks[i].photos, "p", ps) if i in picks else [] for i, ps in enumerate(photos)]
    return kept_videos, kept_photos


def curate_footage(
    topic: str, texts: list[str], videos: list[list[WebVideo]], photos: list[list[WebPhoto]], model: str,
    client=None,
) -> tuple[list[list[WebVideo]], list[list[WebPhoto]]]:
    if not any(videos) and not any(photos):
        return videos, photos
    try:
        if client is None:
            from .script import _client

            client = _client()
        response = client.responses.parse(
            model=model,
            input=[
                {"role": "system", "content": CURATE_PROMPT},
                {"role": "user", "content": build_curation_input(topic, texts, videos, photos)},
            ],
            text_format=Curation,
        )
        parsed = response.output_parsed
    except Exception:  # noqa: BLE001 - the curator is an optional refinement
        return videos, photos
    if parsed is None:
        return videos, photos
    return apply_curation(parsed, videos, photos)
