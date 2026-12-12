"""Kremiere media-kernel MCP server (stdio transport, stdlib only).

Exposes the headless media kernel (`media_kernel.py`) to MCP hosts
(Claude Code, other agents) as typed tools, OpenEdit-style: the server
translates tool arguments into kernel CLI argv, spawns the kernel as a
background process, and returns its JSON report as the tool result.
Stdout is reserved for JSON-RPC messages; diagnostics go to stderr.

Run from the packaged launcher as ``--mcp`` or from source as
``python mcp_server.py``. Renders are synchronous by default; pass
``background: true`` to any render tool to run it as a durable job
and poll ``media_kernel_job_status`` with the returned ``job_id``
(records persist in a JSON job store; a job still ``running`` when the
server died is reported as ``interrupted`` after restart).
"""
from __future__ import annotations

import json
import subprocess
import os
import sys
import threading
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from media_kernel import (GRADE_RANGES, LOWERTHIRD_POSITIONS,
                          LOWERTHIRD_PRESETS, PROXY_ENCODERS, TRANSITIONS)

SERVER_NAME = "kremiere-media-kernel"
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
REPO = Path(__file__).resolve().parent


def _server_version():
    try:
        from patcher import PATCHER_VERSION
        return PATCHER_VERSION
    except Exception:
        return "unknown"


