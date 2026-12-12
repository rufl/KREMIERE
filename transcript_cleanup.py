"""Transcript cleanup: propose filler/pause cuts from SRT, render a cleaned copy.

Segment-level detection works from a plain SRT (``transcribe.parse_srt``):
segments consisting only of filler words, and pauses between segments at or
above a threshold. Word-level filler cuts are added when segments carry word
timings (whisper.cpp word output via ``parse_whisper_json``). The render
reuses the silence-trim machinery (``ffmpeg_tools.keep_ranges`` /
``render_trimmed``) and writes a new media file plus a JSON cut report beside
the source.

This is a rendered copy, not an editable rough-cut project and not a
timeline edit: nothing is imported into Kdenlive or followed after timeline
changes. For an editable Auto-Editor rough cut use the Hub rough-cut action.
"Like" and similar words are deliberately not treated as fillers: they often
carry meaning, and false cuts are worse than kept hesitations.
"""
from __future__ import annotations

import json
import math
import re
import threading
from pathlib import Path
from queue import Empty, Queue

from ffmpeg_tools import _duration, keep_ranges, probe_media, render_trimmed, unique_output
from transcribe import parse_srt

FILLER_WORDS = frozenset({
    "ah", "eh", "er", "erm", "hmm", "uh", "uhh", "uhm", "um", "umm",
})


def _tokens(text):
    return re.findall(r"[a-z']+", (text or "").casefold())


def _word_token(word):
    return re.sub(r"[^a-z']", "", (word or "").casefold())


def analyze_cleanup(segments, min_pause=0.8, filler_words=FILLER_WORDS):
    """Propose cuts sorted by start: filler-word, filler-segment, pause rows.

    Each cut is ``{kind, start, end, text}`` in source-media seconds. Timed
    words win over the segment-level check for their segment.
    """
    if not (math.isfinite(min_pause) and min_pause > 0):
        raise ValueError("Minimum pause must be a positive number of seconds.")
    cuts = []
    ordered = sorted(segments or [], key=lambda s: s["start"])
    for index, segment in enumerate(ordered):
        words = segment.get("words") or []
        if words:
            for word in words:
                if (_word_token(word.get("word")) in filler_words
                        and word.get("end", 0) > word.get("start", 0)):
                    cuts.append({"kind": "filler-word",
                                 "start": float(word["start"]),
                                 "end": float(word["end"]),
                                 "text": (word.get("word") or "").strip()})
        else:
            tokens = _tokens(segment.get("text"))
            if tokens and all(token in filler_words for token in tokens):
                cuts.append({"kind": "filler-segment",
                             "start": float(segment["start"]),
                             "end": float(segment["end"]),
                             "text": segment.get("text") or ""})
        if index + 1 < len(ordered):
            gap_start = float(segment["end"])
            gap_end = float(ordered[index + 1]["start"])
            if gap_end - gap_start >= min_pause:
                cuts.append({"kind": "pause", "start": gap_start,
                             "end": gap_end, "text": ""})
    return sorted(cuts, key=lambda cut: (cut["start"], cut["end"]))


def keep_after_cuts(cuts, duration, margin=0.05, min_keep=0.1):
    """Keep ranges left after removing cuts (each cut padded by margin)."""
    return keep_ranges([(cut["start"], cut["end"]) for cut in cuts],
                       duration, margin=margin, min_keep=min_keep)


def cleaned_output_path(source):
    source = Path(source)
    return unique_output(source.with_name(source.stem + "_cleaned" + source.suffix))


def render_cleanup(ffmpeg, source, srt_text, min_pause=0.8, margin=0.05):
    """Analyze ``srt_text`` and render the cleaned copy; return (output, report).

    Writes a ``<stem>_cleanup.json`` report (source, duration, cuts, keep
    ranges, output) beside the source. Raises ValueError when there is
    nothing to cut.
    """
    source = Path(source)
    info, duration, cuts, keep = _cleanup_plan(ffmpeg, source, srt_text,
                                                min_pause, margin)
    output = cleaned_output_path(source)
    render_trimmed(ffmpeg, source, output, keep, info["has_video"], info["has_audio"])
    report = {"source": str(source), "duration": duration, "min_pause": min_pause,
              "margin": margin, "cuts": cuts,
              "keep": [[start, end] for start, end in keep],
              "output": str(output)}
    report_path = unique_output(source.with_name(source.stem + "_cleanup.json"))
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    return output, report


