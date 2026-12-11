import math
import random
import shutil
import sys
import tempfile
import unittest
import wave
from array import array
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ffmpeg_tools as media
import multicam
import project_markers
import transcribe

FFMPEG = media.find_ffmpeg()
FFPROBE = media.sibling_ffprobe(FFMPEG) if FFMPEG else None


def project_xml(version="1.1", guides="[]", media_resource="clip.mp4"):
    return f"""<?xml version='1.0' encoding='utf-8'?>
<mlt LC_NUMERIC="C" producer="main_bin" version="7.7.0">
 <profile frame_rate_num="25" frame_rate_den="1" width="1920" height="1080"/>
 <producer id="producer0" in="00:00:00.000" out="00:00:10.000">
  <property name="mlt_service">avformat</property>
  <property name="resource">{media_resource}</property>
  <property name="kdenlive:id">2</property>
  <property name="kdenlive:clipname">clip</property>
 </producer>
 <producer id="producer1" in="00:00:00.000" out="00:00:10.000">
  <property name="mlt_service">avformat</property>
  <property name="resource">other/clip.mp4</property>
  <property name="kdenlive:id">3</property>
 </producer>
 <tractor id="tractor4" in="00:00:00.000" out="00:00:10.000">
  <property name="kdenlive:sequenceproperties.guides">{guides}</property>
  <track producer="playlist0"/>
 </tractor>
 <playlist id="main_bin">
  <property name="kdenlive:docproperties.version">{version}</property>
  <entry producer="producer0"/>
  <entry producer="producer1"/>
  <entry producer="tractor4"/>
 </playlist>
 <tractor id="maintractor" in="00:00:00.000" out="00:00:10.000">
  <property name="kdenlive:projectTractor">1</property>
  <track producer="tractor4"/>
 </tractor>
</mlt>
"""


class TranscribeParseTest(unittest.TestCase):
    def test_whisper_json_ms_offsets_and_words(self):
        data = {"transcription": [{
            "text": " Hello world ",
            "offsets": {"from": 1000, "to": 3000},
            "words": [{"word": " Hello", "offsets": {"from": 1000, "to": 1800}},
                      {"word": " world", "start": 1.9, "end": 2.8}],
        }]}
        segments = transcribe.parse_whisper_json(data)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0]["start"], 1.0)
        self.assertEqual(segments[0]["text"], "Hello world")
        self.assertAlmostEqual(segments[0]["words"][0]["end"], 1.8)
        self.assertAlmostEqual(segments[0]["words"][1]["start"], 1.9)

    def test_parse_srt_and_round_trip(self):
        text = ("1\n00:00:01,000 --> 00:00:03,500\nHello\n\n"
                "2\n00:00:04,000 --> 00:00:05,250\nWorld\n")
        segments = transcribe.parse_srt(text)
        self.assertEqual([s["text"] for s in segments], ["Hello", "World"])
        self.assertAlmostEqual(segments[1]["start"], 4.0)
        again = transcribe.parse_srt(transcribe.segments_to_srt(segments))
        self.assertEqual([s["text"] for s in again], ["Hello", "World"])

    def test_missing_model_and_binary_are_clear_errors(self):
        with self.assertRaises(ValueError):
            transcribe.run_transcription(Path("ffmpeg"), None, "", "whatever.mp4")
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "ggml-tiny.bin"
            model.write_bytes(b"x")
            with self.assertRaises(ValueError):
                transcribe.run_transcription(Path("ffmpeg"), "no-such-whisper-cli-xyz",
                                             model, "whatever.mp4")


class ProjectMarkersTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kremiere-markers-"))
        self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))

    def write_project(self, name="proj.kdenlive", **kwargs):
        path = self.folder / name
        path.write_text(project_xml(**kwargs), encoding="utf-8")
        return path

    def test_timeline_guides_gen11_with_categories(self):
        project = self.write_project(media_resource=str(self.folder / "clip.mp4"))
        output = project_markers.add_timeline_markers(
            project, [1.2, (2.52, "Chapter")], marker_type=5)
        self.assertTrue(output.is_file())
        self.assertNotEqual(output, project)
        self.assertEqual(project_markers.read_timeline_markers(project), [])
        markers = project_markers.read_timeline_markers(output)
        self.assertEqual([m["pos"] for m in markers], [30, 63])
        self.assertEqual(markers[1]["comment"], "Chapter")
        self.assertTrue(all(m["type"] == 5 for m in markers))
        # Categories for type 5 were created on main_bin.
        import xml.etree.ElementTree as ET
        root = ET.parse(output).getroot()
        main_bin = root.find("playlist[@id='main_bin']")
        categories = main_bin.find("property[@name='kdenlive:docproperties.guidesCategories']")
        self.assertIsNotNone(categories)
        self.assertIn('"index": 5', categories.text)
        # Original file untouched.
        self.assertEqual(project.read_text(encoding="utf-8").count("Scene"), 0)

    def test_timeline_guides_merge_and_dedupe(self):
        project = self.write_project()
        first = project_markers.add_timeline_markers(project, [1.2])
        second = project_markers.add_timeline_markers(first, [1.2, 3.0])
        markers = project_markers.read_timeline_markers(second)
        self.assertEqual([m["pos"] for m in markers], [30, 75])

    def test_timeline_guides_legacy_main_bin(self):
        project = self.write_project(version="1.04")
        output = project_markers.add_timeline_markers(project, [2.0])
        import xml.etree.ElementTree as ET
        root = ET.parse(output).getroot()
        main_bin = root.find("playlist[@id='main_bin']")
        legacy = main_bin.find("property[@name='kdenlive:docproperties.guides']")
        self.assertIsNotNone(legacy)
        self.assertIn('"pos": 50', legacy.text)

    def test_clip_markers_on_bin_producer(self):
        media_file = self.folder / "clip.mp4"
        media_file.write_bytes(b"x")
        project = self.write_project(media_resource=str(media_file))
        output = project_markers.add_clip_markers(
            project, media_file, [(0.5, "Intro"), 2.0])
        import xml.etree.ElementTree as ET
        root = ET.parse(output).getroot()
        producer = root.find("producer[@id='producer0']")
        prop = producer.find("property[@name='kdenlive:markers']")
        self.assertIsNotNone(prop)
        markers = project_markers.parse_markers(prop.text)
        self.assertEqual([m["pos"] for m in markers], [13, 50])

    def test_clip_markers_unknown_and_ambiguous(self):
        project = self.write_project()
        with self.assertRaises(ValueError):
            project_markers.add_clip_markers(project, self.folder / "missing.mp4", [1.0])
        # Two bin clips share basename "clip.mp4" and neither path matches.
        with self.assertRaises(ValueError):
            project_markers.add_clip_markers(project, self.folder / "elsewhere" / "clip.mp4", [1.0])


class DenoiseReframeUnitTest(unittest.TestCase):
    def test_denoise_filter_shapes(self):
        self.assertEqual(media.build_denoise_filter(-25.0), "afftdn=nf=-25")
        filt = media.build_denoise_filter(-30.0, 50)
        self.assertIn("afftdn=nf=-30", filt)
        self.assertIn("f=50:", filt)
        self.assertIn("f=100:", filt)
        self.assertIn("f=150:", filt)

    def test_crop_dimensions_center_even(self):
        self.assertEqual(media.crop_dimensions(1920, 1080, 9, 16), (606, 1080, 657, 0))
        self.assertEqual(media.crop_dimensions(1280, 720, 1, 1), (720, 720, 280, 0))
        self.assertEqual(media.crop_dimensions(720, 1280, 16, 9), (720, 404, 0, 438))

    def test_parse_cropdetect_takes_last(self):
        text = "crop=640:360:0:60 ... crop=640:352:0:64"
        self.assertEqual(media.parse_cropdetect(text), (640, 352, 0, 64))
        self.assertIsNone(media.parse_cropdetect("nothing"))


class MulticamUnitTest(unittest.TestCase):
    def test_correlate_lag_signs(self):
        rng = random.Random(42)
        ref = [rng.random() for _ in range(500)]
        delayed = [0.0] * 37 + ref[:463]
        lag, score = multicam.correlate_lag(ref, delayed)
        self.assertEqual(lag, 37)
        self.assertGreater(score, 0.9)
        leading = ref[50:] + [0.0] * 50
        lag, score = multicam.correlate_lag(ref, leading)
        self.assertEqual(lag, -50)
        self.assertGreater(score, 0.9)


def write_pattern_wav(path, delay_seconds=0.0, seconds=6.0, rate=8000):
    rng = random.Random(7)
    total = int(seconds * rate)
    pattern = []
    value = 0.0
    while len(pattern) < total:
        block = int(0.05 * rate)
        amplitude = rng.uniform(0.15, 0.9)
        pattern.extend(amplitude * math.sin(2 * math.pi * rng.uniform(80, 900) * i / rate)
                       for i in range(block))
    pattern = pattern[:total]
    offset = int(delay_seconds * rate)
    samples = [0.0] * total
    for index, sample in enumerate(pattern):
        target = index + offset
        if 0 <= target < total:
            samples[target] = sample
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(array("h", (int(s * 32767) for s in samples)).tobytes())
    return path


