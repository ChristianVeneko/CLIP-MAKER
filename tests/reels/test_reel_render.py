import json
import shutil
import subprocess

import pytest

from clipmaker.reels import render as rr


def test_loudnorm_targets_minus_14_lufs():
    assert rr.loudnorm_filter() == "loudnorm=I=-14:TP=-1.5:LRA=11"


def test_cover_filter_fills_1080x1920_at_30fps():
    f = rr.cover_filter()
    assert "scale=1080:1920:force_original_aspect_ratio=increase" in f
    assert "crop=1080:1920" in f and "fps=30" in f and "setsar=1" in f


def test_audio_graph_voice_only():
    assert rr.audio_graph(has_music=False, duration=30) == (
        "[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,apad[aout]"
    )


def test_audio_graph_mixes_music_at_minus_22_db():
    g = rr.audio_graph(has_music=True, duration=31.5)
    assert "[1:a]volume=-22dB,aresample=48000,atrim=0:31.500[music]" in g
    assert "[voice][music]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]" in g
    assert g.startswith("[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,apad[voice];")


def test_background_lavfi_sources():
    assert rr.background_lavfi("solid", 12.0).startswith("color=c=0x")
    assert "s=1080x1920" in rr.background_lavfi("solid", 12.0) and "d=12.000" in rr.background_lavfi("solid", 12.0)
    assert rr.background_lavfi("gradient", 5.0).startswith("gradients=s=1080x1920")
    with pytest.raises(ValueError):
        rr.background_lavfi("plaid", 1.0)


def test_video_graph_concats_shots_and_burns_captions():
    g = rr.video_graph(first_input=2, durations=[2.0, 3.5], subtitles="ass=filename='x.ass'")
    assert "[2:v]" + rr.cover_filter() + ",trim=duration=2.000,setpts=PTS-STARTPTS[v0]" in g
    assert "[3:v]" in g and "[v0][v1]concat=n=2:v=1:a=0[vcat]" in g
    assert g.endswith("[vcat]ass=filename='x.ass'[vout]")
    assert rr.video_graph(1, [1.0], None).endswith("[vcat]null[vout]")


def test_build_reel_command_inputs_and_output_flags(tmp_path):
    shots = [rr.ShotSource(path="a.mp4", duration=2.0), rr.ShotSource(lavfi="color=c=0x000000", duration=3.0)]
    cmd = rr.build_reel_command("ffmpeg", "voice.wav", shots, "out.mp4", 5.0, music="m.mp3", ass_path=None)
    joined = " ".join(cmd)
    assert cmd[cmd.index("-i") + 1] == "voice.wav"
    assert "-stream_loop -1 -i m.mp3" in joined
    assert "-stream_loop -1 -t 2.000 -i a.mp4" in joined and "-f lavfi -i color=c=0x000000" in joined
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "[2:v]" in graph and "[3:v]" in graph and "amix" in graph
    output_args = cmd[cmd.index("-filter_complex") :]
    pairs = {(a, b) for a, b in zip(output_args, output_args[1:])}
    for pair in (("-c:v", "libx264"), ("-pix_fmt", "yuv420p"), ("-r", "30"), ("-movflags", "+faststart"),
                 ("-t", "5.000"), ("-map", "[vout]"), ("-map", "[aout]")):  # fmt: skip
        assert pair in pairs
    assert cmd[-1] == "out.mp4"


def test_build_reel_command_requires_shots():
    with pytest.raises(ValueError):
        rr.build_reel_command("ffmpeg", "v.wav", [], "o.mp4", 1.0)


def _ffmpeg():
    try:
        from clipmaker.render import find_ffmpeg

        return find_ffmpeg()
    except RuntimeError:
        return None