def _cleanup_plan(ffmpeg, source, srt_text, min_pause=0.8, margin=0.05):
    """Probe + analyze; return (info, duration, cuts, keep), or raise."""
    info = probe_media(ffmpeg, source)
    if not info["has_audio"] and not info["has_video"]:
        raise ValueError("The source has neither video nor audio streams.")
    duration = _duration(ffmpeg, source, info)
    segments = parse_srt(srt_text)
    if not segments:
        raise ValueError("No transcript segments found in the SRT.")
    cuts = analyze_cleanup(segments, min_pause=min_pause)
    keep = keep_after_cuts(cuts, duration, margin=margin)
    if not cuts:
        raise ValueError("No filler-only segments or long pauses found to clean.")
    if not keep:
        raise ValueError("Cleanup would remove everything; nothing to render.")
    return info, duration, cuts, keep


def probe_fps(ffmpeg, source):
    """Frame rate for OTIO rational times; 25 when unknown or audio-only."""
    from ffmpeg_tools import _run, sibling_ffprobe
    ffprobe = sibling_ffprobe(ffmpeg)
    if ffprobe:
        try:
            result = _run([str(ffprobe), "-hide_banner", "-v", "quiet",
                           "-print_format", "json", "-show_streams", str(source)])
            if result.returncode == 0:
                for stream in json.loads(result.stdout).get("streams", []):
                    if stream.get("codec_type") != "video":
                        continue
                    rate = (stream.get("avg_frame_rate")
                            or stream.get("r_frame_rate") or "")
                    if "/" in rate:
                        num, den = (float(part) for part in rate.split("/", 1))
                        if den and num / den > 0:
                            return num / den
        except (ValueError, TypeError):
            pass
    return 25.0


def _rational_time(seconds, fps):
    return {"OTIO_SCHEMA": "RationalTime.1",
            "value": int(round(seconds * fps)), "rate": fps}


def keep_ranges_to_otio(source, keep, fps, duration, has_video, has_audio,
                        name=None):
    """Build an OTIO Timeline dict placing ``keep`` ranges back-to-back."""
    if not (math.isfinite(fps) and fps > 0):
        raise ValueError("Frame rate must be a positive number.")
    if not keep:
        raise ValueError("No keep ranges to export.")
    if not has_video and not has_audio:
        raise ValueError("The source has neither video nor audio streams.")
    source = Path(source)
    url = source.resolve().as_uri()

    def clips():
        available = {"OTIO_SCHEMA": "TimeRange.1",
                     "start_time": _rational_time(0, fps),
                     "duration": _rational_time(duration, fps)}
        result = []
        for start, end in keep:
            result.append({
                "OTIO_SCHEMA": "Clip.2", "name": source.stem,
                "media_reference": {
                    "OTIO_SCHEMA": "ExternalReference.1",
                    "target_url": url, "available_range": available},
                "source_range": {
                    "OTIO_SCHEMA": "TimeRange.1",
                    "start_time": _rational_time(start, fps),
                    "duration": {"OTIO_SCHEMA": "RationalTime.1",
                                 "value": max(1, int(round((end - start) * fps))),
                                 "rate": fps}}})
        return result

    tracks = []
    if has_video:
        tracks.append({"OTIO_SCHEMA": "Track.1", "name": "V1",
                       "kind": "Video", "children": clips()})
    if has_audio:
        tracks.append({"OTIO_SCHEMA": "Track.1", "name": "A1",
                       "kind": "Audio", "children": clips()})
    return {"OTIO_SCHEMA": "Timeline.1",
            "name": name or f"{source.stem} (cleaned)",
            "global_start_time": _rational_time(0, fps),
            "tracks": {"OTIO_SCHEMA": "Stack.1", "name": "tracks",
                       "children": tracks}}


