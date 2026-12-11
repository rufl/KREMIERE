"""B-roll / cutaway suggestions from scene cuts + transcript keywords.

Combines ffmpeg scene detection with an SRT (e.g. exported by the transcribe
panel): transcript segments containing a user keyword, and windows starting
at scene cuts, are listed as suggestions. Preview plays the range with
ffplay; Render extracts it to a new file. Nothing is placed into a project
automatically — suggestions are a review list.
"""
from __future__ import annotations

from pathlib import Path


def suggest_broll(segments, cuts, keywords, scene_window=8.0):
    """Return [{start, end, reason, text}] sorted by start.

    Keyword hits win over overlapping scene-cut windows (within 1 s).
    """
    words = [k.strip().lower() for k in (keywords or []) if k and k.strip()]
    suggestions = []
    for segment in segments or []:
        text = str(segment.get("text") or "")
        lowered = text.lower()
        for word in words:
            if word in lowered:
                suggestions.append({"start": float(segment["start"]),
                                    "end": float(segment["end"]),
                                    "reason": f"keyword: {word}", "text": text.strip()})
                break
    scene = []
    ordered = sorted(float(c) for c in (cuts or []))
    for index, cut in enumerate(ordered):
        end = ordered[index + 1] if index + 1 < len(ordered) else cut + scene_window
        scene.append({"start": cut, "end": min(end, cut + scene_window),
                      "reason": "scene cut", "text": ""})
    for item in scene:
        if any(abs(item["start"] - s["start"]) <= 1.0 for s in suggestions):
            continue
        suggestions.append(item)
    suggestions.sort(key=lambda s: (s["start"], s["reason"]))
    return suggestions


def show_broll(parent, ffmpeg=None, media=None):
    import threading
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from ffmpeg_tools import detect_scene_cuts, find_ffmpeg

    ffmpeg = ffmpeg or find_ffmpeg()
    window = tk.Toplevel(parent)
    window.title("B-roll suggestions")
    window.geometry("820x500")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="B-roll suggestions", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Matches SRT transcript segments against your keywords and adds windows at "
                            "scene cuts. Review the list, preview a range, or render it — nothing is "
                            "inserted into a project automatically."),
              wraplength=740).pack(anchor="w", pady=8)

    video_var = tk.StringVar(value=str(media) if media else "")
    srt_var = tk.StringVar()
    keywords_var = tk.StringVar()

    def row_for(label, var, command, text="Choose"):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, width=16).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text=text, command=command).pack(side="left", padx=6)
        return row

    def choose_video():
        value = filedialog.askopenfilename(parent=window)
        if value:
            video_var.set(value)

    def choose_srt():
        value = filedialog.askopenfilename(parent=window, filetypes=[("Subtitles", "*.srt")])
        if value:
            srt_var.set(value)

    row_for("Video file", video_var, choose_video)
    row_for("Transcript (.srt)", srt_var, choose_srt)
    row = ttk.Frame(body)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="Keywords", width=16).pack(side="left")
    ttk.Entry(row, textvariable=keywords_var).pack(side="left", fill="x", expand=True)
    ttk.Label(body, text="Comma-separated; empty = scene cuts only. Review-matched segments are suggested, not auto-placed.",
              wraplength=740).pack(anchor="w")
    status_var = tk.StringVar(value="" if ffmpeg else "FFmpeg not found (needed for scene cuts).")
    ttk.Label(body, textvariable=status_var, wraplength=740).pack(anchor="w", pady=6)
    listing = tk.Listbox(body, height=10)
    listing.pack(fill="both", expand=True)
    state = {"suggestions": []}

    def selected_range():
        selected = listing.curselection()
        if not selected or not state["suggestions"]:
            return None
        return state["suggestions"][selected[0]]

    def do_analyze():
        video = video_var.get()
        if not ffmpeg or not video:
            messagebox.showerror("B-roll suggestions", "Choose a video file; FFmpeg must be found.", parent=window)
            return
        status_var.set("Detecting scenes…")

        def work():
            try:
                from transcribe import parse_srt
                cuts = detect_scene_cuts(ffmpeg, video)
                segments = parse_srt(Path(srt_var.get()).read_text(encoding="utf-8", errors="replace")) if srt_var.get() else []
                keywords = [k for k in keywords_var.get().split(",")]
                suggestions = suggest_broll(segments, cuts, keywords)

                def done():
                    state["suggestions"] = suggestions
                    listing.delete(0, "end")
                    for s in suggestions:
                        listing.insert("end", f"{s['start']:7.2f}-{s['end']:7.2f}  {s['reason']:16s} {s['text'][:60]}")
                    status_var.set(f"{len(suggestions)} suggestion(s).")

                window.after(0, done)
            except Exception as exc:  # noqa: BLE001 - shown to user
                window.after(0, lambda exc=exc: status_var.set(str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def do_preview():
        item = selected_range()
        video = video_var.get()
        if item is None or not video:
            return
        from transcribe import find_ffplay, preview_at
        ffplay = find_ffplay(ffmpeg)
        if not ffplay:
            messagebox.showerror("B-roll suggestions", "ffplay not found beside ffmpeg.", parent=window)
            return
        try:
            preview_at(ffplay, video, item["start"])
        except OSError as exc:
            messagebox.showerror("B-roll suggestions", str(exc), parent=window)

    def do_render():
        item = selected_range()
        video = video_var.get()
        if item is None or not video:
            return
        status_var.set("Rendering range…")

        def work():
            try:
                from transcribe import render_range
                output = render_range(ffmpeg, video, item["start"], item["end"])
                window.after(0, lambda: status_var.set(f"Rendered {output.name}"))
            except Exception as exc:  # noqa: BLE001 - shown to user
                window.after(0, lambda exc=exc: status_var.set(str(exc)))

        threading.Thread(target=work, daemon=True).start()

    row = ttk.Frame(body)
    row.pack(fill="x", pady=8)
    ttk.Button(row, text="Analyze", command=do_analyze).pack(side="left")
    ttk.Button(row, text="Preview range", command=do_preview).pack(side="left", padx=8)
    ttk.Button(row, text="Render range", command=do_render).pack(side="left")
