import json
import subprocess

from clipmaker.reels import webmedia as wm


def line(**d):
    return json.dumps(d)


def test_video_search_keeps_short_clips_and_skips_live_teasers_and_full_matches():
    out = "\n".join([
        line(id="talk", title="Show", duration=900, channel="TV"),
        line(id="hl", title="Resumen", duration=300),
        line(id="clip", title="Gol for edits", duration=5),
        line(id="live", duration=600, live_status="is_live"),
        line(id="blip", duration=2),
        line(id="match", duration=6000),
        "WARNING: not json",
    ])  # fmt: skip
    videos = wm.parse_video_search(out)
    assert [v.id for v in videos] == ["hl", "clip", "talk"]
    assert videos[-1].channel == "TV"


def test_section_starts_skip_intro_and_fit_the_length():
    v = wm.WebVideo("x", "t", 100.0)
    assert wm.section_starts(v, 10) == [15.0, 35.0, 55.0, 75.0]
    assert wm.section_starts(wm.WebVideo("x", "t", 40.0), 35) == [5.0, 5.0, 5.0, 5.0]
    assert wm.section_starts(wm.WebVideo("x", "t", 20.0), 30) == []


def test_youtube_search_runs_ytdlp_flat_search():
    calls = []

    def run(argv, timeout):
        calls.append(argv)
        return line(id="hl", title="t", duration=200)

    videos = wm.YouTubeSource(run).search("Joselu Bayern 2024")
    assert [v.url for v in videos] == ["https://www.youtube.com/watch?v=hl"]  # both searches return it: once
    searches = [a for argv in calls for a in argv if a.startswith("ytsearch")]
    assert searches == ["ytsearch6:Joselu Bayern 2024 #shorts", "ytsearch8:Joselu Bayern 2024"]
    assert all("--flat-playlist" in argv for argv in calls)


def test_youtube_failures_mean_nothing_found(tmp_path):
    def run(argv, timeout):
        raise subprocess.CalledProcessError(1, argv)

    yt = wm.YouTubeSource(run)
    assert yt.search("q") == [] and yt.search("  ") == []
    assert yt.clip(wm.WebVideo("x", "t", 100), 10, 5, tmp_path) is None


def test_youtube_clip_downloads_only_a_section_once(tmp_path):
    calls = []

    def run(argv, timeout):
        calls.append(argv)
        template = argv[argv.index("-o") + 1]
        (tmp_path / template.split("/")[-1].replace("%(ext)s", "mp4")).write_bytes(b"mp4")
        return "1920 1080\n"

    yt = wm.YouTubeSource(run)
    v = wm.WebVideo("abc", "t", 300)
    clip = yt.clip(v, 45.0, 7.5, tmp_path)
    assert clip is not None and clip.landscape and clip.path.name == "yt-abc-45-7.5.mp4"
    assert clip.credit == "https://www.youtube.com/watch?v=abc&t=45s"
    argv = calls[0]
    assert argv[argv.index("--download-sections") + 1] == "*45.0-52.5"
    assert argv[-1] == v.url
    again = yt.clip(v, 45.0, 7.5, tmp_path)  # cached: no second download
    assert again == clip and len(calls) == 1


def test_vertical_youtube_clip_is_not_landscape(tmp_path):
    def run(argv, timeout):
        (tmp_path / "yt-v-1-2.mp4").write_bytes(b"mp4")
        return "1080 1920"

    assert wm.YouTubeSource(run).clip(wm.WebVideo("v", "t", 60), 1, 2, tmp_path).landscape is False


def commons_payload():
    def page(pid, index, mime="image/jpeg", w=2000, h=1500, url=None):
        return {"pageid": pid, "index": index, "imageinfo": [{
            "mime": mime, "width": w, "height": h,
            "thumburl": url or f"https://upload.wikimedia.org/p/{pid}.jpg",
            "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{pid}.jpg"}]}  # fmt: skip

    return {"query": {"pages": {
        "2": page(2, 2), "1": page(1, 1), "3": page(3, 3, mime="image/svg+xml"), "4": page(4, 4, w=500),
        "5": page(5, 5, url="https://evil.example/x.jpg"),
    }}}  # fmt: skip


def test_photo_search_keeps_large_bitmaps_on_wikimedia_in_relevance_order():
    photos = wm.parse_photo_search(commons_payload())
    assert [p.id for p in photos] == ["commons-1", "commons-2"]
    assert photos[0].page_url == "https://commons.wikimedia.org/wiki/File:1.jpg"


def test_commons_search_url_targets_files_only():
    url = wm.commons_search_url("Joselu Real Madrid")
    assert url.startswith("https://commons.wikimedia.org/w/api.php?")
    assert "gsrnamespace=6" in url and "filetype%3Abitmap" in url


def test_commons_download_is_cached_and_refuses_other_hosts(tmp_path):
    fetched = []

    def fetch(url, limit):
        fetched.append(url)
        return json.dumps(commons_payload()).encode() if "api.php" in url else b"jpg"

    src = wm.CommonsSource(fetch)
    photo = src.search("Joselu")[0]
    path = src.download(photo, tmp_path)
    assert path.read_bytes() == b"jpg" and src.download(photo, tmp_path) == path
    assert len(fetched) == 2  # search + one download
    assert src.download(wm.WebPhoto("x", "https://evil.example/x.jpg", "", 1000, 1000), tmp_path) is None


def test_commons_failures_mean_nothing_found(tmp_path):
    def fetch(url, limit):
        raise OSError("offline")

    src = wm.CommonsSource(fetch)
    assert src.search("x") == []
    assert src.download(wm.WebPhoto("p", "https://upload.wikimedia.org/a.jpg", "", 1000, 1000), tmp_path) is None


def test_safe_photo_url():
    assert wm.safe_photo_url("https://upload.wikimedia.org/a.jpg")
    assert not wm.safe_photo_url("http://upload.wikimedia.org/a.jpg")
    assert not wm.safe_photo_url("https://wikimedia.org.evil.com/a.jpg")


def heatmap_json(peaks):
    marks = [{"start_time": float(t), "end_time": float(t + 3), "value": 0.1} for t in range(0, 300, 3)]
    for t, v in peaks:
        marks[t // 3]["value"] = v
    return json.dumps({"heatmap": marks})


def test_long_videos_are_cut_at_their_most_replayed_moments():
    calls = []

    def run(argv, timeout):
        calls.append(argv)
        return heatmap_json([(150, 1.0), (153, 0.95), (60, 0.8)])

    starts = wm.YouTubeSource(run).moments(wm.WebVideo("x", "t", 300.0), 6.0)
    assert starts[:2] == [148.5, 58.5]  # centred on the peaks; the neighbour of the top peak is skipped
    assert "-J" in calls[0] and "--skip-download" in calls[0]


def test_moments_fall_back_to_fixed_positions_without_a_heatmap():
    yt = wm.YouTubeSource(lambda argv, timeout: json.dumps({"heatmap": None}))
    assert yt.moments(wm.WebVideo("x", "t", 100.0), 10) == wm.section_starts(wm.WebVideo("x", "t", 100.0), 10)


def test_short_clips_are_used_from_the_start_without_probing():
    def run(argv, timeout):
        raise AssertionError("no probe for short clips")

    yt = wm.YouTubeSource(run)
    assert yt.moments(wm.WebVideo("c", "t", 5.0), 8.0) == [0.0]
    assert yt.moments(wm.WebVideo("c", "t", 40.0), 8.0) == [2.0]