def export_cleanup_otio(ffmpeg, source, srt_text, min_pause=0.8, margin=0.05):
    """Analyze and write an editable ``<stem>_cleaned.otio`` beside the source.

    Also writes the same ``<stem>_cleanup.json`` cut report as a render.
    Import the OTIO as a timeline in Kdenlive (or another OTIO reader) and
    trim further there; live Kdenlive import acceptance is still pending.
    """
    source = Path(source)
    info, duration, cuts, keep = _cleanup_plan(ffmpeg, source, srt_text,
                                                min_pause, margin)
    fps = probe_fps(ffmpeg, source)
    timeline = keep_ranges_to_otio(source, keep, fps, duration,
                                   info["has_video"], info["has_audio"])
    target = unique_output(source.with_name(source.stem + "_cleaned.otio"))
    target.write_text(json.dumps(timeline, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    report = {"source": str(source), "duration": duration, "min_pause": min_pause,
              "margin": margin, "fps": fps, "cuts": cuts,
              "keep": [[start, end] for start, end in keep],
              "output": str(target)}
    report_path = unique_output(source.with_name(source.stem + "_cleanup.json"))
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    return target, report


def show_transcript_cleanup(parent, media=None, job_store=None):
    """Open the filler/pause cleanup panel for one media file + SRT."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from job_manager import manual_job
    from media_index import matching_srt

    from ffmpeg_tools import find_ffmpeg
    ffmpeg = find_ffmpeg()
    window = tk.Toplevel(parent)
    window.title("Transcript cleanup")
    window.geometry("900x560")
    body = ttk.Frame(window, padding=18)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Transcript cleanup", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Propose cuts for filler-only segments (word-level when timings exist) "
                          "and pauses at or over the threshold, then render a cleaned copy. "
                          "The source and timeline are never modified; import the result explicitly."),
              wraplength=820).pack(anchor="w", pady=6)
    media_var = tk.StringVar(value=str(media) if media else "")
    srt_var = tk.StringVar()
    pause_var = tk.StringVar(value="0.8")
    status_var = tk.StringVar(value="" if ffmpeg else "FFmpeg not found.")
    state = {"cuts": [], "duration": None, "srt_text": ""}
    results = Queue()

    def path_row(label, variable, chooser):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=16).pack(side="left")
        ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Choose", command=chooser).pack(side="left", padx=5)

    def pick_media():
        value = filedialog.askopenfilename(parent=window)
        if value:
            media_var.set(value)

    def pick_srt():
        value = filedialog.askopenfilename(parent=window, filetypes=[("Subtitles", "*.srt")])
        if value:
            srt_var.set(value)

    path_row("Media file", media_var, pick_media)
    path_row("SRT file", srt_var, pick_srt)
    row = ttk.Frame(body)
    row.pack(fill="x", pady=3)
    ttk.Label(row, text="Min pause (s)", width=16).pack(side="left")
    ttk.Entry(row, textvariable=pause_var, width=8).pack(side="left")
    ttk.Label(row, text="(blank SRT = same-stem .srt beside the media)", style="Muted.TLabel").pack(side="left", padx=8)
    listing = tk.Listbox(body, height=13)
    listing.pack(fill="both", expand=True, pady=5)
    ttk.Label(body, textvariable=status_var, wraplength=820).pack(anchor="w", pady=4)

    def load_srt_text():
        chosen = srt_var.get()
        if chosen:
            return Path(chosen).read_text(encoding="utf-8-sig", errors="replace")
        matched = matching_srt(Path(media_var.get()))
        if matched is None:
            raise ValueError("Choose an SRT file or place a same-stem .srt beside the media.")
        return matched.read_text(encoding="utf-8-sig", errors="replace")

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
            analyze_button.configure(state="normal")
            render_button.configure(state="normal")
            otio_button.configure(state="normal")
            if kind == "error":
                status_var.set(str(value))
                return
            if kind == "analysis":
                cuts, duration, srt_text = value
                state.update(cuts=cuts, duration=duration, srt_text=srt_text)
                listing.delete(0, "end")
                for cut in cuts:
                    listing.insert("end", f"{cut['kind']:16s} {cut['start']:8.2f}-{cut['end']:8.2f}  {cut['text'][:55]}")
                removed = sum(cut["end"] - cut["start"] for cut in cuts)
                status_var.set(f"{len(cuts)} proposed cut(s), {removed:.1f}s of {duration:.1f}s. "
                               "Render writes a cleaned copy; click a row to preview it.")
            elif kind == "render":
                output = value
                status_var.set(f"Saved {output.name} plus its cleanup JSON report beside the source. "
                               "Import the cleaned copy into Kdenlive explicitly.")
            else:
                output = value
                status_var.set(f"Saved editable OTIO {output.name} plus its cleanup JSON report. "
                               "Import it as a timeline into Kdenlive or another OTIO reader.")
        except tk.TclError:
            return

    def begin(kind):
        analyze_button.configure(state="disabled")
        render_button.configure(state="disabled")
        otio_button.configure(state="disabled")
        status_var.set("Working…")
        window.after(100, poll)
        return kind

    def analyze():
        if not ffmpeg:
            messagebox.showerror("Transcript cleanup", "FFmpeg not found.", parent=window)
            return
        if not Path(media_var.get()).is_file():
            messagebox.showerror("Transcript cleanup", "Choose an existing media file.", parent=window)
            return
        try:
            min_pause = float(pause_var.get())
        except ValueError:
            messagebox.showerror("Transcript cleanup", "Enter a numeric minimum pause.", parent=window)
            return
        begin("analysis")

        def work():
            def job(record_id):
                if record_id:
                    job_store.append_log(record_id, f"Analyzing {media_var.get()}")
                text = load_srt_text()
                segments = parse_srt(text)
                if not segments:
                    raise ValueError("No transcript segments found in the SRT.")
                source = Path(media_var.get())
                info = probe_media(ffmpeg, source)
                duration = _duration(ffmpeg, source, info)
                cuts = analyze_cleanup(segments, min_pause=min_pause)
                if record_id:
                    job_store.append_log(record_id, f"{len(cuts)} proposed cut(s)")
                return cuts, duration, text
            try:
                result, _id = manual_job(job_store, "transcript-cleanup",
                                         Path(media_var.get()).name, media_var.get(), job)
                results.put(("analysis", result))
            except Exception as exc:
                results.put(("error", exc))

        threading.Thread(target=work, daemon=True).start()

    def render():
        if not ffmpeg:
            messagebox.showerror("Transcript cleanup", "FFmpeg not found.", parent=window)
            return
        if not Path(media_var.get()).is_file():
            messagebox.showerror("Transcript cleanup", "Choose an existing media file.", parent=window)
            return
        try:
            min_pause = float(pause_var.get())
        except ValueError:
            messagebox.showerror("Transcript cleanup", "Enter a numeric minimum pause.", parent=window)
            return
        begin("render")

        def work():
            def job(record_id):
                output, report = render_cleanup(ffmpeg, media_var.get(), load_srt_text(),
                                                min_pause=min_pause)
                if record_id:
                    job_store.append_log(record_id, f"{len(report['cuts'])} cut(s) -> {output}")
                return output
            try:
                output, _id = manual_job(job_store, "cleanup-render",
                                         Path(media_var.get()).name, media_var.get(), job)
                results.put(("render", output))
            except Exception as exc:
                results.put(("error", exc))

        threading.Thread(target=work, daemon=True).start()

    def export_otio():
        if not ffmpeg:
            messagebox.showerror("Transcript cleanup", "FFmpeg not found.", parent=window)
            return
        if not Path(media_var.get()).is_file():
            messagebox.showerror("Transcript cleanup", "Choose an existing media file.", parent=window)
            return
        try:
            min_pause = float(pause_var.get())
        except ValueError:
            messagebox.showerror("Transcript cleanup", "Enter a numeric minimum pause.", parent=window)
            return
        begin("otio")

        def work():
            def job(record_id):
                output, report = export_cleanup_otio(ffmpeg, media_var.get(), load_srt_text(),
                                                     min_pause=min_pause)
                if record_id:
                    job_store.append_log(record_id, f"{len(report['cuts'])} cut(s) -> {output}")
                return output
            try:
                output, _id = manual_job(job_store, "cleanup-otio",
                                         Path(media_var.get()).name, media_var.get(), job)
                results.put(("otio", output))
            except Exception as exc:
                results.put(("error", exc))

        threading.Thread(target=work, daemon=True).start()

    def preview():
        selection = listing.curselection()
        if not selection:
            return
        from transcribe import find_ffplay, preview_at
        player = find_ffplay(ffmpeg)
        if not player:
            messagebox.showerror("Transcript cleanup", "ffplay not found.", parent=window)
            return
        try:
            preview_at(player, media_var.get(), state["cuts"][selection[0]]["start"] + 0.05)
        except OSError as exc:
            messagebox.showerror("Transcript cleanup", str(exc), parent=window)

    row = ttk.Frame(body)
    row.pack(fill="x", pady=6)
    analyze_button = ttk.Button(row, text="Analyze cleanup", command=analyze)
    analyze_button.pack(side="left")
    render_button = ttk.Button(row, text="Render cleaned copy", command=render)
    render_button.pack(side="left", padx=8)
    otio_button = ttk.Button(row, text="Export editable OTIO…", command=export_otio)
    otio_button.pack(side="left", padx=8)
    ttk.Button(row, text="Preview cut", command=preview).pack(side="left")
