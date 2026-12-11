import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import audio_duck
from ffmpeg_tools import find_ffmpeg


def write_tone(path, active):
    rate = 16000
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(rate)
        frames = bytearray()
        for index in range(rate * 3):
            seconds = index / rate
            amplitude = 0.6 if active(seconds) else 0.0
            sample = int(32767 * amplitude *
                         math.sin(2 * math.pi * 440 * seconds))
            frames.extend(struct.pack("<h", sample))
        stream.writeframes(frames)


def rms_at(path, start, end):
    with wave.open(str(path), "rb") as stream:
        stream.setpos(int(start * stream.getframerate()))
        count = int((end - start) * stream.getframerate())
        raw = stream.readframes(count)
        samples = struct.unpack("<" + "h" * (len(raw) // 2), raw)
        return math.sqrt(sum(value * value for value in samples) /
                         len(samples))


class DuckTest(unittest.TestCase):
    def test_controls_are_bounded(self):
        args = audio_duck.build_duck_args(
            "ffmpeg", "music.wav", "voice.wav", "out.wav", 3.0)
        self.assertIn("sidechaincompress=", args[args.index("-filter_complex") + 1])
        self.assertEqual(args[args.index("-map") + 1], "[ducked]")
        for controls in ({"ratio": 21}, {"threshold_db": float("nan")},
                         {"attack_ms": 0}):
            with self.assertRaises(ValueError):
                audio_duck.build_duck_args(
                    "ffmpeg", "music.wav", "voice.wav", "out.wav",
                    3.0, **controls)

    @unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
    def test_generated_dialogue_reduces_music_only_during_speech(self):
        with tempfile.TemporaryDirectory() as folder:
            music = Path(folder) / "music.wav"
            voice = Path(folder) / "dialogue.wav"
            write_tone(music, lambda _: True)
            write_tone(voice, lambda seconds: 1 <= seconds < 2)
            original_music = music.read_bytes()
            output = audio_duck.render_ducked(
                find_ffmpeg(), music, voice, threshold_db=-35,
                ratio=12, attack_ms=20, release_ms=200)
            self.assertTrue(output.is_file())
            self.assertEqual(music.read_bytes(), original_music)
            before = rms_at(output, 0.3, 0.8)
            during = rms_at(output, 1.3, 1.8)
            after = rms_at(output, 2.4, 2.9)
            self.assertLess(during, before * 0.7)
            self.assertGreater(after, during * 1.2)
            with wave.open(str(output), "rb") as stream:
                self.assertAlmostEqual(stream.getnframes() /
                                       stream.getframerate(), 3.0, delta=0.05)
            with self.assertRaises(ValueError):
                audio_duck.render_ducked(find_ffmpeg(), music, music)
            with self.assertRaises(ValueError):
                audio_duck.render_ducked(find_ffmpeg(), music, voice,
                                         output=output)


if __name__ == "__main__":
    unittest.main()