@pytest.mark.skipif(_ffmpeg() is None or shutil.which("ffprobe") is None, reason="ffmpeg/ffprobe not available")
def test_smoke_render_from_sine_voice_and_solid_background(tmp_path):
    from clipmaker.captions import build_captions
    from clipmaker.subtitles import Word

    ffmpeg = _ffmpeg()
    voice = tmp_path / "voice.wav"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=330:duration=3", "-ac", "1", "-ar", "48000", str(voice)], check=True)  # fmt: skip
    ass = tmp_path / "caps.ass"
    ass.write_text(build_captions([Word("hola", 0.2, 0.8), Word("mundo", 0.9, 1.6)], "mozi", 1080, 1920), "utf-8")
    out = tmp_path / "reel.mp4"
    shots = [rr.ShotSource(lavfi=rr.background_lavfi("solid", 3.5), duration=3.5)]
    rr.render_reel(voice, shots, out, 3.5, music=None, ass_path=ass)
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(out)],
        capture_output=True, text=True, check=True).stdout)  # fmt: skip
    v = next(s for s in probe["streams"] if s["codec_type"] == "video")
    assert (v["codec_name"], v["width"], v["height"], v["pix_fmt"]) == ("h264", 1080, 1920, "yuv420p")
    assert v["r_frame_rate"] == "30/1"
    assert any(s["codec_type"] == "audio" for s in probe["streams"])
    assert abs(float(probe["format"]["duration"]) - 3.5) < 0.2
    # faststart: the moov atom comes before mdat
    head = out.read_bytes()[:4096]
    assert b"moov" in head


def test_blur_fill_shows_landscape_footage_whole_over_a_blurred_copy():
    f = rr.shot_filter(rr.ShotSource(path="yt.mp4", duration=3.0, fit="blur"), "4:v", 0)
    assert f.startswith("[4:v]split=2[bg0][fg0];")
    assert "boxblur" in f and "overlay=(W-w)/2:(H-h)/2" in f
    assert "crop='min(iw,ih*4/5)':ih,scale=1080:1350" in f  # cropped close: 4:5, most of the frame
    assert f.endswith("trim=duration=3.000,setpts=PTS-STARTPTS[v0]")


def test_photos_pan_slowly_and_alternate_direction():
    a = rr.shot_filter(rr.ShotSource(path="p.jpg", duration=4.0, fit="pan"), "2:v", 0)
    b = rr.shot_filter(rr.ShotSource(path="p.jpg", duration=4.0, fit="pan"), "3:v", 1)
    assert "crop=1080:1920:x='(iw-ow)*t/4.000'" in a
    assert "crop=1080:1920:x='(iw-ow)*(1-t/4.000)'" in b
    assert a.endswith("[v0]") and b.endswith("[v1]")


def test_cover_shots_keep_the_previous_graph():
    g = rr.video_graph(first_input=2, durations=[2.0], subtitles=None)
    assert g.startswith("[2:v]" + rr.cover_filter() + ",trim=duration=2.000,setpts=PTS-STARTPTS[v0];")


def test_command_seeks_into_clips_and_loops_photos():
    shots = [rr.ShotSource(path="yt.mp4", duration=2.0, start=12.5, fit="blur"),
             rr.ShotSource(path="p.jpg", duration=3.0, still=True, fit="pan")]  # fmt: skip
    joined = " ".join(rr.build_reel_command("ffmpeg", "v.wav", shots, "o.mp4", 5.0))
    assert "-stream_loop -1 -ss 12.500 -t 2.000 -i yt.mp4" in joined
    assert "-loop 1 -framerate 30 -t 3.000 -i p.jpg" in joined
    assert "split=2" in joined and "(iw-ow)*(1-t/3.000)" in joined


@pytest.mark.skipif(_ffmpeg() is None or shutil.which("ffprobe") is None, reason="ffmpeg/ffprobe not available")
def test_smoke_render_landscape_clip_and_photo(tmp_path):
    ffmpeg = _ffmpeg()
    run = lambda *a: subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *a], check=True)  # noqa: E731
    voice, clip, photo = tmp_path / "v.wav", tmp_path / "yt.mp4", tmp_path / "p.png"
    run("-f", "lavfi", "-i", "sine=frequency=330:duration=3", "-ac", "1", str(voice))
    run("-f", "lavfi", "-i", "testsrc=size=1280x720:rate=25:duration=4", "-pix_fmt", "yuv420p", str(clip))
    run("-f", "lavfi", "-i", "testsrc=size=1600x1000", "-frames:v", "1", str(photo))
    out = tmp_path / "reel.mp4"
    shots = [rr.ShotSource(path=str(clip), duration=1.5, start=1.0, fit="blur"),
             rr.ShotSource(path=str(photo), duration=1.5, still=True, fit="pan")]  # fmt: skip
    rr.render_reel(voice, shots, out, 3.0)
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(out)],
        capture_output=True, text=True, check=True).stdout)  # fmt: skip
    v = next(s for s in probe["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"], v["r_frame_rate"]) == (1080, 1920, "30/1")
    assert abs(float(probe["format"]["duration"]) - 3.0) < 0.2
