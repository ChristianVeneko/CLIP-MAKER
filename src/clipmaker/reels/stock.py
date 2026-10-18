"""Pexels stock footage: search, pick vertical files, match clips to beats, cached downloads.

Network access goes through an injectable ``fetch`` so tests never touch the network. The API key
is only sent in the ``Authorization`` header and is never logged or included in reprs.
"""

from __future__ import annotations

import os
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ENV_VAR = "PEXELS_API_KEY"
SEARCH_URL = "https://api.pexels.com/videos/search"
TARGET_HEIGHT = 1920
MAX_SEARCH_BYTES = 5 * 1024 * 1024
MAX_VIDEO_BYTES = 300 * 1024 * 1024
TRUSTED_HOSTS = ("pexels.com", "vimeo.com")

Fetch = Callable[[str, dict, int], bytes]


def pexels_key() -> str | None:
    key = (os.environ.get(ENV_VAR) or "").strip()
    return key or None


@dataclass(frozen=True)
class StockClip:
    id: str
    url: str
    width: int
    height: int
    duration: float
    keyword: str
    page_url: str


def safe_download_url(url: str) -> bool:
    """Only https links on Pexels' own CDN hosts (or the Vimeo hosts it still uses)."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(host == h or host.endswith("." + h) for h in TRUSTED_HOSTS)


def pick_file(files: list[dict]) -> dict | None:
    """The portrait mp4 rendition whose height is closest to 1920 (trusted links only)."""
    portrait = [
        f for f in files
        if f.get("file_type") == "video/mp4" and int(f.get("height") or 0) > int(f.get("width") or 0)
        and safe_download_url(str(f.get("link", "")))
    ]  # fmt: skip
    return min(portrait, key=lambda f: abs(int(f["height"]) - TARGET_HEIGHT), default=None)


def parse_search(payload: dict, keyword: str) -> list[StockClip]:
    out = []
    for v in payload.get("videos", []):
        f = pick_file(v.get("video_files") or [])
        if f is None:
            continue
        out.append(
            StockClip(
                id=f"pexels-{int(v['id'])}", url=f["link"], width=int(f["width"]), height=int(f["height"]),
                duration=float(v.get("duration") or 0), keyword=keyword, page_url=str(v.get("url", "")),
            )
        )  # fmt: skip
    return out


def match_clips(keywords: list[str], candidates: dict[str, list[StockClip]], used: set[str]) -> list[StockClip | None]:
    """One clip per shot keyword, never reusing a clip id in ``used`` (which is updated in place).

    When a keyword runs out, an unused clip from another keyword is borrowed; ``None`` means the
    whole pool is exhausted and the caller must fall back to a generated background.
    """
    out: list[StockClip | None] = []
    for kw in keywords:
        pool = candidates.get(kw, []) + [c for k, cs in candidates.items() if k != kw for c in cs]
        pick = next((c for c in pool if c.id not in used), None)
        if pick is not None:
            used.add(pick.id)
        out.append(pick)
    return out


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Follow redirects only to trusted https hosts, and never carry the API key to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not safe_download_url(newurl):
            raise urllib.error.HTTPError(newurl, code, "Redirect to an untrusted host refused.", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).hostname != urllib.parse.urlsplit(req.full_url).hostname:
            new.remove_header("Authorization")
        return new


_opener = urllib.request.build_opener(SafeRedirectHandler)


def _urllib_fetch(url: str, headers: dict, limit: int) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "clipmaker", **headers})
    with _opener.open(req, timeout=60) as resp:  # noqa: S310 - https-only, checked by callers
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Pexels response is larger than allowed.")
    return data


class PexelsClient:
    def __init__(self, api_key: str, fetch: Fetch | None = None) -> None:
        self._key = api_key
        self._fetch = fetch or _urllib_fetch

    def __repr__(self) -> str:  # never expose the key
        return "PexelsClient(api_key=***)"

    def search(self, keyword: str, per_page: int = 15) -> list[StockClip]:
        query = urllib.parse.urlencode(
            {"query": keyword, "orientation": "portrait", "size": "medium", "per_page": per_page}
        )
        raw = self._fetch(f"{SEARCH_URL}?{query}", {"Authorization": self._key}, MAX_SEARCH_BYTES)
        return parse_search(json.loads(raw), keyword)

    def download(self, clip: StockClip, cache_dir: Path) -> Path:
        """Download (once) into ``cache_dir``; later calls reuse the cached file."""
        if not safe_download_url(clip.url):
            raise ValueError("Refusing to download stock footage from an untrusted host.")
        cache_dir.mkdir(parents=True, exist_ok=True)
        target = cache_dir / f"{clip.id}.mp4"
        if target.is_file() and target.stat().st_size > 0:
            return target
        data = self._fetch(clip.url, {}, MAX_VIDEO_BYTES)
        tmp = target.with_suffix(".part")
        tmp.write_bytes(data)
        os.replace(tmp, target)
        return target