def wav_rms(path):
    with wave.open(str(path), "rb") as handle:
        frames = handle.readframes(handle.getnframes())
    samples = array("h")
    samples.frombytes(frames)
    return math.sqrt(sum((s / 32768.0) ** 2 for s in samples) / max(1, len(samples)))


@unittest.skipUnless(FFMPEG and FFPROBE, "ffmpeg/ffprobe not available")
class GeneratedMediaGapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix="kremiere-gap-"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def run_ffmpeg(self, args):
        result = media._run([str(FFMPEG), "-hide_banner", "-y", *args])
        self.assertEqual(result.returncode, 0, (result.stderr or "")[-1500:])

    def test_denoise_reduces_noise_rms(self):
        tone = self.folder / "noisy.wav"
        self.run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:d=2",
                         "-f", "lavfi", "-i", "anoisesrc=r=48000:d=2:a=0.5",
                         "-filter_complex", "[1:a]volume=0.5[n];[0:a][n]amix=inputs=2",
                         "-c:a", "pcm_s16le", str(tone)])
        output = self.folder / "noisy_denoised.wav"
        media.denoise_audio(FFMPEG, tone, output, nf=-30.0)
        self.assertLess(wav_rms(output), wav_rms(tone) * 0.9)

    def test_reframe_and_detect_crop(self):
        video = self.folder / "bars.mp4"
        self.run_ffmpeg(["-f", "lavfi", "-i", "color=c=red:s=640x480:r=25:d=1",
                         "-vf", "pad=iw:ih+0:(ow-iw)/2:(oh-ih)/2:black",
                         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)])
        rect = media.crop_dimensions(640, 480, 9, 16)
        self.assertEqual(rect, (270, 480, 185, 0))
        output = self.folder / "bars_9x16.mkv"
        media.reframe_video(FFMPEG, video, output, rect)
        self.assertEqual(media.probe_video_size(FFMPEG, output), (270, 480))

        letterboxed = self.folder / "letterboxed.mp4"
        self.run_ffmpeg(["-f", "lavfi", "-i", "color=c=blue:s=640x360:r=25:d=2",
                         "-vf", "pad=640:480:0:60:black",
                         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(letterboxed)])
        detected = media.detect_crop(FFMPEG, letterboxed)
        self.assertLessEqual(abs(detected[0] - 640), 8)
        self.assertLessEqual(abs(detected[1] - 360), 8)
        self.assertLessEqual(abs(detected[3] - 60), 8)

    def test_scene_markers_to_project(self):
        video = self.folder / "cuts.mp4"
        self.run_ffmpeg(["-f", "lavfi", "-i", "color=c=red:s=64x64:r=20:d=1",
                         "-f", "lavfi", "-i", "color=c=blue:s=64x64:r=20:d=1",
                         "-filter_complex", "[0][1]concat=n=2:v=1:a=0",
                         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-t", "2", str(video)])
        project = self.folder / "scene.kdenlive"
        project.write_text(project_xml(), encoding="utf-8")
        output, count = media.scene_markers_to_project(FFMPEG, video, project)
        self.assertGreaterEqual(count, 1)
        markers = project_markers.read_timeline_markers(output)
        self.assertTrue(any(20 <= m["pos"] <= 30 for m in markers))

    def test_render_range(self):
        audio = self.folder / "tone.wav"
        self.run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:d=3",
                         "-c:a", "pcm_s16le", str(audio)])
        output = transcribe.render_range(FFMPEG, audio, 1.0, 2.0)
        duration = media.probe_media(FFMPEG, output)["duration"]
        self.assertAlmostEqual(duration, 1.0, delta=0.25)

    def test_multicam_sync_delays(self):
        ref = write_pattern_wav(self.folder / "ref.wav")
        delayed = write_pattern_wav(self.folder / "delayed.wav", delay_seconds=0.37)
        row = multicam.sync_files(FFMPEG, ref, delayed)
        self.assertAlmostEqual(row["delay_seconds"], 0.37, delta=0.03)
        self.assertGreater(row["coefficient"], 0.7)

        ref_delayed = write_pattern_wav(self.folder / "ref_delayed.wav", delay_seconds=0.5)
        exact = write_pattern_wav(self.folder / "exact.wav")
        row = multicam.sync_files(FFMPEG, ref_delayed, exact)
        self.assertAlmostEqual(row["delay_seconds"], -0.5, delta=0.03)


if __name__ == "__main__":
    unittest.main()
