"""Read-only media QC and transcript range search for the Workflow Hub.

All times are source-media times. Saving a report creates a new JSON file; it
does not alter source files or the currently open Kdenlive project.
"""
from __future__ import annotations

import json
import math
import re
import threading
from pathlib import Path
from queue import Empty, Queue

from ffmpeg_tools import (_check_source, find_ffmpeg, measure_loudness,
                          probe_media, sibling_ffprobe, unique_output)
from processes import run_external


_EVENT_NAMES = {
    "black": ("black_start", "black_end"),
    "freeze": ("freeze_start", "freeze_end"),
    "silence": ("silence_start", "silence_end"),
}
_SCAN_FILTERS = {
    "black": ("-vf", "blackdetect=d=0.25:pix_th=0.10", "-an"),
    "freeze": ("-vf", "freezedetect=n=-50dB:d=1.5", "-an"),
    "silence": ("-af", "silencedetect=noise=-50dB:d=0.5", "-vn"),
}


def parse_scan_events(text, kind, duration=None):
    """Pair FFmpeg start/end markers, including starts without an end marker."""
    if kind not in _EVENT_NAMES:
        raise ValueError(f"Unknown scan kind: {kind}")
    start_name, end_name = _EVENT_NAMES[kind]
    pattern = re.compile(rf"({start_name}|{end_name}):\s*(-?[\d.]+)")
    events, start = [], None
    for match in pattern.finditer(text or ""):
        try:
            value = float(match.group(2))
        except ValueError:
            continue
        if not math.isfinite(value) or value < 0:
            continue
        if match.group(1) == start_name:
            start = value
        elif start is not None:
            end = min(value, duration) if duration is not None else value
            if end > start:
                events.append({"kind": kind, "start": start, "end": end})
            start = None
    if start is not None and duration is not None and duration > start:
        events.append({"kind": kind, "start": start, "end": duration})
    return events


def _scan(ffmpeg, source, kind):
    flag, expression, disable = _SCAN_FILTERS[kind]
    result = run_external(
        [str(ffmpeg), "-hide_banner", "-nostdin", "-i", str(source),
         disable, flag, expression, "-f", "null", "-"],
        capture_output=True, text=True, errors="replace", timeout=3600)
    if result.returncode:
        raise RuntimeError(f"{kind} scan failed: {(result.stderr or '')[-1200:]}")
    return result.stderr or ""


def inspect_media(ffmpeg, source):
    """Probe one source and return metadata plus timecoded QC findings."""
    source = _check_source(source)
    info = probe_media(ffmpeg, source)
    if not (info["has_video"] or info["has_audio"]):
        raise ValueError("No audio or video stream found.")
    report = {"source": str(source), "duration": info["duration"],
              "has_video": info["has_video"], "has_audio": info["has_audio"],
              "streams": [], "events": [], "loudness": None}
    ffprobe = sibling_ffprobe(ffmpeg)
    if ffprobe:
        result = run_external(
            [str(ffprobe), "-v", "error", "-print_format", "json",
             "-show_streams", str(source)],
            capture_output=True, text=True, errors="replace", timeout=60)
        if result.returncode == 0:
            try:
                streams = json.loads(result.stdout or "{}").get("streams", [])
                report["streams"] = [
                    {key: stream.get(key) for key in
                     ("codec_type", "codec_name", "width", "height",
                      "avg_frame_rate", "sample_rate", "channels")}
                    for stream in streams]
            except (ValueError, TypeError):
                pass
    kinds = (["black", "freeze"] if info["has_video"] else [])
    if info["has_audio"]:
        kinds.append("silence")
    for kind in kinds:
        report["events"].extend(
            parse_scan_events(_scan(ffmpeg, source, kind), kind, info["duration"]))
    report["events"].sort(key=lambda event: (event["start"], event["kind"]))
    if info["has_audio"]:
        try:
            levels = measure_loudness(ffmpeg, source)
            report["loudness"] = {
                key: value if value is None or math.isfinite(value) else None
                for key, value in levels.items()}
        except ValueError:
            # Fully silent media has no useful integrated loudness value.
            pass
    return report


def review_ranges(report, srt_text=""):
    """Merge QC events and matching-source SRT segments for review."""
    from transcribe import parse_srt
    ranges = [
        {"start": event["start"], "end": event["end"],
         "kind": event["kind"], "text": event["kind"]}
        for event in report["events"]]
    for segment in parse_srt(srt_text) if srt_text else []:
        if segment["end"] > segment["start"]:
            ranges.append({"start": segment["start"], "end": segment["end"],
                           "kind": "transcript", "text": segment["text"]})
    return sorted(ranges, key=lambda row: (row["start"], row["kind"]))


def search_ranges(ranges, query):
    terms = query.casefold().split()
    return [row for row in ranges if all(
        term in (row["kind"] + " " + row["text"]).casefold() for term in terms)]


def save_report(report, srt_text=""):
    source = Path(report["source"])
    target = unique_output(source.with_name(source.stem + "_review.json"))
    payload = dict(report, ranges=review_ranges(report, srt_text))
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False,
                                 allow_nan=False) + "\n",
                      encoding="utf-8")
    return target


