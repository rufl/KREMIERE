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
        self.assertIn("setpts=PTS/2", joined)
        self.assertIn("atempo=0.5", joined)
        silent = media_kernel.build_slowmo_args(
            "ffmpeg", "in.mp4", "out.mkv", 2.0, 10.0, has_audio=False)
        self.assertNotIn("-af", silent)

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

    def test_stabilize_renders_and_cleans_transforms(self):
        if not has_all(self.ffmpeg, "vidstabdetect", "vidstabtransform"):
            self.skipTest("ffmpeg build lacks vidstab filters")
        output, report = media_kernel.render_stabilize(self.ffmpeg, self.source, 10)
        self.assertEqual(output.name, "clip_stabilized.mkv")
        self.assertEqual(report["command"], "stabilize")
        duration = _duration(self.ffmpeg, output, probe_media(self.ffmpeg, output))
        self.assertAlmostEqual(duration, 2.0, delta=0.5)
        self.assertEqual(list(Path(self.folder.name).glob("*.trf")), [])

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


if __name__ == "__main__":
    unittest.main()
