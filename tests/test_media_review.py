import json
import math
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import media_review
from ffmpeg_tools import find_ffmpeg


class MediaReviewTest(unittest.TestCase):
    def test_log_parsing_keeps_order_and_trailing_event(self):
        black = "black_start:0 black_end:1 black_duration:1\nblack_start:3\n"
        self.assertEqual(media_review.parse_scan_events(black, "black", 4), [
            {"kind": "black", "start": 0.0, "end": 1.0},
            {"kind": "black", "start": 3.0, "end": 4},
        ])
        freeze = "freeze_start: 2.4\nfreeze_end: 4.1 | freeze_duration: 1.7\n"
        self.assertEqual(media_review.parse_scan_events(freeze, "freeze"),
                         [{"kind": "freeze", "start": 2.4, "end": 4.1}])
        with self.assertRaises(ValueError):
            media_review.parse_scan_events("", "missing")

    def test_transcript_and_qc_search(self):
        report = {"events": [{"kind": "silence", "start": 1, "end": 2}]}
        srt = "1\n00:00:03,000 --> 00:00:04,000\nHello world\n"
        ranges = media_review.review_ranges(report, srt)
        self.assertEqual([row["kind"] for row in ranges],
                         ["silence", "transcript"])
        self.assertEqual(media_review.search_ranges(ranges, "HELLO"),
                         [ranges[1]])
        self.assertEqual(media_review.search_ranges(ranges, "world transcript"),
                         [ranges[1]])

    def test_report_is_new_file_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "clip.wav"
            source.write_bytes(b"source")
            report = {"source": str(source), "events": [], "duration": 1}
            first = media_review.save_report(report)
            second = media_review.save_report(report)
            self.assertNotEqual(first, second)
            self.assertEqual(source.read_bytes(), b"source")
            self.assertEqual(json.loads(first.read_text(encoding="utf-8"))["ranges"], [])

    @unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
    def test_generated_audio_silence_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "sample.wav"
            rate = 16000
            with wave.open(str(source), "wb") as output:
                output.setnchannels(1)
                output.setsampwidth(2)
                output.setframerate(rate)
                silent = b"\x00\x00" * rate
                tone = b"".join(struct.pack("<h", int(12000 * math.sin(
                    2 * math.pi * 440 * index / rate))) for index in range(rate))
                output.writeframes(silent + tone)
            report = media_review.inspect_media(find_ffmpeg(), source)
            self.assertTrue(report["has_audio"])
            self.assertFalse(report["has_video"])
            self.assertTrue(any(event["kind"] == "silence" and
                                event["start"] < 0.2 and event["end"] > 0.8
                                for event in report["events"]), report["events"])

    @unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
    def test_generated_black_video_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "black.mkv"
            made = subprocess.run(
                [str(find_ffmpeg()), "-y", "-f", "lavfi", "-i",
                 "color=c=black:s=64x64:r=10:d=2", "-c:v", "mpeg4",
                 str(source)], capture_output=True, text=True)
            self.assertEqual(made.returncode, 0, made.stderr[-500:])
            report = media_review.inspect_media(find_ffmpeg(), source)
            self.assertTrue(report["has_video"])
            self.assertTrue(any(event["kind"] == "black" and
                                event["start"] < 0.2 and event["end"] > 1.5
                                for event in report["events"]), report["events"])


if __name__ == "__main__":
    unittest.main()
