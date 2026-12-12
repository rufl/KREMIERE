"""Fit a music file to a target duration: trim or loop, with fades.

The render is a new audio WAV beside the source (``<stem>_fit.wav`` plus a
``<stem>_fit.json`` report); the source and the Kdenlive timeline are never
modified. When aubiotrack is available, its detected beats can snap the
cut point (the last beat at or before the target, never earlier than 80%
of the target); without it the fit is a plain trim/loop. Loop points are
not musical phrases — real-music listening acceptance is still pending.
"""
from __future__ import annotations

import json
import math
import shutil
import threading
from pathlib import Path
from queue import Empty, Queue

from ffmpeg_tools import _check_source, _duration, _run, probe_media, unique_output


def find_aubiotrack(ffmpeg=None):
    """Path to aubiotrack (PATH or beside ffmpeg), or None."""
    found = shutil.which("aubiotrack")
    if found:
        return found
    if ffmpeg:
        sibling = Path(ffmpeg).with_name("aubiotrack")
        if sibling.is_file():
            return str(sibling)
    return None


def parse_beats(text):
    """Beat times from aubiotrack stdout: one float per line."""
    beats = []
    for line in str(text).splitlines():
        parts = line.split()
        if not parts:
            continue
        try:
            value = float(parts[0])
        except ValueError:
            continue
        if math.isfinite(value) and value >= 0:
            beats.append(value)
    return sorted(beats)


def detect_beats(source, aubiotrack=None):
    """Beat times for source via aubiotrack; [] when unavailable/failing."""
    if not aubiotrack:
        return []
    result = _run([str(aubiotrack), str(source)])
    if result.returncode != 0:
        return []
    return parse_beats(result.stdout or "")


def snap_cut(beats, target):
    """Last beat at or before target when it keeps at least 80% of it."""
    candidates = [b for b in beats if b <= target]
    if not candidates:
        return target
    best = max(candidates)
    return best if best >= target * 0.8 else target


def plan_fit(duration, target, beats=(), beat_snap=True):
    """Return (cut_at, looped): trim, or loop the source to reach the cut."""
    for value in (duration, target):
        if not math.isfinite(value) or value <= 0:
            raise ValueError("Duration and target must be positive numbers.")
    cut_at = snap_cut(beats, target) if beat_snap else target

    return cut_at, duration < cut_at
def plan_loop_repeats(duration, cut_at, crossfade):
    """Segments needed so crossfaded loops cover ``cut_at`` seconds.

    Each join overlaps ``crossfade`` seconds, so N segments of
    ``duration`` yield ``N*duration - (N-1)*crossfade`` seconds.
    """
    for value in (duration, cut_at, crossfade):
        if not math.isfinite(value):
            raise ValueError("Loop planning values must be finite numbers.")
    if duration <= 0 or cut_at <= 0:
        raise ValueError("Duration and cut length must be positive numbers.")
    if crossfade < 0 or crossfade >= duration:
        raise ValueError(
            "Loop crossfade must be shorter than the source duration.")
    if cut_at <= duration:
        return 1
    return max(1, math.ceil((cut_at - crossfade) / (duration - crossfade)))


