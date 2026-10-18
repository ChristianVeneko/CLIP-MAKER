"""Real-world footage for reels: YouTube clips (yt-dlp, short sections only) and Wikimedia Commons photos.

Processes and network go through injectable ``run`` / ``fetch`` callables so tests never touch either.
Every failure is reported as "nothing found" (empty list / ``None``): the caller falls back to the next
source instead of aborting the reel.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..download import _ffmpeg_args, _ytdlp, ytdlp_extra_args

MIN_VIDEO, MAX_VIDEO = 4.0, 20 * 60.0  # seconds: keep short clips, skip blips and full-length uploads
PREFERRED_MAX = 10 * 60.0  # highlight reels are usually shorter than talk shows
SHORT_MAX = 60.0  # clips up to a minute are the moment itself: used from (almost) the start
SECTION_FRACTIONS = (0.15, 0.35, 0.55, 0.75)  # where sections are cut, skipping intros and outros
MIN_PEAK = 0.3  # heatmap values below this are not "most replayed"
MAX_MOMENTS = 4
SHORTS_RESULTS, VIDEO_RESULTS = 6, 8
VIDEO_FORMAT = "bv*[height<=1080][ext=mp4]/bv*[height<=1080]/b[height<=1080]"
SEARCH_TIMEOUT, DOWNLOAD_TIMEOUT = 60, 180

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
PHOTO_HOSTS = ("wikimedia.org",)
PHOTO_MIMES = ("image/jpeg", "image/png")
MIN_PHOTO_SIDE = 800
MAX_API_BYTES = 2 * 1024 * 1024
MAX_PHOTO_BYTES = 25 * 1024 * 1024
USER_AGENT = "ClipMaker/1.0 (personal short-video tool)"

Run = Callable[[list[str], int], str]  # (argv, timeout) -> stdout; raises on failure
Fetch = Callable[[str, int], bytes]  # (url, byte limit) -> body; raises on failure


# -- YouTube -------------------------------------------------------------------------------


@dataclass(frozen=True)
class WebVideo:
    id: str
    title: str
    duration: float
    channel: str = ""

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.id}"


@dataclass(frozen=True)
class WebClip:
    path: Path
    landscape: bool
    credit: str  # watch URL at the section start


def parse_video_search(stdout: str) -> list[WebVideo]:
    """yt-dlp ``--flat-playlist --dump-json`` lines -> usable videos, highlight-length ones first."""
    videos = []
    for line in stdout.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        vid, duration = str(d.get("id") or ""), float(d.get("duration") or 0)
        if not vid or d.get("live_status") in ("is_live", "is_upcoming", "post_live"):
            continue
        if MIN_VIDEO <= duration <= MAX_VIDEO:
            videos.append(WebVideo(vid, str(d.get("title") or ""), duration, str(d.get("channel") or "")))
    return sorted(videos, key=lambda v: v.duration > PREFERRED_MAX)  # stable: keeps search order otherwise


def section_starts(video: WebVideo, length: float) -> list[float]:
    """Candidate section starts inside the video, each leaving room for ``length`` seconds."""
    room = video.duration - length
    if room <= 0:
        return []
    return [round(min(room, video.duration * f), 1) for f in SECTION_FRACTIONS]


def heatmap_moments(heatmap: list[dict] | None, duration: float, length: float) -> list[float]:
    """Section starts centred on the most-replayed peaks, strongest first, never overlapping."""
    room = duration - length
    starts: list[float] = []
    for mark in sorted(heatmap or [], key=lambda m: -float(m.get("value") or 0)):
        if float(mark.get("value") or 0) < MIN_PEAK or len(starts) >= MAX_MOMENTS or room <= 0:
            break
        centre = (float(mark["start_time"]) + float(mark["end_time"])) / 2
        start = round(min(room, max(0.0, centre - length / 2)), 1)
        if all(abs(start - s) >= length for s in starts):
            starts.append(start)
    return starts


def _subprocess_run(argv: list[str], timeout: int) -> str:
    return subprocess.run(argv, check=True, capture_output=True, text=True, timeout=timeout).stdout


class YouTubeSource:
    def __init__(self, run: Run | None = None) -> None:
        self._run = run or _subprocess_run

    def _search(self, query: str, n: int) -> list[WebVideo]:
        argv = [*_ytdlp(), f"ytsearch{n}:{query}", "--flat-playlist", "--dump-json", "--no-warnings",
                *ytdlp_extra_args("youtube")]  # fmt: skip
        try:
            return parse_video_search(self._run(argv, SEARCH_TIMEOUT))
        except (OSError, subprocess.SubprocessError):
            return []

    def search(self, query: str) -> list[WebVideo]:
        """Short (often vertical) clips of the moment first, then regular videos; no duplicates."""
        if not query.strip():
            return []
        found = self._search(f"{query} #shorts", SHORTS_RESULTS) + self._search(query, VIDEO_RESULTS)
        seen: set[str] = set()
        return [v for v in found if not (v.id in seen or seen.add(v.id))]

    def moments(self, video: WebVideo, length: float) -> list[float]:
        """Where to cut ``length`` seconds: short clips near their start, long ones at the most-replayed peaks."""
        if video.duration <= SHORT_MAX:
            return [round(min(video.duration * 0.05, max(0.0, video.duration - length)), 1)]
        argv = [*_ytdlp(), "-J", "--skip-download", "--no-playlist", "--no-warnings",
                *ytdlp_extra_args("youtube"), video.url]  # fmt: skip
        try:
            heatmap = json.loads(self._run(argv, SEARCH_TIMEOUT)).get("heatmap")
        except (OSError, ValueError, subprocess.SubprocessError):
            heatmap = None
        return heatmap_moments(heatmap, video.duration, length) or section_starts(video, length)

    def clip(self, video: WebVideo, start: float, length: float, cache_dir: Path) -> WebClip | None:
        """Download (once) ``length`` seconds of ``video`` from ``start``; ``None`` when it fails."""
        cache_dir.mkdir(parents=True, exist_ok=True)
        stem = f"yt-{video.id}-{start:g}-{length:g}"
        target, meta = cache_dir / f"{stem}.mp4", cache_dir / f"{stem}.json"
        credit = f"{video.url}&t={int(start)}s"
        if target.is_file() and target.stat().st_size > 0 and meta.is_file():
            return WebClip(target, bool(json.loads(meta.read_text()).get("landscape", True)), credit)
        argv = [
            *_ytdlp(), "--no-playlist", "--no-progress", "--no-warnings", "-f", VIDEO_FORMAT,
            "--download-sections", f"*{start:.1f}-{start + length:.1f}", "--remux-video", "mp4",
            *_ffmpeg_args(), *ytdlp_extra_args("youtube"),
            "-o", str(cache_dir / f"{stem}.%(ext)s"), "--print", "after_move:%(width)s %(height)s", "--no-simulate",
            video.url,
        ]  # fmt: skip
        try:
            out = self._run(argv, DOWNLOAD_TIMEOUT)
        except (OSError, subprocess.SubprocessError):
            return None
        if not (target.is_file() and target.stat().st_size > 0):
            return None
        landscape = _is_landscape(out)
        meta.write_text(json.dumps({"landscape": landscape}))
        return WebClip(target, landscape, credit)


def _is_landscape(printed: str) -> bool:
    try:
        w, h = (int(x) for x in printed.split()[-2:])
    except ValueError:
        return True  # YouTube uploads are landscape unless proven otherwise
    return w >= h


# -- Wikimedia Commons ---------------------------------------------------------------------


@dataclass(frozen=True)
class WebPhoto:
    id: str
    url: str
    page_url: str
    width: int
    height: int


def safe_photo_url(url: str) -> bool:
    """Only https links on Wikimedia's own hosts."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(host == h or host.endswith("." + h) for h in PHOTO_HOSTS)


