"""Kremiere media kernel: headless CLI for background media jobs.

The Workflow Hub (and any other front-end) drives this module as a
background process, never in-process: ``python -m media_kernel slowmo
SOURCE --factor 2`` or, in the packaged launcher, ``--kernel slowmo ...``.
Each command renders a new file beside the source plus a JSON report,
prints the report as one JSON line on stdout, and exits nonzero with the
error on stderr when the FFmpeg build lacks the needed filter. Sources
and the open Kdenlive project are never modified.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from ffmpeg_tools import (_check_source, _duration, _run, find_ffmpeg,
                          probe_media, sibling_ffprobe, unique_output)


def has_filter(ffmpeg, name):
    """True when this FFmpeg build exposes filter ``name``."""
    try:
        result = _run([str(ffmpeg), "-hide_banner", "-filters"])
    except OSError:
        return False
    if result.returncode != 0:
        return False
    return any(name in line.split() for line in (result.stdout or "").splitlines())


def _parse_fps(text):
    """Parse an ffprobe frame-rate string (``num/den`` or plain) to fps."""
    try:
        if text and "/" in str(text):
            numerator, denominator = str(text).split("/", 1)
            denominator = float(denominator)
            return float(numerator) / denominator if denominator else 25.0
        value = float(text)
        return value if value > 0 else 25.0
    except (TypeError, ValueError, ZeroDivisionError):
        return 25.0


def probe_fps(ffmpeg, source):
    """Source frame rate from ffprobe; 25.0 when unavailable."""
    ffprobe = sibling_ffprobe(ffmpeg)
    if not ffprobe:
        return 25.0
    try:
        result = _run([str(ffprobe), "-hide_banner", "-v", "quiet",
                       "-select_streams", "v:0",
                       "-show_entries", "stream=avg_frame_rate,r_frame_rate",
                       "-of", "json", str(source)])
        streams = json.loads(result.stdout or "{}").get("streams") or []
    except (OSError, ValueError):
        return 25.0
    if streams:
        return _parse_fps(streams[0].get("avg_frame_rate") or
                          streams[0].get("r_frame_rate"))
    return 25.0


def _atempo_chain(factor):
    """``atempo`` filter text for a speed factor, chained into 0.5..2.0 steps."""
    parts = []
    remaining = float(factor)
    while remaining > 2.0:
        parts.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        parts.append(0.5)
        remaining /= 0.5
    parts.append(remaining)
    return ",".join(f"atempo={value:g}" for value in parts)


def _validate_factor(factor):
    if not math.isfinite(factor) or not 0.1 <= factor <= 8.0 or factor == 1.0:
        raise ValueError("Slow-motion factor must be between 0.1 and 8 (not 1).")
    return float(factor)


def _quote_path(path):
    # Forward slashes, escaped colons/quotes: a drive colon inside quotes
    # still breaks filtergraph option parsing on Windows builds.
    escaped = (str(path).replace("\\", "/")
               .replace("'", "\\'").replace(":", "\\:"))
    return f"'{escaped}'"


def _minterpolate_vsb_option(ffmpeg):
    """Variable-block option spelling for this build: ``vsbmc`` or ``vsb``.

    FFmpeg 7+ spells it ``vsbmc``; older builds (e.g. Debian's 5.1) use
    ``vsb`` and reject the new name, and vice versa.
    """
    try:
        result = _run([str(ffmpeg), "-hide_banner", "-h", "filter=minterpolate"])
    except OSError:
        return "vsbmc"
    tokens = set((result.stdout or "").split())
    if "vsb" in tokens and "vsbmc" not in tokens:
        return "vsb"
    return "vsbmc"


def build_slowmo_args(ffmpeg, source, output, factor, fps, has_audio=True,
                      vsb_option="vsbmc"):
    """FFmpeg args: optical-flow interpolate to ``fps*factor``, retime."""
    target_fps = fps * factor
    video_filter = (
        f"minterpolate=fps={target_fps:g}:mi_mode=mci:mc_mode=aobmc:"
        f"me_mode=bidir:{vsb_option}=1,setpts=PTS/{factor:g}")
    args = [str(ffmpeg), "-y", "-hide_banner", "-i", str(source),
            "-vf", video_filter, "-c:v", "libx264", "-crf", "18",
            "-preset", "veryfast"]
    if has_audio:
        args += ["-af", _atempo_chain(1.0 / factor), "-c:a", "aac"]
    args.append(str(output))
    return args


def build_stabilize_detect_args(ffmpeg, source, transforms):
    """Pass 1 args: extract relative transforms to ``transforms``."""
    return [str(ffmpeg), "-y", "-hide_banner", "-i", str(source),
            "-vf", f"vidstabdetect=result={_quote_path(transforms)}",
            "-f", "null", "-"]


def build_stabilize_args(ffmpeg, source, transforms, output, smoothing,
                         has_audio=True):
    """Pass 2 args: apply transforms with the given smoothing (0..300)."""
    args = [str(ffmpeg), "-y", "-hide_banner", "-i", str(source),
            "-vf", f"vidstabtransform=input={_quote_path(transforms)}:"
                   f"smoothing={int(smoothing)}",
            "-c:v", "libx264", "-crf", "18", "-preset", "veryfast"]
    if has_audio:
        args += ["-c:a", "copy"]
    args.append(str(output))
    return args


def _require_ffmpeg(ffmpeg):
    if not ffmpeg:
        raise RuntimeError("FFmpeg not found; install FFmpeg or Kdenlive.")
    return ffmpeg


def _write_report(source, kind, report):
    path = unique_output(source.with_name(f"{source.stem}_{kind}.json"))
    report["report"] = str(path)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path


def render_slowmo(ffmpeg, source, factor=2.0):
    """Optical-flow retime ``source`` by ``factor``; return (output, report).

    ``factor`` above 1 plays slower (more, interpolated frames); below 1
    speeds up. Audio follows with pitch-preserved ``atempo`` when present.
    """
    factor = _validate_factor(factor)
    ffmpeg = _require_ffmpeg(ffmpeg)
    source = _check_source(source)
    info = probe_media(ffmpeg, source)
    if not info["has_video"]:
        raise ValueError("The source has no video stream to retime.")
    if not has_filter(ffmpeg, "minterpolate"):
        raise RuntimeError("This FFmpeg build lacks the minterpolate filter "
                           "(optical-flow slow motion); try another build.")
    fps = probe_fps(ffmpeg, source)
    duration = _duration(ffmpeg, source, info)
    output = unique_output(source.with_name(source.stem + "_slowmo.mkv"))
    args = build_slowmo_args(ffmpeg, source, output, factor, fps,
                             has_audio=info["has_audio"],
                             vsb_option=_minterpolate_vsb_option(ffmpeg))
    result = _run(args)
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(
            f"FFmpeg slow-motion render failed: {(result.stderr or '')[-1500:]}")
    report = {"tool": "media_kernel", "command": "slowmo",
              "source": str(source), "output": str(output),
              "factor": factor, "source_fps": fps,
              "target_fps": fps * factor, "duration": duration}
    _write_report(source, "slowmo", report)
    return output, report


def render_stabilize(ffmpeg, source, smoothing=10):
    """Two-pass vidstab stabilization; return (output, report)."""
    if not isinstance(smoothing, int) or isinstance(smoothing, bool) \
            or not 0 <= smoothing <= 300:
        raise ValueError("Smoothing must be an integer between 0 and 300.")
    ffmpeg = _require_ffmpeg(ffmpeg)
    source = _check_source(source)
    info = probe_media(ffmpeg, source)
    if not info["has_video"]:
        raise ValueError("The source has no video stream to stabilize.")
    for name in ("vidstabdetect", "vidstabtransform"):
        if not has_filter(ffmpeg, name):
            raise RuntimeError(f"This FFmpeg build lacks the {name} filter "
                               "(stabilization); try another build.")
    duration = _duration(ffmpeg, source, info)
    output = unique_output(source.with_name(source.stem + "_stabilized.mkv"))
    transforms = output.with_name(output.stem + ".trf")
    try:
        detect = _run(build_stabilize_detect_args(ffmpeg, source, transforms))
        if detect.returncode != 0 or not transforms.is_file():
            raise RuntimeError("FFmpeg vidstabdetect failed: "
                               f"{(detect.stderr or detect.stdout or '')[-1500:]}")
        result = _run(build_stabilize_args(ffmpeg, source, transforms, output,
                                           smoothing, has_audio=info["has_audio"]))
    finally:
        try:
            transforms.unlink(missing_ok=True)
        except OSError:
            pass
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(
            f"FFmpeg stabilization render failed: {(result.stderr or '')[-1500:]}")
    report = {"tool": "media_kernel", "command": "stabilize",
              "source": str(source), "output": str(output),
              "smoothing": smoothing, "duration": duration}
    _write_report(source, "stabilize", report)
    return output, report


def _emit(text, stream):
    try:
        if stream is not None:
            print(text, file=stream)
    except (OSError, ValueError):
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="media_kernel",
        description="Kremiere media kernel: headless background media jobs")
    parser.add_argument("--ffmpeg", help="ffmpeg executable (default: auto-detect)")
    subparsers = parser.add_subparsers(dest="command", required=True)
    slowmo = subparsers.add_parser(
        "slowmo", help="optical-flow retime via minterpolate")
    slowmo.add_argument("source", help="source media file")
    slowmo.add_argument("--factor", type=float, default=2.0,
                        help="playback speed factor; >1 is slower (default 2)")
    slowmo.add_argument("--report", type=Path,
                        help="also write the JSON report to this path")
    stabilize = subparsers.add_parser(
        "stabilize", help="two-pass stabilization via vidstab")
    stabilize.add_argument("source", help="source media file")
    stabilize.add_argument("--smoothing", type=int, default=10,
                           help="vidstab smoothing 0..300 (default 10)")
    stabilize.add_argument("--report", type=Path,
                           help="also write the JSON report to this path")
    args = parser.parse_args(argv)
    ffmpeg = Path(args.ffmpeg) if args.ffmpeg else find_ffmpeg()
    try:
        if args.command == "slowmo":
            _output, report = render_slowmo(ffmpeg, args.source, args.factor)
        else:
            _output, report = render_stabilize(ffmpeg, args.source,
                                               args.smoothing)
    except (ValueError, RuntimeError, OSError) as exc:
        _emit(f"media-kernel: error: {exc}", sys.stderr)
        return 1
    if args.report:
        try:
            args.report.write_text(
                json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8")
        except OSError as exc:
            _emit(f"media-kernel: error: cannot write report: {exc}", sys.stderr)
            return 1
    _emit(json.dumps(report), sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