def build_fit_args(ffmpeg, source, output, cut_at, looped,
                   fade_in=0.0, fade_out=0.0, duration=None,
                   loop_crossfade=0.0):
    """FFmpeg args rendering cut_at seconds (looping first if requested).

    With ``loop_crossfade`` > 0 and looping, successive repeats are
    joined with ``acrossfade`` instead of a hard restart; ``duration``
    (the source length) is then required.
    """
    repeats = 1
    if looped and loop_crossfade > 0:
        if duration is None:
            raise ValueError(
                "Loop crossfade needs the source duration to plan repeats.")
        repeats = plan_loop_repeats(duration, cut_at, loop_crossfade)
    args = [str(ffmpeg), "-y", "-hide_banner"]
    if repeats > 1:
        # One input per repeat: splitting a single input across
        # trimmed branches starves later branches on some FFmpeg
        # builds (container found output truncated to the first join).
        for _ in range(repeats):
            args += ["-i", str(source)]
        graph = []
        for i in range(repeats):
            graph.append(f"[{i}:a]atrim=0:{duration:.3f},"
                         f"asetpts=PTS-STARTPTS[s{i}]")
        label = "s0"
        for i in range(1, repeats):
            nxt = f"x{i}" if i < repeats - 1 else "mix"
            graph.append(f"[{label}][s{i}]acrossfade=d={loop_crossfade:.3f}:"
                         f"c1=tri:c2=tri[{nxt}]")
            label = nxt
        tail = [f"atrim=0:{cut_at:.3f}", "asetpts=PTS-STARTPTS"]
        if fade_in > 0:
            tail.append(f"afade=t=in:st=0:d={fade_in:.3f}")
        if fade_out > 0:
            tail.append(
                f"afade=t=out:st={cut_at - fade_out:.3f}:d={fade_out:.3f}")
        graph.append(f"[mix]{','.join(tail)}[outa]")
        args += ["-filter_complex", ";".join(graph), "-map", "[outa]"]
    else:
        if looped:
            args += ["-stream_loop", "-1"]
        args += ["-i", str(source), "-t", f"{cut_at:.3f}"]
        filters = []
        if fade_in > 0:
            filters.append(f"afade=t=in:st=0:d={fade_in:.3f}")
        if fade_out > 0:
            filters.append(
                f"afade=t=out:st={cut_at - fade_out:.3f}:d={fade_out:.3f}")
        if filters:
            args += ["-af", ",".join(filters)]
    args += ["-vn", "-c:a", "pcm_s16le", str(output)]
    return args




def fit_music(ffmpeg, source, target, fade_in=1.0, fade_out=1.0,
              beat_snap=True, aubiotrack=None, loop_crossfade=0.0):
    """Render ``source`` fitted to ``target`` seconds; return (output, report).

    Writes ``<stem>_fit.wav`` and a ``<stem>_fit.json`` report beside the
    source. ``aubiotrack=None`` auto-detects the tool; ``False`` disables
    beat detection. Fades are clamped to half the cut length. When the
    source must loop and ``loop_crossfade`` > 0, repeats are joined with
    an ``acrossfade`` of that length instead of a hard restart (the
    report records the effective ``loop_crossfade``/``loop_repeats``).
    """
    for value in (target, fade_in, fade_out, loop_crossfade):
        if not math.isfinite(value) or value < 0:
            raise ValueError("Target and fades must be finite, non-negative numbers.")
    if target <= 0:
        raise ValueError("Target duration must be positive.")
    source = _check_source(source)
    info = probe_media(ffmpeg, source)
    if not info["has_audio"]:
        raise ValueError("The source has no audio stream to fit.")
    duration = _duration(ffmpeg, source, info)
    exe = find_aubiotrack(ffmpeg) if aubiotrack is None else (aubiotrack or None)
    beats = detect_beats(source, exe) if beat_snap else []
    cut_at, looped = plan_fit(duration, target, beats, beat_snap=beat_snap)
    fade_in = min(fade_in, cut_at / 2)
    fade_out = min(fade_out, cut_at / 2)
    effective_xfade = loop_crossfade if looped else 0.0
    repeats = (plan_loop_repeats(duration, cut_at, effective_xfade)
               if effective_xfade > 0 else 1)
    output = unique_output(source.with_name(source.stem + "_fit.wav"))
    result = _run(build_fit_args(ffmpeg, source, output, cut_at, looped,
                                 fade_in, fade_out, duration=duration,
                                 loop_crossfade=effective_xfade))
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(
            f"FFmpeg music fit failed: {(result.stderr or '')[-1500:]}")
    report = {"source": str(source), "duration": duration, "target": target,
              "cut_at": cut_at, "looped": looped,
              "fade_in": fade_in, "fade_out": fade_out,
              "loop_crossfade": effective_xfade, "loop_repeats": repeats,
              "beat_snap": bool(beat_snap), "beats_found": len(beats),
              "output": str(output)}
    report_path = unique_output(source.with_name(source.stem + "_fit.json"))
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    return output, report