def show_media_review(parent, media=None, job_store=None):
    """Open the source-based QC and transcript search panel."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    ffmpeg = find_ffmpeg()
    window = tk.Toplevel(parent)
    window.title("Media review")
    window.geometry("860x560")
    body = ttk.Frame(window, padding=18)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Media QC and range search",
              style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text="Find black/frozen frames, silence and loudness; search an optional matching SRT. Times refer to the source file. Analysis never changes media.",
              wraplength=800).pack(anchor="w", pady=6)
    source_var = tk.StringVar(value=str(media) if media else "")
    srt_var = tk.StringVar()
    query_var = tk.StringVar()
    status_var = tk.StringVar(value="" if ffmpeg else "FFmpeg not found.")
    state = {"report": None, "srt": "", "ranges": [], "shown": [], "record_id": None}
    results = Queue()

    def path_row(label, variable, filetypes=None):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=15).pack(side="left")
        ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
        def choose():
            path = filedialog.askopenfilename(parent=window, filetypes=filetypes)
            if path:
                variable.set(path)
        ttk.Button(row, text="Choose", command=choose).pack(side="left", padx=5)

    path_row("Source media", source_var)
    path_row("Matching SRT", srt_var, [("Subtitles", "*.srt")])
    row = ttk.Frame(body)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="Search ranges", width=15).pack(side="left")
    ttk.Entry(row, textvariable=query_var).pack(side="left", fill="x", expand=True)
    listing = tk.Listbox(body, height=13)
    listing.pack(fill="both", expand=True, pady=5)
    ttk.Label(body, textvariable=status_var, wraplength=800).pack(anchor="w", pady=4)

    def refresh(*_):
        state["shown"] = search_ranges(state["ranges"], query_var.get())
        listing.delete(0, "end")
        for item in state["shown"]:
            listing.insert("end", f"{item['start']:8.2f}-{item['end']:8.2f}  "
                           f"{item['kind']:11s} {item['text'][:75]}")
    query_var.trace_add("write", refresh)

    def poll():
        try:
            kind, value = results.get_nowait()
        except Empty:
            if window.winfo_exists():
                window.after(100, poll)
            return
        analyze_button.configure(state="normal")
        if kind == "error":
            status_var.set(str(value))
        else:
            report, srt_text, record_id = value
            state.update(report=report, srt=srt_text, record_id=record_id,
                         ranges=review_ranges(report, srt_text))
            refresh()
            level = report["loudness"]
            loudness = (f"; {level['integrated_lufs']:.1f} LUFS"
                        if level and level.get("integrated_lufs") is not None else "")
            status_var.set(f"{len(report['events'])} QC finding(s), "
                           f"{len(state['ranges'])} review range(s){loudness}.")

    def analyze():
        if not ffmpeg:
            messagebox.showerror("Media review", "FFmpeg not found.", parent=window)
            return
        source, srt = source_var.get(), srt_var.get()
        if not Path(source).is_file() or (srt and not Path(srt).is_file()):
            messagebox.showerror("Media review", "Choose an existing source and SRT, if supplied.", parent=window)
            return
        analyze_button.configure(state="disabled")
        status_var.set("Analyzing source media…")
        def work():
            record_id = None
            if job_store is not None:
                record = job_store.create("media-review", Path(source).name, [],
                                          source=source)
                record_id = record["id"]
                job_store.begin(record_id)
                job_store.append_log(record_id, f"Analyzing {source}")
            try:
                report = inspect_media(ffmpeg, source)
                text = Path(srt).read_text(encoding="utf-8-sig", errors="replace") if srt else ""
                if record_id:
                    job_store.finish(record_id, "succeeded")
                    job_store.append_log(record_id, f"{len(report['events'])} QC finding(s)")
                results.put(("done", (report, text, record_id)))
            except Exception as exc:
                if record_id:
                    job_store.finish(record_id, "failed", error=exc)
                results.put(("error", exc))
        threading.Thread(target=work, daemon=True).start()
        window.after(100, poll)

    def preview():
        selection = listing.curselection()
        if not selection or state["report"] is None:
            return
        from transcribe import find_ffplay, preview_at
        player = find_ffplay(ffmpeg)
        if not player:
            messagebox.showerror("Media review", "ffplay not found.", parent=window)
            return
        try:
            preview_at(player, state["report"]["source"],
                       state["shown"][selection[0]]["start"])
        except OSError as exc:
            messagebox.showerror("Media review", str(exc), parent=window)

    def export():
        if state["report"] is None:
            return
        try:
            target = save_report(state["report"], state["srt"])
            if job_store is not None and state.get("record_id"):
                job_store.update(state["record_id"], output=str(target))
            status_var.set(f"Saved {target.name} beside the source.")
        except OSError as exc:
            messagebox.showerror("Media review", str(exc), parent=window)

    row = ttk.Frame(body)
    row.pack(fill="x", pady=6)
    analyze_button = ttk.Button(row, text="Analyze", command=analyze)
    analyze_button.pack(side="left")
    ttk.Button(row, text="Preview selected", command=preview).pack(side="left", padx=8)
    ttk.Button(row, text="Save JSON report", command=export).pack(side="left")
