import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import kernel_panels
import media_kernel
from ffmpeg_tools import _duration, _run, find_ffmpeg, probe_media

REPO = Path(__file__).resolve().parent.parent


def write_test_video(ffmpeg, path):
    """2 s 160x120 10 fps synthetic video with a sine tone."""
    result = _run([ffmpeg, "-y", "-hide_banner",
                   "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=2",
                   "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2",
                   "-shortest", str(path)])
    if result.returncode != 0:
        raise RuntimeError(result.stderr or "test video generation failed")
    return path


def has_all(ffmpeg, *names):
    return bool(ffmpeg) and all(media_kernel.has_filter(ffmpeg, n) for n in names)


class PureTest(unittest.TestCase):
    def test_parse_fps(self):
        self.assertAlmostEqual(media_kernel._parse_fps("30000/1001"), 29.97, places=2)
        self.assertEqual(media_kernel._parse_fps("25/1"), 25.0)
        self.assertEqual(media_kernel._parse_fps("0/0"), 25.0)
        self.assertEqual(media_kernel._parse_fps("junk"), 25.0)
        self.assertEqual(media_kernel._parse_fps(None), 25.0)

    def test_atempo_chain_bounds(self):
        self.assertEqual(media_kernel._atempo_chain(1.5), "atempo=1.5")
        self.assertEqual(media_kernel._atempo_chain(4.0), "atempo=2,atempo=2")
        self.assertEqual(media_kernel._atempo_chain(0.25), "atempo=0.5,atempo=0.5")

    def test_build_slowmo_args(self):
        args = media_kernel.build_slowmo_args("ffmpeg", "in.mp4", "out.mkv", 2.0, 10.0)
        joined = ",".join(args)
        self.assertIn("minterpolate=fps=20:", joined)
        self.assertIn("vsbmc=1", joined)
        self.assertIn("setpts=N/(10*TB)", joined)
        self.assertIn("atempo=0.5", joined)
        silent = media_kernel.build_slowmo_args(
            "ffmpeg", "in.mp4", "out.mkv", 2.0, 10.0, has_audio=False)
        self.assertNotIn("-af", silent)

    def test_build_slowmo_args_video_bitrate_mode(self):
        args = media_kernel.build_slowmo_args(
            "ffmpeg", "in.mp4", "out.mkv", 2.0, 10.0, video_bitrate=4000000)
        self.assertEqual(args[args.index("-b:v") + 1], "4000000")
        self.assertNotIn("-crf", args)
        for bad in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                media_kernel.build_slowmo_args(
                    "ffmpeg", "in.mp4", "out.mkv", 2.0, 10.0,
                    video_bitrate=bad)

    def test_parse_encoders_skips_legend(self):
        text = ("Encoders:\n V..... = Video\n A..... = Audio\n ------\n"
                " V....D libx264 libx264 H.264\n"
                " V..... h264_nvenc NVIDIA NVENC\n A..... aac AAC\n")
        self.assertEqual(media_kernel._parse_encoders(text),
                         {"libx264", "h264_nvenc", "aac"})

    def test_probe_capabilities_without_ffmpeg(self):
        report = media_kernel.probe_capabilities(None)
        self.assertFalse(report["available"])
        self.assertIsNone(report["ffmpeg"])
        self.assertEqual(report["commands"], {})

    def test_source_revision_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.mkv"
            path.write_bytes(b"12345")
            revision = media_kernel._source_revision(path, 2.5)
            self.assertEqual(revision["size"], 5)
            self.assertEqual(revision["modified_ns"],
                             path.stat().st_mtime_ns)
            self.assertEqual(revision["duration"], 2.5)

    def test_build_transition_args_dissolve(self):
        args = media_kernel.build_transition_args(
            "ffmpeg", "a.mp4", "b.mp4", "out.mkv", "dissolve", 0.5, 2.5,
            fps=10, width=320, height=240, has_audio=True)
        joined = " ".join(args)
        self.assertIn("xfade=transition=fade:duration=0.5:offset=2.5",
                      joined)
        self.assertIn("acrossfade=d=0.5", joined)
        self.assertIn("scale=320:240", joined)

    def test_build_transition_args_glitch_window(self):
        args = media_kernel.build_transition_args(
            "ffmpeg", "a.mp4", "b.mp4", "out.mkv", "glitch", 0.5, 2.5,
            fps=10, width=320, height=240, has_audio=False)
        joined = " ".join(args)
        self.assertIn("xfade=transition=pixelize", joined)
        self.assertIn("rgbashift=rh=10:bh=-10", joined)
        self.assertIn("between(t,2.5,3)", joined)
        self.assertNotIn("acrossfade", joined)

    def test_build_transition_args_hardcut_concat(self):
        plain = media_kernel.build_transition_args(
            "ffmpeg", "a.mp4", "b.mp4", "out.mkv", "hardcut",
            has_audio=False)
        self.assertIn("concat=n=2:v=1:a=0", " ".join(plain))
        self.assertNotIn("xfade", " ".join(plain))
        cut = media_kernel.build_transition_args(
            "ffmpeg", "a.mp4", "b.mp4", "out.mkv", "hardcut", offset=1.5,
            has_audio=True)
        joined = " ".join(cut)
        self.assertIn("trim=end=1.5", joined)
        self.assertIn("trim=start=1.5", joined)

    def test_build_lowerthird_args_fade_preset(self):
        args = media_kernel.build_lowerthird_args(
            "ffmpeg", "in.mp4", "out.mkv", "Jane O'Brien",
            title="Editor: Cut", preset="fade", start=1.0, duration=4.0,
            width=320, height=240, fps=10, has_audio=True)
        joined = " ".join(args)
        self.assertIn("drawbox=", joined)
        self.assertIn("color=black@0.55", joined)
        self.assertIn("text='Jane O\\'Brien'", joined)
        self.assertIn("text='Editor\\: Cut'", joined)
        self.assertIn("fade=t=in:st=1:d=0.5:alpha=1", joined)
        self.assertIn("fade=t=out:st=4.5:d=0.5:alpha=1", joined)
        self.assertIn("overlay=x='0':y='0':enable='between(t,1,5)'", joined)
        self.assertIn("color=c=black@0.0:s=320x240:r=10", joined)

    def test_build_lowerthird_args_slide_pop_static(self):
        slide = " ".join(media_kernel.build_lowerthird_args(
            "ffmpeg", "in.mp4", "out.mkv", "Jane", preset="slide-left",
            start=1.0, duration=4.0, width=320, height=240))
        self.assertIn("overlay=x='if(between(t,1,1.5),-", slide)
        self.assertNotIn("fade=t=in", slide)
        pop = " ".join(media_kernel.build_lowerthird_args(
            "ffmpeg", "in.mp4", "out.mkv", "Jane", preset="pop",
            start=1.0, duration=4.0, width=320, height=240))
        self.assertIn("fade=t=in:st=1:d=0.25:alpha=1", pop)
        self.assertIn("y='if(between(t,1,1.25),", pop)
        static = " ".join(media_kernel.build_lowerthird_args(
            "ffmpeg", "in.mp4", "out.mkv", "Jane", preset="static",
            start=1.0, duration=4.0, width=320, height=240))
        self.assertNotIn("fade=t=in", static)
        self.assertNotIn("if(between", static)

    def test_lowerthird_validation_and_geometry(self):
        ok = media_kernel._validate_lowerthird(
            " Jane Doe ", "Editor", "fade", 1, 4, "bottom-left", "yellow")
        self.assertEqual(ok["name"], "Jane Doe")
        for bad in (("", "Editor", "fade", 1, 4, "bottom-left", "yellow"),
                    ("Jane", "Ed\nitor", "fade", 1, 4, "bottom-left",
                     "yellow"),
                    ("Jane", "Editor", "zip", 1, 4, "bottom-left", "yellow"),
                    ("Jane", "Editor", "fade", -1, 4, "bottom-left",
                     "yellow"),
                    ("Jane", "Editor", "fade", 1, 0, "bottom-left",
                     "yellow"),
                    ("Jane", "Editor", "fade", 1, 4, "middle", "yellow"),
                    ("Jane", "Editor", "fade", 1, 4, "bottom-left",
                     "not a color!")):
            with self.assertRaises(ValueError):
                media_kernel._validate_lowerthird(*bad)
        left = media_kernel._lowerthird_geometry(
            320, 240, "Jane Doe", "Editor", "bottom-left")
        right = media_kernel._lowerthird_geometry(
            320, 240, "Jane Doe", "Editor", "bottom-right")
        self.assertGreater(right["bar_x"], left["bar_x"])
        self.assertEqual(left["bar_y"] + left["bar_h"], 240 - 12)

    def test_build_proxy_args_scale_libx264(self):
        args = media_kernel.build_proxy_args(
            "ffmpeg", "in.mp4", "out.mkv", scale=0.5, encoder="libx264",
            has_audio=True)
        joined = " ".join(args)
        self.assertIn("scale=iw*0.5:-2", joined)
        self.assertIn("setsar=1,format=yuv420p", joined)
        self.assertEqual(args[args.index("-crf") + 1], "23")
        self.assertIn("-c:a", args)

    def test_build_proxy_args_width_hw_bitrate(self):
        args = media_kernel.build_proxy_args(
            "ffmpeg", "in.mp4", "out.mkv", scale=None, width=960,
            encoder="h264_nvenc", video_bitrate=800000, has_audio=False)
        joined = " ".join(args)
        self.assertIn("scale=960:-2", joined)
        self.assertIn("h264_nvenc", args)
        self.assertIn("800000", args)
        self.assertNotIn("-crf", args)
        self.assertNotIn("-c:a", args)

    def test_proxy_validation_and_parsing(self):
        self.assertEqual(media_kernel.parse_proxy_options("0.5"),
                         (0.5, None, "auto"))
        self.assertEqual(media_kernel.parse_proxy_options("960,auto"),
                         (None, 960, "auto"))
        self.assertEqual(
            media_kernel.parse_proxy_options("0.5,h264_qsv")[2], "h264_qsv")
        for bad_text in ("zip", "2", "0.5,bogus", "0.5,auto,extra"):
            with self.assertRaises(ValueError):
                media_kernel.parse_proxy_options(bad_text)
        with self.assertRaises(ValueError):
            media_kernel._validate_proxy(0.5, 960, "auto")
        with self.assertRaises(ValueError):
            media_kernel.build_proxy_args(
                "ffmpeg", "in.mp4", "out.mkv", encoder="auto")

    def test_transition_validation_and_parsing(self):
        self.assertEqual(media_kernel._validate_transition("hardcut", 3),
                         ("hardcut", 0.0))
        for name, dur in (("zip", 0.5), ("dissolve", 0), ("glitch", 99)):
            with self.assertRaises(ValueError):
                media_kernel._validate_transition(name, dur)
        self.assertEqual(media_kernel.parse_transition_params("glitch"),
                         ("glitch", 0.5, None))
        self.assertEqual(
            media_kernel.parse_transition_params("wipe-left,0.8,12.5"),
            ("wipe-left", 0.8, 12.5))
        with self.assertRaises(ValueError):
            media_kernel.parse_transition_params("dissolve,0.5,-1")

    def test_slowmo_encoding_validation_precedes_ffmpeg(self):
        for kwargs in (
                {"crf": 12, "preserve_source_bitrate": True},
                {"crf": 12, "video_bitrate": 1000},
                {"video_bitrate": 0},
                {"video_bitrate": 1000, "preserve_source_bitrate": True}):
            with self.assertRaises(ValueError):
                media_kernel.render_slowmo(None, "whatever.mp4", 2.0, **kwargs)

    def test_parse_slowmo_options(self):
        self.assertEqual(kernel_panels.parse_slowmo_options("2"), (2.0, ()))
        self.assertEqual(
            kernel_panels.parse_slowmo_options("2,source-bitrate"),
            (2.0, ("--preserve-source-bitrate",)))
        self.assertEqual(
            kernel_panels.parse_slowmo_options("1.5,crf=20"),
            (1.5, ("--crf", "20")))
        self.assertEqual(
            kernel_panels.parse_slowmo_options("2,bitrate=8000000"),
            (2.0, ("--video-bitrate", "8000000")))
        for bad in ("", "x", "2,crf=99", "2,crf=x", "2,bitrate=0",
                    "2,unknown=1", "2,source-bitrate,crf=18"):
            with self.assertRaises(ValueError):
                kernel_panels.parse_slowmo_options(bad)

    def test_build_stabilize_args(self):
        detect = media_kernel.build_stabilize_detect_args(
            "ffmpeg", "in.mp4", r"C:\tmp\scene.trf")
        self.assertIn(r"vidstabdetect=result='C\:/tmp/scene.trf'", ",".join(detect))
        args = media_kernel.build_stabilize_args(
            "ffmpeg", "in.mp4", "scene.trf", "out.mkv", 15)
        self.assertIn("vidstabtransform=input='scene.trf':smoothing=15",
                      ",".join(args))
        self.assertIn("copy", args)

    def test_has_filter_false_for_missing_ffmpeg(self):
        self.assertFalse(media_kernel.has_filter("definitely-missing-ffmpeg-xyz",
                                                 "minterpolate"))

    def test_factor_validation_precedes_ffmpeg(self):
        with self.assertRaises(ValueError):
            media_kernel.render_slowmo(None, "whatever.mp4", 99.0)
        with self.assertRaises(ValueError):
            media_kernel.render_slowmo(None, "whatever.mp4", 1.0)

    def test_kernel_argv_source_mode(self):
        argv = kernel_panels.kernel_argv(["slowmo", "in.mp4"])
        self.assertEqual(argv[:3], [sys.executable, "-m", "media_kernel"])
        self.assertEqual(argv[3:], ["slowmo", "in.mp4"])


@unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
class ErrorTest(unittest.TestCase):
    def test_junk_source_raises_value_error(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            junk = Path(folder) / "junk.mp4"
            junk.write_text("not media", encoding="utf-8")
            with self.assertRaises(ValueError):
                media_kernel.render_slowmo(ffmpeg, junk, 2.0)
            with self.assertRaises(ValueError):
                media_kernel.render_stabilize(ffmpeg, junk)

    def test_missing_smoothing_range(self):
        with self.assertRaises(ValueError):
            media_kernel.render_stabilize(find_ffmpeg(), "x.mp4", smoothing=999)


@unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
class GeneratedKernelTest(unittest.TestCase):
    def setUp(self):
        self.ffmpeg = find_ffmpeg()
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.source = write_test_video(self.ffmpeg, Path(self.folder.name) / "clip.mp4")

    def test_slowmo_doubles_duration(self):
        if not media_kernel.has_filter(self.ffmpeg, "minterpolate"):
            self.skipTest("ffmpeg build lacks minterpolate")
        output, report = media_kernel.render_slowmo(self.ffmpeg, self.source, 2.0)
        self.assertEqual(output.name, "clip_slowmo.mkv")
        self.assertEqual(report["command"], "slowmo")
        self.assertEqual(report["factor"], 2.0)
        duration = _duration(self.ffmpeg, output, probe_media(self.ffmpeg, output))
        self.assertAlmostEqual(duration, 4.0, delta=0.6)

    def _two_moving_clips(self):
        folder = Path(self.folder.name)
        a = write_moving_square_video(self.ffmpeg, folder / "a.mp4")
        b = write_moving_square_video(self.ffmpeg, folder / "b.mp4")
        return a, b

    def test_transition_dissolve_duration_and_report(self):
        if not media_kernel.has_filter(self.ffmpeg, "xfade"):
            self.skipTest("ffmpeg build lacks xfade")
        a, b = self._two_moving_clips()
        output, report = media_kernel.render_transition(
            self.ffmpeg, a, b, "dissolve", 0.5)
        self.assertEqual(report["command"], "transition")
        self.assertEqual(report["transition"], "dissolve")
        self.assertAlmostEqual(report["offset"], 2.5, delta=0.2)
        self.assertEqual(len(report["source_revisions"]), 2)
        self.assertTrue(report["verification"]["verified"])
        duration = _duration(self.ffmpeg, output,
                             probe_media(self.ffmpeg, output))
        self.assertAlmostEqual(duration, 5.5, delta=0.6)

    def test_transition_glitch_differs_only_inside_window(self):
        if not all(media_kernel.has_filter(self.ffmpeg, name)
                   for name in ("xfade", "rgbashift", "noise")):
            self.skipTest("ffmpeg build lacks glitch filters")
        a, b = self._two_moving_clips()
        dissolve, _ = media_kernel.render_transition(
            self.ffmpeg, a, b, "dissolve", 0.5)
        glitch, _ = media_kernel.render_transition(
            self.ffmpeg, a, b, "glitch", 0.5)

        def frame_at(source, at):
            width, height = media_kernel._probe_dimensions(
                self.ffmpeg, source)
            result = subprocess.run(
                [str(self.ffmpeg), "-hide_banner", "-ss", str(at),
                 "-i", str(source), "-frames:v", "1", "-f", "rawvideo",
                 "-pix_fmt", "rgb24", "-"], capture_output=True, timeout=300)
            return result.stdout[:width * height * 3]

        def mean_abs_diff(left, right):
            return sum(abs(x - y) for x, y in zip(left, right)) / len(left)

        before = mean_abs_diff(frame_at(dissolve, 1.0),
                               frame_at(glitch, 1.0))
        inside = mean_abs_diff(frame_at(dissolve, 2.75),
                               frame_at(glitch, 2.75))
        self.assertLess(before, 1.0)
        self.assertGreater(inside, 3.0)

    def test_transition_hardcut_concatenates(self):
        a, b = self._two_moving_clips()
        output, report = media_kernel.render_transition(
            self.ffmpeg, a, b, "hardcut")
        self.assertEqual(report["duration"], 0.0)
        duration = _duration(self.ffmpeg, output,
                             probe_media(self.ffmpeg, output))
        self.assertAlmostEqual(duration, 6.0, delta=0.6)

    def test_transition_rejects_overlong_duration(self):
        a, b = self._two_moving_clips()
        with self.assertRaises(ValueError):
            media_kernel.render_transition(self.ffmpeg, a, b,
                                           "dissolve", 99.0)

    def test_render_report_revision_and_verification(self):
        if not all(media_kernel.has_filter(self.ffmpeg, name)
                   for name in ("curves", "eq", "colorbalance")):
            self.skipTest("ffmpeg build lacks grade filters")
        _output, report = media_kernel.render_grade(
            self.ffmpeg, self.source, preset="warm")
        self.assertTrue(report["verification"]["verified"])
        self.assertTrue(report["verification"]["has_video"])
        revision = report["source_revision"]
        self.assertEqual(revision["size"], self.source.stat().st_size)
        self.assertEqual(revision["modified_ns"],
                         self.source.stat().st_mtime_ns)

    def test_verify_output_duration_mismatch_raises(self):
        if not all(media_kernel.has_filter(self.ffmpeg, name)
                   for name in ("curves", "eq", "colorbalance")):
            self.skipTest("ffmpeg build lacks grade filters")
        output, _report = media_kernel.render_grade(
            self.ffmpeg, self.source, preset="warm")
        with self.assertRaises(RuntimeError):
            media_kernel._verify_output(self.ffmpeg, output, 999.0)

    def test_slowmo_explicit_bitrate_render(self):
        if not media_kernel.has_filter(self.ffmpeg, "minterpolate"):
            self.skipTest("ffmpeg build lacks minterpolate")
        output, report = media_kernel.render_slowmo(
            self.ffmpeg, self.source, 2.0, video_bitrate=200000)
        self.assertTrue(output.is_file())
        self.assertEqual(report["encoding"], "target-bitrate")
        self.assertIsNone(report["crf"])
        self.assertEqual(report["video_bitrate"], 200000)
        duration = _duration(self.ffmpeg, output, probe_media(self.ffmpeg, output))
        self.assertAlmostEqual(duration, 4.0, delta=0.6)

    def test_slowmo_preserve_source_bitrate_render(self):
        if not media_kernel.has_filter(self.ffmpeg, "minterpolate"):
            self.skipTest("ffmpeg build lacks minterpolate")
        source_bitrate = media_kernel._probe_video_bitrate(
            self.ffmpeg, self.source)
        if source_bitrate is None:
            self.skipTest("ffprobe did not report a source video bitrate")
        output, report = media_kernel.render_slowmo(
            self.ffmpeg, self.source, 2.0, preserve_source_bitrate=True)
        self.assertTrue(output.is_file())
        self.assertEqual(report["encoding"], "source-bitrate")
        self.assertIsNone(report["crf"])
        self.assertEqual(report["video_bitrate"], source_bitrate)
        self.assertEqual(report["source_video_bitrate"], source_bitrate)

    def test_stabilize_renders_and_cleans_transforms(self):
        if not has_all(self.ffmpeg, "vidstabdetect", "vidstabtransform"):
            self.skipTest("ffmpeg build lacks vidstab filters")
        output, report = media_kernel.render_stabilize(self.ffmpeg, self.source, 10)
        self.assertEqual(output.name, "clip_stabilized.mkv")
        self.assertEqual(report["command"], "stabilize")
        duration = _duration(self.ffmpeg, output, probe_media(self.ffmpeg, output))
        self.assertAlmostEqual(duration, 2.0, delta=0.5)
        self.assertEqual(list(Path(self.folder.name).glob("*.trf")), [])

    def test_lowerthird_bar_visible_only_in_window(self):
        if not has_all(self.ffmpeg, "drawtext", "drawbox", "overlay",
                       "fade"):
            self.skipTest("ffmpeg build lacks lower-third filters")
        output, report = media_kernel.render_lowerthird(
            self.ffmpeg, self.source, "Jane Doe", title="Editor",
            preset="static", start=0.2, duration=1.0)
        self.assertEqual(output.name, "clip_lowerthird.mkv")
        self.assertEqual(report["command"], "lowerthird")
        self.assertEqual(report["window"]["end"], 1.2)
        self.assertTrue(report["verification"]["verified"])
        geo = media_kernel._lowerthird_geometry(
            160, 120, "Jane Doe", "Editor", "bottom-left")

        def bar_mean(at):
            result = subprocess.run(
                [str(self.ffmpeg), "-hide_banner", "-loglevel", "error",
                 "-ss", str(at), "-i", str(output), "-frames:v", "1",
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                capture_output=True, timeout=300)
            frame = result.stdout
            values = []
            for y in range(geo["bar_y"] + 2, geo["bar_y"] + geo["bar_h"] - 2):
                row = frame[y * 160 * 3:(y + 1) * 160 * 3]
                values.extend(row[geo["bar_x"] * 3:(geo["bar_x"] + 40) * 3])
            return sum(values) / max(1, len(values))

        self.assertLess(bar_mean(1.0), bar_mean(0.05) - 15)
        with self.assertRaises(ValueError):
            media_kernel.render_lowerthird(
                self.ffmpeg, self.source, "Jane Doe", start=1.5,
                duration=1.0)

    def test_proxy_half_size_renders(self):
        output, report = media_kernel.render_proxy(
            self.ffmpeg, self.source, scale=0.5, encoder="libx264")
        self.assertEqual(output.name, "clip_proxy.mkv")
        self.assertEqual(report["command"], "proxy")
        self.assertEqual(report["encoder"], "libx264")
        self.assertEqual(report["crf"], 23)
        self.assertEqual(report["source_dimensions"], [160, 120])
        self.assertEqual(report["proxy_dimensions"], [80, 60])
        self.assertEqual(
            media_kernel._probe_dimensions(self.ffmpeg, output), (80, 60))
        self.assertTrue(report["verification"]["verified"])
        with self.assertRaises(ValueError):
            media_kernel.render_proxy(
                self.ffmpeg, self.source, width=160, encoder="libx264")
        encoders = media_kernel._parse_encoders(
            _run([str(self.ffmpeg), "-hide_banner",
                  "-encoders"]).stdout or "")
        if "h264_videotoolbox" not in encoders:
            with self.assertRaises(ValueError):
                media_kernel.render_proxy(
                    self.ffmpeg, self.source, scale=0.5,
                    encoder="h264_videotoolbox")

    def test_missing_filter_reports_clearly(self):
        if media_kernel.has_filter(self.ffmpeg, "minterpolate"):
            self.skipTest("ffmpeg build has minterpolate")
        with self.assertRaises(RuntimeError) as caught:
            media_kernel.render_slowmo(self.ffmpeg, self.source, 2.0)
        self.assertIn("minterpolate", str(caught.exception))


@unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
class CliTest(unittest.TestCase):
    def run_kernel(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "media_kernel", *args],
            cwd=str(REPO), capture_output=True, text=True, timeout=600)

    def test_slowmo_cli_json_report(self):
        ffmpeg = find_ffmpeg()
        if not media_kernel.has_filter(ffmpeg, "minterpolate"):
            self.skipTest("ffmpeg build lacks minterpolate")
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = write_test_video(ffmpeg, folder / "clip.mp4")
            report_path = folder / "cli-report.json"
            result = self.run_kernel("slowmo", str(source), "--factor", "2",
                                     "--report", str(report_path))
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertEqual(report["command"], "slowmo")
            self.assertTrue(Path(report["output"]).is_file())
            self.assertTrue(report_path.is_file())
            self.assertEqual(json.loads(report_path.read_text(encoding="utf-8"))["output"],
                             report["output"])

    def test_slowmo_cli_bitrate_report(self):
        ffmpeg = find_ffmpeg()
        if not media_kernel.has_filter(ffmpeg, "minterpolate"):
            self.skipTest("ffmpeg build lacks minterpolate")
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = write_test_video(ffmpeg, folder / "clip.mp4")
            result = self.run_kernel(
                "slowmo", str(source), "--video-bitrate", "200000")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertEqual(report["command"], "slowmo")
            self.assertEqual(report["encoding"], "target-bitrate")
            self.assertEqual(report["video_bitrate"], 200000)
            self.assertIsNone(report["crf"])

    def test_trackreframe_cli_json_report(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = write_moving_square_video(ffmpeg, folder / "moving.mp4")
            result = self.run_kernel("trackreframe", str(source),
                                     "--ratio", "1:1")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertEqual(report["command"], "trackreframe")
            self.assertEqual(report["crop"], [240, 240])
            self.assertTrue(Path(report["output"]).is_file())

    def test_doctor_cli_json_report(self):
        result = self.run_kernel("doctor")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(report["command"], "doctor")
        self.assertTrue(report["available"])
        self.assertTrue(report["encoders"]["libx264"])
        self.assertIn("minterpolate", report["filters"])
        self.assertIn("drawtext", report["filters"])
        self.assertEqual(set(report["commands"]),
                         {"slowmo", "stabilize", "trackreframe",
                          "clog3", "grade", "transition", "lowerthird",
                          "proxy"})


    def test_transition_cli_json_report(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            a = write_moving_square_video(ffmpeg, folder / "a.mp4")
            b = write_moving_square_video(ffmpeg, folder / "b.mp4")
            result = self.run_kernel("transition", str(a), str(b),
                                     "--transition", "glitch",
                                     "--duration", "0.5")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertEqual(report["command"], "transition")
            self.assertEqual(report["transition"], "glitch")
            self.assertTrue(report["verification"]["verified"])
            self.assertTrue(Path(report["output"]).is_file())

    def test_lowerthird_cli_json_report(self):
        ffmpeg = find_ffmpeg()
        if not has_all(ffmpeg, "drawtext", "drawbox", "overlay", "fade"):
            self.skipTest("ffmpeg build lacks lower-third filters")
        with tempfile.TemporaryDirectory() as folder:
            source = write_test_video(ffmpeg, Path(folder) / "clip.mp4")
            result = self.run_kernel(
                "lowerthird", str(source), "--name", "Jane Doe",
                "--title", "Editor", "--preset", "slide-left",
                "--start", "0.2", "--duration", "1")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertEqual(report["command"], "lowerthird")
            self.assertEqual(report["name"], "Jane Doe")
            self.assertEqual(report["preset"], "slide-left")
            self.assertEqual(report["window"]["start"], 0.2)
            self.assertTrue(report["verification"]["verified"])
            self.assertTrue(Path(report["output"]).is_file())
    def test_proxy_cli_json_report(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            source = write_test_video(ffmpeg, Path(folder) / "clip.mp4")
            result = self.run_kernel("proxy", str(source),
                                     "--scale", "0.5",
                                     "--encoder", "libx264")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertEqual(report["command"], "proxy")
            self.assertEqual(report["encoder"], "libx264")
            self.assertEqual(report["proxy_dimensions"], [80, 60])
            self.assertTrue(report["verification"]["verified"])
            self.assertTrue(Path(report["output"]).is_file())

    def test_cli_error_exit_and_stderr(self):
        result = self.run_kernel("slowmo", str(REPO / "does-not-exist.mp4"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("media-kernel: error", result.stderr)


class GuiTest(unittest.TestCase):
    def test_panels_construct(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable: {exc}")
        root.withdraw()
        try:
            kernel_panels.show_slowmo(root)
            kernel_panels.show_stabilize(root)
            kernel_panels.show_track_reframe(root)
            kernel_panels.show_canon_log3(root)
            kernel_panels.show_grade(root)
            kernel_panels.show_transition(root)
            kernel_panels.show_lowerthird(root)
            kernel_panels.show_proxy(root)
            root.update()
        finally:
            root.destroy()


def write_moving_square_video(ffmpeg, path, width=320, height=240, fps=10,
                              frames=30, square=56):
    """Dark video; bright square starts centered, drifts right 2px/frame."""
    proc = subprocess.Popen(
        [str(ffmpeg), "-y", "-hide_banner", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps),
         "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)
    background = bytes((30, 30, 30)) * (width * height)
    bright = b"\xff\xff\xff" * square
    for i in range(frames):
        frame = bytearray(background)
        sx = 132 + i * 2
        sy = 92
        for y in range(sy, sy + square):
            base = (y * width + sx) * 3
            frame[base:base + square * 3] = bright
        proc.stdin.write(bytes(frame))
    proc.stdin.close()
    proc.wait(timeout=300)
    return path


def last_frame_bright_centroid_x(ffmpeg, source):
    width, height = media_kernel._probe_dimensions(ffmpeg, source)
    result = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-i", str(source), "-vf",
         "format=gray", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, timeout=300)
    size = width * height
    frame = result.stdout[-size:]
    total = count = 0
    for y in range(height):
        row = frame[y * width:(y + 1) * width]
        for x, value in enumerate(row):
            if value > 200:
                total += x
                count += 1
    if not count:
        raise AssertionError("no bright pixels in the last frame")
    return total / count


class TrackPureTest(unittest.TestCase):
    def test_parse_ratio(self):
        self.assertEqual(media_kernel._parse_ratio("9:16"), (9, 16))
        self.assertEqual(media_kernel._parse_ratio("1:1"), (1, 1))
        for junk in ("9-16", "9:", ":16", "0:16", "-9:16", "a:b", ""):
            with self.assertRaises(ValueError):
                media_kernel._parse_ratio(junk)

    def test_crop_window_and_clamp_center(self):
        self.assertEqual(media_kernel._crop_window(1920, 1080, (9, 16)),
                         (606, 1080))
        self.assertEqual(media_kernel._crop_window(320, 240, (1, 1)),
                         (240, 240))
        self.assertEqual(media_kernel._clamp_center(0, 0, 320, 240, 240, 240),
                         (120, 120))
        self.assertEqual(
            media_kernel._clamp_center(999, 999, 320, 240, 240, 240),
            (200, 120))

    def test_template_tracker_follows_block(self):
        tracker = media_kernel._TemplateTracker(64, 48)

        def frame(cx):
            data = bytearray(64 * 48)
            for y in range(18, 30):
                for x in range(cx - 6, cx + 6):
                    data[y * 64 + x] = 255
            return bytes(data)

        centers = [tracker.update(frame(32 + i * 2)) for i in range(6)]
        self.assertEqual(centers[0], (32, 24))
        self.assertGreaterEqual(centers[-1][0], 38)
        self.assertLessEqual(centers[-1][0], 44)


@unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
class TrackReframeTest(unittest.TestCase):
    def test_trackreframe_follows_moving_square(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = write_moving_square_video(ffmpeg, folder / "moving.mp4")
            output, report = media_kernel.render_track_reframe(
                ffmpeg, source, (1, 1))
            self.assertTrue(output.is_file())
            self.assertEqual(report["crop"], [240, 240])
            self.assertGreaterEqual(report["frames"], 28)
            centroid = last_frame_bright_centroid_x(ffmpeg, output)
            # A static center crop would leave the square at ~178; the
            # tracked crop keeps it near the middle of the output.
            self.assertTrue(100 <= centroid <= 160, centroid)


def write_identity_cube(path, size=4):
    lines = [f"LUT_3D_SIZE {size}"]
    for b in range(size):
        for g in range(size):
            for r in range(size):
                lines.append(f"{r / (size - 1):.6f} {g / (size - 1):.6f} "
                             f"{b / (size - 1):.6f}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


class CanonLogTest(unittest.TestCase):
    def test_validate_lut_rejects_junk(self):
        for junk in ("", "  ", None, "canon.txt", "does-not-exist.cube"):
            with self.assertRaises(ValueError):
                media_kernel._validate_lut(junk)

    def test_build_clog3_args_quotes_lut_path(self):
        args = media_kernel.build_clog3_args(
            "ffmpeg", "in.mp4", r"C:\luts\o'brien\canon.cube", "out.mkv")
        self.assertIn(r"lut3d=file='C\:/luts/o\'brien/canon.cube'",
                      ",".join(args))
        self.assertIn("copy", args)
        silent = media_kernel.build_clog3_args(
            "ffmpeg", "in.mp4", "canon.cube", "out.mkv", has_audio=False)
        self.assertNotIn("copy", silent)

    @unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
    def test_clog3_generated_render_and_cli(self):
        ffmpeg = find_ffmpeg()
        if not media_kernel.has_filter(ffmpeg, "lut3d"):
            self.skipTest("ffmpeg build lacks lut3d")
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = write_test_video(ffmpeg, folder / "clip.mp4")
            lut = write_identity_cube(folder / "canon.cube")
            output, report = media_kernel.render_canon_log3(
                ffmpeg, source, lut)
            self.assertTrue(output.is_file())
            self.assertTrue(str(output).endswith("_709.mkv"))
            self.assertEqual(report["input"], "Canon C-Log 3 (C-Gamut)")
            self.assertIn("Rec.709", report["output_profile"])
            self.assertEqual(media_kernel._probe_dimensions(ffmpeg, output),
                             media_kernel._probe_dimensions(ffmpeg, source))
            result = subprocess.run(
                [sys.executable, "-m", "media_kernel", "clog3",
                 str(source), "--lut", str(lut)],
                cwd=str(REPO), capture_output=True, text=True, timeout=600)
            self.assertEqual(result.returncode, 0, result.stderr)
            cli_report = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertEqual(cli_report["command"], "clog3")
            self.assertTrue(Path(cli_report["output"]).is_file())


def first_frame_rgb(ffmpeg, source):
    width, height = media_kernel._probe_dimensions(ffmpeg, source)
    result = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-i", str(source), "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, timeout=300)
    return result.stdout[:width * height * 3]


def channel_means(frame):
    return tuple(sum(frame[i::3]) / max(1, len(frame[i::3]))
                 for i in range(3))


class GradeTest(unittest.TestCase):
    def test_merge_params_preset_and_overrides(self):
        params = media_kernel._merge_grade_params("warm")
        self.assertEqual(params["temperature"], 0.6)
        self.assertEqual(params["gamma"], 1.0)
        overridden = media_kernel._merge_grade_params(
            "warm", {"temperature": -0.5})
        self.assertEqual(overridden["temperature"], -0.5)
        for bad_call in (
                lambda: media_kernel._merge_grade_params("nope"),
                lambda: media_kernel._merge_grade_params(
                    None, {"exposure": 2}),
                lambda: media_kernel._merge_grade_params(None, {"gamma": 0}),
                lambda: media_kernel._merge_grade_params(None, {"lift": -0.1}),
                lambda: media_kernel._merge_grade_params(
                    None, {"bogus": 1})):
            with self.assertRaises(ValueError):
                bad_call()

    def test_parse_grade_params_text(self):
        self.assertEqual(media_kernel.parse_grade_params("warm"),
                         ("warm", {}))
        self.assertEqual(media_kernel.parse_grade_params(""), (None, {}))
        preset, overrides = media_kernel.parse_grade_params(
            "exposure=0.1, saturation=1.2")
        self.assertIsNone(preset)
        self.assertEqual(overrides, {"exposure": "0.1", "saturation": "1.2"})
        with self.assertRaises(ValueError):
            media_kernel.parse_grade_params("hello")
        with self.assertRaises(ValueError):
            media_kernel.parse_grade_params("gamma=99")

    def test_build_grade_args_warm_chain(self):
        params = media_kernel._merge_grade_params("warm")
        args = media_kernel.build_grade_args(
            "ffmpeg", "in.mp4", "out.mkv", params)
        joined = ",".join(args)
        self.assertIn("curves=master='0/0.0000", joined)
        self.assertIn("eq=brightness=0:contrast=1:saturation=1.1", joined)
        self.assertIn("colorbalance=rs=0.18:gs=0:bs=-0.18:rm=0.18:gm=0:"
                      "bm=-0.18:rh=0.18:gh=0:bh=-0.18", joined)

    def test_slowmo_crf_override(self):
        args = media_kernel.build_slowmo_args(
            "ffmpeg", "in.mp4", "out.mkv", 2.0, 25.0, crf=12)
        self.assertEqual(args[args.index("-crf") + 1], "12")

    @unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
    def test_grade_generated_directional_and_cli(self):
        ffmpeg = find_ffmpeg()
        for name in ("curves", "eq", "colorbalance"):
            if not media_kernel.has_filter(ffmpeg, name):
                self.skipTest(f"ffmpeg build lacks {name}")
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = write_test_video(ffmpeg, folder / "clip.mp4")
            output, report = media_kernel.render_grade(
                ffmpeg, source, preset="warm")
            self.assertTrue(output.is_file())
            self.assertEqual(report["preset"], "warm")
            self.assertEqual(report["params"]["temperature"], 0.6)
            src_means = channel_means(first_frame_rgb(ffmpeg, source))
            out_means = channel_means(first_frame_rgb(ffmpeg, output))
            self.assertGreater(out_means[0] - out_means[2],
                               src_means[0] - src_means[2])
            lifted, _report = media_kernel.render_grade(
                ffmpeg, source, lift=0.3)
            self.assertGreaterEqual(min(first_frame_rgb(ffmpeg, lifted)), 40)
            result = subprocess.run(
                [sys.executable, "-m", "media_kernel", "grade",
                 str(source), "--preset", "cool", "--crf", "20"],
                cwd=str(REPO), capture_output=True, text=True, timeout=600)
            self.assertEqual(result.returncode, 0, result.stderr)
            cli_report = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertEqual(cli_report["command"], "grade")
            self.assertEqual(cli_report["crf"], 20)


if __name__ == "__main__":
    unittest.main()
