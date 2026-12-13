import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import broll
import color_presets
import ffmpeg_tools as media
import project_markers
import render_queue

FFMPEG = media.find_ffmpeg()
MELT = render_queue.find_melt(FFMPEG) if FFMPEG else render_queue.find_melt()


def project_xml(clip, other):
    return f"""<?xml version='1.0' encoding='utf-8'?>
<mlt LC_NUMERIC="C" producer="main_bin" version="7.7.0">
 <profile frame_rate_num="25" frame_rate_den="1" width="1920" height="1080"/>
 <producer id="producer0" in="00:00:00.000" out="00:00:10.000">
  <property name="mlt_service">avformat</property>
  <property name="resource">{clip}</property>
  <property name="kdenlive:id">2</property>
 </producer>
 <producer id="producer1" in="00:00:00.000" out="00:00:10.000">
  <property name="mlt_service">avformat</property>
  <property name="resource">{other}</property>
  <property name="kdenlive:id">3</property>
 </producer>
 <chain id="chain0">
  <property name="mlt_service">avformat</property>
  <property name="resource">{clip}</property>
  <property name="length">250</property>
  <property name="kdenlive:id">2</property>
 </chain>
 <chain id="chain1">
  <property name="mlt_service">avformat</property>
  <property name="resource">{other}</property>
  <property name="length">250</property>
  <property name="kdenlive:id">3</property>
 </chain>
 <playlist id="main_bin">
  <property name="kdenlive:docproperties.version">1.1</property>
  <entry producer="producer0"/>
  <entry producer="producer1"/>
 </playlist>
 <playlist id="playlist0">
  <entry producer="chain0" in="00:00:00.000" out="00:00:02.000"/>
  <entry producer="chain1" in="00:00:01.000" out="00:00:03.000"/>
 </playlist>
</mlt>
"""


class SlipTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kremiere-slip-"))
        self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))
        self.clip = self.folder / "clip.mp4"
        self.project = self.folder / "proj.kdenlive"
        self.project.write_text(project_xml(self.clip, self.folder / "cam2.mp4"), encoding="utf-8")

    def test_timecode_round_trip(self):
        self.assertEqual(project_markers.parse_timecode("00:01:02.500", 25), 1562)
        self.assertEqual(project_markers.format_timecode(1562, 25), "00:01:02.480")
        self.assertEqual(project_markers.parse_timecode("157", 25), 157)
        self.assertEqual(project_markers.format_timecode(157, 25, clock=False), "157")

    def test_slip_shifts_source_only(self):
        output, counts = project_markers.slip_clips(self.project, {str(self.clip): 0.52})
        self.assertEqual(counts, {str(self.clip): 1})
        self.assertTrue(output.name.endswith("_synced.kdenlive"))
        entries = {e.get("producer"): e for e in ET.parse(output).getroot().iter("entry")
                   if e.get("producer") in ("chain0", "chain1")}
        self.assertEqual(entries["chain0"].get("in"), "00:00:00.520")
        self.assertEqual(entries["chain0"].get("out"), "00:00:02.520")
        self.assertEqual(entries["chain1"].get("in"), "00:00:01.000")
        original = {e.get("producer"): e for e in ET.parse(self.project).getroot().iter("entry")
                    if e.get("producer") == "chain0"}
        self.assertEqual(original["chain0"].get("in"), "00:00:00.000")

    def test_slip_refuses_negative_and_past_end(self):
        with self.assertRaises(ValueError):
            project_markers.slip_clips(self.project, {str(self.clip): -0.5})
        with self.assertRaises(ValueError):
            project_markers.slip_clips(self.project, {str(self.clip): 9.0})


class ColorPresetTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kremiere-grade-"))
        self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))
        self.clip = self.folder / "clip.mp4"
        self.project = self.folder / "proj.kdenlive"
        self.project.write_text(project_xml(self.clip, self.folder / "cam2.mp4"), encoding="utf-8")

    def test_preset_filter_properties(self):
        element = color_presets.build_filter_element("filter9", color_presets.PRESETS["Warm interview"])
        props = {p.get("name"): p.text for p in element.findall("property")}
        self.assertEqual(props["mlt_service"], "lift_gamma_gain")
        self.assertEqual(props["kdenlive_id"], "lift_gamma_gain")
        self.assertEqual(props["gain_r"], "1.05")
        self.assertEqual(props["gamma_b"], "1.04")
        self.assertEqual(props["lift_r"], "0.012")

    def test_apply_to_one_clip_and_all(self):
        output, count = color_presets.apply_preset(self.project, "Faded film", str(self.clip))
        self.assertEqual(count, 1)
        self.assertTrue(output.name.endswith("_graded.kdenlive"))
        root = ET.parse(output).getroot()
        graded = [e for e in root.iter("entry") if e.get("producer") in ("chain0", "chain1")
                  and e.find("filter") is not None]
        self.assertEqual([e.get("producer") for e in graded], ["chain0"])
        output2, count2 = color_presets.apply_preset(self.project, "Neutral punch")
        self.assertEqual(count2, 2)
        with self.assertRaises(ValueError):
            color_presets.apply_preset(self.project, "Adobe Movie", str(self.clip))

    def test_lut_filter_and_apply(self):
        lut = self.folder / "look.cube"
        lut.write_text("LUT_3D_SIZE 2\n0 0 0\n1 0 0\n0 1 0\n1 1 0\n"
                       "0 0 1\n1 0 1\n0 1 1\n1 1 1\n", encoding="utf-8")
        element = color_presets.build_lut_filter_element("filter9", lut.resolve())
        props = {p.get("name"): p.text for p in element.findall("property")}
        self.assertEqual(props["mlt_service"], "avfilter.lut3d")
        self.assertEqual(props["kdenlive_id"], "avfilter.lut3d")
        self.assertEqual(props["av.file"], lut.resolve().as_posix())
        self.assertEqual(props["av.interp"], "tetrahedral")
        output, count = color_presets.apply_lut(self.project, lut, str(self.clip))
        self.assertEqual(count, 1)
        self.assertTrue(output.name.endswith("_lut.kdenlive"))
        root = ET.parse(output).getroot()
        graded = []
        for entry in root.iter("entry"):
            if entry.get("producer") not in ("chain0", "chain1"):
                continue
            for filt in entry.iter("filter"):
                service = filt.find("property[@name='mlt_service']")
                if service is not None and service.text == "avfilter.lut3d":
                    graded.append(entry.get("producer"))
                    self.assertEqual(filt.find("property[@name='av.file']").text,
                                     lut.resolve().as_posix())
        self.assertEqual(graded, ["chain0"])

    def test_lut_validation(self):
        with self.assertRaises(ValueError):
            color_presets.apply_lut(self.project, str(self.folder / "missing.cube"))
        not_cube = self.folder / "look.txt"
        not_cube.write_text("x", encoding="utf-8")
        with self.assertRaises(ValueError):
            color_presets.apply_lut(self.project, not_cube)

    def test_parse_signalstats(self):
        text = "lavfi.signalstats.YAVG=76.0\nlavfi.signalstats.UAVG=85.0\nlavfi.signalstats.other=1\n"
        stats = color_presets.parse_signalstats(text)
        self.assertEqual(stats, {"YAVG": 76.0, "UAVG": 85.0})


class RenderQueueTest(unittest.TestCase):
    def test_build_args(self):
        args = render_queue.build_render_args("melt", "in.kdenlive", "out.mp4", "MP4 (H.264/AAC)")
        self.assertEqual(args[0], "melt")
        self.assertEqual(args[2], "-consumer")
        self.assertEqual(args[3], "avformat:out.mp4")
        self.assertIn("vcodec=libx264", args)


class BrollTest(unittest.TestCase):
    def test_keyword_and_scene_suggestions(self):
        segments = [{"start": 1.0, "end": 3.0, "text": "the Interview starts now"},
                    {"start": 5.0, "end": 6.0, "text": "plain talk"}]
        suggestions = broll.suggest_broll(segments, [4.0, 12.0], ["interview"])
        reasons = [(round(s["start"], 1), s["reason"]) for s in suggestions]
        self.assertIn((1.0, "keyword: interview"), reasons)
        self.assertIn((4.0, "scene cut"), reasons)
        self.assertTrue(any(s["reason"] == "scene cut" and abs(s["start"] - 12.0) < 0.01 for s in suggestions))

    def test_scene_window_deduped_near_keyword(self):
        segments = [{"start": 2.0, "end": 4.0, "text": "keyword here"}]
        suggestions = broll.suggest_broll(segments, [2.5], ["keyword"])
        self.assertEqual(len(suggestions), 1)
        self.assertEqual(suggestions[0]["reason"], "keyword: keyword")
        self.assertEqual(broll.suggest_broll([], [], []), [])


@unittest.skipUnless(FFMPEG, "ffmpeg not available")
class GeneratedColorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix="kremiere-color-test-"))
        cls.video = cls.folder / "red.mp4"
        result = subprocess.run([str(FFMPEG), "-y", "-f", "lavfi", "-i",
                                 "color=c=red:s=64x64:r=10:d=1", "-c:v", "libx264",
                                 "-pix_fmt", "yuv420p", str(cls.video)],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stderr[-800:]

    def test_signalstats_red_frame(self):
        stats = color_presets.probe_color_stats(FFMPEG, self.video)
        self.assertAlmostEqual(stats["YAVG"], 76.0, delta=5)
        self.assertGreater(stats["UAVG"], 80)

    @unittest.skipUnless(MELT, "melt not available beside ffmpeg/PATH")
    def test_melt_render_job(self):
        job = render_queue.RenderJob(self.video, "MP4 (H.264/AAC)", MELT)
        render_queue.run_job(job, MELT)
        self.assertEqual(job.status, "done", job.log.read_text(encoding="utf-8", errors="replace")[-500:])
        self.assertTrue(job.output.is_file() and job.output.stat().st_size > 0)
        self.assertTrue(job.log.is_file())


if __name__ == "__main__":
    unittest.main()
