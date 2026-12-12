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
import os
import re
import subprocess
import sys
import tempfile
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

def _validate_crf(crf):
    if not isinstance(crf, int) or isinstance(crf, bool) or not 0 <= crf <= 51:
        raise ValueError("CRF must be an integer between 0 and 51.")
    return crf


def _validate_video_bitrate(bitrate):
    if (not isinstance(bitrate, int) or isinstance(bitrate, bool)
            or bitrate <= 0):
        raise ValueError("Video bitrate must be a positive integer (bits/s).")
    return bitrate


def _probe_video_bitrate(ffmpeg, source):
    """Source video bitrate (bits/s) from ffprobe, or None when absent."""
    ffprobe = sibling_ffprobe(ffmpeg)
    if not ffprobe:
        return None

    def positive_int(value):
        try:
            number = int(float(value))
        except (TypeError, ValueError):
            return None
        return number if number > 0 else None

    try:
        result = _run([str(ffprobe), "-hide_banner", "-v", "quiet",
                       "-show_entries", "stream=codec_type,bit_rate:format=bit_rate",
                       "-of", "json", str(source)])
        data = json.loads(result.stdout or "{}")
    except (OSError, ValueError):
        return None
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is not None:
        rate = positive_int(video.get("bit_rate"))
        if rate:
            return rate
    format_rate = positive_int((data.get("format") or {}).get("bit_rate"))
    if format_rate is None:
        return None
    audio_rates = [positive_int(s.get("bit_rate")) for s in streams
                   if s.get("codec_type") == "audio"]
    if audio_rates and all(rate is not None for rate in audio_rates):
        video_rate = format_rate - sum(audio_rates)
        return video_rate if video_rate > 0 else None
    return format_rate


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
                      vsb_option="vsbmc", crf=18, video_bitrate=None):
    """FFmpeg args: optical-flow interpolate to ``fps*factor``, retime.

    CRF mode (default) controls encoding quality, not a fixed bitrate.
    When ``video_bitrate`` (bits/s) is given, x264 average-bitrate mode
    targets that rate instead. Retime stamps frames by number at the
    source rate (``setpts=N/(fps*TB)``): dividing PTS is unreliable
    because minterpolate builds vary in emitted timestamps (golden
    test found video playing at source speed despite 2x factor).
    """
    target_fps = fps * factor
    if video_bitrate is not None:
        rate_args = ["-b:v", str(_validate_video_bitrate(video_bitrate))]
    else:
        rate_args = ["-crf", str(_validate_crf(18 if crf is None else crf))]
    video_filter = (
        f"minterpolate=fps={target_fps:g}:mi_mode=mci:mc_mode=aobmc:"
        f"me_mode=bidir:{vsb_option}=1,fps={target_fps:g},"
        f"setpts=N/({fps:g}*TB)")
    args = [str(ffmpeg), "-y", "-hide_banner", "-i", str(source),
            "-vf", video_filter, "-c:v", "libx264", *rate_args,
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


def _source_revision(source, duration=None):
    """Immutable source snapshot recorded in every report: size and
    modification time identify the exact file that was rendered, so a
    later report can be checked against the source it came from."""
    stat = source.stat()
    return {"size": stat.st_size, "modified_ns": stat.st_mtime_ns,
            "duration": duration}


def _verify_output(ffmpeg, output, expected_duration=None):
    """Probe a finished render before trusting it: a video stream must
    be present and the duration must land within tolerance
    (max(0.75 s, 10%)) of the expectation. Returns a verification dict;
    raises RuntimeError on mismatch."""
    info = probe_media(ffmpeg, output)
    if not info["has_video"]:
        raise RuntimeError(f"Output verification failed: {output} has no "
                           "video stream.")
    duration = _duration(ffmpeg, output, info)
    if expected_duration is not None:
        tolerance = max(0.75, 0.1 * expected_duration)
        if abs(duration - expected_duration) > tolerance:
            raise RuntimeError(
                f"Output verification failed: expected duration "
                f"~{expected_duration:g}s, got {duration:g}s ({output}).")
    return {"verified": True, "duration": duration, "has_video": True,
            "has_audio": info["has_audio"], "size": output.stat().st_size}


def _write_json_atomic(path, payload):
    """Write JSON via a temp sibling + replace, so a crash mid-write
    never leaves a truncated report behind."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False)
                       + "\n", encoding="utf-8")
        tmp.replace(path)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _write_report(source, kind, report):
    path = unique_output(source.with_name(f"{source.stem}_{kind}.json"))
    report["report"] = str(path)
    _write_json_atomic(path, report)
    return path


DOCTOR_FILTERS = ("minterpolate", "vidstabdetect", "vidstabtransform",
                 "lut3d", "curves", "eq", "colorbalance", "arnndn", "xfade",
                 "drawtext", "drawbox", "overlay", "fade")
HW_ENCODERS = ("h264_nvenc", "hevc_nvenc", "av1_nvenc", "h264_qsv",
               "hevc_qsv", "av1_qsv", "h264_amf", "hevc_amf", "av1_amf",
               "h264_videotoolbox", "hevc_videotoolbox", "h264_vaapi",
               "hevc_vaapi")


def _parse_encoders(text):
    """Encoder names from `ffmpeg -encoders` output (flags token first)."""
    names = set()
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and len(parts[0]) >= 4 and parts[1][0].isalnum():
            names.add(parts[1])
    return names


def probe_capabilities(ffmpeg):
    """Doctor report: what this FFmpeg build actually supports, per
    kernel command. Diagnostic only; installs nothing."""
    report = {"tool": "media_kernel", "command": "doctor",
              "ffmpeg": str(ffmpeg) if ffmpeg else None,
              "available": bool(ffmpeg), "version": None, "ffprobe": None,
              "filters": {}, "vsb_option": None, "encoders": {},
              "hardware_encoders": [], "commands": {},
              "rnnoise_model": os.environ.get("KREMIERE_RNNOISE_MODEL")
              or None}
    if not ffmpeg:
        return report
    found_probe = sibling_ffprobe(ffmpeg)
    report["ffprobe"] = str(found_probe) if found_probe else None
    version = _run([str(ffmpeg), "-hide_banner", "-version"])
    lines = (version.stdout or "").splitlines()
    report["version"] = lines[0] if lines else None
    filters = {name: has_filter(ffmpeg, name) for name in DOCTOR_FILTERS}
    report["filters"] = filters
    encoders = _parse_encoders(
        _run([str(ffmpeg), "-hide_banner", "-encoders"]).stdout or "")
    report["encoders"] = {"libx264": "libx264" in encoders}
    report["hardware_encoders"] = [name for name in HW_ENCODERS
                                   if name in encoders]
    if filters["minterpolate"]:
        report["vsb_option"] = _minterpolate_vsb_option(ffmpeg)
    has_x264 = report["encoders"]["libx264"]
    report["commands"] = {
        "slowmo": bool(filters["minterpolate"] and has_x264),
        "stabilize": bool(filters["vidstabdetect"]
                          and filters["vidstabtransform"] and has_x264),
        "trackreframe": True,
        "clog3": bool(filters["lut3d"] and has_x264),
        "grade": bool(all(filters[name] for name in
                          ("curves", "eq", "colorbalance")) and has_x264),
        "transition": bool(filters["xfade"] and has_x264),
        "lowerthird": bool(all(filters[name] for name in
                                ("drawtext", "drawbox", "overlay", "fade"))
                           and has_x264),
        "proxy": bool(has_x264 or any(name in encoders
                                      for name in PROXY_HW_ENCODERS)),
    }
    return report


def render_slowmo(ffmpeg, source, factor=2.0, crf=None,
                  preserve_source_bitrate=False, video_bitrate=None):
    """Optical-flow retime ``source`` by ``factor``; return (output, report).

    ``factor`` above 1 plays slower (more, interpolated frames); below 1
    speeds up. Audio follows with pitch-preserved ``atempo`` when present.
    Encoding is CRF quality mode unless a bitrate target is requested:
    ``preserve_source_bitrate`` targets the source video bitrate reported
    by ffprobe, while ``video_bitrate`` targets an explicit bits/s rate.
    CRF chooses quality and therefore does not preserve a fixed bitrate.
    """
    factor = _validate_factor(factor)
    if preserve_source_bitrate and video_bitrate is not None:
        raise ValueError("Choose either source-bitrate preservation or an "
                         "explicit video bitrate, not both.")
    if (preserve_source_bitrate or video_bitrate is not None) \
            and crf is not None:
        raise ValueError("Choose CRF quality or a bitrate target, not both.")
    source_video_bitrate = None
    if preserve_source_bitrate:
        encoding = "source-bitrate"
    elif video_bitrate is not None:
        encoding = "target-bitrate"
        video_bitrate = _validate_video_bitrate(video_bitrate)
    else:
        encoding = "crf"
        crf = _validate_crf(18 if crf is None else crf)
    ffmpeg = _require_ffmpeg(ffmpeg)
    source = _check_source(source)
    info = probe_media(ffmpeg, source)
    if not info["has_video"]:
        raise ValueError("The source has no video stream to retime.")
    if preserve_source_bitrate:
        source_video_bitrate = _probe_video_bitrate(ffmpeg, source)
        if source_video_bitrate is None:
            raise ValueError(
                "Cannot preserve source bitrate: ffprobe did not report a "
                "video bitrate for this file; pass an explicit --video-bitrate "
                "or use CRF mode instead.")
        video_bitrate = source_video_bitrate
    if not has_filter(ffmpeg, "minterpolate"):
        raise RuntimeError("This FFmpeg build lacks the minterpolate filter "
                           "(optical-flow slow motion); try another build.")
    fps = probe_fps(ffmpeg, source)
    duration = _duration(ffmpeg, source, info)
    revision = _source_revision(source, duration)
    output = unique_output(source.with_name(source.stem + "_slowmo.mkv"))
    args = build_slowmo_args(ffmpeg, source, output, factor, fps,
                             has_audio=info["has_audio"],
                             vsb_option=_minterpolate_vsb_option(ffmpeg),
                             crf=crf, video_bitrate=video_bitrate)
    result = _run(args)
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(
            f"FFmpeg slow-motion render failed: {(result.stderr or '')[-1500:]}")
    verification = _verify_output(ffmpeg, output, duration * factor)
    report = {"tool": "media_kernel", "command": "slowmo",
              "source": str(source), "output": str(output),
              "factor": factor, "encoding": encoding, "crf": crf,
              "video_bitrate": video_bitrate,
              "source_video_bitrate": source_video_bitrate,
              "source_fps": fps,
              "target_fps": fps * factor, "duration": duration,
              "source_revision": revision, "verification": verification}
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
    revision = _source_revision(source, duration)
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
    verification = _verify_output(ffmpeg, output, duration)
    report = {"tool": "media_kernel", "command": "stabilize",
              "source": str(source), "output": str(output),
              "smoothing": smoothing, "duration": duration,
              "source_revision": revision, "verification": verification}
    _write_report(source, "stabilize", report)
    return output, report


WORK_WIDTH = 256
PATCH_SIZE = 48
SEARCH_RADIUS = 48


def _parse_ratio(text):
    """Parse 'W:H' into positive ints, e.g. '9:16' -> (9, 16)."""
    parts = str(text).split(":")
    if len(parts) != 2:
        raise ValueError(f"Ratio must look like '9:16', not {text!r}.")
    try:
        width, height = int(parts[0]), int(parts[1])
    except ValueError:
        raise ValueError(f"Ratio must look like '9:16', not {text!r}.") from None
    if width <= 0 or height <= 0:
        raise ValueError("Ratio parts must be positive.")
    return width, height


def _even(value):
    return value - value % 2


def _crop_window(width, height, ratio):
    """Largest even (w, h) with the ratio aspect fitting width x height."""
    rw, rh = ratio
    win_w, win_h = _even(width), _even(height)
    if win_w * rh > win_h * rw:
        win_w = _even((win_h * rw) // rh)
    else:
        win_h = _even((win_w * rh) // rw)
    return max(2, win_w), max(2, win_h)


def _clamp_center(cx, cy, frame_w, frame_h, win_w, win_h):
    lo_x, hi_x = win_w // 2, frame_w - win_w // 2
    lo_y, hi_y = win_h // 2, frame_h - win_h // 2
    if hi_x < lo_x:
        hi_x = lo_x
    if hi_y < lo_y:
        hi_y = lo_y
    return min(max(cx, lo_x), hi_x), min(max(cy, lo_y), hi_y)


def _smooth_centers(centers, radius=2):
    """Moving-average smoothing (radius 2 = 5-frame window) of centers."""
    if not centers:
        return centers
    smoothed = []
    for i in range(len(centers)):
        window = centers[max(0, i - radius):i + radius + 1]
        smoothed.append((sum(c[0] for c in window) // len(window),
                         sum(c[1] for c in window) // len(window)))
    return smoothed


class _TemplateTracker:
    """Track the center patch of the first frame by subsampled SAD.

    Gray frame bytes in, (cx, cy) patch center out per frame.
    Coarse-to-fine search around the previous position.
    """

    def __init__(self, frame_w, frame_h, patch=PATCH_SIZE,
                 search=SEARCH_RADIUS):
        self.frame_w = frame_w
        self.frame_h = frame_h
        self.patch_w = min(patch, frame_w)
        self.patch_h = min(patch, frame_h)
        self.search = search
        self.samples = None
        self.top_left = None

    def _clamp_top_left(self, x0, y0):
        return (min(max(x0, 0), self.frame_w - self.patch_w),
                min(max(y0, 0), self.frame_h - self.patch_h))

    def _sad(self, frame, x0, y0):
        total = 0
        fw = self.frame_w
        for dx, dy, value in self.samples:
            total += abs(frame[(y0 + dy) * fw + (x0 + dx)] - value)
        return total

    def update(self, frame):
        if self.samples is None:
            x0, y0 = self._clamp_top_left(
                self.frame_w // 2 - self.patch_w // 2,
                self.frame_h // 2 - self.patch_h // 2)
            self.top_left = (x0, y0)
            self.samples = [
                (dx, dy, frame[(y0 + dy) * self.frame_w + (x0 + dx)])
                for dy in range(0, self.patch_h, 4)
                for dx in range(0, self.patch_w, 4)]
            return (x0 + self.patch_w // 2, y0 + self.patch_h // 2)
        best_pos, best_score = self.top_left, None
        for radius, step in ((self.search, 4), (4, 1)):
            center_x, center_y = best_pos
            for y0 in range(center_y - radius, center_y + radius + 1, step):
                for x0 in range(center_x - radius, center_x + radius + 1, step):
                    cx, cy = self._clamp_top_left(x0, y0)
                    score = self._sad(frame, cx, cy)
                    if best_score is None or score < best_score:
                        best_score, best_pos = score, (cx, cy)
        self.top_left = best_pos
        return (best_pos[0] + self.patch_w // 2,
                best_pos[1] + self.patch_h // 2)


def _probe_dimensions(ffmpeg, source):
    result = _run([str(sibling_ffprobe(ffmpeg)), "-hide_banner", "-v",
                   "quiet", "-select_streams", "v:0", "-show_entries",
                   "stream=width,height", "-of", "json", str(source)])
    try:
        stream = json.loads(result.stdout)["streams"][0]
        return int(stream["width"]), int(stream["height"])
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"Cannot probe source dimensions: {source}") from exc


def _read_exact(stream, size):
    chunks, remaining = [], size
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _crop_rgb24(frame, frame_w, x0, y0, win_w, win_h):
    row_bytes = win_w * 3
    stride = frame_w * 3
    out = bytearray()
    for y in range(y0, y0 + win_h):
        start = y * stride + x0 * 3
        out += frame[start:start + row_bytes]
    return bytes(out)


def render_track_reframe(ffmpeg, source, ratio=(9, 16)):
    """Track the first frame's center subject; render a ratio crop
    following it. Two decode passes (work-res tracking, full-res crop
    render) around the pure-Python tracker; return (output, report)."""
    ffmpeg = _require_ffmpeg(ffmpeg)
    source = _check_source(source)
    info = probe_media(ffmpeg, source)
    if not info["has_video"]:
        raise ValueError("The source has no video stream to reframe.")
    source_duration = _duration(ffmpeg, source, info)
    revision = _source_revision(source, source_duration)
    from processes import spawn_external
    width, height = _probe_dimensions(ffmpeg, source)
    fps = probe_fps(ffmpeg, source) or 25.0
    work_w = WORK_WIDTH
    work_h = max(2, _even(round(height * work_w / width)))
    win_w, win_h = _crop_window(width, height, ratio)
    tracker = _TemplateTracker(work_w, work_h)
    decode = spawn_external(
        [str(ffmpeg), "-hide_banner", "-i", str(source), "-vf",
         f"scale={work_w}:{work_h},format=gray", "-f", "rawvideo",
         "-pix_fmt", "gray", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL)
    centers = []
    frame_size = work_w * work_h
    try:
        while True:
            frame = _read_exact(decode.stdout, frame_size)
            if frame is None:
                break
            centers.append(tracker.update(frame))
    finally:
        decode.stdout.close()
        decode.wait()
    if not centers:
        raise RuntimeError("Cannot decode source video frames.")
    path = [_clamp_center(cx * width // work_w, cy * height // work_h,
                          width, height, win_w, win_h)
            for cx, cy in _smooth_centers(centers)]
    output = unique_output(source.with_name(source.stem + "_reframed.mkv"))
    decode2 = spawn_external(
        [str(ffmpeg), "-hide_banner", "-i", str(source), "-vf",
         "format=rgb24", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL)
    index = 0
    with tempfile.TemporaryFile() as err_log:
        encode = spawn_external(
            [str(ffmpeg), "-y", "-hide_banner", "-f", "rawvideo",
             "-pix_fmt", "rgb24", "-s", f"{win_w}x{win_h}", "-r",
             str(fps), "-i", "-", "-i", str(source), "-map", "0:v:0",
             "-map", "1:a:0?", "-c:v", "libx264", "-crf", "18",
             "-preset", "veryfast", "-c:a", "copy", "-shortest",
             str(output)],
            stdin=subprocess.PIPE, stderr=err_log)
        full_size = width * height * 3
        try:
            while True:
                frame = _read_exact(decode2.stdout, full_size)
                if frame is None:
                    break
                cx, cy = path[index] if index < len(path) else path[-1]
                x0 = min(max(cx - win_w // 2, 0), width - win_w)
                y0 = min(max(cy - win_h // 2, 0), height - win_h)
                try:
                    encode.stdin.write(
                        _crop_rgb24(frame, width, x0, y0, win_w, win_h))
                except (BrokenPipeError, OSError):
                    break
                index += 1
        finally:
            decode2.stdout.close()
            decode2.wait()
            try:
                encode.stdin.close()
            except OSError:
                pass
            returncode = encode.wait()
        if returncode != 0 or index == 0 or not output.is_file() \
                or output.stat().st_size == 0:
            err_log.seek(0)
            tail = err_log.read().decode("utf-8", "replace")[-1500:]
            raise RuntimeError(f"FFmpeg tracked-reframe render failed: {tail}")
    verification = _verify_output(ffmpeg, output, source_duration)
    report = {"tool": "media_kernel", "command": "trackreframe",
              "source": str(source), "output": str(output),
              "ratio": f"{ratio[0]}:{ratio[1]}", "crop": [win_w, win_h],
              "frames": index, "duration": source_duration,
              "source_revision": revision, "verification": verification}
    _write_report(source, "trackreframe", report)
    return output, report


def _validate_lut(lut):
    """Validate the user-supplied .cube LUT path (Canon LUTs not bundled)."""
    if lut is None or not str(lut).strip():
        raise ValueError("Choose the Canon .cube LUT file first.")
    path = Path(lut)
    if path.suffix.lower() != ".cube":
        raise ValueError("The LUT must be a .cube file.")
    if not path.is_file():
        raise ValueError("Choose an existing .cube LUT file first.")
    return path


def build_clog3_args(ffmpeg, source, lut, output, has_audio=True):
    """FFmpeg args: Canon C-Log 3 (C-Gamut) -> Rec.709 via user .cube LUT."""
    args = [str(ffmpeg), "-y", "-hide_banner", "-i", str(source),
            "-vf", f"lut3d=file={_quote_path(lut)}",
            "-c:v", "libx264", "-crf", "18", "-preset", "veryfast"]
    if has_audio:
        args += ["-c:a", "copy"]
    args.append(str(output))
    return args


def render_canon_log3(ffmpeg, source, lut):
    """Render Canon C-Log 3 source to Rec.709 via the user's LUT;
    return (output, report). The .cube is user-supplied (Canon LUTs are
    not bundled), matching the Premiere Lumetri input-LUT workflow."""
    lut = _validate_lut(lut)
    ffmpeg = _require_ffmpeg(ffmpeg)
    source = _check_source(source)
    info = probe_media(ffmpeg, source)
    if not info["has_video"]:
        raise ValueError("The source has no video stream to convert.")
    if not has_filter(ffmpeg, "lut3d"):
        raise RuntimeError("This FFmpeg build lacks the lut3d filter "
                           "(Canon Log conversion); try another build.")
    duration = _duration(ffmpeg, source, info)
    revision = _source_revision(source, duration)
    output = unique_output(source.with_name(source.stem + "_709.mkv"))
    result = _run(build_clog3_args(ffmpeg, source, lut, output,
                                   has_audio=info["has_audio"]))
    if result.returncode != 0 or not output.is_file() \
            or output.stat().st_size == 0:
        raise RuntimeError("FFmpeg Canon Log conversion failed: "
                           f"{(result.stderr or result.stdout or '')[-1500:]}")
    verification = _verify_output(ffmpeg, output, duration)
    report = {"tool": "media_kernel", "command": "clog3",
              "source": str(source), "output": str(output),
              "lut": str(lut), "input": "Canon C-Log 3 (C-Gamut)",
              "output_profile": "Rec.709 (via LUT)", "duration": duration,
              "source_revision": revision, "verification": verification}
    _write_report(source, "clog3", report)
    return output, report


GRADE_DEFAULTS = {"exposure": 0.0, "contrast": 1.0, "saturation": 1.0,
                  "temperature": 0.0, "lift": 0.0, "gamma": 1.0, "gain": 1.0}
GRADE_RANGES = {"exposure": (-1.0, 1.0), "contrast": (0.25, 4.0),
                "saturation": (0.0, 4.0), "temperature": (-1.0, 1.0),
                "lift": (0.0, 0.5), "gamma": (0.2, 5.0), "gain": (0.0, 2.0)}
GRADE_PRESETS = {
    "warm": {"temperature": 0.6, "saturation": 1.1},
    "cool": {"temperature": -0.6, "saturation": 1.05},
    "vivid": {"saturation": 1.6, "contrast": 1.15},
    "muted": {"saturation": 0.7, "contrast": 0.95},
}


def _merge_grade_params(preset=None, overrides=None):
    """DaVinci-style primaries: preset first, explicit overrides win."""
    params = dict(GRADE_DEFAULTS)
    if preset:
        if preset not in GRADE_PRESETS:
            raise ValueError(f"Unknown grade preset {preset!r}; choose "
                             f"one of: {', '.join(sorted(GRADE_PRESETS))}.")
        params.update(GRADE_PRESETS[preset])
    for key, value in (overrides or {}).items():
        if key not in GRADE_RANGES:
            raise ValueError(f"Unknown grade parameter {key!r}.")
        lo, hi = GRADE_RANGES[key]
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"Grade parameter {key} must be a number.") from None
        if not lo <= number <= hi:
            raise ValueError(f"Grade parameter {key} must be between "
                             f"{lo} and {hi}.")
        params[key] = number
    return params


def parse_grade_params(text):
    """Parse panel text: a preset name or 'exposure=0.1,contrast=1.2'."""
    text = (text or "").strip()
    if not text:
        return None, {}
    if text in GRADE_PRESETS:
        return text, {}
    overrides = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        key, sep, value = part.partition("=")
        if not sep:
            raise ValueError(f"Grade option must be a preset or key=value "
                             f"list, not {text!r}.")
        overrides[key.strip()] = value.strip()
    _merge_grade_params(None, overrides)
    return None, overrides


def _grade_curves_points(params):
    """Master curve points for lift/gamma/gain (DaVinci primaries math):
    y = lift + gain * x**(1/gamma) * (1 - lift), clamped to 0..1."""
    lift, gamma, gain = params["lift"], params["gamma"], params["gain"]
    points = []
    for x in (0.0, 0.25, 0.5, 0.75, 1.0):
        y = lift + gain * (x ** (1.0 / gamma)) * (1.0 - lift)
        y = min(max(y, 0.0), 1.0)
        points.append(f"{x:g}/{y:.4f}")
    return " ".join(points)


def build_grade_args(ffmpeg, source, output, params, has_audio=True, crf=18):
    """FFmpeg args: parametric grade (curves lift/gamma/gain, eq
    exposure/contrast/saturation, colorbalance temperature). No LUT.

    Temperature drives shadows, midtones and highlights together:
    a white-balance shift must act at every luminance, and some
    FFmpeg builds leave the shadows-only weights inert (golden test).
    """
    temp = 0.3 * params["temperature"]
    video_filter = (
        f"curves=master='{_grade_curves_points(params)}',"
        f"eq=brightness={params['exposure']:g}:contrast={params['contrast']:g}"
        f":saturation={params['saturation']:g},"
        f"colorbalance=rs={temp:g}:gs=0:bs={-temp:g}:"
        f"rm={temp:g}:gm=0:bm={-temp:g}:rh={temp:g}:gh=0:bh={-temp:g}")
    args = [str(ffmpeg), "-y", "-hide_banner", "-i", str(source),
            "-vf", video_filter, "-c:v", "libx264", "-crf", str(crf),
            "-preset", "veryfast"]
    if has_audio:
        args += ["-c:a", "copy"]
    args.append(str(output))
    return args


def render_grade(ffmpeg, source, preset=None, crf=18, **overrides):
    """Parametric DaVinci-style grade (no LUT); return (output, report)."""
    params = _merge_grade_params(preset, overrides)
    if not isinstance(crf, int) or isinstance(crf, bool) or not 0 <= crf <= 51:
        raise ValueError("CRF must be an integer between 0 and 51.")
    ffmpeg = _require_ffmpeg(ffmpeg)
    source = _check_source(source)
    info = probe_media(ffmpeg, source)
    if not info["has_video"]:
        raise ValueError("The source has no video stream to grade.")
    for name in ("curves", "eq", "colorbalance"):
        if not has_filter(ffmpeg, name):
            raise RuntimeError(f"This FFmpeg build lacks the {name} filter "
                               "(parametric grade); try another build.")
    duration = _duration(ffmpeg, source, info)
    revision = _source_revision(source, duration)
    output = unique_output(source.with_name(source.stem + "_graded.mkv"))
    result = _run(build_grade_args(ffmpeg, source, output, params,
                                   has_audio=info["has_audio"], crf=crf))
    if result.returncode != 0 or not output.is_file() \
            or output.stat().st_size == 0:
        raise RuntimeError("FFmpeg grade render failed: "
                           f"{(result.stderr or result.stdout or '')[-1500:]}")
    verification = _verify_output(ffmpeg, output, duration)
    report = {"tool": "media_kernel", "command": "grade",
              "source": str(source), "output": str(output),
              "preset": preset, "params": params, "crf": crf,
              "duration": duration,
              "source_revision": revision, "verification": verification}
    _write_report(source, "grade", report)
    return output, report

TRANSITIONS = {
    "dissolve": "fade",
    "wipe-left": "wipeleft",
    "wipe-right": "wiperight",
    "wipe-up": "wipeup",
    "wipe-down": "wipedown",
    "slide-left": "slideleft",
    "slide-right": "slideright",
    "slide-up": "slideup",
    "slide-down": "slidedown",
    "glitch": "pixelize",
    "hardcut": None,
}


def _validate_transition(name, duration):
    """Validate a transition name/duration; return (name, duration)."""
    if name not in TRANSITIONS:
        raise ValueError(f"Unknown transition {name!r}; choose one of: "
                         f"{', '.join(sorted(TRANSITIONS))}.")
    try:
        dur = float(duration)
    except (TypeError, ValueError):
        raise ValueError("Transition duration must be a number.") from None
    if name == "hardcut":
        return name, 0.0
    if not math.isfinite(dur) or not 0.05 <= dur <= 10:
        raise ValueError("Transition duration must be between 0.05 and "
                         "10 seconds.")
    return name, dur


def parse_transition_params(text):
    """Parse 'glitch', 'glitch,0.8' or 'glitch,0.8,12.5'."""
    parts = [part.strip() for part in (text or "").split(",") if part.strip()]
    if not parts:
        raise ValueError("Enter a transition such as 'glitch' or "
                         "'dissolve,0.5'.")
    if len(parts) > 3:
        raise ValueError("Transition option must be "
                         "name[,duration[,offset]].")
    try:
        duration = float(parts[1]) if len(parts) > 1 else 0.5
    except ValueError:
        raise ValueError("Transition duration must be a number.") from None
    offset = None
    if len(parts) > 2:
        try:
            offset = float(parts[2])
        except ValueError:
            raise ValueError("Transition offset must be a number.") from None
        if not math.isfinite(offset) or offset < 0:
            raise ValueError("Transition offset must be a finite number "
                             ">= 0.")
    name, duration = _validate_transition(parts[0].lower(), duration)
    return name, duration, offset


def build_transition_args(ffmpeg, source_a, source_b, output,
                          transition="dissolve", duration=0.5, offset=None,
                          fps=25.0, width=1280, height=720, has_audio=True,
                          crf=18):
    """FFmpeg args: join two clips with an xfade transition (glitch adds
    rgbashift+noise enabled only inside the transition window) or a hard
    cut. The second clip is normalized to the first clip's fps/size."""
    transition, duration = _validate_transition(transition, duration)
    norm = (f"fps={fps:g},scale={width}:{height},setsar=1,"
            "format=yuv420p,settb=AVTB")
    anorm = "aformat=sample_rates=44100:channel_layouts=stereo,aresample=async=1"
    graph = []
    if transition == "hardcut":
        va = f"[0:v]{norm}" + (f",trim=end={offset:g},setpts=PTS-STARTPTS"
                               if offset is not None else "") + "[v0]"
        vb = f"[1:v]{norm}" + (f",trim=start={offset:g},setpts=PTS-STARTPTS"
                               if offset is not None else "") + "[v1]"
        graph += [va, vb, "[v0][v1]concat=n=2:v=1:a=0[vout]"]
        if has_audio:
            aa = f"[0:a]{anorm}" + (f",atrim=end={offset:g},asetpts=PTS-STARTPTS"
                                    if offset is not None else "") + "[a0]"
            ab = f"[1:a]{anorm}" + (f",atrim=start={offset:g},asetpts=PTS-STARTPTS"
                                    if offset is not None else "") + "[a1]"
            graph += [aa, ab, "[a0][a1]concat=n=2:v=0:a=1[aout]"]
    else:
        if offset is None:
            raise ValueError("xfade transitions need an offset; render "
                             "resolves it from the first clip's duration.")
        graph += [f"[0:v]{norm}[v0]", f"[1:v]{norm}[v1]",
                  f"[v0][v1]xfade=transition={TRANSITIONS[transition]}"
                  f":duration={duration:g}:offset={offset:g}[vxf]"]
        if transition == "glitch":
            window = f"enable='between(t,{offset:g},{offset + duration:g})'"
            graph.append(f"[vxf]rgbashift=rh=10:bh=-10:{window},"
                         f"noise=alls=24:allf=t:{window}[vout]")
        else:
            graph.append("[vxf]null[vout]")
        if has_audio:
            graph += [f"[0:a]{anorm}[a0]", f"[1:a]{anorm}[a1]",
                      f"[a0][a1]acrossfade=d={duration:g}[aout]"]
    args = [str(ffmpeg), "-y", "-hide_banner", "-i", str(source_a),
            "-i", str(source_b), "-filter_complex", ";".join(graph),
            "-map", "[vout]"]
    if has_audio:
        args += ["-map", "[aout]"]
    args += ["-c:v", "libx264", "-crf", str(crf), "-preset", "veryfast"]
    if has_audio:
        args += ["-c:a", "aac", "-b:a", "192k"]
    args.append(str(output))
    return args


def render_transition(ffmpeg, source_a, source_b, transition="dissolve",
                      duration=0.5, offset=None, crf=18):
    """Render clip A into clip B with a named transition between them;
    return (output, report). Offset defaults to the last `duration`
    seconds of A. Audio is kept only when both clips carry it."""
    transition, duration = _validate_transition(transition, duration)
    if not isinstance(crf, int) or isinstance(crf, bool) \
            or not 0 <= crf <= 51:
        raise ValueError("CRF must be an integer between 0 and 51.")
    ffmpeg = _require_ffmpeg(ffmpeg)
    a = _check_source(source_a)
    b = _check_source(source_b)
    info_a = probe_media(ffmpeg, a)
    info_b = probe_media(ffmpeg, b)
    if not info_a["has_video"] or not info_b["has_video"]:
        raise ValueError("Both sources need a video stream to join.")
    dur_a = _duration(ffmpeg, a, info_a)
    dur_b = _duration(ffmpeg, b, info_b)
    if transition == "hardcut":
        if offset is not None and (not math.isfinite(offset)
                                   or not 0 <= offset <= min(dur_a, dur_b)):
            raise ValueError("Hard-cut offset must be between 0 and the "
                             "shorter clip's duration.")
        resolved = offset
        expected = dur_a + dur_b if offset is None else dur_b
    else:
        resolved = dur_a - duration if offset is None else offset
        if not math.isfinite(resolved) or resolved < 0:
            raise ValueError("Transition offset must be >= 0 (the first "
                             "clip is shorter than the transition).")
        if resolved + duration > dur_a + 1e-6:
            raise ValueError("The transition must fit inside the first "
                             "clip; lower the offset or duration.")
        if dur_b < duration:
            raise ValueError("The second clip is shorter than the "
                             "transition duration.")
        if not has_filter(ffmpeg, "xfade"):
            raise RuntimeError("This FFmpeg build lacks the xfade filter "
                               "(transitions); try another build.")
        if transition == "glitch":
            for name in ("rgbashift", "noise"):
                if not has_filter(ffmpeg, name):
                    raise RuntimeError(f"This FFmpeg build lacks the {name} "
                                       "filter (glitch transition); try "
                                       "another build.")
        expected = resolved + dur_b
    fps = probe_fps(ffmpeg, a) or probe_fps(ffmpeg, b) or 25.0
    width, height = _probe_dimensions(ffmpeg, a)
    has_audio = bool(info_a["has_audio"] and info_b["has_audio"])
    revisions = [_source_revision(a, dur_a), _source_revision(b, dur_b)]
    output = unique_output(a.with_name(a.stem + "_transition.mkv"))
    args = build_transition_args(ffmpeg, a, b, output, transition,
                                 duration, resolved, fps, width, height,
                                 has_audio=has_audio, crf=crf)
    result = _run(args)
    if result.returncode != 0 or not output.is_file() \
            or output.stat().st_size == 0:
        raise RuntimeError("FFmpeg transition render failed: "
                           f"{(result.stderr or result.stdout or '')[-1500:]}")
    verification = _verify_output(ffmpeg, output, expected)
    report = {"tool": "media_kernel", "command": "transition",
              "sources": [str(a), str(b)], "output": str(output),
              "transition": transition, "duration": duration,
              "offset": resolved, "crf": crf, "has_audio": has_audio,
              "source_durations": [dur_a, dur_b],
              "source_revisions": revisions, "verification": verification}
    _write_report(a, "transition", report)
    return output, report

LOWERTHIRD_PRESETS = ("fade", "slide-left", "slide-up", "pop", "static")
LOWERTHIRD_POSITIONS = ("bottom-left", "bottom-center", "bottom-right",
                        "top-left", "top-center", "top-right")


def _escape_drawtext(text):
    """Escape drawtext text for a single-quoted option value."""
    return (text.replace("\\", "\\\\").replace("'", "\\'")
            .replace(":", "\\:"))


def _validate_lowerthird(name, title, preset, start, duration, position,
                         accent):
    """Validate lower-third text/preset/window; return normalized parts."""
    name = (name or "").strip()
    title = (title or "").strip()
    if not name:
        raise ValueError("Lower-third name text is required.")
    for label, text in (("Name", name), ("Title", title)):
        if "\n" in text or "\r" in text:
            raise ValueError(f"Lower-third {label} must be one line.")
        if len(text) > 80:
            raise ValueError(f"Lower-third {label} must be at most "
                             "80 characters.")
    preset = (preset or "fade").lower()
    if preset not in LOWERTHIRD_PRESETS:
        raise ValueError(f"Unknown lower-third preset {preset!r}; choose "
                         f"one of: {', '.join(LOWERTHIRD_PRESETS)}.")
    position = (position or "bottom-left").lower()
    if position not in LOWERTHIRD_POSITIONS:
        raise ValueError(f"Unknown lower-third position {position!r}; "
                         f"choose one of: {', '.join(LOWERTHIRD_POSITIONS)}.")
    try:
        start = float(start)
        duration = float(duration)
    except (TypeError, ValueError):
        raise ValueError("Lower-third start and duration must be "
                         "numbers.") from None
    if not math.isfinite(start) or start < 0:
        raise ValueError("Lower-third start must be a finite number >= 0.")
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Lower-third duration must be > 0 seconds.")
    accent = (accent or "yellow").strip()
    if not re.fullmatch(r"[A-Za-z]+|0x[0-9A-Fa-f]{6}|#[0-9A-Fa-f]{6}",
                        accent):
        raise ValueError(f"Invalid accent color {accent!r}; use a color "
                         "name (yellow) or 0xRRGGBB.")
    return {"name": name, "title": title, "preset": preset,
            "start": start, "duration": duration, "position": position,
            "accent": accent}


def _lowerthird_geometry(width, height, name, title, position):
    """Bar/text geometry in pixels, scaled from the frame size."""
    margin_x = max(12, round(width * 0.04))
    margin_y = max(12, round(height * 0.05))
    fs_name = max(12, round(height * 0.055))
    fs_title = max(10, round(height * 0.036)) if title else 0
    pad_x = max(10, round(fs_name * 0.7))
    pad_y = max(8, round(fs_name * 0.45))
    accent_w = max(4, round(fs_name * 0.22))
    gap = round(fs_title * 0.4) if title else 0
    bar_h = pad_y * 2 + fs_name + ((gap + fs_title) if title else 0)
    text_w = max(len(name) * fs_name * 0.62,
                 (len(title) * fs_title * 0.62) if title else 0)
    bar_w = round(pad_x * 2 + accent_w + text_w)
    bar_w = max(min(bar_w, width - 2 * margin_x), accent_w + pad_x * 2)
    if position.endswith("left"):
        bar_x = margin_x
    elif position.endswith("center"):
        bar_x = (width - bar_w) // 2
    else:
        bar_x = width - margin_x - bar_w
    bar_y = margin_y if position.startswith("top") \
        else height - margin_y - bar_h
    return {"bar_x": bar_x, "bar_y": bar_y, "bar_w": bar_w,
            "bar_h": bar_h, "accent_w": accent_w, "fs_name": fs_name,
            "fs_title": fs_title, "text_x": bar_x + accent_w + pad_x,
            "name_y": bar_y + pad_y,
            "title_y": bar_y + pad_y + fs_name + gap}


def build_lowerthird_args(ffmpeg, source, output, name, title="",
                          preset="fade", start=1.0, duration=4.0,
                          position="bottom-left", accent="yellow",
                          font=None, width=1280, height=720, fps=25.0,
                          source_duration=None, has_audio=True, crf=18):
    """FFmpeg args: animated lower third burned in via a transparent
    overlay stream (drawbox bar + drawtext lines), faded/slid inside
    its window and enabled only while visible. No image tool needed."""
    parts = _validate_lowerthird(name, title, preset, start, duration,
                                 position, accent)
    name, title = parts["name"], parts["title"]
    preset, position, accent = parts["preset"], parts["position"], \
        parts["accent"]
    start, visible = parts["start"], parts["duration"]
    end = start + visible
    geo = _lowerthird_geometry(width, height, name, title, position)
    cap = 0.25 if preset == "pop" else 0.5
    anim = 0.0 if preset == "static" else min(cap, visible / 3)
    font_opt = f"fontfile={_quote_path(font)}:" if font else ""
    overlay_parts = [
        "format=rgba",
        f"drawbox=x={geo['bar_x']}:y={geo['bar_y']}:w={geo['bar_w']}"
        f":h={geo['bar_h']}:color=black@0.55:t=fill",
        f"drawbox=x={geo['bar_x']}:y={geo['bar_y']}:w={geo['accent_w']}"
        f":h={geo['bar_h']}:color={accent}:t=fill",
        f"drawtext=text='{_escape_drawtext(name)}':{font_opt}"
        f"expansion=none:fontsize={geo['fs_name']}:fontcolor=white"
        f":x={geo['text_x']}:y={geo['name_y']}"]
    if title:
        overlay_parts.append(
            f"drawtext=text='{_escape_drawtext(title)}':{font_opt}"
            f"expansion=none:fontsize={geo['fs_title']}"
            f":fontcolor=0xCCCCCC:x={geo['text_x']}:y={geo['title_y']}")
    if preset in ("fade", "pop") and anim > 0:
        overlay_parts.append(f"fade=t=in:st={start:g}:d={anim:g}:alpha=1")
        overlay_parts.append(
            f"fade=t=out:st={end - anim:g}:d={anim:g}:alpha=1")
    x_expr, y_expr = "0", "0"
    if preset == "slide-left" and anim > 0:
        travel = geo["bar_x"] + geo["bar_w"]
        x_expr = (f"if(between(t,{start:g},{start + anim:g}),"
                  f"-{travel:g}*(1-(t-{start:g})/{anim:g}),"
                  f"if(lt(t,{end - anim:g}),0,"
                  f"-{travel:g}*((t-{end - anim:g})/{anim:g})))")
    elif preset in ("slide-up", "pop") and anim > 0:
        if position.startswith("top"):
            travel = -(geo["bar_y"] + geo["bar_h"])
        else:
            travel = height - geo["bar_y"]
        y_expr = (f"if(between(t,{start:g},{start + anim:g}),"
                  f"{travel:g}*(1-(t-{start:g})/{anim:g}),"
                  f"if(lt(t,{end - anim:g}),0,"
                  f"{travel:g}*((t-{end - anim:g})/{anim:g})))")
    color_src = (f"color=c=black@0.0:s={width}x{height}:r={fps:g}"
                 + (f":d={source_duration:g}"
                    if source_duration is not None else ""))
    graph = ";".join([
        "[0:v]setsar=1[v0]",
        "[1:v]" + ",".join(overlay_parts) + "[ov]",
        f"[v0][ov]overlay=x='{x_expr}':y='{y_expr}'"
        f":enable='between(t,{start:g},{end:g})'[vout]"])
    args = [str(ffmpeg), "-y", "-hide_banner", "-i", str(source),
            "-f", "lavfi", "-i", color_src, "-filter_complex", graph,
            "-map", "[vout]"]
    if has_audio:
        args += ["-map", "0:a"]
    args += ["-c:v", "libx264", "-crf", str(crf), "-preset", "veryfast"]
    if has_audio:
        args += ["-c:a", "copy"]
    args.append(str(output))
    return args


def render_lowerthird(ffmpeg, source, name, title="", preset="fade",
                      start=1.0, duration=4.0, position="bottom-left",
                      accent="yellow", font=None, crf=18):
    """Burn an animated lower third into a copy of ``source``; return
    (output, report). The visible window must fit inside the source."""
    parts = _validate_lowerthird(name, title, preset, start, duration,
                                 position, accent)
    crf = _validate_crf(crf)
    ffmpeg = _require_ffmpeg(ffmpeg)
    source = _check_source(source)
    if font is not None and not Path(font).is_file():
        raise ValueError(f"Lower-third font not found: {font}")
    info = probe_media(ffmpeg, source)
    if not info["has_video"]:
        raise ValueError("The source has no video stream for a "
                         "lower third.")
    for filter_name in ("drawtext", "drawbox", "overlay", "fade"):
        if not has_filter(ffmpeg, filter_name):
            raise RuntimeError(f"This FFmpeg build lacks the {filter_name} "
                               "filter (lower third); try another build.")
    source_duration = _duration(ffmpeg, source, info)
    end = parts["start"] + parts["duration"]
    if end > source_duration + 1e-6:
        raise ValueError("The lower-third window must fit inside the "
                         "source; lower the start or duration.")
    width, height = _probe_dimensions(ffmpeg, source)
    fps = probe_fps(ffmpeg, source)
    revision = _source_revision(source, source_duration)
    output = unique_output(source.with_name(source.stem + "_lowerthird.mkv"))
    args = build_lowerthird_args(
        ffmpeg, source, output, parts["name"], title=parts["title"],
        preset=parts["preset"], start=parts["start"],
        duration=parts["duration"], position=parts["position"],
        accent=parts["accent"], font=font, width=width, height=height,
        fps=fps, source_duration=source_duration,
        has_audio=info["has_audio"], crf=crf)
    result = _run(args)
    if result.returncode != 0 or not output.is_file() \
            or output.stat().st_size == 0:
        raise RuntimeError("FFmpeg lower-third render failed: "
                           f"{(result.stderr or result.stdout or '')[-1500:]}")
    verification = _verify_output(ffmpeg, output, source_duration)
    report = {"tool": "media_kernel", "command": "lowerthird",
              "source": str(source), "output": str(output),
              "name": parts["name"], "title": parts["title"],
              "preset": parts["preset"], "position": parts["position"],
              "accent": parts["accent"],
              "font": str(font) if font else None, "crf": crf,
              "start": parts["start"], "duration": source_duration,
              "window": {"start": parts["start"],
                         "duration": parts["duration"], "end": end},
              "source_revision": revision, "verification": verification}
    _write_report(source, "lowerthird", report)
    return output, report

PROXY_HW_ENCODERS = ("h264_nvenc", "h264_qsv", "h264_amf",
                     "h264_videotoolbox")
PROXY_ENCODERS = ("libx264",) + PROXY_HW_ENCODERS


def _validate_proxy(scale, width, encoder):
    """Validate proxy scale/width/encoder; return (scale, width, encoder)
    with exactly one of scale/width set."""
    encoder = (encoder or "auto").lower()
    if encoder != "auto" and encoder not in PROXY_ENCODERS:
        raise ValueError(f"Unknown proxy encoder {encoder!r}; choose auto "
                         f"or one of: {', '.join(PROXY_ENCODERS)}.")
    if width is not None:
        if scale is not None:
            raise ValueError("Proxy scale and width are mutually "
                             "exclusive.")
        if isinstance(width, bool):
            raise ValueError("Proxy width must be an integer pixel "
                             "count.")
        try:
            width = int(width)
        except (TypeError, ValueError):
            raise ValueError("Proxy width must be an integer pixel "
                             "count.") from None
        if width < 16:
            raise ValueError("Proxy width must be at least 16 pixels.")
        return None, width, encoder
    try:
        scale = float(0.5 if scale is None else scale)
    except (TypeError, ValueError):
        raise ValueError("Proxy scale must be a number.") from None
    if not math.isfinite(scale) or not 0.05 <= scale <= 1.0:
        raise ValueError("Proxy scale must be between 0.05 and 1.")
    return scale, None, encoder


def parse_proxy_options(text):
    """Parse panel text: '0.5', '960', '0.5,h264_nvenc' or '960,auto'.
    A value <= 1 is a scale factor; above 1 it is a target width."""
    parts = [part.strip() for part in (text or "").split(",")
             if part.strip()]
    if not parts or len(parts) > 2:
        raise ValueError("Proxy option must be a scale such as 0.5 or a "
                         "width such as 960, optionally with an encoder.")
    try:
        value = float(parts[0])
    except ValueError:
        raise ValueError("Proxy option must start with a scale or width "
                         "number.") from None
    encoder = parts[1].lower() if len(parts) > 1 else "auto"
    if value <= 1:
        return _validate_proxy(value, None, encoder)
    if value != int(value):
        raise ValueError("Proxy width must be an integer pixel count.")
    return _validate_proxy(None, int(value), encoder)


def build_proxy_args(ffmpeg, source, output, scale=0.5, width=None,
                     encoder="libx264", crf=23, video_bitrate=None,
                     has_audio=True):
    """FFmpeg args: scaled-down proxy copy. libx264 uses CRF quality
    mode; hardware encoders use an explicit video bitrate instead."""
    scale, width, encoder = _validate_proxy(scale, width, encoder)
    if encoder == "auto":
        raise ValueError("Resolve proxy encoder 'auto' to a concrete "
                         "encoder first (render_proxy does).")
    if encoder == "libx264":
        crf = _validate_crf(crf)
        encoder_args = ["-c:v", "libx264", "-crf", str(crf),
                        "-preset", "veryfast"]
    else:
        video_bitrate = _validate_video_bitrate(video_bitrate)
        encoder_args = ["-c:v", encoder, "-b:v", str(video_bitrate)]
    scale_filter = (f"scale={width}:-2" if width is not None
                    else f"scale=iw*{scale:g}:-2")
    args = [str(ffmpeg), "-y", "-hide_banner", "-i", str(source),
            "-vf", f"{scale_filter},setsar=1,format=yuv420p",
            *encoder_args]
    if has_audio:
        args += ["-c:a", "copy"]
    args.append(str(output))
    return args


def render_proxy(ffmpeg, source, scale=None, width=None, encoder="auto",
                 crf=23):
    """Render an Optimised-Media-style proxy copy of ``source``; return
    (output, report). ``scale`` (default 0.5 when neither is given) and
    ``width`` are mutually exclusive. ``encoder='auto'`` picks the first
    hardware H.264 encoder this build lists (NVENC/QSV/AMF/VideoToolbox)
    and falls back to libx264 when that encode fails; an explicit
    encoder must be present in the build. Audio is copied when present."""
    scale, width, encoder = _validate_proxy(scale, width, encoder)
    crf = _validate_crf(crf)
    ffmpeg = _require_ffmpeg(ffmpeg)
    source = _check_source(source)
    info = probe_media(ffmpeg, source)
    if not info["has_video"]:
        raise ValueError("The source has no video stream to proxy.")
    src_w, src_h = _probe_dimensions(ffmpeg, source)
    if width is not None and width >= src_w:
        raise ValueError("Proxy width must be smaller than the source "
                         f"width ({src_w}); use --scale 1 for a same-size "
                         "optimized copy.")
    duration = _duration(ffmpeg, source, info)
    factor = (width / src_w) if width is not None else scale
    encoders = _parse_encoders(
        _run([str(ffmpeg), "-hide_banner", "-encoders"]).stdout or "")
    requested = encoder
    if encoder == "auto":
        chosen = next((name for name in PROXY_HW_ENCODERS
                       if name in encoders), "libx264")
    else:
        chosen = encoder
        if chosen not in encoders:
            raise ValueError(f"Encoder {chosen!r} is not present in this "
                             "FFmpeg build (see `media_kernel doctor`).")
    if chosen == "libx264" and "libx264" not in encoders:
        raise ValueError("Encoder 'libx264' is not present in this "
                         "FFmpeg build (see `media_kernel doctor`).")
    src_bitrate = _probe_video_bitrate(ffmpeg, source)
    fps = probe_fps(ffmpeg, source)
    if src_bitrate:
        hw_bitrate = max(300_000, int(src_bitrate * factor * factor))
    else:
        hw_bitrate = max(300_000,
                         int(src_w * factor * src_h * factor * fps * 0.12))
    revision = _source_revision(source, duration)
    output = unique_output(source.with_name(source.stem + "_proxy.mkv"))

    def build(chosen_encoder):
        return build_proxy_args(
            ffmpeg, source, output, scale=scale, width=width,
            encoder=chosen_encoder, crf=crf,
            video_bitrate=hw_bitrate if chosen_encoder != "libx264"
            else None,
            has_audio=info["has_audio"])

    fallback = False
    result = _run(build(chosen))
    failed = result.returncode != 0 or not output.is_file() \
        or output.stat().st_size == 0
    if failed and chosen != "libx264" and requested == "auto":
        chosen = "libx264"
        fallback = True
        result = _run(build(chosen))
        failed = result.returncode != 0 or not output.is_file() \
            or output.stat().st_size == 0
    if failed:
        raise RuntimeError("FFmpeg proxy render failed: "
                           f"{(result.stderr or result.stdout or '')[-1500:]}")
    out_w, out_h = _probe_dimensions(ffmpeg, output)
    verification = _verify_output(ffmpeg, output, duration)
    report = {"tool": "media_kernel", "command": "proxy",
              "source": str(source), "output": str(output),
              "scale": scale, "width": width, "factor": factor,
              "encoder": chosen, "encoder_requested": requested,
              "encoder_fallback": fallback,
              "crf": crf if chosen == "libx264" else None,
              "video_bitrate": None if chosen == "libx264" else hw_bitrate,
              "has_audio": bool(info["has_audio"]),
              "source_dimensions": [src_w, src_h],
              "proxy_dimensions": [out_w, out_h],
              "duration": duration,
              "source_revision": revision, "verification": verification}
    _write_report(source, "proxy", report)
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
    slowmo_rate = slowmo.add_mutually_exclusive_group()
    slowmo_rate.add_argument(
        "--crf", type=int, default=None,
        help="x264 quality 0..51, lower is better (default 18 in CRF mode; "
             "CRF does not fix the output bitrate)")
    slowmo_rate.add_argument(
        "--preserve-source-bitrate", action="store_true",
        help="target the source video bitrate reported by ffprobe")
    slowmo_rate.add_argument(
        "--video-bitrate", type=int,
        help="target video bitrate in bits/s (instead of CRF mode)")
    slowmo.add_argument("--report", type=Path,
                        help="also write the JSON report to this path")
    stabilize = subparsers.add_parser(
        "stabilize", help="two-pass stabilization via vidstab")
    stabilize.add_argument("source", help="source media file")
    stabilize.add_argument("--smoothing", type=int, default=10,
                           help="vidstab smoothing 0..300 (default 10)")
    stabilize.add_argument("--report", type=Path,
                           help="also write the JSON report to this path")
    track = subparsers.add_parser(
        "trackreframe", help="track the center subject; render a ratio crop")
    track.add_argument("source", help="source media file")
    track.add_argument("--ratio", default="9:16",
                       help="crop ratio W:H (default 9:16)")
    track.add_argument("--report", type=Path,
                       help="also write the JSON report to this path")
    clog = subparsers.add_parser(
        "clog3", help="Canon C-Log 3 (C-Gamut) to Rec.709 via a .cube LUT")
    clog.add_argument("source", help="source media file")
    clog.add_argument("--lut", required=True,
                      help="user-supplied Canon .cube LUT (not bundled)")
    clog.add_argument("--report", type=Path,
                       help="also write the JSON report to this path")
    grade = subparsers.add_parser(
        "grade", help="parametric DaVinci-style grade (no LUT)")
    grade.add_argument("source", help="source media file")
    grade.add_argument("--preset",
                       help="warm, cool, vivid or muted (overridable below)")
    for name in ("exposure", "contrast", "saturation", "temperature",
                 "lift", "gamma", "gain"):
        grade.add_argument(f"--{name}", type=float, default=None,
                           help=f"{name} override (see GRADE_RANGES)")
    grade.add_argument("--crf", type=int, default=18,
                       help="x264 quality 0..51, lower is better (default 18)")
    grade.add_argument("--report", type=Path,
                       help="also write the JSON report to this path")
    trans = subparsers.add_parser(
        "transition", help="join two clips with an xfade/glitch/hardcut transition")
    trans.add_argument("source_a", help="first clip")
    trans.add_argument("source_b", help="second clip")
    trans.add_argument("--transition", default="dissolve",
                       help="dissolve, wipe-*, slide-*, glitch or hardcut")
    trans.add_argument("--duration", type=float, default=0.5,
                       help="transition duration seconds (default 0.5)")
    trans.add_argument("--offset", type=float, default=None,
                       help="transition start in first clip (default: its end)")
    trans.add_argument("--crf", type=int, default=18,
                       help="x264 quality 0..51, lower is better (default 18)")
    trans.add_argument("--report", type=Path,
                       help="also write the JSON report to this path")
    third = subparsers.add_parser(
        "lowerthird", help="burn an animated lower third (preset-ready)")
    third.add_argument("source", help="source media file")
    third.add_argument("--name", required=True, help="main line (person)")
    third.add_argument("--title", default="", help="second line (role)")
    third.add_argument("--preset", default="fade",
                       help="fade, slide-left, slide-up, pop or static")
    third.add_argument("--start", type=float, default=1.0,
                       help="visible window start seconds (default 1)")
    third.add_argument("--duration", type=float, default=4.0,
                       help="visible window seconds (default 4)")
    third.add_argument("--position", default="bottom-left",
                       help="bottom-left/center/right or top-left/center/right")
    third.add_argument("--accent", default="yellow",
                       help="accent bar color name or 0xRRGGBB")
    third.add_argument("--font",
                       help="font file for drawtext (default: build font)")
    third.add_argument("--crf", type=int, default=18,
                       help="x264 quality 0..51, lower is better (default 18)")
    third.add_argument("--report", type=Path,
                       help="also write the JSON report to this path")
    proxy = subparsers.add_parser(
        "proxy", help="render an Optimised-Media proxy copy (scaled down)")
    proxy.add_argument("source", help="source media file")
    proxy_size = proxy.add_mutually_exclusive_group()
    proxy_size.add_argument("--scale", type=float, default=None,
                            help="size factor 0.05..1 (default 0.5)")
    proxy_size.add_argument("--width", type=int, default=None,
                            help="target width in pixels (< source width)")
    proxy.add_argument("--encoder", default="auto",
                       help="auto (first hardware H.264 encoder present, "
                            "else libx264), libx264, h264_nvenc, h264_qsv, "
                            "h264_amf or h264_videotoolbox")
    proxy.add_argument("--crf", type=int, default=23,
                       help="libx264 quality 0..51 (default 23; hardware "
                            "encoders use a derived bitrate instead)")
    proxy.add_argument("--report", type=Path,
                       help="also write the JSON report to this path")
    doctor = subparsers.add_parser(
        "doctor", help="report FFmpeg filters/encoders this build supports")
    doctor.add_argument("--report", type=Path,
                        help="also write the JSON report to this path")
    args = parser.parse_args(argv)
    ffmpeg = Path(args.ffmpeg) if args.ffmpeg else find_ffmpeg()
    try:
        if args.command == "slowmo":
            _output, report = render_slowmo(
                ffmpeg, args.source, args.factor, crf=args.crf,
                preserve_source_bitrate=args.preserve_source_bitrate,
                video_bitrate=args.video_bitrate)
        elif args.command == "stabilize":
            _output, report = render_stabilize(ffmpeg, args.source,
                                               args.smoothing)
        elif args.command == "clog3":
            _output, report = render_canon_log3(ffmpeg, args.source,
                                                args.lut)
        elif args.command == "grade":
            overrides = {name: getattr(args, name)
                         for name in GRADE_RANGES
                         if getattr(args, name) is not None}
            _output, report = render_grade(ffmpeg, args.source,
                                           preset=args.preset, crf=args.crf,
                                           **overrides)
        elif args.command == "transition":
            _output, report = render_transition(
                ffmpeg, args.source_a, args.source_b,
                transition=args.transition, duration=args.duration,
                offset=args.offset, crf=args.crf)
        elif args.command == "lowerthird":
            _output, report = render_lowerthird(
                ffmpeg, args.source, args.name, title=args.title,
                preset=args.preset, start=args.start,
                duration=args.duration, position=args.position,
                accent=args.accent, font=args.font, crf=args.crf)
        elif args.command == "proxy":
            _output, report = render_proxy(
                ffmpeg, args.source, scale=args.scale, width=args.width,
                encoder=args.encoder, crf=args.crf)
        elif args.command == "doctor":
            report = probe_capabilities(ffmpeg)
        else:
            _output, report = render_track_reframe(
                ffmpeg, args.source, _parse_ratio(args.ratio))
    except (ValueError, RuntimeError, OSError) as exc:
        _emit(f"media-kernel: error: {exc}", sys.stderr)
        return 1
    if args.report:
        try:
            _write_json_atomic(args.report, report)
        except OSError as exc:
            _emit(f"media-kernel: error: cannot write report: {exc}", sys.stderr)
            return 1
    _emit(json.dumps(report), sys.stdout)
    return 0 if args.command != "doctor" or report.get("available") else 1


if __name__ == "__main__":
    raise SystemExit(main())
