import json
import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import music_fit
from ffmpeg_tools import find_ffmpeg, probe_media

RATE = 16000


def write_tone_wav(path, seconds=2.0):
    frames = int(RATE * seconds)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        output.writeframes(b"".join(
            struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * i / RATE)))
            for i in range(frames)))

def write_two_tone_wav(path, seconds=4.0, split=2.0):
    """440 Hz before ``split``, 880 Hz after; loop seam blends the two."""
    frames = int(RATE * seconds)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        samples = []
        for i in range(frames):
            freq = 440 if i / RATE < split else 880
            samples.append(int(12000 * math.sin(2 * math.pi * freq * i / RATE)))
        output.writeframes(b"".join(struct.pack("<h", s) for s in samples))


def goertzel_power(samples, freq):
    re = sum(s * math.cos(2 * math.pi * freq * i / RATE)
             for i, s in enumerate(samples))
    im = sum(s * math.sin(2 * math.pi * freq * i / RATE)
             for i, s in enumerate(samples))
    return re * re + im * im


def read_window(path, start, end):
    with wave.open(str(path), "rb") as handle:
        frames = handle.readframes(handle.getnframes())
    samples = struct.unpack(f"<{len(frames) // 2}h", frames)
    return samples[int(start * RATE):int(end * RATE)]


def write_click_wav(path, seconds=4.0):
    """Short loud bursts every 0.5 s (from 0.45 s) over silence."""
    frames = int(RATE * seconds)
    samples = []
    for i in range(frames):
        t = i / RATE
        phase = t - 0.45
        burst = 0.0 <= phase % 0.5 < 0.05
        samples.append(int(12000 * math.sin(2 * math.pi * 1000 * t)) if burst else 0)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        output.writeframes(b"".join(struct.pack("<h", s) for s in samples))


class PureTest(unittest.TestCase):
    def test_parse_beats_skips_junk_and_negatives(self):
        text = "1.959161\n2.455442\n\nnot a beat\n3.0 extra\n-1.5\n"
        self.assertEqual(music_fit.parse_beats(text), [1.959161, 2.455442, 3.0])

    def test_snap_cut_last_beat_within_eighty_percent(self):
        beats = [0.5, 1.0, 1.5, 2.0]
        self.assertEqual(music_fit.snap_cut(beats, 1.7), 1.5)
        self.assertEqual(music_fit.snap_cut(beats, 0.4), 0.4)
        self.assertEqual(music_fit.snap_cut([0.1], 2.0), 2.0)
        self.assertEqual(music_fit.snap_cut([], 2.0), 2.0)

    def test_plan_fit_trim_loop_and_snap_off(self):
        self.assertEqual(music_fit.plan_fit(4.0, 3.5, [1.0, 2.0, 3.0]), (3.0, False))
        self.assertEqual(music_fit.plan_fit(2.0, 3.5, [1.0, 2.0, 3.0]), (3.0, True))
        self.assertEqual(music_fit.plan_fit(2.0, 3.5, [], beat_snap=False), (3.5, True))
        with self.assertRaises(ValueError):
            music_fit.plan_fit(0.0, 3.5)

    def test_build_args_loop_and_fades(self):
        args = music_fit.build_fit_args("ffmpeg", "in.wav", "out.wav", 3.0, True, 0.5, 1.0)
        self.assertEqual(args[args.index("-stream_loop") + 1], "-1")
        joined = ",".join(args)
        self.assertIn("afade=t=in:st=0:d=0.500", joined)
        self.assertIn("afade=t=out:st=2.000:d=1.000", joined)
        self.assertEqual(args[-4:], ["-vn", "-c:a", "pcm_s16le", "out.wav"])

    def test_plan_loop_repeats_covers_target(self):
        self.assertEqual(music_fit.plan_loop_repeats(4.0, 7.0, 1.0), 2)
        self.assertEqual(music_fit.plan_loop_repeats(2.0, 5.0, 1.0), 4)
        self.assertEqual(music_fit.plan_loop_repeats(2.0, 5.0, 0.0), 3)
        self.assertEqual(music_fit.plan_loop_repeats(4.0, 3.0, 1.0), 1)
        with self.assertRaises(ValueError):
            music_fit.plan_loop_repeats(2.0, 5.0, 2.0)
        with self.assertRaises(ValueError):
            music_fit.plan_loop_repeats(2.0, 5.0, -0.5)

    def test_build_args_crossfade_joins_repeats(self):
        args = music_fit.build_fit_args(
            "ffmpeg", "in.wav", "out.wav", 7.0, True, 0.5, 1.0,
            duration=4.0, loop_crossfade=1.0)
        joined = ",".join(args)
        self.assertNotIn("-stream_loop", args)
        self.assertIn("-filter_complex", args)
        self.assertEqual(args.count("-i"), 2)
        self.assertIn("[0:a]atrim=0:4.000", joined)
        self.assertIn("[1:a]atrim=0:4.000", joined)
        self.assertIn("atrim=0:7.000", joined)
        self.assertEqual(args[-4:], ["-vn", "-c:a", "pcm_s16le", "out.wav"])
        with self.assertRaises(ValueError):
            music_fit.build_fit_args(
                "ffmpeg", "in.wav", "out.wav", 7.0, True,
                loop_crossfade=1.0)


@unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
class GeneratedFitTest(unittest.TestCase):
    def test_loop_extends_short_source(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "music.wav"
            write_tone_wav(source, 2.0)
            output, report = music_fit.fit_music(
                ffmpeg, source, 3.2, fade_in=0.2, fade_out=0.2, aubiotrack=False)
            self.assertEqual(output.name, "music_fit.wav")
            self.assertTrue(report["looped"])
            self.assertEqual(report["cut_at"], 3.2)
            self.assertAlmostEqual(probe_media(ffmpeg, output)["duration"], 3.2, delta=0.25)
            saved = Path(folder) / "music_fit.json"
            self.assertEqual(json.loads(saved.read_text(encoding="utf-8"))["output"],
                             str(output))

    def test_trim_shortens_long_source(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "music.wav"
            write_tone_wav(source, 4.0)
            output, report = music_fit.fit_music(
                ffmpeg, source, 1.5, fade_in=0.1, fade_out=0.1, aubiotrack=False)
            self.assertFalse(report["looped"])
            self.assertAlmostEqual(probe_media(ffmpeg, output)["duration"], 1.5, delta=0.25)

    def test_loop_crossfade_blends_seam_tones(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "two.wav"
            write_two_tone_wav(source, 4.0)
            output, report = music_fit.fit_music(
                ffmpeg, source, 7.0, fade_in=0.1, fade_out=0.1,
                aubiotrack=False, loop_crossfade=1.0)
            self.assertTrue(report["looped"])
            self.assertEqual(report["loop_crossfade"], 1.0)
            self.assertEqual(report["loop_repeats"], 2)
            self.assertAlmostEqual(
                probe_media(ffmpeg, output)["duration"], 7.0, delta=0.25)
            # Overlap window (output 3-4 s): the 880 Hz tail fades out
            # while the 440 Hz head fades in, so both tones are present
            # near its centre; a hard loop would contain only 880 Hz.
            window = read_window(output, 3.4, 3.6)
            p440 = goertzel_power(window, 440)
            p880 = goertzel_power(window, 880)
            ratio = p440 / (p440 + p880)
            self.assertGreater(ratio, 0.15)
            self.assertLess(ratio, 0.85)

    def test_invalid_inputs_raise(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "music.wav"
            write_tone_wav(source, 1.0)
            with self.assertRaises(ValueError):
                music_fit.fit_music(ffmpeg, source, 0)
            junk = Path(folder) / "junk.wav"
            junk.write_text("not audio", encoding="utf-8")
            with self.assertRaises(ValueError):
                music_fit.fit_music(ffmpeg, junk, 2.0, aubiotrack=False)


@unittest.skipUnless(music_fit.find_aubiotrack(find_ffmpeg()), "aubiotrack not available")
class AubiotrackTest(unittest.TestCase):
    def test_beats_detected_and_cut_snaps(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "clicks.wav"
            write_click_wav(source)
            beats = music_fit.detect_beats(source, music_fit.find_aubiotrack(ffmpeg))
            self.assertTrue(beats)
            output, report = music_fit.fit_music(ffmpeg, source, 3.2)
            self.assertGreaterEqual(report["beats_found"], 1)
            self.assertLessEqual(report["cut_at"], 3.2)


class GuiTest(unittest.TestCase):
    def test_panel_constructs(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable: {exc}")
        root.withdraw()
        try:
            music_fit.show_music_fit(root)
            root.update()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
