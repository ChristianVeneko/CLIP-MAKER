import pytest

from clipmaker.render import (
    build_ffmpeg_command,
    escape_filter_path,
    horizontal_filter,
    slugify,
    vertical_filter,
)


def test_slugify():
    assert slugify("¡Cómo ganar más dinero!") == "como-ganar-mas-dinero"
    assert slugify("   ") == "clip"
    assert len(slugify("a" * 200)) <= 50


def test_escape_filter_path():
    assert escape_filter_path("/a/b c/d.ass") == "/a/b c/d.ass"
    assert escape_filter_path("C:\\x\\y.ass") == "C\\:/x/y.ass"
    assert escape_filter_path("/a/it's.ass") == "/a/it\\'s.ass"


def test_horizontal_filter():
    f = horizontal_filter(1920, 1080)
    assert "scale=1920:1080" in f and "pad=1920:1080" in f and "force_original_aspect_ratio=decrease" in f


def test_vertical_filter_contains_crop_and_scale():
    f = vertical_filter(crop_w=606, crop_h=1080, x_expr="120", out_w=1080, out_h=1920)
    assert f.startswith("crop=w=606:h=1080:x='120':y=0")
    assert "scale=1080:1920" in f


class TestCommand:
    def base(self, **kw):
        args = dict(
            ffmpeg="ffmpeg",
            source="src.mp4",
            output="out.mp4",
            start=12.5,
            duration=30.0,
            filter_script="filters.txt",
        )
        args.update(kw)
        return build_ffmpeg_command(**args)

    def test_seek_before_input_and_duration(self):
        cmd = self.base()
        assert cmd.index("-ss") < cmd.index("-i")
        assert cmd[cmd.index("-ss") + 1] == "12.500"
        assert cmd[cmd.index("-t") + 1] == "30.000"

    def test_codecs_and_faststart(self):
        cmd = self.base()
        assert cmd[cmd.index("-c:v") + 1] == "libx264"
        assert cmd[cmd.index("-c:a") + 1] == "aac"
        assert "+faststart" in cmd
        assert cmd[cmd.index("-pix_fmt") + 1] == "yuv420p"

    def test_filter_script_used(self):
        cmd = self.base()
        assert cmd[cmd.index("-filter_script:v") + 1] == "filters.txt"

    def test_output_last_and_overwrite(self):
        cmd = self.base()
        assert cmd[-1] == "out.mp4"
        assert "-y" in cmd


def test_build_frame_command_absolute_timestamps():
    from clipmaker.render import build_frame_command

    cmd = build_frame_command("ffmpeg", "in.mp4", "out.png", 12.5, "scale=10:10")
    assert cmd[cmd.index("-ss") + 1] == "12.500"
    vf = cmd[cmd.index("-vf") + 1]
    assert vf.startswith("setpts=PTS+12.5/TB,") and vf.endswith("scale=10:10")
    assert "-frames:v" in cmd and cmd[-1] == "out.png"


class TestZoomFilters:
    def test_zoom_filter_scales_per_frame_then_recrops(self):
        from clipmaker.render import zoom_filter

        f = zoom_filter(1080, 1920, "1+0.1*t")
        assert "eval=frame" in f
        assert "w='trunc(1080*(1+0.1*t)/2)*2'" in f and "h='trunc(1920*(1+0.1*t)/2)*2'" in f
        assert f.endswith("crop=1080:1920:'(iw-ow)/2':'(ih-oh)*0.4'")

    def test_vertical_filter_with_zoom_appends_zoom_after_crop_scale(self):
        f = vertical_filter(606, 1080, "120", 1080, 1920, zoom_expr="1.05")
        assert f.index("crop=w=606") < f.index("eval=frame")
        assert "setsar=1" in f

    def test_vertical_filter_without_zoom_unchanged(self):
        assert "eval=frame" not in vertical_filter(606, 1080, "120", 1080, 1920)

    def test_fit_filter_for_native_aspect(self):
        from clipmaker.render import fit_filter

        assert "scale=1920:1080" in fit_filter(1920, 1080, 1920, 1080)
        assert "eval=frame" in fit_filter(1920, 1080, 1920, 1080, zoom_expr="1.05")

    def test_build_command_without_subtitles_filter_still_valid(self):
        from clipmaker.render import subtitle_filter

        assert subtitle_filter("/a.ass", None) == "ass=filename='/a.ass'"


class TestSplitFilter:
    def graph(self, **kw):
        from clipmaker.render import SplitPanel, split_filter

        panels = [SplitPanel(816, 720, "100+5*clip((t-0)/1,0,1)", 40), SplitPanel(816, 720, "1100", 60)]
        return split_filter(panels, out_w=1080, panel_h=952, divider=16, color="#000000", **kw)

    def test_stacks_two_tracked_crops_with_a_divider(self):
        g = self.graph()
        assert g.startswith("split=2[sp0][sp1];")
        assert "[sp0]crop=w=816:h=720:x='100+5*clip((t-0)/1,0,1)':y=40,scale=1080:952:flags=lanczos,setsar=1" in g
        assert "[sp1]crop=w=816:h=720:x='1100':y=60,scale=1080:952:flags=lanczos,setsar=1" in g
        assert "pad=1080:968:0:0:color=0x000000[top]" in g
        assert g.endswith("[top][bot]vstack=inputs=2,setsar=1")

    def test_zoom_is_applied_per_panel(self):
        g = self.graph(zoom_expr="1.05")
        assert g.count("eval=frame") == 2
        assert "crop=1080:952:" in g

    def test_subtitles_can_be_appended_to_the_last_chain(self):
        from clipmaker.render import subtitle_filter

        g = self.graph() + "," + subtitle_filter("/a.ass", None)
        assert g.endswith("vstack=inputs=2,setsar=1,ass=filename='/a.ass'")


def test_vertical_filter_previous_output_unchanged():
    assert vertical_filter(606, 1080, "120", 1080, 1920) == "crop=w=606:h=1080:x='120':y=0,scale=1080:1920:flags=lanczos,setsar=1"


class TestLayoutFilter:
    def test_switches_between_single_and_split_by_time(self):
        from clipmaker.render import SplitPanel, layout_filter, split_filter

        single = "crop=w=606:h=1080:x='120':y=0,scale=1080:1920:flags=lanczos,setsar=1"
        pair = split_filter([SplitPanel(816, 720, "100", 40), SplitPanel(816, 720, "1100", "60+10*clip((t-3)/0.001,0,1)")],
                            out_w=1080, panel_h=952, divider=16, color="#000000")  # fmt: skip
        g = layout_filter(single, pair, [(3.0, 6.0), (8.5, 10.0)])
        assert g.startswith("split=2[ly0][ly1];[ly0]" + single + "[single];[ly1]split=2[sp0][sp1];")
        assert ":y='60+10*clip((t-3)/0.001,0,1)'," in g
        assert g.endswith("[pair];[single][pair]overlay=0:0:enable='between(t,3,6)+between(t,8.5,10)'")

    def test_split_panel_with_int_y_unchanged(self):
        from clipmaker.render import SplitPanel, split_filter

        g = split_filter([SplitPanel(816, 720, "1", 40), SplitPanel(816, 720, "2", 60)], 1080, 952, 16, "#000000")
        assert ":y=40," in g and ":y=60," in g
