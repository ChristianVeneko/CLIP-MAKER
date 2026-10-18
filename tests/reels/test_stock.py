import json

import pytest

from clipmaker.reels import stock


def video(vid, files, duration=12):
    return {"id": vid, "width": 1080, "height": 1920, "duration": duration, "url": f"https://www.pexels.com/video/{vid}/",
            "video_files": files}  # fmt: skip


def vfile(w, h, link="https://videos.pexels.com/video-files/1/a.mp4", ftype="video/mp4"):
    return {"width": w, "height": h, "file_type": ftype, "link": link}


def test_pick_file_prefers_portrait_mp4_closest_to_1920():
    files = [vfile(1920, 1080), vfile(720, 1280), vfile(1080, 1920), vfile(2160, 3840), vfile(1080, 1920, ftype="video/webm")]
    assert stock.pick_file(files) == files[2]
    assert stock.pick_file([vfile(1920, 1080)]) is None
    assert stock.pick_file([vfile(1080, 1920, link="http://evil.example/x.mp4")]) is None


def test_parse_search_skips_videos_without_portrait_files():
    payload = {"videos": [video(1, [vfile(1080, 1920)]), video(2, [vfile(1920, 1080)])]}
    clips = stock.parse_search(payload, "ocean")
    assert [c.id for c in clips] == ["pexels-1"] and clips[0].keyword == "ocean"
    assert clips[0].page_url == "https://www.pexels.com/video/1/"


def clip(cid, kw):
    return stock.StockClip(id=cid, url=f"https://videos.pexels.com/{cid}.mp4", width=1080, height=1920,
                           duration=10, keyword=kw, page_url="")  # fmt: skip


def test_match_clips_never_reuses_within_a_batch():
    cands = {"cat": [clip("a", "cat"), clip("b", "cat")], "dog": [clip("c", "dog")]}
    used: set[str] = {"b"}
    out = stock.match_clips(["cat", "cat", "dog", "dog"], cands, used)
    assert [c.id if c else None for c in out] == ["a", "c", None, None]
    assert used == {"a", "b", "c"}


def test_match_clips_borrows_unused_clips_from_other_keywords():
    cands = {"cat": [clip("a", "cat")], "dog": [clip("c", "dog"), clip("d", "dog")]}
    out = stock.match_clips(["cat", "cat"], cands, set())
    assert [c.id for c in out] == ["a", "c"]


def test_safe_download_url():
    assert stock.safe_download_url("https://videos.pexels.com/video-files/1/x.mp4")
    assert stock.safe_download_url("https://player.vimeo.com/external/1.hd.mp4")
    assert not stock.safe_download_url("http://videos.pexels.com/x.mp4")
    assert not stock.safe_download_url("https://videos.pexels.com.evil.io/x.mp4")
    assert not stock.safe_download_url("file:///etc/passwd")


class FakeFetch:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, url, headers, limit):
        self.calls.append((url, headers, limit))
        return self.responses[url] if url in self.responses else self.responses["*"]


def test_client_search_sends_key_header_and_portrait_query():
    payload = json.dumps({"videos": [video(7, [vfile(1080, 1920)])]}).encode()
    fetch = FakeFetch({"*": payload})
    client = stock.PexelsClient("secret-key", fetch=fetch)
    clips = client.search("space rocket")
    url, headers, _ = fetch.calls[0]
    assert url.startswith("https://api.pexels.com/videos/search?")
    assert "query=space+rocket" in url and "orientation=portrait" in url
    assert headers["Authorization"] == "secret-key"
    assert clips[0].id == "pexels-7"
    assert "secret-key" not in repr(client)


def test_client_download_caches_files(tmp_path):
    fetch = FakeFetch({"*": b"mp4bytes"})
    client = stock.PexelsClient("k", fetch=fetch)
    c = clip("pexels-9", "x")
    path = client.download(c, tmp_path)
    assert path.read_bytes() == b"mp4bytes" and path.name == "pexels-9.mp4"
    assert client.download(c, tmp_path) == path and len(fetch.calls) == 1


def test_client_download_rejects_untrusted_urls(tmp_path):
    client = stock.PexelsClient("k", fetch=FakeFetch({"*": b""}))
    bad = stock.StockClip(id="pexels-1", url="https://evil.example/x.mp4", width=1, height=2, duration=1,
                          keyword="x", page_url="")  # fmt: skip
    with pytest.raises(ValueError):
        client.download(bad, tmp_path)


def test_pexels_key_from_env(monkeypatch):
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    assert stock.pexels_key() is None
    monkeypatch.setenv("PEXELS_API_KEY", "  abc ")
    assert stock.pexels_key() == "abc"


def test_redirects_stay_on_trusted_hosts_and_drop_the_key_across_hosts():
    import urllib.error
    import urllib.request

    from clipmaker.reels.stock import SafeRedirectHandler

    handler = SafeRedirectHandler()
    req = urllib.request.Request("https://api.pexels.com/videos/search?q=x", headers={"Authorization": "k"})
    with pytest.raises(urllib.error.HTTPError):
        handler.redirect_request(req, None, 302, "Found", {}, "http://evil.example/steal")
    same = handler.redirect_request(req, None, 302, "Found", {}, "https://api.pexels.com/videos/search?page=2")
    assert same.get_header("Authorization") == "k"
    other = handler.redirect_request(req, None, 302, "Found", {}, "https://videos.pexels.com/file.mp4")
    assert other.get_header("Authorization") is None