def _kernel_argv(kernel_args):
    """Argv that runs the media kernel in source or packaged mode."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--kernel",
                *[str(a) for a in kernel_args]]
    return [sys.executable, "-m", "media_kernel",
            *[str(a) for a in kernel_args]]


def _require(args, *names):
    for name in names:
        if args.get(name) in (None, ""):
            raise ValueError(f"missing required argument: {name}")
    return [args[name] for name in names]


def _string(args, name, default=None):
    value = args.get(name, default)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"argument {name} must be a string")
    return value


def _number(args, name, default=None):
    value = args.get(name, default)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"argument {name} must be a number")
    return value


def _integer(args, name, default=None):
    value = _number(args, name, default)
    if value is None:
        return None
    if int(value) != value:
        raise ValueError(f"argument {name} must be an integer")
    return int(value)


def _flag(args, name):
    value = args.get(name, False)
    if not isinstance(value, bool):
        raise ValueError(f"argument {name} must be a boolean")
    return value


def _build_doctor(args):
    return ["doctor"]


def _build_slowmo(args):
    _require(args, "source")
    argv = ["slowmo", str(args["source"]),
            "--factor", str(_number(args, "factor", 2.0))]
    if _flag(args, "preserve_source_bitrate"):
        argv.append("--preserve-source-bitrate")
    elif args.get("video_bitrate") is not None:
        argv += ["--video-bitrate", str(_integer(args, "video_bitrate"))]
    elif args.get("crf") is not None:
        argv += ["--crf", str(_integer(args, "crf"))]
    return argv


def _build_stabilize(args):
    _require(args, "source")
    return ["stabilize", str(args["source"]), "--smoothing",
            str(_integer(args, "smoothing", 10))]


def _build_trackreframe(args):
    _require(args, "source")
    return ["trackreframe", str(args["source"]), "--ratio",
            _string(args, "ratio", "9:16")]


def _build_clog3(args):
    _require(args, "source", "lut")
    return ["clog3", str(args["source"]), "--lut", str(args["lut"])]


def _build_grade(args):
    _require(args, "source")
    argv = ["grade", str(args["source"]),
            "--crf", str(_integer(args, "crf", 18))]
    preset = _string(args, "preset")
    if preset:
        argv += ["--preset", preset]
    params = args.get("params") or {}
    if not isinstance(params, dict):
        raise ValueError("argument params must be an object")
    for key, value in params.items():
        if key not in GRADE_RANGES:
            raise ValueError(f"unknown grade parameter {key!r}; choose "
                             f"one of: {', '.join(sorted(GRADE_RANGES))}")
        argv += [f"--{key}", str(_number({"v": value}, "v"))]
    return argv


def _build_transition(args):
    _require(args, "source_a", "source_b")
    argv = ["transition", str(args["source_a"]), str(args["source_b"]),
            "--transition", _string(args, "transition", "dissolve"),
            "--duration", str(_number(args, "duration", 0.5)),
            "--crf", str(_integer(args, "crf", 18))]
    if args.get("offset") is not None:
        argv += ["--offset", str(_number(args, "offset"))]
    return argv


def _build_lowerthird(args):
    _require(args, "source", "name")
    argv = ["lowerthird", str(args["source"]), "--name",
            str(args["name"]),
            "--title", _string(args, "title", ""),
            "--preset", _string(args, "preset", "fade"),
            "--start", str(_number(args, "start", 1.0)),
            "--duration", str(_number(args, "duration", 4.0)),
            "--position", _string(args, "position", "bottom-left"),
            "--accent", _string(args, "accent", "yellow"),
            "--crf", str(_integer(args, "crf", 18))]
    font = _string(args, "font")
    if font:
        argv += ["--font", font]
    return argv


def _build_proxy(args):
    _require(args, "source")
    if args.get("scale") is not None and args.get("width") is not None:
        raise ValueError("arguments scale and width are mutually "
                         "exclusive")
    argv = ["proxy", str(args["source"]),
            "--encoder", _string(args, "encoder", "auto"),
            "--crf", str(_integer(args, "crf", 23))]
    if args.get("width") is not None:
        argv += ["--width", str(_integer(args, "width"))]
    elif args.get("scale") is not None:
        argv += ["--scale", str(_number(args, "scale"))]
    return argv


def _schema(properties, required=()):
    return {"type": "object", "properties": properties,
            "required": list(required), "additionalProperties": False}


_SOURCE = {"type": "string", "description": "source media file path"}
_CRF = {"type": "integer", "description": "libx264 CRF 0..51, lower is better"}

TOOLS = [
    {"name": "media_kernel_doctor",
     "description": "Report what this FFmpeg build supports per kernel "
                    "command (filters, encoders incl. hardware). Runs "
                    "no render.",
     "inputSchema": _schema({}), "builder": _build_doctor},
    {"name": "media_kernel_slowmo",
     "description": "Optical-flow retime via minterpolate. factor > 1 "
                    "is slower. Encoding: preserve_source_bitrate, an "
                    "explicit video_bitrate, or crf (default kernel "
                    "mode). Returns the JSON render report.",
     "inputSchema": _schema({
         "source": _SOURCE,
         "factor": {"type": "number", "default": 2.0},
         "crf": _CRF,
         "preserve_source_bitrate": {"type": "boolean"},
         "video_bitrate": {"type": "integer",
                           "description": "target bits/s (excludes crf)"}},
         ("source",)),
     "builder": _build_slowmo},
    {"name": "media_kernel_stabilize",
     "description": "Two-pass vidstab stabilization. Returns the JSON "
                    "render report.",
     "inputSchema": _schema({
         "source": _SOURCE,
         "smoothing": {"type": "integer", "default": 10,
                       "description": "vidstab smoothing 0..300"}},
         ("source",)),
     "builder": _build_stabilize},
    {"name": "media_kernel_trackreframe",
     "description": "Track the center-starting subject and render a "
                    "ratio crop that follows it (static crop fallback). "
                    "Returns the JSON render report.",
     "inputSchema": _schema({
         "source": _SOURCE,
         "ratio": {"type": "string", "default": "9:16",
                   "description": "crop ratio W:H"}},
         ("source",)),
     "builder": _build_trackreframe},
    {"name": "media_kernel_canon_log3",
     "description": "Canon C-Log 3 (C-Gamut) to Rec.709 via a "
                    "user-supplied .cube LUT. Returns the JSON render "
                    "report.",
     "inputSchema": _schema({
         "source": _SOURCE,
         "lut": {"type": "string",
                 "description": "user-supplied Canon .cube LUT path"}},
         ("source", "lut")),
     "builder": _build_clog3},
    {"name": "media_kernel_grade",
     "description": "Parametric DaVinci-style grade (no LUT): preset "
                    "warm/cool/vivid/muted plus params overrides "
                    "(exposure, contrast, saturation, temperature, "
                    "lift, gamma, gain). Returns the JSON render report.",
     "inputSchema": _schema({
         "source": _SOURCE, "crf": _CRF,
         "preset": {"type": "string",
                    "enum": ["warm", "cool", "vivid", "muted"]},
         "params": {"type": "object",
                    "description": "numeric overrides by parameter name"}},
         ("source",)),
     "builder": _build_grade},
    {"name": "media_kernel_transition",
     "description": "Join two clips with a named xfade/glitch/hardcut "
                    "transition. offset defaults to the end of the "
                    "first clip minus duration. Returns the JSON "
                    "render report.",
     "inputSchema": _schema({
         "source_a": {"type": "string", "description": "first clip"},
         "source_b": {"type": "string", "description": "second clip"},
         "transition": {"type": "string", "default": "dissolve",
                        "enum": sorted(TRANSITIONS)},
         "duration": {"type": "number", "default": 0.5},
         "offset": {"type": "number"},
         "crf": _CRF},
         ("source_a", "source_b")),
     "builder": _build_transition},
    {"name": "media_kernel_lowerthird",
     "description": "Burn a ready-made animated lower third (fade / "
                    "slide-left / slide-up / pop / static presets) into "
                    "a copy of the clip. Returns the JSON render report.",
     "inputSchema": _schema({
         "source": _SOURCE,
         "name": {"type": "string", "description": "main line (person)"},
         "title": {"type": "string", "default": "",
                   "description": "second line (role)"},
         "preset": {"type": "string", "default": "fade",
                    "enum": list(LOWERTHIRD_PRESETS)},
         "start": {"type": "number", "default": 1.0},
         "duration": {"type": "number", "default": 4.0},
         "position": {"type": "string", "default": "bottom-left",
                      "enum": list(LOWERTHIRD_POSITIONS)},
         "accent": {"type": "string", "default": "yellow"},
         "font": {"type": "string",
                  "description": "drawtext font file (optional)"},
         "crf": _CRF},
         ("source", "name")),
     "builder": _build_lowerthird},
    {"name": "media_kernel_proxy",
     "description": "Render an Optimised-Media proxy copy (scale factor "
                    "or target width; encoder auto picks the first "
                    "hardware H.264 encoder present, else libx264). "
                    "Returns the JSON render report.",
     "inputSchema": _schema({
         "source": _SOURCE,
         "scale": {"type": "number",
                   "description": "0.05..1 (default 0.5; excludes width)"},
         "width": {"type": "integer",
                   "description": "target width < source width"},
         "encoder": {"type": "string", "default": "auto",
                     "enum": ["auto", *PROXY_ENCODERS]},
         "crf": _CRF},
         ("source",)),
     "builder": _build_proxy},
]

JOB_STATUS_TOOL = "media_kernel_job_status"
_BACKGROUND = {"type": "boolean", "default": False,
               "description": "run as a background job; returns a "
                              "job_id to poll with media_kernel_job_status"}
for _render_tool in TOOLS[1:]:
    _render_tool["inputSchema"]["properties"]["background"] = _BACKGROUND
TOOLS.append(
    {"name": JOB_STATUS_TOOL,
     "description": "Status of a background kernel job started with "
                    "background=true: running, succeeded (with the "
                    "kernel JSON report), failed (with its error), or "
                    "interrupted (server restarted while running).",
     "inputSchema": _schema(
         {"job_id": {"type": "string",
                     "description": "id returned by the background call"}},
         ("job_id",)),
     "builder": None})
TOOLS_BY_NAME = {tool["name"]: tool for tool in TOOLS}

# Durable background jobs: job_id -> record dict (tool/status/started_at/
# result/is_error), mutated by the worker thread and persisted to a JSON
# store so status survives a server restart. ``KREMIERE_MCP_JOBS`` points
# at the store file; the default is ``kremiere-mcp-jobs.json`` in the
# system temp folder. Records still ``running`` at load time belonged to
# a dead server process and become ``interrupted``.
_JOBS = {}
_JOBS_LOCK = threading.Lock()
_LOADED = False
_MAX_JOBS = 200


def _jobs_path():
    raw = os.environ.get("KREMIERE_MCP_JOBS")
    if raw:
        return Path(raw)
    return Path(tempfile.gettempdir()) / "kremiere-mcp-jobs.json"


def _load_jobs():
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    try:
        data = json.loads(_jobs_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    with _JOBS_LOCK:
        for job_id, record in data.items():
            if not isinstance(record, dict):
                continue
            if record.get("status") == "running":
                record["status"] = "interrupted"
                record["result"] = {
                    "error": "server restarted while the job was running"}
                record["is_error"] = True
            _JOBS.setdefault(str(job_id), record)


def _save_jobs():
    with _JOBS_LOCK:
        while len(_JOBS) > _MAX_JOBS:
            finished = [(rec.get("started_at", ""), jid) for jid, rec
                        in _JOBS.items() if rec.get("status") != "running"]
            if not finished:
                break
            del _JOBS[min(finished)[1]]
        snapshot = dict(_JOBS)
    path = _jobs_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        for _attempt in range(10):
            try:
                tmp.write_text(json.dumps(snapshot), encoding="utf-8")
                os.replace(tmp, path)
                break
            except PermissionError:
                # Windows: a concurrent reader holds the store open
                # without delete sharing; retry briefly.
                time.sleep(0.05)
    except OSError:
        pass  # durability is best-effort; the in-memory job still runs


def _public_tools():
    return [{"name": t["name"], "description": t["description"],
             "inputSchema": t["inputSchema"]} for t in TOOLS]


def _result(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _error(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": code, "message": message}}


def _tool_result(payload, is_error=False):
    result = {"content": [{"type": "text",
                           "text": json.dumps(payload)}],
              "isError": is_error}
    if not is_error and isinstance(payload, dict):
        result["structuredContent"] = payload
    return result


def _execute(argv):
    """Run the kernel once; return (payload, is_error)."""
    try:
        completed = subprocess.run(_kernel_argv(argv), cwd=str(REPO),
                                   capture_output=True, text=True)
    except OSError as exc:
        return {"error": f"cannot spawn media kernel: {exc}"}, True
    lines = [line for line in (completed.stdout or "").splitlines()
             if line.strip()]
    if completed.returncode == 0 and lines:
        try:
            return json.loads(lines[-1]), False
        except ValueError:
            return {"output": lines[-1]}, False
    message = (completed.stderr or "").strip() \
        or (lines[-1] if lines else "media kernel failed without output")
    return {"error": message}, True


def _run_job(job_id, argv):
    payload, is_error = _execute(argv)
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job is not None:
            job["result"] = payload
            job["is_error"] = is_error
            job["status"] = "failed" if is_error else "succeeded"
    _save_jobs()


def _job_status_result(arguments):
    try:
        _require(arguments, "job_id")
    except ValueError as exc:
        return _tool_result({"error": str(exc)}, is_error=True)
    job_id = str(arguments["job_id"])
    _load_jobs()
    job = _JOBS.get(job_id)
    if job is None:
        return _tool_result(
            {"error": f"unknown job_id: {job_id}"}, is_error=True)
    payload = {"job_id": job_id, "tool": job["tool"],
               "status": job["status"],
               "started_at": job["started_at"]}
    if job["status"] == "running":
        return _tool_result(payload)
    payload.update(job["result"])
    payload["status"] = job["status"]
    return _tool_result(payload, is_error=job["is_error"])


def _run_tool(tool, arguments):
    if tool["name"] == JOB_STATUS_TOOL:
        return _job_status_result(arguments)
    try:
        argv = tool["builder"](arguments)
        background = _flag(arguments, "background")
    except ValueError as exc:
        return _tool_result({"error": str(exc)}, is_error=True)
    if not background or tool["name"] == "media_kernel_doctor":
        payload, is_error = _execute(argv)
        return _tool_result(payload, is_error=is_error)
    _load_jobs()
    job_id = f"job-{uuid.uuid4().hex[:12]}"
    job = {"tool": tool["name"], "status": "running",
           "started_at": datetime.now(timezone.utc).isoformat(),
           "result": None, "is_error": False}
    _JOBS[job_id] = job
    _save_jobs()
    threading.Thread(target=_run_job, args=(job_id, argv),
                     daemon=True).start()
    return _tool_result({"job_id": job_id, "tool": tool["name"],
                         "status": "running"})


def handle_message(message):
    """One JSON-RPC message -> response dict, or None for notifications."""
    if not isinstance(message, dict):
        return _error(None, -32600, "invalid request: expected an object")
    method = message.get("method")
    mid = message.get("id")
    params = message.get("params") or {}
    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested in PROTOCOL_VERSIONS \
            else PROTOCOL_VERSIONS[0]
        return _result(mid, {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME,
                           "version": _server_version()}})
    if method is None or not isinstance(method, str):
        return _error(mid, -32600, "invalid request: missing method") \
            if mid is not None else None
    if method.startswith("notifications/"):
        return None
    if mid is None:
        return None
    if method == "ping":
        return _result(mid, {})
    if method == "tools/list":
        return _result(mid, {"tools": _public_tools()})
    if method == "tools/call":
        name = params.get("name")
        tool = TOOLS_BY_NAME.get(name)
        if tool is None:
            return _error(mid, -32602, f"unknown tool: {name!r}")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _error(mid, -32602, "arguments must be an object")
        return _result(mid, _run_tool(tool, arguments))
    return _error(mid, -32601, f"method not found: {method}")


def serve(stdin=None, stdout=None):
    """NDJSON stdio loop: one JSON-RPC message per line until EOF."""
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout
    for raw in stdin:
        line = raw.decode("utf-8", "replace").strip() \
            if isinstance(raw, bytes) else str(raw).strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response = _error(None, -32700, "parse error")
        else:
            try:
                response = handle_message(message)
            except Exception as exc:  # never break the stdio loop
                print(f"{SERVER_NAME}: internal error: {exc}",
                      file=sys.stderr)
                mid = message.get("id") if isinstance(message, dict) \
                    else None
                response = _error(mid, -32603, "internal error")
        if response is not None:
            stdout.write(json.dumps(response) + "\n")
            stdout.flush()
    return 0


def main():
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
