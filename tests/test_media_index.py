import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import media_index
from ffmpeg_tools import find_ffmpeg


def write_wav(path, silent_first=False):
    rate = 16000
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        tone = b"".join(struct.pack("<h", int(12000 * math.sin(
            2 * math.pi * 440 * index / rate))) for index in range(rate))
        silent = b"\x00\x00" * rate
        output.writeframes((silent + tone) if silent_first else tone)


def write_srt(path, text):
    path.write_text(f"1\n00:00:01,000 --> 00:00:01,800\n{text}\n",
                    encoding="utf-8")


class DiscoverTest(unittest.TestCase):
    def test_discover_media_and_matching_srt(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for name in ("b.wav", "a.mp4", "notes.txt", "a.srt", "B.SRT"):
                (folder / name).write_text("x", encoding="utf-8")
            found = media_index.discover_media(folder)
            self.assertEqual([p.name for p in found], ["a.mp4", "b.wav"])
            self.assertEqual(media_index.matching_srt(folder / "a.mp4"),
                             folder / "a.srt")
            self.assertEqual(media_index.matching_srt(folder / "b.wav"),
                             folder / "B.SRT")
            self.assertIsNone(media_index.matching_srt(folder / "missing.mp4"))


class SearchIndexPureTest(unittest.TestCase):
    def test_search_sorted_across_sources_and_all_terms(self):
        index = {"sources": [
            {"source": "zebra.mp4", "ranges": [
                {"start": 5.0, "end": 6.0, "kind": "transcript", "text": "shared word"}]},
            {"source": "alpha.mp4", "ranges": [
                {"start": 9.0, "end": 10.0, "kind": "transcript", "text": "other"},
                {"start": 2.0, "end": 3.0, "kind": "silence", "text": "silence"}]},
        ]}
        hits = media_index.search_index(index, "")
        self.assertEqual([(Path(h["source"]).name, h["start"]) for h in hits],
                         [("alpha.mp4", 2.0), ("alpha.mp4", 9.0), ("zebra.mp4", 5.0)])
        self.assertEqual(len(media_index.search_index(index, "shared")), 1)
        self.assertEqual(media_index.search_index(index, "shared other"), [])


class SaveLoadTest(unittest.TestCase):
    def test_roundtrip_unique_and_invalid(self):
        index = {"version": 1, "created_at": "2026-12-12T00:00:00+00:00",
                 "sources": [{"source": "a.mp4", "ranges": []}], "errors": []}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            first = media_index.save_index(index, folder=folder)
            second = media_index.save_index(index, folder=folder)
            self.assertNotEqual(first, second)
            self.assertEqual(media_index.load_index(first)["sources"],
                             index["sources"])
            bad = folder / "bad.json"
            bad.write_text("[]", encoding="utf-8")
            with self.assertRaises(ValueError):
                media_index.load_index(bad)


@unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
class GeneratedIndexTest(unittest.TestCase):
    def test_build_search_and_error_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            alpha = folder / "alpha.wav"
            beta = folder / "beta.wav"
            broken = folder / "broken.wav"
            write_wav(alpha, silent_first=True)
            write_wav(beta)
            write_srt(folder / "alpha.srt", "interview begins")
            write_srt(folder / "beta.srt", "cooking recipe")
            broken.write_text("not audio", encoding="utf-8")

            index = media_index.build_index(find_ffmpeg(), [beta, broken, alpha])
            self.assertEqual(sorted(Path(s["source"]).name for s in index["sources"]),
                             ["alpha.wav", "beta.wav"])
            self.assertEqual([Path(e["source"]).name for e in index["errors"]],
                             ["broken.wav"])
            alpha_entry = next(s for s in index["sources"]
                               if s["source"] == str(alpha))
            self.assertEqual(Path(alpha_entry["srt"]).name, "alpha.srt")

            hits = media_index.search_index(index, "interview")
            self.assertEqual(len(hits), 1)
            self.assertEqual(Path(hits[0]["source"]).name, "alpha.wav")
            self.assertEqual(hits[0]["kind"], "transcript")
            self.assertGreaterEqual(hits[0]["start"], 0.9)

            hits = media_index.search_index(index, "cooking recipe")
            self.assertEqual([Path(h["source"]).name for h in hits], ["beta.wav"])

            hits = media_index.search_index(index, "silence")
            self.assertTrue(any(Path(h["source"]).name == "alpha.wav" and
                                h["kind"] == "silence" and h["end"] > 0.8
                                for h in hits), hits)

            self.assertEqual(media_index.search_index(index, "interview cooking"), [])


    def test_progress_callback_per_source(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            alpha = folder / "alpha.wav"
            write_wav(alpha)
            broken = folder / "broken.wav"
            broken.write_text("not audio", encoding="utf-8")
            calls = []
            media_index.build_index(
                ffmpeg, [alpha, broken],
                on_progress=lambda s, ok, d: calls.append((Path(s).name, ok, bool(d))))
            self.assertEqual(calls, [("alpha.wav", True, False),
                                     ("broken.wav", False, True)])

def sample_index():
    return {
        "version": 1, "created_at": "2026-01-01T00:00:00+00:00",
        "sources": [
            {"source": "/v/alpha.wav", "srt": "/v/alpha.srt", "duration": 3.0,
             "has_video": False, "has_audio": True,
             "loudness": {"integrated": -14.0}, "events": [],
             "ranges": [
                 {"start": 0.0, "end": 1.0, "kind": "transcript",
                  "text": "Hello Interview"},
                 {"start": 1.0, "end": 2.0, "kind": "silence", "text": "silence"},
                 {"start": 2.0, "end": 3.0, "kind": "transcript",
                  "text": "100% sure now"}]},
            {"source": "/v/beta.wav", "srt": None, "duration": 2.0,
             "has_video": True, "has_audio": True, "loudness": None, "events": [],
             "ranges": [
                 {"start": 0.5, "end": 1.5, "kind": "transcript",
                  "text": "cooking interview tips"},
                 {"start": 1.5, "end": 2.0, "kind": "transcript",
                  "text": "1000 items counted"}]},
        ],
        "errors": [{"source": "/v/bad.wav", "error": "boom"}],
    }


class SqliteIndexTest(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = media_index.save_index_sqlite(
                sample_index(), Path(folder) / "idx.db")
            loaded = media_index.load_index_sqlite(path)
            self.assertEqual(loaded["created_at"], "2026-01-01T00:00:00+00:00")
            self.assertEqual(loaded["errors"],
                             [{"source": "/v/bad.wav", "error": "boom"}])
            self.assertEqual(len(loaded["sources"]), 2)
            alpha, beta = loaded["sources"]
            self.assertEqual(alpha["srt"], "/v/alpha.srt")
            self.assertEqual(alpha["loudness"], {"integrated": -14.0})
            self.assertFalse(alpha["has_video"])
            self.assertTrue(beta["has_video"])
            self.assertEqual(alpha["ranges"][0]["text"], "Hello Interview")
            self.assertEqual(beta["ranges"][1]["text"], "1000 items counted")

    def test_search_sqlite(self):
        with tempfile.TemporaryDirectory() as folder:
            path = media_index.save_index_sqlite(
                sample_index(), Path(folder) / "idx.db")
            hits = media_index.search_index_sqlite(path, "INTERVIEW")
            self.assertEqual([h["source"] for h in hits],
                             ["/v/alpha.wav", "/v/beta.wav"])
            hits = media_index.search_index_sqlite(path, "cooking interview")
            self.assertEqual([h["text"] for h in hits], ["cooking interview tips"])
            hits = media_index.search_index_sqlite(path, "100%")
            self.assertEqual([h["text"] for h in hits], ["100% sure now"])
            self.assertEqual(len(media_index.search_index_sqlite(path, "")), 5)

    def test_invalid_database(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "bad.db"
            bad.write_text("not a database", encoding="utf-8")
            with self.assertRaises(ValueError):
                media_index.load_index_sqlite(bad)
            with self.assertRaises(ValueError):
                media_index.search_index_sqlite(bad, "x")
            with self.assertRaises(ValueError):
                media_index.load_index_sqlite(Path(folder) / "missing.db")


class GuiTest(unittest.TestCase):
    def test_media_index_constructs(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable: {exc}")
        root.withdraw()
        try:
            media_index.show_media_index(root)
            root.update()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
