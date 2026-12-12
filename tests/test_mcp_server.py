import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import mcp_server
from ffmpeg_tools import find_ffmpeg

REPO = Path(__file__).resolve().parent.parent
EXPECTED_TOOLS = {"media_kernel_doctor", "media_kernel_slowmo",
                  "media_kernel_stabilize", "media_kernel_trackreframe",
                  "media_kernel_canon_log3", "media_kernel_grade",
                  "media_kernel_transition", "media_kernel_lowerthird",
                  "media_kernel_proxy", "media_kernel_job_status"}


def call(method, params=None, mid=1):
    message = {"jsonrpc": "2.0", "id": mid, "method": method}
    if params is not None:
        message["params"] = params
    return mcp_server.handle_message(message)


class ProtocolTest(unittest.TestCase):
    def test_initialize_negotiates_and_identifies(self):
        response = call("initialize",
                        {"protocolVersion": "2025-03-26"})
        self.assertEqual(response["result"]["protocolVersion"],
                         "2025-03-26")
        self.assertEqual(response["result"]["serverInfo"]["name"],
                         "kremiere-media-kernel")
        self.assertIn("tools", response["result"]["capabilities"])
        fallback = call("initialize",
                        {"protocolVersion": "2999-01-01"})
        self.assertEqual(fallback["result"]["protocolVersion"],
                         mcp_server.PROTOCOL_VERSIONS[0])

    def test_tools_list_registers_every_kernel_command(self):
        tools = call("tools/list")["result"]["tools"]
        by_name = {tool["name"]: tool for tool in tools}
        self.assertEqual(set(by_name), EXPECTED_TOOLS)
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertFalse(tool["inputSchema"]["additionalProperties"])
        self.assertEqual(by_name["media_kernel_canon_log3"]
                         ["inputSchema"]["required"], ["source", "lut"])
        self.assertEqual(by_name["media_kernel_transition"]
                         ["inputSchema"]["required"],
                         ["source_a", "source_b"])
        self.assertIn("dissolve", by_name["media_kernel_transition"]
                      ["inputSchema"]["properties"]["transition"]["enum"])

    def test_ping_notifications_and_unknowns(self):
        self.assertEqual(call("ping")["result"], {})
        self.assertIsNone(mcp_server.handle_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertEqual(call("bogus/method")["error"]["code"], -32601)
        unknown = call("tools/call", {"name": "nope", "arguments": {}})
        self.assertEqual(unknown["error"]["code"], -32602)
        self.assertEqual(mcp_server.handle_message("x")["error"]["code"],
                         -32600)

    def test_background_schema_only_on_render_tools(self):
        tools = call("tools/list")["result"]["tools"]
        by_name = {tool["name"]: tool for tool in tools}
        for name, tool in by_name.items():
            props = tool["inputSchema"]["properties"]
            if name in ("media_kernel_doctor", "media_kernel_job_status"):
                self.assertNotIn("background", props)
            else:
                self.assertEqual(props["background"]["type"], "boolean")
        self.assertEqual(by_name["media_kernel_job_status"]
                         ["inputSchema"]["required"], ["job_id"])


class BuilderTest(unittest.TestCase):
    def builder(self, name):
        return mcp_server.TOOLS_BY_NAME[name]["builder"]

    def test_slowmo_encoding_modes_are_mutually_exclusive(self):
        build = self.builder("media_kernel_slowmo")
        self.assertEqual(build({"source": "in.mp4"}),
                         ["slowmo", "in.mp4", "--factor", "2.0"])
        self.assertIn("--preserve-source-bitrate",
                      build({"source": "in.mp4", "crf": 20,
                             "preserve_source_bitrate": True}))
        bitrate = build({"source": "in.mp4", "crf": 20,
                         "video_bitrate": 8000000})
        self.assertIn("--video-bitrate", bitrate)
        self.assertNotIn("--crf", bitrate)
        with self.assertRaises(ValueError):
            build({})
        with self.assertRaises(ValueError):
            build({"source": "in.mp4", "factor": True})

    def test_grade_params_map_to_flags_and_validate(self):
        build = self.builder("media_kernel_grade")
        argv = build({"source": "in.mp4", "preset": "warm",
                      "params": {"exposure": 0.3, "saturation": 1.2}})
        self.assertEqual(argv[:3], ["grade", "in.mp4", "--crf"])
        for flag, value in (("--exposure", "0.3"),
                            ("--saturation", "1.2")):
            self.assertEqual(argv[argv.index(flag) + 1], value)
        with self.assertRaises(ValueError):
            build({"source": "in.mp4", "params": {"nope": 1}})

    def test_proxy_scale_width_exclusive(self):
        build = self.builder("media_kernel_proxy")
        self.assertIn("--scale", build({"source": "in.mp4",
                                        "scale": 0.5}))
        self.assertIn("--width", build({"source": "in.mp4",
                                        "width": 640}))
        with self.assertRaises(ValueError):
            build({"source": "in.mp4", "scale": 0.5, "width": 640})

    def test_lowerthird_and_transition_defaults(self):
        lt = self.builder("media_kernel_lowerthird")
        argv = lt({"source": "in.mp4", "name": "Jane Doe"})
        self.assertEqual(argv[argv.index("--preset") + 1], "fade")
        self.assertEqual(argv[argv.index("--position") + 1],
                         "bottom-left")
        tr = self.builder("media_kernel_transition")
        argv = tr({"source_a": "a.mp4", "source_b": "b.mp4"})
        self.assertEqual(argv[argv.index("--transition") + 1], "dissolve")


class ToolCallTest(unittest.TestCase):
    def test_missing_argument_is_tool_error_not_protocol_error(self):
        response = call("tools/call",
                        {"name": "media_kernel_slowmo", "arguments": {}})
        result = response["result"]
        self.assertTrue(result["isError"])
        self.assertNotIn("structuredContent", result)
        self.assertIn("missing required argument",
                      json.loads(result["content"][0]["text"])["error"])

    @unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
    def test_doctor_tool_runs_kernel_and_returns_report(self):
        response = call("tools/call",
                        {"name": "media_kernel_doctor", "arguments": {}})
        result = response["result"]
        self.assertFalse(result["isError"])
        report = result["structuredContent"]
        self.assertTrue(report["available"])
        self.assertLessEqual(
            {"slowmo", "stabilize", "trackreframe", "clog3", "grade",
             "transition", "lowerthird", "proxy"},
            set(report["commands"]))

    def test_unknown_job_status_is_tool_error(self):
        response = call("tools/call", {"name": "media_kernel_job_status",
                                       "arguments": {"job_id": "job-nope"}})
        result = response["result"]
        self.assertTrue(result["isError"])
        self.assertIn("unknown job_id",
                      json.loads(result["content"][0]["text"])["error"])

    def test_background_must_be_boolean_and_args_validated(self):
        bad_flag = call("tools/call", {"name": "media_kernel_doctor",
                                       "arguments": {"background": "yes"}})
        self.assertTrue(bad_flag["result"]["isError"])
        missing = call("tools/call", {"name": "media_kernel_proxy",
                                      "arguments": {"background": True}})
        self.assertTrue(missing["result"]["isError"])
        self.assertIn("missing required argument",
                      json.loads(missing["result"]["content"][0]["text"])["error"])

    @unittest.skipUnless(find_ffmpeg(), "ffmpeg not available")
    def test_background_proxy_job_completes_via_status_poll(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "clip.mp4"
            subprocess.run(
                [ffmpeg, "-y", "-hide_banner", "-f", "lavfi",
                 "-i", "color=c=0x306080:s=128x96:r=10:d=1",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source)],
                capture_output=True, check=True, timeout=120)
            started = call("tools/call", {
                "name": "media_kernel_proxy",
                "arguments": {"source": str(source), "scale": 0.5,
                              "background": True}})["result"]
            self.assertFalse(started["isError"])
            job_id = started["structuredContent"]["job_id"]
            self.assertTrue(job_id.startswith("job-"))
            self.assertEqual(started["structuredContent"]["tool"],
                             "media_kernel_proxy")
            deadline = time.time() + 120
            payload = {}
            while time.time() < deadline:
                polled = call("tools/call", {
                    "name": "media_kernel_job_status",
                    "arguments": {"job_id": job_id}})["result"]
                payload = json.loads(polled["content"][0]["text"])
                if payload["status"] != "running":
                    break
                time.sleep(0.2)
            self.assertEqual(payload["status"], "succeeded", payload)
            self.assertEqual(payload["job_id"], job_id)
            self.assertTrue(Path(payload["output"]).is_file())


class DurableJobsTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = Path(self.folder.name) / "jobs.json"
        self._prev_env = os.environ.get("KREMIERE_MCP_JOBS")
        os.environ["KREMIERE_MCP_JOBS"] = str(self.store)
        self._prev_jobs = dict(mcp_server._JOBS)
        self._prev_loaded = mcp_server._LOADED
        mcp_server._JOBS.clear()
        mcp_server._LOADED = False

    def tearDown(self):
        mcp_server._JOBS.clear()
        mcp_server._JOBS.update(self._prev_jobs)
        mcp_server._LOADED = self._prev_loaded
        if self._prev_env is None:
            os.environ.pop("KREMIERE_MCP_JOBS", None)
        else:
            os.environ["KREMIERE_MCP_JOBS"] = self._prev_env

    def _restart(self):
        mcp_server._JOBS.clear()
        mcp_server._LOADED = False

    def _poll(self, job_id):
        result = call("tools/call", {
            "name": "media_kernel_job_status",
            "arguments": {"job_id": job_id}})["result"]
        return result, json.loads(result["content"][0]["text"])

    def _seed(self, job_id, record):
        self.store.write_text(json.dumps({job_id: record}),
                              encoding="utf-8")

    def test_finished_job_survives_restart(self):
        self._seed("job-done", {
            "tool": "media_kernel_proxy", "status": "succeeded",
            "started_at": "2026-12-12T00:00:00+00:00",
            "result": {"output": "proxy.mkv"}, "is_error": False})
        self._restart()
        result, payload = self._poll("job-done")
        self.assertFalse(result["isError"])
        self.assertEqual(payload["status"], "succeeded")
        self.assertEqual(payload["output"], "proxy.mkv")

    def test_running_job_is_interrupted_after_restart(self):
        self._seed("job-stuck", {
            "tool": "media_kernel_slowmo", "status": "running",
            "started_at": "2026-12-12T00:00:00+00:00",
            "result": None, "is_error": False})
        self._restart()
        result, payload = self._poll("job-stuck")
        self.assertTrue(result["isError"])
        self.assertEqual(payload["status"], "interrupted")
        self.assertIn("restarted", payload["error"])

    def test_background_start_persists_and_completes(self):
        source = Path(self.folder.name) / "clip.mp4"
        source.write_bytes(b"fake")
        with mock.patch.object(mcp_server, "_execute",
                               lambda argv: ({"output": "done"}, False)):
            started = call("tools/call", {
                "name": "media_kernel_proxy",
                "arguments": {"source": str(source), "scale": 0.5,
                              "background": True}})["result"]
        job_id = started["structuredContent"]["job_id"]
        deadline = time.time() + 10
        payload = {}
        while time.time() < deadline:
            _result, payload = self._poll(job_id)
            if payload["status"] != "running":
                break
            time.sleep(0.05)
        self.assertEqual(payload["status"], "succeeded", payload)
        deadline = time.time() + 10
        stored = {}
        while time.time() < deadline:
            stored = json.loads(self.store.read_text(encoding="utf-8"))
            if stored.get(job_id, {}).get("status") == "succeeded":
                break
            time.sleep(0.05)
        self.assertEqual(stored[job_id]["status"], "succeeded")
        self._restart()
        _result, payload = self._poll(job_id)
        self.assertEqual(payload["status"], "succeeded")
        self.assertEqual(payload["output"], "done")


class StdioSessionTest(unittest.TestCase):
    def test_ndjson_session_until_eof(self):
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "ping"},
        ]
        payload = "\n".join(json.dumps(m) for m in messages) \
            + "\nnot-json\n"
        result = subprocess.run(
            [sys.executable, "mcp_server.py"], input=payload,
            capture_output=True, text=True, timeout=120, cwd=str(REPO))
        self.assertEqual(result.returncode, 0, result.stderr)
        responses = [json.loads(line)
                     for line in result.stdout.splitlines() if line]
        self.assertEqual([r["id"] for r in responses], [1, 2, 3, None])
        self.assertEqual(responses[0]["result"]["protocolVersion"],
                         "2024-11-05")
        self.assertEqual({t["name"] for t in
                          responses[1]["result"]["tools"]},
                         EXPECTED_TOOLS)
        self.assertEqual(responses[-1]["error"]["code"], -32700)


if __name__ == "__main__":
    unittest.main()
