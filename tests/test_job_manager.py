import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import job_manager
import render_queue
from job_manager import JobStore

from ffmpeg_tools import find_ffmpeg
FFMPEG = find_ffmpeg()
MELT = render_queue.find_melt(FFMPEG) if FFMPEG else render_queue.find_melt()


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kremiere-jobs-test-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.store = JobStore(self.folder / "jobs")

    def create(self, **kwargs):
        kwargs.setdefault("command", [sys.executable, "-c", "pass"])
        return self.store.create("test", "label", **kwargs)

    def test_create_persists_and_reloads(self):
        record = self.create(output=str(self.folder / "out.txt"))
        self.assertTrue((self.folder / "jobs" / f"{record['id']}.json").is_file())
        self.assertEqual(record["status"], "queued")
        reopened = JobStore(self.folder / "jobs")
        loaded = {r["id"]: r for r in reopened.list()}
        self.assertIn(record["id"], loaded)
        # A queued record from a previous Hub session is not resumed.
        self.assertEqual(loaded[record["id"]]["status"], "interrupted")

    def test_corrupt_record_skipped(self):
        record = self.create()
        (self.folder / "jobs" / "broken.json").write_text("{nope", encoding="utf-8")
        reopened = JobStore(self.folder / "jobs")
        self.assertEqual([r["id"] for r in reopened.list()
                          if r["id"] == record["id"]], [record["id"]])

    def test_running_record_interrupted_on_reopen(self):
        record = self.create()
        self.store.update(record["id"], status="running", pid=4242)
        reopened = JobStore(self.folder / "jobs")
        loaded = reopened.get(record["id"])
        self.assertEqual(loaded["status"], "interrupted")
        self.assertIsNotNone(loaded["finished_at"])
        self.assertIn("Hub closed", loaded["error"])


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kremiere-jobs-test-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.store = JobStore(self.folder / "jobs")

    def run_python(self, script, output=None, extra_args=()):
        record = self.store.create(
            "test", "run", [sys.executable, "-c", script, *extra_args],
            output=str(output) if output else None)
        return job_manager.run_record(self.store, record)

    def test_run_succeeds_and_streams_log(self):
        output = self.folder / "out.txt"
        self.assertEqual(job_manager.parse_progress_detail("x time=00:00:01.500 y"),
                         "time 00:00:01.500")
        record = self.run_python(
            "import sys; print('hello'); open(sys.argv[1], 'w').write('x')",
            output=output, extra_args=(str(output),))
        self.assertEqual(record["status"], "succeeded")
        self.assertEqual(record["returncode"], 0)
        self.assertTrue(output.is_file())
        log = Path(record["log"]).read_text(encoding="utf-8")
        self.assertIn("hello", log)
        self.assertEqual(self.store.get(record["id"])["status"], "succeeded")

    def test_run_failed_exit_code(self):
        record = self.run_python("import sys; sys.exit(3)")
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["returncode"], 3)

    def test_run_failed_missing_output(self):
        missing = self.folder / "never.txt"
        record = self.run_python("print('ok')", output=missing)
        self.assertEqual(record["status"], "failed")
        self.assertIn("no output", record["error"])

    def test_spawn_failure_recorded(self):
        record = self.store.create("test", "missing",
                                   [str(self.folder / "no-such-program")])
        record = job_manager.run_record(self.store, record)
        self.assertEqual(record["status"], "failed")
        self.assertTrue(record["error"])

    def test_cancel_running_job(self):
        record = self.store.create(
            "test", "sleeper", [sys.executable, "-c", "import time; time.sleep(60)"])
        handle = job_manager.start_record(self.store, record)
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                current = self.store.get(record["id"])
                if current["status"] == "running" and current["pid"]:
                    break
                time.sleep(0.05)
            self.assertEqual(current["status"], "running")
            self.assertTrue(self.store.cancel(record["id"]))
            self.assertTrue(handle.join(10), "cancelled job did not stop")
        finally:
            handle.cancel()
            handle.join(10)
        self.assertEqual(self.store.get(record["id"])["status"], "cancelled")


