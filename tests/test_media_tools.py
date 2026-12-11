import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ffmpeg_tools as media

FFMPEG = media.find_ffmpeg()


class ParseTest(unittest.TestCase):
    def test_parse_loudnorm_quoted_and_inf(self):
        text = ('[Parsed_loudnorm @ 0x1] \n{\n"input_i" : "-23.50",\n"input_tp" : "-1.20",\n'
                '"input_lra" : "7.00",\n"input_thresh" : "-34.10",\n"target_offset" : "0.40"\n}')
        values = media.parse_loudnorm(text)
        self.assertEqual(values["input_i"], -23.5)
        self.assertEqual(values["input_tp"], -1.2)
        with self.assertRaises(ValueError):
            media.parse_loudnorm("no loudness here")

    def test_parse_silences_with_open_tail(self):
        text = "silence_start: 1.00001\nsilence_end: 2.00029 | silence_duration: 1.00028\nsilence_start: 4.5\n"
        self.assertEqual(media.parse_silences(text), [(1.00001, 2.00029), (4.5, None)])

    def test_keep_ranges_margin_and_open_tail(self):
        keep = media.keep_ranges([(1.0, 2.0), (4.5, None)], 5.0, margin=0.25)
        self.assertEqual(keep, [(0.0, 0.75), (2.25, 4.25)])
        self.assertEqual(media.keep_ranges([], 3.0), [(0.0, 3.0)])

    def test_chapters_srt_and_csv(self):
        srt = media.chapters_srt([1.05, 9.9], 3.0)
        self.assertIn("00:00:00,000 --> 00:00:01,050", srt)
        self.assertIn("00:00:01,050 --> 00:00:03,000", srt)
        self.assertEqual(media.cuts_csv([1.05]), "time_seconds\n1.050\n")

    def test_build_trim_filter_shapes(self):
        audio = media.build_trim_filter([(0, 1), (2, 3)], False, True)
        self.assertIn("concat=n=2:v=0:a=1[aout]", audio)
        both = media.build_trim_filter([(0, 1)], True, True)
        self.assertIn("concat=n=1:v=1:a=1[vout][aout]", both)
        with self.assertRaises(ValueError):
            media.build_trim_filter([], True, True)

    def test_unique_output_never_reuses_existing(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "clip_loudnorm.wav"
            self.assertEqual(media.unique_output(target), target)
            target.touch()
            self.assertEqual(media.unique_output(target).name, "clip_loudnorm-2.wav")


@unittest.skipUnless(FFMPEG, "ffmpeg not available (PATH or Kdenlive install)")
class GeneratedMediaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix="kremiere-media-test-"))
        cls.wav = cls.folder / "speech.wav"
        cls._run([str(FFMPEG), "-y",
                  "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:d=1",
                  "-t", "1", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                  "-f", "lavfi", "-i", "sine=frequency=660:sample_rate=48000:d=1",
                  "-filter_complex", "[0:a][1:a][2:a]concat=n=3:v=0:a=1",
                  "-c:a", "pcm_s16le", "-t", "3", str(cls.wav)])

    @staticmethod
    def _run(args):
        result = subprocess.run(args, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr[-800:]

    def test_measure_and_normalize_loudness(self):
        measured = media.measure_loudness(FFMPEG, self.wav)
        self.assertGreater(measured["integrated_lufs"], -40)
        self.assertLess(measured["integrated_lufs"], 0)
        output = self.folder / "speech_loudnorm.wav"
        media.normalize_loudness(FFMPEG, self.wav, output, -16.0, -1.0)
        self.assertTrue(output.is_file() and output.stat().st_size > 0)
        again = media.measure_loudness(FFMPEG, output)
        self.assertLessEqual(abs(again["integrated_lufs"] + 16.0), 2.0)

    def test_silence_detect_and_trim_render(self):
        info = media.probe_media(FFMPEG, self.wav)
        self.assertTrue(info["has_audio"])
        self.assertAlmostEqual(info["duration"], 3.0, delta=0.2)
        silences = media.detect_silences(FFMPEG, self.wav)
        self.assertEqual(len(silences), 1)
        self.assertAlmostEqual(silences[0][0], 1.0, delta=0.3)
        keep = media.keep_ranges(silences, info["duration"])
        output = self.folder / "speech_trimmed.wav"
        media.render_trimmed(FFMPEG, self.wav, output, keep, False, True)
        trimmed = media.probe_media(FFMPEG, output)["duration"]
        # 3s source minus the 1s silence, plus 0.25s margins kept either side.
        self.assertLess(trimmed, 1.7)
        self.assertGreater(trimmed, 1.3)

    def test_scene_cut_detection(self):
        video = self.folder / "vid.mp4"
        self._run([str(FFMPEG), "-y",
                   "-f", "lavfi", "-i", "color=c=red:s=64x64:r=20:d=1",
                   "-f", "lavfi", "-i", "color=c=blue:s=64x64:r=20:d=1",
                   "-filter_complex", "[0][1]concat=n=2:v=1:a=0",
                   "-c:v", "libx264", "-pix_fmt", "yuv420p", "-t", "2", str(video)])
        cuts = media.detect_scene_cuts(FFMPEG, video)
        self.assertTrue(any(0.8 <= cut <= 1.2 for cut in cuts), cuts)

    def test_video_silence_trim_render(self):
        video = self.folder / "clip.mp4"
        self._run([str(FFMPEG), "-y",
                   "-f", "lavfi", "-i", "testsrc=s=64x64:r=20:d=3",
                   "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:d=1",
                   "-t", "1", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                   "-f", "lavfi", "-i", "sine=frequency=660:sample_rate=48000:d=1",
                   "-filter_complex", "[0:v]null[v];[1:a][2:a][3:a]concat=n=3:v=0:a=1[a]",
                   "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
                   "-pix_fmt", "yuv420p", "-c:a", "aac", "-t", "3", str(video)])
        info = media.probe_media(FFMPEG, video)
        self.assertTrue(info["has_video"] and info["has_audio"])
        keep = media.keep_ranges(media.detect_silences(FFMPEG, video), info["duration"])
        output = self.folder / "clip_trimmed.mkv"
        media.render_trimmed(FFMPEG, video, output, keep, True, True)
        trimmed = media.probe_media(FFMPEG, output)
        self.assertTrue(trimmed["has_video"] and trimmed["has_audio"])
        self.assertLess(trimmed["duration"], 1.9)
        self.assertGreater(trimmed["duration"], 1.2)


if __name__ == "__main__":
    unittest.main()
