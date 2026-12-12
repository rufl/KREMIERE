import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import tts


class PureTest(unittest.TestCase):
    def test_build_synth_args(self):
        args = tts.build_synth_args("piper", "v.onnx", None, 1.0, "out.wav")
        self.assertEqual(args[0], "piper")
        self.assertEqual(args[args.index("--output_file") + 1], "out.wav")
        self.assertEqual(args[args.index("--length_scale") + 1], "1")
        self.assertNotIn("--config", args)
        args = tts.build_synth_args("piper", "v.onnx", "v.onnx.json", 0.8, "out.wav")
        self.assertEqual(args[args.index("--config") + 1], "v.onnx.json")
        self.assertEqual(args[args.index("--length_scale") + 1], "0.8")

    def test_find_piper_cli_configured_wins(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "piper"
            fake.write_text("x", encoding="utf-8")
            self.assertEqual(tts.find_piper_cli(fake), fake)

    def test_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            model = folder / "voice.onnx"
            model.write_bytes(b"onnx")
            config = folder / "voice.onnx.json"
            config.write_text("{}", encoding="utf-8")
            with self.assertRaises(ValueError):
                tts.synthesize("piper", model, "   ")
            with self.assertRaises(ValueError):
                tts.synthesize("piper", folder / "missing.onnx", "hello")
            wrong = folder / "voice.wav"
            wrong.write_bytes(b"x")
            with self.assertRaises(ValueError):
                tts.synthesize("piper", wrong, "hello")
            with self.assertRaises(ValueError):
                tts.synthesize("piper", model, "hello", config=folder / "missing.json")
            with self.assertRaises(ValueError):
                tts.synthesize("piper", model, "hello", config=wrong)
            with self.assertRaises(ValueError):
                tts.synthesize("piper", model, "hello", length_scale=0.05)
            with self.assertRaises(ValueError):
                tts.synthesize("piper", model, "hello", length_scale="fast")
            with self.assertRaises(ValueError):
                tts.synthesize(str(folder / "no-piper"), model, "hello")


class FakePiperTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kremiere-tts-"))
        self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))
        self.model = self.folder / "voice.onnx"
        self.model.write_bytes(b"onnx")
        self.piper = self.folder / "piper"
        self.piper.write_text("fake", encoding="utf-8")

    def test_synthesize_writes_wav_and_report(self):
        seen = {}

        def fake_run(args, **kwargs):
            seen["args"] = args
            seen["input"] = kwargs.get("input")
            out = Path(args[args.index("--output_file") + 1])
            out.write_bytes(b"RIFFfake-wav-bytes")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        with mock.patch("processes.run_external", fake_run):
            output, report = tts.synthesize(self.piper, self.model, "Hello world",
                                            output=self.folder / "spoken.wav")
        self.assertEqual(seen["input"], "Hello world\n")
        self.assertIn("--length_scale", seen["args"])
        self.assertTrue(output.is_file())
        self.assertEqual(report["chars"], 11)
        self.assertEqual(report["bytes"], len(b"RIFFfake-wav-bytes"))
        self.assertIsNone(report["config"])
        saved = json.loads((self.folder / "spoken.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["output"], str(output))
        self.assertEqual(saved["tool"], "piper")

    def test_piper_failure_raises(self):
        def fake_run(args, **kwargs):
            return SimpleNamespace(returncode=1, stdout="", stderr="voice exploded")

        with mock.patch("processes.run_external", fake_run):
            with self.assertRaises(RuntimeError) as caught:
                tts.synthesize(self.piper, self.model, "hello",
                               output=self.folder / "spoken.wav")
        self.assertIn("voice exploded", str(caught.exception))
        self.assertFalse((self.folder / "spoken.wav").exists())


class GuiTest(unittest.TestCase):
    def test_panel_constructs(self):
        import tkinter as tk

        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        root.withdraw()
        try:
            tts.show_tts(root)
            root.update()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