@unittest.skipUnless(FFMPEG, "ffmpeg not available")
@unittest.skipUnless(MELT, "melt not available beside ffmpeg/PATH")
class RenderQueuePersistenceTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kremiere-jobs-render-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.video = self.folder / "red.mp4"
        result = subprocess.run([str(FFMPEG), "-y", "-f", "lavfi", "-i",
                                 "color=c=red:s=64x64:r=10:d=1", "-c:v", "libx264",
                                 "-pix_fmt", "yuv420p", str(self.video)],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stderr[-800:]

    def test_melt_render_recorded(self):
        store = JobStore(self.folder / "jobs")
        job = render_queue.RenderJob(self.video, "MP4 (H.264/AAC)", MELT)
        render_queue.run_job(job, MELT, store=store)
        self.assertEqual(job.status, "done",
                         job.log.read_text(encoding="utf-8", errors="replace")[-500:])
        self.assertTrue(job.output.is_file() and job.output.stat().st_size > 0)
        record = store.get(job.record_id)
        self.assertEqual(record["status"], "succeeded")
        self.assertEqual(record["kind"], "melt-render")
        self.assertEqual(record["log"], str(job.log))
        self.assertIn("-consumer", job.log.read_text(encoding="utf-8", errors="replace"))
        reopened = JobStore(self.folder / "jobs")
        self.assertEqual(reopened.get(job.record_id)["status"], "succeeded")


class LifecycleTest(unittest.TestCase):
    """Manual lifecycle for multi-step panel jobs (no single command)."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kremiere-jobs-life-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.store = JobStore(self.folder / "jobs")

    def test_begin_append_log_finish(self):
        record = self.store.create("media-index", "Index clips", [], source="/x")
        started = self.store.begin(record["id"])
        self.assertEqual(started["status"], "running")
        self.assertTrue(started["started_at"])
        self.store.append_log(record["id"], "line one")
        self.store.append_log(record["id"], "line two")
        finished = self.store.finish(record["id"], "succeeded", output="/x/out.json")
        self.assertEqual(finished["status"], "succeeded")
        self.assertEqual(finished["output"], "/x/out.json")
        self.assertTrue(finished["finished_at"])
        self.assertIsNone(finished["error"])
        log = Path(finished["log"]).read_text(encoding="utf-8")
        self.assertEqual(log.splitlines(), ["line one", "line two"])
        reopened = JobStore(self.folder / "jobs")
        self.assertEqual(reopened.get(record["id"])["status"], "succeeded")
        with self.assertRaises(ValueError):
            self.store.finish(record["id"], "running")

    def test_begun_unfinished_reopens_interrupted(self):
        record = self.store.create("media-review", "clip.wav", [], source="/x.wav")
        self.store.begin(record["id"])
        reopened = JobStore(self.folder / "jobs")
        self.assertEqual(reopened.get(record["id"])["status"], "interrupted")


class ManualJobTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kremiere-jobs-manual-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.store = JobStore(self.folder / "jobs")

    def test_none_store_passthrough(self):
        seen = []
        result, job_id = job_manager.manual_job(
            None, "kind", "label", "src", lambda rid: seen.append(rid) or 42)
        self.assertEqual(result, 42)
        self.assertIsNone(job_id)
        self.assertEqual(seen, [None])

    def test_success_path_output_and_log(self):
        out = self.folder / "out.wav"
        def work(record_id):
            self.store.append_log(record_id, "working")
            return out
        result, job_id = job_manager.manual_job(
            self.store, "dialogue-duck", "music.wav", "music.wav", work)
        self.assertEqual(result, out)
        record = self.store.get(job_id)
        self.assertEqual(record["status"], "succeeded")
        self.assertEqual(record["output"], str(out))
        self.assertIn("working", Path(record["log"]).read_text(encoding="utf-8"))

    def test_failure_finishes_failed_and_reraises(self):
        def work(record_id):
            raise RuntimeError("boom")
        with self.assertRaises(RuntimeError):
            job_manager.manual_job(self.store, "transcribe", "clip.wav", "clip.wav", work)
        record = self.store.list()[0]
        self.assertEqual(record["status"], "failed")
        self.assertIn("boom", record["error"])

    def test_tuple_path_result_becomes_output(self):
        out = self.folder / "spoken.wav"
        _result, job_id = job_manager.manual_job(
            self.store, "text-to-speech", "voice.onnx", "voice.onnx",
            lambda rid: (out, {"output": str(out)}))
        self.assertEqual(self.store.get(job_id)["output"], str(out))

    def test_non_path_tuple_result_has_no_output(self):
        _result, job_id = job_manager.manual_job(
            self.store, "media-review", "clip.mp4", "clip.mp4",
            lambda rid: ("report text", {"k": 1}))
        self.assertIsNone(self.store.get(job_id)["output"])


class RevealOutputTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kremiere-reveal-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.output = self.folder / "out.wav"
        self.output.write_bytes(b"x")
        self.record = {"output": str(self.output), "log": str(self.folder / "job.log")}

    def test_output_path_of(self):
        self.assertEqual(job_manager.output_path_of(self.record), self.output)
        self.assertIsNone(job_manager.output_path_of(
            {"output": str(self.folder / "gone.wav")}))
        self.assertIsNone(job_manager.output_path_of({}))
        self.assertIsNone(job_manager.output_path_of(None))

    def test_reveal_windows_selects_file(self):
        seen = []
        with mock.patch.object(job_manager.sys, "platform", "win32"), \
                mock.patch("processes.spawn_external",
                           lambda argv, **kw: seen.append(argv)):
            shown = job_manager.reveal_output(self.record)
        self.assertEqual(shown, self.output)
        self.assertEqual(seen, [["explorer", f"/select,{self.output}"]])

    def test_reveal_macos_uses_open_R(self):
        seen = []
        with mock.patch.object(job_manager.sys, "platform", "darwin"), \
                mock.patch("processes.spawn_external",
                           lambda argv, **kw: seen.append(argv)):
            job_manager.reveal_output(self.record)
        self.assertEqual(seen, [["open", "-R", str(self.output)]])

    def test_reveal_fallback_opens_folder(self):
        seen = []
        record = {"log": str(self.folder / "job.log")}
        with mock.patch.object(job_manager, "open_with_default", seen.append):
            shown = job_manager.reveal_output(record)
        self.assertEqual(shown, self.folder)
        self.assertEqual(seen, [self.folder])


class GuiTest(unittest.TestCase):
    def test_job_manager_constructs(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable: {exc}")
        root.withdraw()
        try:
            folder = Path(tempfile.mkdtemp(prefix="kremiere-jobs-gui-"))
            self.addCleanup(shutil.rmtree, folder, True)
            store = JobStore(folder)
            store.create("test", "label", [sys.executable, "-c", "pass"])
            job_manager.show_job_manager(root, store)
            root.update()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
