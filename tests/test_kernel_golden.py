"""Golden-frame regression checks for the media kernel.

Each kernel command renders a deterministic synthetic scene and the
output frames are asserted on statistical properties (channel means,
bright-pixel centroids, durations) with generous tolerances. Hash
goldens would break across FFmpeg builds; frame statistics pin the
visual behaviour (motion retimed, subject tracked, grade warmed,
transition blended) without pinning the encoder.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import media_kernel
from ffmpeg_tools import _run, find_ffmpeg, probe_media

REPO = Path(__file__).resolve().parent.parent


def _lavfi(ffmpeg, path, video, audio=True):
    args = [ffmpeg, "-y", "-hide_banner", "-f", "lavfi", "-i", video]
    if audio:
        args += ["-f", "lavfi", "-i",
                 "sine=frequency=440:sample_rate=44100:duration=3"]
        args += ["-map", "0:v", "-map", "1:a", "-c:a", "aac",
                 "-shortest"]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)]
    result = _run(args)
    if result.returncode != 0:
        raise RuntimeError(result.stderr or "fixture generation failed")
    return path


def write_tracked_scene(ffmpeg, path, jitter=False):
    """320x240 mid-blue scene, white 48px square + sine tone, 3 s.

    Move mode (10 fps): square starts centered, drifts right 45 px/s.
    Jitter mode (30 fps): square oscillates +-12 px around center.
    Frames are piped raw (drawbox expressions do not reliably
    re-evaluate per frame across builds), then tone is muxed in.
    """
    import math
    fps = 30 if jitter else 10
    width, height, square = 320, 240, 48
    silent = path.with_suffix(".silent.mp4")
    proc = subprocess.Popen(
        [str(ffmpeg), "-y", "-hide_banner", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps),
         "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         str(silent)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)
    background = bytes((40, 70, 120)) * (width * height)
    bright = b"\xff\xff\xff" * square
    for i in range(fps * 3):
        if jitter:
            sx = 136 + round(12 * math.sin(55 * i / fps))
        else:
            sx = 136 + round(45 * i / fps)
        frame = bytearray(background)
        for y in range(96, 96 + square):
            base = (y * width + sx) * 3
            frame[base:base + square * 3] = bright
        proc.stdin.write(bytes(frame))
    proc.stdin.close()
    proc.wait(timeout=300)
    result = _run([ffmpeg, "-y", "-hide_banner", "-i", str(silent),
                   "-f", "lavfi", "-i",
                   "sine=frequency=440:sample_rate=44100:duration=3",
                   "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                   "-c:a", "aac", "-shortest", str(path)])
    silent.unlink(missing_ok=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr or "scene mux failed")
    return path


def write_color(ffmpeg, path, color, duration=2):
    return _lavfi(ffmpeg, path,
                  f"color=c={color}:s=320x240:r=10:d={duration}")


def frame_at(ffmpeg, path, at):
    """Frame at `at` seconds via output seek (decode from start);
    input seeking miscounts frames on some kernel outputs (slow-mo)."""
    width, height = media_kernel._probe_dimensions(ffmpeg, path)
    result = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-loglevel", "error",
         "-i", str(path), "-ss", str(at), "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, timeout=300)
    frame = result.stdout
    if len(frame) < width * height * 3:
        raise AssertionError(f"no frame at t={at} in {path}")
    return frame, width, height


def channel_means(frame):
    totals = [0, 0, 0]
    count = 0
    for i in range(0, len(frame) - 2, 3 * 7):
        totals[0] += frame[i]
        totals[1] += frame[i + 1]
        totals[2] += frame[i + 2]
        count += 1
    return tuple(t / max(1, count) for t in totals)


def bright_centroid_x(frame, width, height):
    total = count = 0
    for y in range(height):
        base = y * width * 3
        for x in range(width):
            i = base + x * 3
            if min(frame[i], frame[i + 1], frame[i + 2]) > 190:
                total += x
                count += 1
    if not count:
        raise AssertionError("no bright pixels in frame")
    return total / count


def region_mean(frame, width, x0, y0, x1, y1):
    total = count = 0
    for y in range(y0, y1):
        base = y * width * 3
        for x in range(x0, x1):
            i = base + x * 3
            total += frame[i] + frame[i + 1] + frame[i + 2]
            count += 3
    return total / max(1, count)


def accent_pixels(frame, width, height):
    count = 0
    for i in range(0, width * height * 3, 3):
        r, g, b = frame[i], frame[i + 1], frame[i + 2]
        if r > 150 and g > 150 and b < 110:
            count += 1
    return count


def duration_of(ffmpeg, path):
    return float(probe_media(ffmpeg, path)["duration"] or 0)


def has_audio(ffmpeg, path):
    return bool(probe_media(ffmpeg, path)["has_audio"])


@unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
class GoldenTest(unittest.TestCase):
    def setUp(self):
        self.ffmpeg = find_ffmpeg()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def require(self, *filters):
        for name in filters:
            if not media_kernel.has_filter(self.ffmpeg, name):
                self.skipTest(f"ffmpeg build lacks {name}")

    def test_slowmo_moves_and_stretches(self):
        self.require("minterpolate")
        source = write_tracked_scene(self.ffmpeg,
                                     self.folder / "scene.mp4")
        output, report = media_kernel.render_slowmo(
            self.ffmpeg, source, 2.0)
        self.assertTrue(report["verification"]["verified"])
        self.assertAlmostEqual(duration_of(self.ffmpeg, output), 6.0,
                               delta=0.6)
        self.assertTrue(has_audio(self.ffmpeg, output))
        early, w, h = frame_at(self.ffmpeg, output, 1.0)
        late, _, _ = frame_at(self.ffmpeg, output, 5.0)
        self.assertLess(bright_centroid_x(early, w, h),
                        bright_centroid_x(late, w, h) - 20)

    def test_stabilize_reduces_centroid_jitter(self):
        self.require("vidstabdetect", "vidstabtransform")
        source = write_tracked_scene(
            self.ffmpeg, self.folder / "jitter.mp4", jitter=True)
        output, report = media_kernel.render_stabilize(
            self.ffmpeg, source, smoothing=30)
        self.assertTrue(report["verification"]["verified"])

        def variance(path):
            centroids = []
            for at in (0.3, 0.7, 1.1, 1.5, 1.9, 2.3, 2.7):
                frame, w, h = frame_at(self.ffmpeg, path, at)
                centroids.append(bright_centroid_x(frame, w, h))
            mean = sum(centroids) / len(centroids)
            return sum((c - mean) ** 2 for c in centroids) / len(centroids)

        self.assertLess(variance(output), variance(source) * 0.5)

    def test_trackreframe_keeps_subject_centered(self):
        self.require("vidstabdetect")
        source = write_tracked_scene(self.ffmpeg,
                                    self.folder / "scene.mp4")
        output, report = media_kernel.render_track_reframe(
            self.ffmpeg, source, ratio=(9, 16))
        self.assertTrue(report["verification"]["verified"])
        width, height = media_kernel._probe_dimensions(self.ffmpeg, output)
        # 9:16 of 240 high is 135 wide; yuv420 rounds the crop to even.
        self.assertEqual((width, height), (134, 240))
        center = width / 2
        centroids = []
        for at in (0.3, 1.5, 2.7):
            frame, w, h = frame_at(self.ffmpeg, output, at)
            centroids.append(bright_centroid_x(frame, w, h))
        for centroid in centroids:
            self.assertAlmostEqual(centroid, center, delta=35)
        self.assertLess(max(centroids) - min(centroids), 45)

    def test_clog3_lut_halving_red_drops_red_mean(self):
        self.require("lut3d")
        source = _lavfi(self.ffmpeg, self.folder / "src.mp4",
                        "testsrc2=s=320x240:r=10:d=2")
        lut = self.folder / "half-red.cube"
        lines = ["LUT_3D_SIZE 2", "DOMAIN_MIN 0 0 0", "DOMAIN_MAX 1 1 1"]
        for b in (0, 1):
            for g in (0, 1):
                for r in (0, 1):
                    lines.append(f"{r * 0.5} {g} {b}")
        lut.write_text("\n".join(lines) + "\n", encoding="utf-8")
        output, report = media_kernel.render_canon_log3(
            self.ffmpeg, source, lut)
        self.assertTrue(report["verification"]["verified"])
        before, _, _ = frame_at(self.ffmpeg, source, 0.5)
        after, _, _ = frame_at(self.ffmpeg, output, 0.5)
        self.assertLess(channel_means(after)[0],
                        channel_means(before)[0] - 8)

    def test_grade_warm_shifts_temperature(self):
        self.require("eq", "colorbalance", "curves")
        source = _lavfi(self.ffmpeg, self.folder / "src.mp4",
                        "color=c=0x404040:s=320x240:r=10:d=2")
        output, report = media_kernel.render_grade(
            self.ffmpeg, source, preset="warm")
        self.assertTrue(report["verification"]["verified"])
        before = channel_means(frame_at(self.ffmpeg, source, 0.5)[0])
        after = channel_means(frame_at(self.ffmpeg, output, 0.5)[0])
        # Warmth is a red/blue spread (temperature is shadows-weighted
        # colorbalance); a master curve may shift all channels together.
        self.assertGreater((after[0] - after[2]),
                           (before[0] - before[2]) + 6)

    def test_transition_dissolve_blends_hardcut_concatenates(self):
        self.require("xfade")
        red = write_color(self.ffmpeg, self.folder / "red.mp4", "red")
        blue = write_color(self.ffmpeg, self.folder / "blue.mp4", "blue")
        joined, report = media_kernel.render_transition(
            self.ffmpeg, red, blue, transition="dissolve", duration=1.0)
        self.assertTrue(report["verification"]["verified"])
        self.assertAlmostEqual(duration_of(self.ffmpeg, joined), 3.0,
                               delta=0.5)
        start = channel_means(frame_at(self.ffmpeg, joined, 0.4)[0])
        middle = channel_means(frame_at(self.ffmpeg, joined, 1.5)[0])
        end = channel_means(frame_at(self.ffmpeg, joined, 2.6)[0])
        self.assertGreater(start[0], 140)
        self.assertLess(start[2], 90)
        self.assertGreater(middle[0], 60)
        self.assertGreater(middle[2], 60)
        self.assertLess(end[0], 90)
        self.assertGreater(end[2], 140)
        cut, _ = media_kernel.render_transition(
            self.ffmpeg, red, blue, transition="hardcut", duration=1.0)
        self.assertAlmostEqual(duration_of(self.ffmpeg, cut), 4.0,
                               delta=0.5)
        before = channel_means(frame_at(self.ffmpeg, cut, 1.9)[0])
        after = channel_means(frame_at(self.ffmpeg, cut, 2.1)[0])
        self.assertGreater(before[0], 140)
        self.assertLess(after[0], 90)

    def test_lowerthird_window_and_accent(self):
        self.require("drawbox", "drawtext", "overlay", "fade")
        source = write_tracked_scene(self.ffmpeg,
                                    self.folder / "scene.mp4")
        output, report = media_kernel.render_lowerthird(
            self.ffmpeg, source, "Jane Doe", title="Editor",
            start=1.0, duration=1.0)
        self.assertTrue(report["verification"]["verified"])
        src_out, _, _ = frame_at(self.ffmpeg, source, 1.5)
        out_in, w, h = frame_at(self.ffmpeg, output, 1.5)
        out_pre, _, _ = frame_at(self.ffmpeg, output, 0.3)
        src_pre, _, _ = frame_at(self.ffmpeg, source, 0.3)
        self.assertGreater(accent_pixels(out_in, w, h), 40)
        self.assertGreater(
            abs(region_mean(out_in, w, 10, 185, 210, 232)
                - region_mean(src_out, w, 10, 185, 210, 232)), 8)
        self.assertAlmostEqual(
            region_mean(out_pre, w, 10, 185, 210, 232),
            region_mean(src_pre, w, 10, 185, 210, 232), delta=7)

    def test_proxy_dimensions_duration_and_audio(self):
        encoders = media_kernel._parse_encoders(
            _run([str(self.ffmpeg), "-hide_banner", "-encoders"]).stdout
            or "")
        if "libx264" not in encoders:
            self.skipTest("ffmpeg build lacks libx264")
        source = write_tracked_scene(self.ffmpeg,
                                    self.folder / "scene.mp4")
        output, report = media_kernel.render_proxy(
            self.ffmpeg, source, width=160, encoder="libx264")
        self.assertTrue(report["verification"]["verified"])
        self.assertEqual(
            media_kernel._probe_dimensions(self.ffmpeg, output),
            (160, 120))
        self.assertAlmostEqual(duration_of(self.ffmpeg, output), 3.0,
                               delta=0.5)
        self.assertTrue(has_audio(self.ffmpeg, output))


if __name__ == "__main__":
    unittest.main()
