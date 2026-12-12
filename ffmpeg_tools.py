"""FFmpeg-backed media helpers: loudness, silence trim, scene chapters.

Uses an ffmpeg the user already has — Kdenlive ships ffmpeg/ffprobe next to
kdenlive.exe — falling back to PATH. Nothing is downloaded or bundled, and
outputs are always new files beside the source; sources are never modified.
Import the results back into Kdenlive (bin clips, subtitle/chapter files).
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path

# label -> (integrated LUFS target, true-peak ceiling dBTP)
LOUDNESS_PRESETS = {
    "Streaming (-14 LUFS)": (-14.0, -1.0),
    "Podcast (-16 LUFS)": (-16.0, -1.0),
    "Broadcast EBU R128 (-23 LUFS)": (-23.0, -1.0),
}
AUDIO_SUFFIXES = {".wav", ".flac", ".mp3", ".ogg", ".aiff", ".m4a"}


def find_ffmpeg():
    """Locate ffmpeg: PATH first, then the Kdenlive install directory."""
    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    name = "ffmpeg.exe" if _is_windows() else "ffmpeg"
    roots = []
    if _is_windows():
        import os
        for variable in ("ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(variable):
                roots.append(Path(os.environ[variable]) / "Kdenlive" / "bin" / name)
        local = Path.home() / "AppData" / "Local" / "Programs" / "Kdenlive" / "bin" / name
        roots.append(local)
    else:
        roots.append(Path("/usr/bin") / name)
    return next((p for p in roots if p.is_file()), None)


def _is_windows():
    import sys
    return sys.platform == "win32"


def sibling_ffprobe(ffmpeg):
    name = "ffprobe.exe" if _is_windows() else "ffprobe"
    sibling = Path(ffmpeg).with_name(name)
    if sibling.is_file():
        return sibling
    found = shutil.which("ffprobe")
    return Path(found) if found else None


def _run(args, timeout=3600):
    from processes import run_external
    return run_external(args, stdin=subprocess.DEVNULL, capture_output=True,
                        text=True, errors="replace", timeout=timeout)


def _check_source(source):
    source = Path(source).expanduser().resolve()
    if not source.is_file():
        raise ValueError("Choose an existing media file first.")
    return source


def probe_media(ffmpeg, source):
    """Return {has_video, has_audio, duration} via ffprobe, else ffmpeg -i."""
    source = _check_source(source)
    ffprobe = sibling_ffprobe(ffmpeg)
    if ffprobe:
        result = _run([str(ffprobe), "-hide_banner", "-v", "quiet", "-print_format",
                       "json", "-show_streams", "-show_format", str(source)])
        if result.returncode == 0:
            try:
                data = json.loads(result.stdout)
                types = {s.get("codec_type") for s in data.get("streams", [])}
                duration = float(data.get("format", {}).get("duration") or 0) or None
                return {"has_video": "video" in types, "has_audio": "audio" in types,
                        "duration": duration}
            except (ValueError, TypeError):
                pass
    result = _run([str(ffmpeg), "-hide_banner", "-i", str(source)])
    text = result.stderr or ""
    match = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", text)
    duration = None
    if match:
        duration = int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3))
    return {"has_video": " Video:" in text, "has_audio": " Audio:" in text,
            "duration": duration}


def _duration(ffmpeg, source, info=None):
    info = info or probe_media(ffmpeg, source)
    if not info.get("duration"):
        raise ValueError("Could not determine the clip duration (no ffprobe and no ffmpeg Duration line).")
    return float(info["duration"])


def unique_output(path):
    path = Path(path)
    if not path.exists():
        return path
    for index in range(2, 1000):
        candidate = path.with_name(f"{path.stem}-{index}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise ValueError(f"Too many existing files like {path.name}.")


def parse_loudnorm(text):
    """Extract loudnorm JSON measurements (values may be quoted/-inf)."""
    def grab(key):
        match = re.search(rf'"{key}"\s*:\s*"?(−|-)?(inf|[\d.]+)"?', text)
        if not match:
            return None
        raw = ("-" if match.group(1) else "") + match.group(2)
        try:
            return float(raw)
        except ValueError:
            return None
    values = {key: grab(key) for key in
              ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}
    if values["input_i"] is None:
        raise ValueError("Loudness measurement returned no integrated loudness (silent or audio-less source?).")
    return values


def measure_loudness(ffmpeg, source):
    source = _check_source(source)
    result = _run([str(ffmpeg), "-hide_banner", "-i", str(source), "-vn", "-nostdin",
                   "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    values = parse_loudnorm(result.stderr or "")
    return {"integrated_lufs": values["input_i"], "true_peak_db": values["input_tp"],
            "loudness_range_lu": values["input_lra"], "threshold": values["input_thresh"],
            "target_offset": values["target_offset"]}


def normalize_loudness(ffmpeg, source, output, target_i=-14.0, target_tp=-1.0, target_lra=11.0):
    """Two-pass loudnorm render to a new WAV file. Returns (output, measured)."""
    source = _check_source(source)
    output = Path(output).resolve()
    if output.resolve() == source:
        raise ValueError("Refusing to overwrite the source file.")
    if output.suffix.lower() != ".wav":
        raise ValueError("Loudness normalization writes a .wav file.")
    if not (math.isfinite(target_i) and math.isfinite(target_tp)):
        raise ValueError("Use finite loudness targets.")
    measured = measure_loudness(ffmpeg, source)
    offset = target_i - measured["integrated_lufs"]
    linear = measured["true_peak_db"] is not None and measured["true_peak_db"] + offset <= target_tp
    filt = ("loudnorm=I={i}:TP={tp}:LRA={lra}:measured_I={mi}:measured_TP={mtp}:"
            "measured_LRA={mlra}:measured_thresh={mt}:offset={off}:linear={lin}").format(
        i=target_i, tp=target_tp, lra=target_lra, mi=measured["integrated_lufs"],
        mtp=measured["true_peak_db"] if measured["true_peak_db"] is not None else "-inf",
        mlra=measured["loudness_range_lu"] if measured["loudness_range_lu"] is not None else "0",
        mt=measured["threshold"] if measured["threshold"] is not None else measured["integrated_lufs"],
        off=offset, lin="true" if linear else "false")
    output.parent.mkdir(parents=True, exist_ok=True)
    result = _run([str(ffmpeg), "-hide_banner", "-y", "-i", str(source), "-vn",
                   "-af", filt, "-ar", "48000", "-c:a", "pcm_s16le", str(output)])
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg loudness render failed:\n{(result.stderr or '')[-2000:]}")
    return output, measured


def parse_silences(text):
    """Pair silencedetect silence_start/silence_end timestamps (seconds)."""
    starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", text)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", text)]
    ranges = []
    for index, start in enumerate(starts):
        end = ends[index] if index < len(ends) else None
        ranges.append((start, end))
    return ranges


def detect_silences(ffmpeg, source, noise_db=-50.0, min_silence=0.5):
    source = _check_source(source)
    if not (math.isfinite(noise_db) and -120 <= noise_db <= 0 and min_silence > 0):
        raise ValueError("Use a noise threshold between -120 and 0 dB and a positive duration.")
    result = _run([str(ffmpeg), "-hide_banner", "-i", str(source), "-vn", "-nostdin",
                   "-af", f"silencedetect=noise={noise_db:g}dB:d={min_silence:g}",
                   "-f", "null", "-"])
    return parse_silences(result.stderr or "")


def keep_ranges(silences, duration, margin=0.25, min_keep=0.05):
    """Timeline ranges left after removing silences (expanded by margin)."""
    if not (math.isfinite(duration) and duration > 0 and 0 <= margin):
        raise ValueError("Invalid duration or margin.")
    removed = []
    for start, end in silences:
        end = duration if end is None else min(end, duration)
        start = max(0.0, start - margin)
        end = min(duration, end + margin) if end is not None else duration
        if end > start:
            removed.append((start, end))
    removed.sort()
    keep, cursor = [], 0.0
    for start, end in removed:
        if start > cursor:
            keep.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < duration:
        keep.append((cursor, duration))
    return [(a, b) for a, b in keep if b - a >= min_keep]


def _fmt(value):
    return f"{value:.3f}"


def build_trim_filter(keep, has_video, has_audio):
    if not keep:
        raise ValueError("No audio ranges remain after removing silence.")
    if not has_video and not has_audio:
        raise ValueError("The source has neither video nor audio streams.")
    parts, labels_v, labels_a = [], [], []
    count = len(keep)
    if has_video and count > 1:
        parts.append("[0:v]split=" + str(count) + "".join(f"[vi{i}]" for i in range(count)))
    if has_audio and count > 1:
        parts.append("[0:a]asplit=" + str(count) + "".join(f"[ai{i}]" for i in range(count)))
    for index, (start, end) in enumerate(keep):
        if has_video:
            src = f"[vi{index}]" if count > 1 else "[0:v]"
            parts.append(f"{src}trim=start={_fmt(start)}:end={_fmt(end)},setpts=PTS-STARTPTS[v{index}]")
            labels_v.append(f"[v{index}]")
        if has_audio:
            src = f"[ai{index}]" if count > 1 else "[0:a]"
            parts.append(f"{src}atrim=start={_fmt(start)}:end={_fmt(end)},asetpts=PTS-STARTPTS[a{index}]")
            labels_a.append(f"[a{index}]")
    if has_video and has_audio:
        parts.append("".join(x for pair in zip(labels_v, labels_a) for x in pair) + f"concat=n={count}:v=1:a=1[vout][aout]")
    elif has_video:
        parts.append("".join(labels_v) + f"concat=n={count}:v=1:a=0[vout]")
    else:
        parts.append("".join(labels_a) + f"concat=n={count}:v=0:a=1[aout]")
    return ";".join(parts)


def _video_encoder(ffmpeg):
    result = _run([str(ffmpeg), "-hide_banner", "-encoders"])
    text = result.stdout or ""
    for codec in ("libx264", "mpeg4"):
        if re.search(rf"\b{re.escape(codec)}\b", text):
            return codec
    raise RuntimeError("This ffmpeg has neither libx264 nor mpeg4 video encoding.")


def render_trimmed(ffmpeg, source, output, keep, has_video, has_audio):
    """Render the keep ranges (silences removed) to a new file."""
    source = _check_source(source)
    output = Path(output).resolve()
    if output.resolve() == source:
        raise ValueError("Refusing to overwrite the source file.")
    graph = build_trim_filter(keep, has_video, has_audio)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Inline graph (ffmpeg 9 dropped -filter_complex_script); argv, no shell.
    # Very long keep lists could hit OS argv limits — sources with thousands
    # of silence gaps should use Auto-Editor instead.
    args = [str(ffmpeg), "-hide_banner", "-y", "-i", str(source),
            "-filter_complex", graph]
    if has_video:
        args += ["-map", "[vout]", "-c:v", _video_encoder(ffmpeg),
                 "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
    if has_audio:
        args += ["-map", "[aout]"]
        if output.suffix.lower() == ".wav":
            args += ["-c:a", "pcm_s16le"]
        else:
            args += ["-c:a", "aac", "-b:a", "192k"]
    args.append(str(output))
    result = _run(args)
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg silence-trim render failed:\n{(result.stderr or '')[-2000:]}")
    return output


def parse_scene_cuts(text):
    times = sorted({float(x) for x in re.findall(r"pts_time:\s*([\d.]+)", text)})
    return [t for t in times if t > 0]


def detect_scene_cuts(ffmpeg, source, threshold=0.4):
    source = _check_source(source)
    if not (math.isfinite(threshold) and 0 < threshold < 1):
        raise ValueError("Use a scene threshold between 0 and 1.")
    result = _run([str(ffmpeg), "-hide_banner", "-i", str(source), "-nostdin",
                   "-vf", f"select='gt(scene,{threshold:g})',showinfo",
                   "-f", "null", "-"])
    return parse_scene_cuts(result.stderr or "")


def srt_timestamp(seconds):
    if seconds < 0:
        seconds = 0
    total_ms = int(round(seconds * 1000))
    hours, rem = divmod(total_ms, 3600000)
    minutes, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def chapters_srt(cuts, duration):
    starts = [0.0] + [c for c in sorted(cuts) if 0 < c < duration]
    lines = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else duration
        lines += [str(index + 1), f"{srt_timestamp(start)} --> {srt_timestamp(end)}",
                  f"Scene {index + 1}", ""]
    return "\n".join(lines)


def cuts_csv(cuts):
    rows = ["time_seconds", *[f"{c:.3f}" for c in sorted(cuts)]]
    return "\n".join(rows) + "\n"


def trimmed_output_path(source, has_video):
    source = Path(source)
    suffix = ".mkv" if has_video else ".wav"
    return unique_output(source.with_name(source.stem + "_trimmed" + suffix))


# label -> afftdn noise floor (dB); lower = stronger reduction
DENOISE_PRESETS = {"Light (nf -20 dB)": -20.0, "Standard (nf -25 dB)": -25.0,
                   "Strong (nf -30 dB)": -30.0}
HUM_OPTIONS = {"None": None, "50 Hz mains hum": 50, "60 Hz mains hum": 60}
# label -> (ratio width, ratio height)
REFRAME_RATIOS = {"9:16 vertical": (9, 16), "1:1 square": (1, 1),
                  "4:5 portrait": (4, 5), "21:9 wide": (21, 9)}


def build_denoise_filter(nf=-25.0, hum_hz=None):
    """afftdn noise-floor reduction, optionally with mains-hum notches."""
    parts = [f"afftdn=nf={float(nf):g}"]
    if hum_hz:
        for multiple in (1, 2, 3):
            parts.append(f"equalizer=f={int(hum_hz) * multiple}:width_type=o:width=0.5:g=-18")
    return ",".join(parts)


def denoised_output_path(source):
    return unique_output(Path(source).with_name(Path(source).stem + "_denoised.wav"))


def denoise_audio(ffmpeg, source, output, nf=-25.0, hum_hz=None):
    """Render a denoised/dehummed WAV copy (audio only; source untouched)."""
    source = _check_source(source)
    output = Path(output).expanduser().resolve()
    if output == source:
        raise ValueError("Refusing to overwrite the source media.")
    output.parent.mkdir(parents=True, exist_ok=True)
    result = _run([str(ffmpeg), "-y", "-v", "error", "-i", str(source), "-vn",
                   "-af", build_denoise_filter(nf, hum_hz),
                   "-c:a", "pcm_s16le", str(output)])
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg denoise failed:\n{(result.stderr or '')[-2000:]}")
    return output


def probe_video_size(ffmpeg, source):
    source = _check_source(source)
    ffprobe = sibling_ffprobe(ffmpeg)
    if ffprobe:
        result = _run([str(ffprobe), "-hide_banner", "-v", "quiet", "-print_format",
                       "json", "-show_streams", str(source)])
        if result.returncode == 0:
            try:
                for stream in json.loads(result.stdout).get("streams", []):
                    if stream.get("codec_type") == "video" and stream.get("width"):
                        return int(stream["width"]), int(stream["height"])
            except (ValueError, TypeError):
                pass
    result = _run([str(ffmpeg), "-hide_banner", "-i", str(source)])
    match = re.search(r"Video:[^\n]*?(\d{2,5})x(\d{2,5})", result.stderr or "")
    if match:
        return int(match.group(1)), int(match.group(2))
    raise RuntimeError("Could not determine the video frame size (no ffprobe and no ffmpeg Video line).")


def crop_dimensions(width, height, ratio_w, ratio_h):
    """Largest centered even-dimension crop of ratio_w:ratio_h inside frame."""
    width, height = int(width), int(height)
    if width * ratio_h > height * ratio_w:
        crop_w, crop_h = height * ratio_w // ratio_h, height
    else:
        crop_w, crop_h = width, width * ratio_h // ratio_w
    crop_w = max(2, crop_w - crop_w % 2)
    crop_h = max(2, crop_h - crop_h % 2)
    return crop_w, crop_h, (width - crop_w) // 2, (height - crop_h) // 2


def parse_cropdetect(text):
    matches = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", text or "")
    if not matches:
        return None
    return tuple(int(value) for value in matches[-1])


def detect_crop(ffmpeg, source, max_frames=300):
    """Steady detected content crop (e.g. inside letterbox bars)."""
    source = _check_source(source)
    result = _run([str(ffmpeg), "-hide_banner", "-i", str(source),
                   "-vf", "cropdetect=limit=24:round=2:reset=0",
                   "-frames:v", str(max_frames), "-f", "null", "-"])
    crop = parse_cropdetect(result.stderr or "")
    if crop is None:
        raise RuntimeError("cropdetect found no crop rectangle.")
    return crop


def reframed_output_path(source, ratio_w, ratio_h):
    return unique_output(Path(source).with_name(
        f"{Path(source).stem}_reframe_{ratio_w}x{ratio_h}.mkv"))


def reframe_video(ffmpeg, source, output, rect):
    """Render a statically reframed (cropped) copy. Center/static only."""
    source = _check_source(source)
    output = Path(output).expanduser().resolve()
    if output == source:
        raise ValueError("Refusing to overwrite the source media.")
    crop_w, crop_h, x, y = (int(v) for v in rect)
    info = probe_media(ffmpeg, source)
    args = [str(ffmpeg), "-y", "-v", "error", "-i", str(source),
            "-vf", f"crop={crop_w}:{crop_h}:{x}:{y},format=yuv420p",
            "-c:v", _video_encoder(ffmpeg), "-preset", "veryfast", "-crf", "18"]
    if info["has_audio"]:
        args += ["-c:a", "aac", "-b:a", "192k"]
    args.append(str(output))
    result = _run(args)
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg reframe failed:\n{(result.stderr or '')[-2000:]}")
    return output


def scene_markers_to_project(ffmpeg, source, project_path):
    """Detect scene cuts and write timeline guides into a project copy."""
    from project_markers import add_timeline_markers
    info = probe_media(ffmpeg, source)
    if not info["has_video"]:
        raise ValueError("Scene detection needs a video stream.")
    cuts = detect_scene_cuts(ffmpeg, source)
    output = add_timeline_markers(project_path, cuts, default_comment="Scene cut",
                                  marker_type=5)
    return output, len(cuts)


def show_media_tools(parent, media, job_store=None):
    import threading
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from job_manager import manual_job
    ffmpeg = find_ffmpeg()
    window = tk.Toplevel(parent); window.title("Media tools (FFmpeg)")
    window.geometry("700x590")
    body = ttk.Frame(window, padding=20); body.pack(fill="both", expand=True)
    ttk.Label(body, text="Loudness, silence trim, scene chapters, denoise, reframe", style="Title.TLabel").pack(anchor="w")
    source_var = tk.StringVar(value=str(Path(media).resolve()) if media else "")
    row = ttk.Frame(body); row.pack(fill="x", pady=(12, 4))
    ttk.Entry(row, textvariable=source_var).pack(side="left", fill="x", expand=True)
    def choose():
        value = filedialog.askopenfilename(parent=window)
        if value:
            source_var.set(value)
    ttk.Button(row, text="Choose media", command=choose).pack(side="left", padx=6)
    ttk.Label(body, text=(f"FFmpeg: {ffmpeg}" if ffmpeg else
                          "FFmpeg not found. Kdenlive ships ffmpeg next to kdenlive.exe; otherwise put ffmpeg on PATH."),
              wraplength=640).pack(anchor="w", pady=4)
    ttk.Label(body, text="Outputs are new files beside the source; the source is never modified. Import them back into Kdenlive. Loudness/silence tools work on the whole file, not the current timeline selection.",
              wraplength=640).pack(anchor="w", pady=8)
    preset_var = tk.StringVar(value=next(iter(LOUDNESS_PRESETS)))
    row = ttk.Frame(body); row.pack(fill="x", pady=4)
    ttk.Label(row, text="Loudness preset", width=18).pack(side="left")
    ttk.Combobox(row, textvariable=preset_var, values=list(LOUDNESS_PRESETS), state="readonly").pack(side="left")
    denoise_var = tk.StringVar(value=next(iter(DENOISE_PRESETS)))
    row = ttk.Frame(body); row.pack(fill="x", pady=4)
    ttk.Label(row, text="Denoise", width=18).pack(side="left")
    ttk.Combobox(row, textvariable=denoise_var, values=list(DENOISE_PRESETS), state="readonly").pack(side="left")
    hum_var = tk.StringVar(value=next(iter(HUM_OPTIONS)))
    ttk.Label(row, text="Hum notch", width=12).pack(side="left", padx=(10, 2))
    ttk.Combobox(row, textvariable=hum_var, values=list(HUM_OPTIONS), state="readonly", width=16).pack(side="left")
    reframe_var = tk.StringVar(value=next(iter(REFRAME_RATIOS)))
    row = ttk.Frame(body); row.pack(fill="x", pady=4)
    ttk.Label(row, text="Reframe", width=18).pack(side="left")
    ttk.Combobox(row, textvariable=reframe_var, values=list(REFRAME_RATIOS), state="readonly").pack(side="left")
    cropmode_var = tk.StringVar(value="Center crop")
    ttk.Combobox(row, textvariable=cropmode_var, values=["Center crop", "Detected crop (black bars)"], state="readonly", width=22).pack(side="left", padx=(10, 0))
    status_var = tk.StringVar(value="Measure first, or pick a preset and normalize." if ffmpeg else "")
    ttk.Label(body, textvariable=status_var, wraplength=640).pack(anchor="w", pady=10)
    buttons = []
    def busy(fn, done, label=None):
        if not ffmpeg:
            messagebox.showerror("Media tools", "FFmpeg not found (see above).", parent=window); return
        source = source_var.get()
        if not source:
            messagebox.showerror("Media tools", "Choose a media file first.", parent=window); return
        for button in buttons:
            button.configure(state="disabled")
        status_var.set("Working…")
        def work():
            def job(record_id):
                text = fn(Path(source))
                if record_id:
                    job_store.append_log(record_id, text)
                return text
            try:
                text, _record_id = manual_job(job_store, "media-tools", label or fn.__name__, source, job)
                window.after(0, lambda text=text: (status_var.set(text), [b.configure(state="normal") for b in buttons]))
            except Exception as exc:  # surface any tool failure in the window
                window.after(0, lambda exc=exc: (status_var.set(str(exc)), [b.configure(state="normal") for b in buttons]))
        threading.Thread(target=work, daemon=True).start()
    def do_measure(source):
        values = measure_loudness(ffmpeg, source)
        return (f"Loudness: {values['integrated_lufs']:.1f} LUFS integrated, "
                f"true peak {values['true_peak_db']:.1f} dBTP, range {values['loudness_range_lu']:.1f} LU.")
    def do_normalize(source):
        target_i, target_tp = LOUDNESS_PRESETS[preset_var.get()]
        output = unique_output(source.with_name(source.stem + "_loudnorm.wav"))
        _, measured = normalize_loudness(ffmpeg, source, output, target_i, target_tp)
        return (f"Normalized to {target_i:.0f} LUFS (was {measured['integrated_lufs']:.1f}). "
                f"Import {output.name} into Kdenlive.")
    def do_trim(source):
        info = probe_media(ffmpeg, source)
        if not info["has_audio"]:
            raise ValueError("Silence trimming needs an audio stream.")
        duration = _duration(ffmpeg, source, info)
        silences = detect_silences(ffmpeg, source)
        keep = keep_ranges(silences, duration)
        removed = duration - sum(b - a for a, b in keep)
        if removed <= 0.05:
            raise ValueError("No silence found to remove (try a lower threshold in a custom ffmpeg run).")
        output = trimmed_output_path(source, info["has_video"])
        render_trimmed(ffmpeg, source, output, keep, info["has_video"], info["has_audio"])
        return f"Removed {removed:.1f}s of silence → {output.name}. Import it into Kdenlive."
    def do_scenes(source):
        info = probe_media(ffmpeg, source)
        if not info["has_video"]:
            raise ValueError("Scene detection needs a video stream.")
        duration = _duration(ffmpeg, source, info)
        cuts = detect_scene_cuts(ffmpeg, source)
        srt_path = unique_output(source.with_name(source.stem + "_chapters.srt"))
        csv_path = source.with_name(srt_path.stem.replace("_chapters", "_cuts") + ".csv")
        csv_path = unique_output(csv_path)
        srt_path.write_text(chapters_srt(cuts, duration), encoding="utf-8")
        csv_path.write_text(cuts_csv(cuts), encoding="utf-8")
        return f"Found {len(cuts)} scene cuts. Chapters: {srt_path.name}, cuts: {csv_path.name}."
    def do_denoise(source):
        hum = HUM_OPTIONS[hum_var.get()]
        output = denoised_output_path(source)
        denoise_audio(ffmpeg, source, output, DENOISE_PRESETS[denoise_var.get()], hum)
        label = f"denoised ({denoise_var.get()}" + (f", {hum} Hz hum notch)" if hum else ")")
        return f"Rendered {label} audio → {output.name}. Import it into Kdenlive."
    def do_reframe(source):
        ratio_w, ratio_h = REFRAME_RATIOS[reframe_var.get()]
        if cropmode_var.get().startswith("Detected"):
            rect = detect_crop(ffmpeg, source)
        else:
            width, height = probe_video_size(ffmpeg, source)
            rect = crop_dimensions(width, height, ratio_w, ratio_h)
        output = reframed_output_path(source, ratio_w, ratio_h)
        reframe_video(ffmpeg, source, output, rect)
        return (f"Reframed to {reframe_var.get()} ({rect[0]}x{rect[1]}) → {output.name}. "
                "Static center crop — import it into Kdenlive.")
    def do_project_markers(source):
        project = filedialog.askopenfilename(parent=window, filetypes=[("Kdenlive project", "*.kdenlive")])
        if not project:
            return "Cancelled."
        output, count = scene_markers_to_project(ffmpeg, source, project)
        return f"Detected scene cuts and wrote {count} timeline markers into project copy {output.name}."
    for label, fn in [("Measure loudness", do_measure), ("Normalize loudness", do_normalize),
                      ("Remove silences", do_trim), ("Scene chapters", do_scenes)]:
        button = ttk.Button(body, text=label, command=lambda fn=fn, label=label: busy(fn, None, label))
        button.pack(anchor="w", pady=2)
        buttons.append(button)
    for label, fn in [("Denoise / dehum audio", do_denoise),
                      ("Render reframed copy", do_reframe),
                      ("Scene markers into project copy…", do_project_markers)]:
        button = ttk.Button(body, text=label, command=lambda fn=fn, label=label: busy(fn, None, label))
        button.pack(anchor="w", pady=2)
        buttons.append(button)