def show_music_fit(parent, media=None, job_store=None):
    """Open the music-fit panel for one audio file."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from ffmpeg_tools import find_ffmpeg
    from job_manager import manual_job
    ffmpeg = find_ffmpeg()
    window = tk.Toplevel(parent)
    window.title("Fit music to duration")
    window.geometry("760x430")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Fit music to duration", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Render a new WAV trimmed or looped to the target length, "
                          "with fade in/out. When aubiotrack is installed, the cut can "
                          "snap to the last beat at or before the target. The source "
                          "and timeline are never modified; import the result explicitly."),
             wraplength=700).pack(anchor="w", pady=8)
    media_var = tk.StringVar(value=str(Path(media).resolve()) if media else "")
    target_var = tk.StringVar(value="60")
    fade_in_var = tk.StringVar(value="1.0")
    fade_out_var = tk.StringVar(value="1.0")
    loop_xfade_var = tk.StringVar(value="0")
    snap_var = tk.BooleanVar(value=True)
    status_var = tk.StringVar(value="Choose a music file and target duration.")
    results = Queue()

    def row_for(var, label, command=None):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, width=16).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
        if command:
            ttk.Button(row, text="Choose", command=command).pack(side="left", padx=6)
        return row

    def choose_media():
        value = filedialog.askopenfilename(parent=window)
        if value:
            media_var.set(value)

    row_for(media_var, "Music file", choose_media)
    row_for(target_var, "Target seconds")
    row_for(fade_in_var, "Fade in (seconds)")
    row_for(fade_out_var, "Fade out (seconds)")
    row_for(loop_xfade_var, "Loop crossfade (s, 0=hard)")
    ttk.Checkbutton(body, text="Snap cut to aubiotrack beat when available",
                    variable=snap_var).pack(anchor="w", pady=4)
    ttk.Label(body, textvariable=status_var, wraplength=700).pack(anchor="w", pady=10)

    def poll():
        try:
            kind, value = results.get_nowait()
        except Empty:
            try:
                alive = window.winfo_exists()
            except tk.TclError:
                alive = False
            if alive:
                window.after(100, poll)
            return
        try:
            render_button.configure(state="normal")
        except tk.TclError:
            return
        if kind == "error":
            status_var.set(str(value))
        else:
            output, report = value
            mode = "looped" if report["looped"] else "trimmed"
            status_var.set(f"Saved {output.name} ({mode} to {report['cut_at']:.1f}s, "
                           f"{report['beats_found']} beat(s) found) plus its fit report. "
                           "Import it into Kdenlive explicitly.")

    def render():
        if not ffmpeg:
            messagebox.showerror("Fit music", "FFmpeg not found.", parent=window)
            return
        if not Path(media_var.get()).is_file():
            messagebox.showerror("Fit music", "Choose an existing music file.", parent=window)
            return
        try:
            target = float(target_var.get())
            fade_in = float(fade_in_var.get())
            fade_out = float(fade_out_var.get())
            loop_crossfade = float(loop_xfade_var.get())
        except ValueError:
            messagebox.showerror("Fit music", "Enter numeric duration/fade values.", parent=window)
            return
        render_button.configure(state="disabled")
        status_var.set("Working…")
        window.after(100, poll)

        def work():
            def job(record_id):
                output, report = fit_music(ffmpeg, media_var.get(), target,
                                           fade_in=fade_in, fade_out=fade_out,
                                           beat_snap=snap_var.get(),
                                           loop_crossfade=loop_crossfade)
                if record_id:
                    job_store.append_log(record_id, f"fitted -> {output}")
                return output, report
            try:
                result, _id = manual_job(job_store, "music-fit",
                                         Path(media_var.get()).name, media_var.get(), job)
                results.put(("done", result))
            except Exception as exc:
                results.put(("error", exc))

        threading.Thread(target=work, daemon=True).start()

    row = ttk.Frame(body)
    row.pack(fill="x", pady=6)
    render_button = ttk.Button(row, text="Render fitted music", command=render)
    render_button.pack(side="left")
