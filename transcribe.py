"""Whisper.cpp transcription panel: captions, clickable transcript, ranges.

This is a small CLI handoff, not a bundled speech model: it drives a
user-installed ``whisper.cpp`` binary (``whisper-cli``) with a user-chosen
model file, plus the ffmpeg Kdenlive already ships. Dropping a binary and a
.ggml model on disk is all the setup there is.

Native alternative: Kdenlive's own Speech Editor (Captions and Graphics
workspace) already wraps Whisper/Vosk for source-transcript assembly. This
panel adds what that does not expose: standalone SRT/VTT-style caption files
from any media file, a clickable transcript listing, rendered range clips,
and transcript markers written into a copy of the project.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path


def find_whisper_cli(configured=None):
    """Locate whisper-cli: explicit path first, then PATH."""
    candidates = []
    if configured:
        candidates.append(Path(configured).expanduser())
    for name in ("whisper-cli", "whisper"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def find_ffplay(ffmpeg):
    if ffmpeg:
        sibling = Path(ffmpeg).with_name(
            "ffplay.exe" if Path(ffmpeg).suffix.lower() == ".exe" else "ffplay")
        if sibling.is_file():
            return sibling
    found = shutil.which("ffplay")
    return Path(found) if found else None


def extract_audio_16k(ffmpeg, source, wav_path):
    from ffmpeg_tools import _run
    result = _run([str(ffmpeg), "-y", "-v", "error", "-i", str(source),
                   "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
                   str(wav_path)])
    if result.returncode != 0 or not Path(wav_path).is_file():
        raise RuntimeError(f"ffmpeg audio extraction failed:\n{(result.stderr or '')[-2000:]}")
    return Path(wav_path)


def _seconds_from_ms_or_s(value, is_ms):
    number = float(value)
    return number / 1000.0 if is_ms else number


def _segment_times(item):
    offsets = item.get("offsets") or {}
    if "from" in offsets or "to" in offsets:
        start = _seconds_from_ms_or_s(offsets.get("from", 0), True)
        end = _seconds_from_ms_or_s(offsets.get("to", 0), True)
    else:
        start = _seconds_from_ms_or_s(item.get("start", 0), False)
        end = _seconds_from_ms_or_s(item.get("end", 0), False)
    return start, end


def _word_times(item):
    offsets = item.get("offsets") or {}
    if "from" in offsets or "to" in offsets:
        start = _seconds_from_ms_or_s(offsets.get("from", 0), True)
        end = _seconds_from_ms_or_s(offsets.get("to", 0), True)
    else:
        start = float(item.get("start", 0))
        end = float(item.get("end", 0))
        # Some builds emit millisecond integers under start/end.
        if start > 100000 or end > 100000:
            start, end = start / 1000.0, end / 1000.0
    return start, end


def parse_whisper_json(data):
    """Parse whisper.cpp JSON into [{start, end, text, words:[...]}]."""
    segments = []
    for item in (data or {}).get("transcription", []):
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        start, end = _segment_times(item)
        words = []
        for raw in item.get("words") or []:
            word = str(raw.get("word") or raw.get("text") or "").strip()
            if not word:
                continue
            w_start, w_end = _word_times(raw)
            words.append({"start": w_start, "end": w_end, "word": word})
        segments.append({"start": start, "end": end, "text": text, "words": words})
    return segments


_SRT_TS = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d+):(\d{2}):(\d{2})[,.](\d{3})")


def _srt_seconds(hours, minutes, seconds, ms):
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(ms) / 1000.0


def parse_srt(text):
    """Parse SRT text into segments without word timings."""
    segments = []
    for block in re.split(r"\n\s*\n", text or ""):
        match = _SRT_TS.search(block)
        if not match:
            continue
        lines = [line for line in block.splitlines() if line.strip()
                 and not line.strip().isdigit() and "-->" not in line]
        caption = " ".join(line.strip() for line in lines).strip()
        if not caption:
            continue
        groups = match.groups()
        segments.append({
            "start": _srt_seconds(*groups[:4]),
            "end": _srt_seconds(*groups[4:]),
            "text": caption,
            "words": [],
        })
    return segments


def segments_to_srt(segments):
    from ffmpeg_tools import srt_timestamp
    lines = []
    for index, segment in enumerate(segments, 1):
        lines.append(str(index))
        lines.append(f"{srt_timestamp(segment['start'])} --> {srt_timestamp(segment['end'])}")
        lines.append(segment["text"])
        lines.append("")
    return "\n".join(lines)


def run_transcription(ffmpeg, whisper_exe, model, source, language="auto"):
    """Transcribe media with whisper.cpp. Returns (segments, srt_text)."""
    from ffmpeg_tools import _check_source, _run
    source = _check_source(source)
    model = Path(model).expanduser().resolve() if model else None
    if not model or not model.is_file():
        raise ValueError("Choose a whisper.cpp model file (.bin, e.g. ggml-base.bin).")
    whisper_exe = Path(whisper_exe).expanduser().resolve() if whisper_exe else find_whisper_cli()
    if not whisper_exe or not Path(whisper_exe).is_file():
        raise ValueError("whisper-cli not found. Install whisper.cpp and put whisper-cli on PATH, "
                         "or choose the executable in this panel.")
    with tempfile.TemporaryDirectory(prefix="kremiere-whisper-") as folder:
        folder = Path(folder)
        wav = extract_audio_16k(ffmpeg, source, folder / "audio.wav")
        base = folder / "transcript"
        args = [str(whisper_exe), "-m", str(model), "-f", str(wav),
                "-osrt", "-ojf", "-of", str(base), "-np"]
        if language and language.lower() != "auto":
            args += ["-l", language]
        result = _run(args, timeout=7200)
        if result.returncode != 0:
            raise RuntimeError(f"whisper-cli failed:\n{(result.stderr or result.stdout or '')[-2000:]}")
        json_path = base.with_suffix(".json")
        srt_path = base.with_suffix(".srt")
        segments = []
        if json_path.is_file():
            segments = parse_whisper_json(json.loads(json_path.read_text(encoding="utf-8", errors="replace")))
        if not segments and srt_path.is_file():
            segments = parse_srt(srt_path.read_text(encoding="utf-8", errors="replace"))
        if not segments:
            raise RuntimeError("whisper-cli produced no transcript (no speech found, or enable full JSON output).")
        return segments, segments_to_srt(segments)


def range_output_path(source, has_video):
    from ffmpeg_tools import unique_output
    suffix = ".mkv" if has_video else ".wav"
    return unique_output(Path(source).with_name(Path(source).stem + "_range" + suffix))


def render_range(ffmpeg, source, start, end, output=None):
    """Render one transcript range to a new media file beside the source."""
    from ffmpeg_tools import _check_source, _run, _video_encoder, probe_media
    source = _check_source(source)
    start = max(0.0, float(start))
    end = float(end)
    if end <= start:
        raise ValueError("Range end must be after its start.")
    info = probe_media(ffmpeg, source)
    if output is None:
        output = range_output_path(source, info["has_video"])
    else:
        output = Path(output).expanduser().resolve()
        if output == source:
            raise ValueError("Refusing to overwrite the source media.")
    args = [str(ffmpeg), "-y", "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
            "-i", str(source)]
    if info["has_video"]:
        args += ["-c:v", _video_encoder(ffmpeg), "-preset", "veryfast", "-crf", "18",
                 "-pix_fmt", "yuv420p"]
    if info["has_audio"]:
        args += ["-c:a", "pcm_s16le" if Path(output).suffix.lower() == ".wav" else "aac",
                 "-b:a", "192k"] if info["has_video"] else ["-c:a", "pcm_s16le"]
    args.append(str(output))
    result = _run(args)
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"ffmpeg range render failed:\n{(result.stderr or '')[-2000:]}")
    return output


def preview_at(ffplay, source, seconds):
    """Play media from a timestamp in the small ffplay window."""
    from processes import spawn_external
    spawn_external([str(ffplay), "-ss", f"{max(0.0, float(seconds)):.3f}",
                    "-i", str(source)], close_fds=True)


def _fmt_time(seconds):
    seconds = max(0.0, float(seconds))
    minutes = int(seconds // 60)
    return f"{minutes:d}:{seconds - minutes * 60:05.2f}"


def show_transcript(parent, media, ffmpeg=None, whisper_exe=None, model=None, job_store=None):
    import threading
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from ffmpeg_tools import find_ffmpeg, unique_output
    from job_manager import manual_job

    ffmpeg = ffmpeg or find_ffmpeg()
    whisper_exe = whisper_exe or find_whisper_cli()
    ffplay = find_ffplay(ffmpeg)
    window = tk.Toplevel(parent)
    window.title("Transcribe / captions (whisper.cpp)")
    window.geometry("800x560")
    body = ttk.Frame(window, padding=16)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Transcript panel", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Uses your own whisper.cpp binary + model (nothing is downloaded or bundled). "
                            "Kdenlive's Speech Editor does source-transcript assembly natively; this panel "
                            "adds caption files, clickable preview, range renders and project markers."),
              wraplength=760).pack(anchor="w", pady=6)
    vars_ = {
        "source": tk.StringVar(value=str(Path(media).resolve()) if media else ""),
        "model": tk.StringVar(value=str(model) if model else ""),
        "whisper": tk.StringVar(value=str(whisper_exe) if whisper_exe else ""),
        "lang": tk.StringVar(value="auto"),
    }

    def add_row(key, label, chooser=None, width=16):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=width).pack(side="left")
        ttk.Entry(row, textvariable=vars_[key]).pack(side="left", fill="x", expand=True)
        if chooser:
            ttk.Button(row, text="Choose", command=chooser).pack(side="left", padx=6)
        return row

    def pick(key, filetypes):
        def chooser():
            value = filedialog.askopenfilename(parent=window, filetypes=filetypes)
            if value:
                vars_[key].set(value)
        return chooser

    add_row("source", "Media file", pick("source", [("Media", "*.*")]))
    add_row("model", "Whisper model", pick("model", [("Whisper model", "*.bin")]))
    add_row("whisper", "whisper-cli", pick("whisper", [("Executable", "*.exe")]))
    row = ttk.Frame(body)
    row.pack(fill="x", pady=3)
    ttk.Label(row, text="Language", width=16).pack(side="left")
    ttk.Entry(row, textvariable=vars_["lang"], width=10).pack(side="left")
    ttk.Label(row, text="(auto, or en/de/…)").pack(side="left", padx=6)
    status_var = tk.StringVar(value=(
        "" if ffmpeg else "FFmpeg not found (see Media tools). "
        + ("" if whisper_exe else "whisper-cli not on PATH — choose it above.")))
    ttk.Label(body, textvariable=status_var, wraplength=760).pack(anchor="w", pady=6)
    seg_list = tk.Listbox(body, height=11, exportselection=False)
    seg_list.pack(fill="both", expand=True)
    word_list = tk.Listbox(body, height=4, exportselection=False)
    word_list.pack(fill="both", expand=False, pady=(4, 0))
    state = {"segments": [], "srt": "", "word_range": None}
    buttons = []

    def selected_segment():
        selection = seg_list.curselection()
        if not selection or not state["segments"]:
            return None
        return state["segments"][selection[0]]

    def do_preview(seconds):
        if not ffplay:
            status_var.set("ffplay not found next to ffmpeg; preview unavailable.")
            return
        try:
            preview_at(ffplay, vars_["source"].get(), seconds)
        except (OSError, ValueError) as exc:
            status_var.set(str(exc))

    def on_segment_click(_event=None):
        segment = selected_segment()
        word_list.delete(0, "end")
        state["word_range"] = None
        if segment:
            for word in segment["words"]:
                word_list.insert("end", f"{_fmt_time(word['start'])}  {word['word']}")
            do_preview(segment["start"])

    def on_word_click(_event=None):
        segment = selected_segment()
        selection = word_list.curselection()
        if segment and selection and segment["words"]:
            word = segment["words"][selection[0]]
            state["word_range"] = (word["start"], word["end"])
            do_preview(word["start"])

    seg_list.bind("<<ListboxSelect>>", on_segment_click)
    word_list.bind("<<ListboxSelect>>", on_word_click)

    def run_in_thread(job, done, kind="transcribe", label="Transcription", source=None):
        for button in buttons:
            button.configure(state="disabled")
        status_var.set("Working…")

        def work():
            try:
                text, _record_id = manual_job(job_store, kind, label,
                                              source or vars_["source"].get(), job)
                window.after(0, lambda: (done(text), [b.configure(state="normal") for b in buttons]))
            except Exception as exc:
                window.after(0, lambda exc=exc: (status_var.set(str(exc)),
                                                  [b.configure(state="normal") for b in buttons]))
        threading.Thread(target=work, daemon=True).start()

    def do_transcribe():
        if not ffmpeg:
            messagebox.showerror("Transcribe", "FFmpeg not found (see Media tools).", parent=window)
            return
        source = vars_["source"].get()

        def job(record_id=None):
            segments, srt = run_transcription(ffmpeg, vars_["whisper"].get() or None,
                                              vars_["model"].get(), source,
                                              vars_["lang"].get().strip() or "auto")
            if record_id:
                job_store.append_log(record_id, f"{len(segments)} segment(s)")
            return segments, srt

        def done(result):
            segments, srt = result
            state["segments"] = segments
            state["srt"] = srt
            seg_list.delete(0, "end")
            word_list.delete(0, "end")
            for segment in segments:
                seg_list.insert("end", f"{_fmt_time(segment['start'])}–{_fmt_time(segment['end'])}  {segment['text']}")
            status_var.set(f"{len(segments)} segments. Double-click a line (or click) to preview; "
                             "words appear when the whisper build emits word timings.")
        run_in_thread(job, done, label=f"Transcribe {Path(source).name}", source=source)

    def do_export_srt():
        if not state["segments"]:
            messagebox.showerror("Transcribe", "Transcribe first.", parent=window)
            return
        source = Path(vars_["source"].get())
        output = unique_output(source.with_name(source.stem + "_captions.srt"))
        output.write_text(state["srt"], encoding="utf-8")
        status_var.set(f"Saved {output.name}. Import it as a subtitle clip/track in Kdenlive.")

    def do_render():
        segment = selected_segment()
        if not segment:
            messagebox.showerror("Transcribe", "Select a transcript segment first.", parent=window)
            return
        start, end = state["word_range"] or (segment["start"], segment["end"])
        source = vars_["source"].get()

        def job(record_id=None):
            output = render_range(ffmpeg, source, start, end)
            if record_id:
                job_store.append_log(record_id, str(output))
            return f"Rendered {_fmt_time(start)}–{_fmt_time(end)} → {output.name}. Import it into Kdenlive."
        run_in_thread(job, status_var.set, kind="range-render",
                      label=f"Range {_fmt_time(start)}-{_fmt_time(end)}", source=source)

    def do_markers():
        if not state["segments"]:
            messagebox.showerror("Transcribe", "Transcribe first.", parent=window)
            return
        project = filedialog.askopenfilename(parent=window, filetypes=[("Kdenlive project", "*.kdenlive")])
        if not project:
            return
        source = vars_["source"].get()

        def job(record_id=None):
            from project_markers import add_clip_markers
            points = [(s["start"], s["text"][:80]) for s in state["segments"]]
            output = add_clip_markers(project, source, points, marker_type=3)
            if record_id:
                job_store.append_log(record_id, str(output))
            return f"Project copy with {len(points)} clip markers: {output.name}."
        run_in_thread(job, status_var.set, kind="project-markers",
                      label="Markers into project copy", source=source)

    for label, command in [("Transcribe", do_transcribe),
                           ("Export SRT captions", do_export_srt),
                           ("Render selected range", do_render),
                           ("Add markers to project copy…", do_markers)]:
        button = ttk.Button(body, text=label, command=command)
        button.pack(anchor="w", pady=2)
        buttons.append(button)
