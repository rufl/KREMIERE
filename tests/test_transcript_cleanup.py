import json
import math
import shutil
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import transcript_cleanup
from ffmpeg_tools import find_ffmpeg, probe_media


def segment(start, end, text, words=None):
    return {"start": start, "end": end, "text": text, "words": words or []}


def write_tone_wav(path, seconds=3.0):
    rate = 16000
    frames = b"".join(
        struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * i / rate)))
        for i in range(int(rate * seconds)))
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(frames)


SRT = (
    "1\n00:00:00,000 --> 00:00:01,000\nhello there\n\n"
    "2\n00:00:01,000 --> 00:00:02,000\num uh\n\n"
    "3\n00:00:02,500 --> 00:00:03,000\ngoodbye now\n"
)


class AnalyzeTest(unittest.TestCase):
    def test_filler_segment_and_pause(self):
        segments = [
            segment(0.0, 1.0, "hello there"),
            segment(1.0, 2.0, "Um, uh..."),
            segment(3.5, 4.5, "goodbye now"),
        ]
        cuts = transcript_cleanup.analyze_cleanup(segments)
        self.assertEqual([(c["kind"], c["start"], c["end"]) for c in cuts],
                         [("filler-segment", 1.0, 2.0), ("pause", 2.0, 3.5)])

    def test_short_gap_and_meaningful_like_are_kept(self):
        segments = [
            segment(0.0, 1.0, "I like it"),
            segment(1.3, 2.0, "um yes"),
        ]
        self.assertEqual(transcript_cleanup.analyze_cleanup(segments), [])

    def test_word_level_filler_only(self):
        segments = [segment(4.6, 5.6, "well um yes", words=[
            {"word": "well", "start": 4.6, "end": 4.9},
            {"word": "um", "start": 4.9, "end": 5.2},
            {"word": "yes", "start": 5.2, "end": 5.6},
        ])]
        cuts = transcript_cleanup.analyze_cleanup(segments)
        self.assertEqual([(c["kind"], c["start"], c["end"]) for c in cuts],
                         [("filler-word", 4.9, 5.2)])

    def test_invalid_min_pause(self):
        with self.assertRaises(ValueError):
            transcript_cleanup.analyze_cleanup([], min_pause=0)

    def test_keep_after_cuts_and_min_keep(self):
        cuts = [{"kind": "pause", "start": 1.0, "end": 2.0, "text": ""}]
        self.assertEqual(transcript_cleanup.keep_after_cuts(cuts, 4.0, margin=0.0),
                         [(0.0, 1.0), (2.0, 4.0)])
        sliver = [{"kind": "pause", "start": 0.0, "end": 2.95, "text": ""}]
        self.assertEqual(transcript_cleanup.keep_after_cuts(sliver, 3.0, margin=0.0), [])


@unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
class RenderTest(unittest.TestCase):
    def test_render_cleaned_copy_and_report(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = folder / "talk.wav"
            write_tone_wav(source)
            output, report = transcript_cleanup.render_cleanup(
                ffmpeg, source, SRT, min_pause=0.4)
            self.assertTrue(output.is_file() and output.stat().st_size > 0)
            self.assertEqual(output.name, "talk_cleaned.wav")
            kinds = [(c["kind"], c["start"]) for c in report["cuts"]]
            self.assertIn(("filler-segment", 1.0), kinds)
            self.assertIn(("pause", 2.0), kinds)
            cleaned = probe_media(ffmpeg, output)
            self.assertLess(cleaned["duration"], 2.2)
            reports = list(folder.glob("*_cleanup.json"))
            self.assertEqual(len(reports), 1)
            self.assertEqual(reports[0].name, "talk_cleanup.json")

    def test_no_cuts_raises(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "talk.wav"
            write_tone_wav(source)
            srt = ("1\n00:00:00,000 --> 00:00:01,000\nhello there\n\n"
                   "2\n00:00:01,200 --> 00:00:02,000\ngoodbye now\n")
            with self.assertRaises(ValueError):
                transcript_cleanup.render_cleanup(ffmpeg, source, srt)


OTIO_SRT = ("1\n00:00:00,000 --> 00:00:01,000\nhello there\n\n"
       "2\n00:00:01,000 --> 00:00:02,000\nUm uh...\n\n"
       "3\n00:00:02,000 --> 00:00:04,000\nmore to say\n")


def ranges_of(clip):
    rng = clip["source_range"]
    return (rng["start_time"]["value"], rng["duration"]["value"],
            rng["start_time"]["rate"])


class OtioPureTest(unittest.TestCase):
    def test_audio_only_shape_and_frames(self):
        timeline = transcript_cleanup.keep_ranges_to_otio(
            "C:/media/talk.wav", [(1.0, 2.5), (4.0, 5.0)], 30.0, 6.0,
            False, True)
        self.assertEqual(timeline["OTIO_SCHEMA"], "Timeline.1")
        self.assertEqual(timeline["name"], "talk (cleaned)")
        tracks = timeline["tracks"]["children"]
        self.assertEqual([(t["name"], t["kind"]) for t in tracks],
                         [("A1", "Audio")])
        clips = tracks[0]["children"]
        self.assertEqual([ranges_of(c) for c in clips],
                         [(30, 45, 30.0), (120, 30, 30.0)])
        reference = clips[0]["media_reference"]
        self.assertEqual(reference["OTIO_SCHEMA"], "ExternalReference.1")
        self.assertTrue(reference["target_url"].startswith("file:///"))
        available = reference["available_range"]
        self.assertEqual(available["duration"]["value"], 180)

    def test_av_source_gets_video_and_audio_tracks(self):
        timeline = transcript_cleanup.keep_ranges_to_otio(
            "C:/media/clip.mp4", [(0.5, 1.5)], 25.0, 6.0, True, True)
        tracks = timeline["tracks"]["children"]
        self.assertEqual([(t["name"], t["kind"]) for t in tracks],
                         [("V1", "Video"), ("A1", "Audio")])
        for track in tracks:
            self.assertEqual(len(track["children"]), 1)
            self.assertEqual(ranges_of(track["children"][0]), (12, 25, 25.0))

    def test_invalid_inputs_raise(self):
        with self.assertRaises(ValueError):
            transcript_cleanup.keep_ranges_to_otio(
                "C:/media/talk.wav", [], 30.0, 6.0, False, True)
        with self.assertRaises(ValueError):
            transcript_cleanup.keep_ranges_to_otio(
                "C:/media/talk.wav", [(0.0, 1.0)], 0.0, 6.0, False, True)
        with self.assertRaises(ValueError):
            transcript_cleanup.keep_ranges_to_otio(
                "C:/media/talk.wav", [(0.0, 1.0)], 30.0, 6.0, False, False)


@unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
class OtioExportTest(unittest.TestCase):
    def test_export_writes_otio_and_report(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "talk.wav"
            write_tone_wav(source)
            target, report = transcript_cleanup.export_cleanup_otio(
                ffmpeg, source, OTIO_SRT)
            self.assertTrue(target.is_file())
            self.assertEqual(target.name, "talk_cleaned.otio")
            timeline = json.loads(target.read_text(encoding="utf-8"))
            tracks = timeline["tracks"]["children"]
            self.assertEqual([t["kind"] for t in tracks], ["Audio"])
            self.assertEqual(len(tracks[0]["children"]), len(report["keep"]))
            self.assertEqual(report["fps"], 25.0)
            self.assertEqual(report["output"], str(target))
            report_path = Path(folder) / "talk_cleanup.json"
            self.assertTrue(report_path.is_file())
            self.assertEqual(json.loads(report_path.read_text(
                encoding="utf-8"))["output"], str(target))

    def test_no_cuts_raises(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "talk.wav"
            write_tone_wav(source)
            srt = ("1\n00:00:00,000 --> 00:00:01,000\nhello there\n\n"
                   "2\n00:00:01,200 --> 00:00:02,000\ngoodbye now\n")
            with self.assertRaises(ValueError):
                transcript_cleanup.export_cleanup_otio(ffmpeg, source, srt)

class GuiTest(unittest.TestCase):
    def test_panel_constructs(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable: {exc}")
        root.withdraw()
        try:
            transcript_cleanup.show_transcript_cleanup(root)
            root.update()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