def commons_search_url(query: str, n: int = 10) -> str:
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": n,
        "gsrsearch": f"{query} filetype:bitmap", "prop": "imageinfo", "iiprop": "url|size|mime",
        "iiurlwidth": 1600,
    }  # fmt: skip
    return f"{COMMONS_API}?{urllib.parse.urlencode(params)}"


def parse_photo_search(payload: dict) -> list[WebPhoto]:
    """Large-enough JPEG/PNG files on Wikimedia hosts, in search-relevance order."""
    pages = sorted((payload.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    out = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        url = str(info.get("thumburl") or info.get("url") or "")
        w, h = int(info.get("width") or 0), int(info.get("height") or 0)
        if info.get("mime") not in PHOTO_MIMES or min(w, h) < MIN_PHOTO_SIDE or not safe_photo_url(url):
            continue
        out.append(WebPhoto(f"commons-{int(page['pageid'])}", url, str(info.get("descriptionurl") or ""), w, h))
    return out


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not safe_photo_url(newurl):
            raise urllib.error.HTTPError(newurl, code, "Redirect to an untrusted host refused.", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_SafeRedirect)


def _urllib_fetch(url: str, limit: int) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with _opener.open(req, timeout=60) as resp:  # noqa: S310 - https Wikimedia only, checked by callers
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Wikimedia response is larger than allowed.")
    return data


class CommonsSource:
    def __init__(self, fetch: Fetch | None = None) -> None:
        self._fetch = fetch or _urllib_fetch

    def search(self, query: str, n: int = 10) -> list[WebPhoto]:
        if not query.strip():
            return []
        try:
            return parse_photo_search(json.loads(self._fetch(commons_search_url(query, n), MAX_API_BYTES)))
        except (OSError, ValueError):
            return []

    def download(self, photo: WebPhoto, cache_dir: Path) -> Path | None:
        if not safe_photo_url(photo.url):
            return None
        cache_dir.mkdir(parents=True, exist_ok=True)
        ext = ".png" if photo.url.split("?")[0].lower().endswith(".png") else ".jpg"
        target = cache_dir / f"{photo.id}{ext}"
        if target.is_file() and target.stat().st_size > 0:
            return target
        try:
            data = self._fetch(photo.url, MAX_PHOTO_BYTES)
        except (OSError, ValueError):
            return None
        tmp = target.with_suffix(".part")
        tmp.write_bytes(data)
        os.replace(tmp, target)
        return target
