import math
import os
import random
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import denoise
from ffmpeg_tools import find_ffmpeg

RATE = 48000


def write_noisy_wav(path):
    """220 Hz tone + seeded noise for 2 s, then noise only for 1 s."""
    rng = random.Random(42)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        frames = []
        for i in range(RATE * 3):
            t = i / RATE
            tone = int(9000 * math.sin(2 * math.pi * 220 * t)) if t < 2 else 0
            frames.append(struct.pack(
                "<h", max(-32767, min(32767, tone + rng.randint(-4000, 4000)))))
        output.writeframes(b"".join(frames))


def segment_rms(path, start, end):
    with wave.open(str(path)) as wav:
        rate = wav.getframerate()
        samples = struct.unpack("<%dh" % wav.getnframes(),
                                wav.readframes(wav.getnframes()))
    segment = samples[int(start * rate):int(end * rate)]
    return math.sqrt(sum(s * s for s in segment) / len(segment))


def available_model():
    candidate = os.environ.get("KREMIERE_RNNOISE_MODEL", "")
    return candidate if candidate and Path(candidate).is_file() else None


class PureTest(unittest.TestCase):
    def test_build_args_escapes_model_path_and_mix(self):
        args = denoise.build_denoise_args(
            "ffmpeg", "in.wav", r"C:\media\o'brien\std.rnnn", "out.wav", mix=0.5)
        joined = ",".join(args)
        self.assertIn(r"arnndn=model='C:\\media\\o\'brien\\std.rnnn':mix=0.5", joined)
        plain = denoise.build_denoise_args("ffmpeg", "in.wav", "/tmp/std.rnnn", "out.wav")
        self.assertIn("arnndn=model='/tmp/std.rnnn'", ",".join(plain))

    def test_has_arnndn_false_for_missing_ffmpeg(self):
        self.assertFalse(denoise.has_arnndn("definitely-missing-ffmpeg-xyz"))


@unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
class ErrorTest(unittest.TestCase):
    def test_missing_model_and_junk_source_raise(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = folder / "voice.wav"
            write_noisy_wav(source)
            with self.assertRaises(ValueError):
                denoise.render_denoised(ffmpeg, source, folder / "missing.rnnn")
            junk = folder / "junk.wav"
            junk.write_text("not audio", encoding="utf-8")
            model = folder / "model.rnnn"
            model.write_bytes(b"placeholder")
            with self.assertRaises(ValueError):
                denoise.render_denoised(ffmpeg, junk, model)


@unittest.skipUnless(find_ffmpeg() and denoise.has_arnndn(find_ffmpeg())
                     and available_model(), "arnndn filter + KREMIERE_RNNOISE_MODEL required")
class GeneratedDenoiseTest(unittest.TestCase):
    def test_noise_segment_reduces(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = folder / "voice.wav"
            write_noisy_wav(source)
            output, report = denoise.render_denoised(ffmpeg, source, available_model())
            self.assertEqual(output.name, "voice_denoised.wav")
            self.assertEqual(report["output"], str(output))
            self.assertLess(segment_rms(output, 2.2, 2.9),
                            segment_rms(source, 2.2, 2.9) * 0.5)


class GuiTest(unittest.TestCase):
    def test_panel_constructs(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable: {exc}")
        root.withdraw()
        try:
            denoise.show_denoise(root)
            root.update()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
