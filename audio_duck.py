"""Render a music stem ducked by an aligned dialogue stem with FFmpeg."""
from __future__ import annotations

import math
import threading
from pathlib import Path
from queue import Empty, Queue

from ffmpeg_tools import (_check_source, _run, find_ffmpeg, probe_media,
                          unique_output)


def duck_output_path(music):
    music = Path(music)
    return unique_output(music.with_name(music.stem + "_ducked.wav"))


def build_duck_args(ffmpeg, music, dialogue, output, duration,
                    threshold_db=-30.0, ratio=8.0, attack_ms=25.0,
                    release_ms=400.0):
    """Build a bounded sidechaincompress render; the music is input zero."""
    numbers = (duration, threshold_db, ratio, attack_ms, release_ms)
    if not all(math.isfinite(value) for value in numbers):
        raise ValueError("Ducking controls must be finite numbers.")
    if not (duration > 0 and -60 <= threshold_db <= -6 and
            1 <= ratio <= 20 and 0.01 <= attack_ms <= 2000 and
            0.01 <= release_ms <= 9000):
        raise ValueError("Ducking controls are outside supported limits.")
    threshold = 10 ** (threshold_db / 20)
    graph = (
        "[0:a]aresample=48000,asetpts=PTS-STARTPTS[music];"
        "[1:a]aresample=48000,asetpts=PTS-STARTPTS,apad[voice];"
        f"[music][voice]sidechaincompress=threshold={threshold:.8f}:"
        f"ratio={ratio:g}:attack={attack_ms:g}:release={release_ms:g}"
        "[ducked]"
    )
    return [str(ffmpeg), "-hide_banner", "-nostdin", "-n",
            "-i", str(music), "-i", str(dialogue),
            "-filter_complex", graph, "-map", "[ducked]",
            "-t", f"{duration:.6f}", "-c:a", "pcm_s16le", str(output)]


def render_ducked(ffmpeg, music, dialogue, output=None, **controls):
    """Return a new ducked music WAV; source stems are never modified."""
    music, dialogue = _check_source(music), _check_source(dialogue)
    if music == dialogue:
        raise ValueError("Choose different music and dialogue files.")
    music_info = probe_media(ffmpeg, music)
    voice_info = probe_media(ffmpeg, dialogue)
    if not music_info["has_audio"] or not voice_info["has_audio"]:
        raise ValueError("Both inputs need an audio stream.")
    if not music_info["duration"]:
        raise ValueError("Could not determine music duration.")
    output = Path(output).expanduser().resolve() if output else duck_output_path(music)
    if output.suffix.lower() != ".wav" or output in (music, dialogue):
        raise ValueError("Output must be a new WAV file, separate from both inputs.")
    if output.exists():
        raise ValueError("Output already exists; choose a new filename.")
    args = build_duck_args(ffmpeg, music, dialogue, output,
                           float(music_info["duration"]), **controls)
    result = _run(args)
    if result.returncode or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg ducking failed: {(result.stderr or '')[-1500:]}")
    return output


def show_audio_duck(parent, media=None, job_store=None):
    """Open the Kremiere music-ducking panel for two aligned source stems."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    ffmpeg = find_ffmpeg()
    window = tk.Toplevel(parent)
    window.title("Dialogue ducking")
    window.geometry("760x390")
    body = ttk.Frame(window, padding=18)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Duck music against dialogue",
              style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text="Choose music and dialogue files aligned from the same start time. The result is a new music-only WAV to import into Kdenlive; dialogue is not mixed into it.",
              wraplength=700).pack(anchor="w", pady=6)
    music_var = tk.StringVar(value=str(media) if media else "")
    voice_var = tk.StringVar()
    threshold_var = tk.StringVar(value="-30")
    ratio_var = tk.StringVar(value="8")
    attack_var = tk.StringVar(value="25")
    release_var = tk.StringVar(value="400")
    status_var = tk.StringVar(value="" if ffmpeg else "FFmpeg not found.")
    results = Queue()
    state = {"output": None, "record_id": None}

    def path_row(label, variable):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, width=17).pack(side="left")
        ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
        def choose():
            path = filedialog.askopenfilename(parent=window)
            if path:
                variable.set(path)
        ttk.Button(row, text="Choose", command=choose).pack(side="left", padx=5)

    path_row("Music stem", music_var)
    path_row("Dialogue stem", voice_var)
    for label, variable, hint in (
            ("Threshold (dBFS)", threshold_var, "-60 to -6"),
            ("Reduction ratio", ratio_var, "1 to 20"),
            ("Attack (ms)", attack_var, "0.01 to 2000"),
            ("Release (ms)", release_var, "0.01 to 9000")):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text=label, width=17).pack(side="left")
        ttk.Entry(row, textvariable=variable, width=12).pack(side="left")
        ttk.Label(row, text=hint).pack(side="left", padx=8)
    ttk.Label(body, textvariable=status_var, wraplength=700).pack(anchor="w", pady=8)

    def poll():
        try:
            kind, value = results.get_nowait()
        except Empty:
            if window.winfo_exists():
                window.after(100, poll)
            return
        render_button.configure(state="normal")
        if kind == "error":
            status_var.set(str(value))
        else:
            state["output"] = value
            status_var.set(f"Saved {value.name}. Import it as the music stem in Kdenlive.")

    def render():
        if not ffmpeg:
            messagebox.showerror("Dialogue ducking", "FFmpeg not found.", parent=window)
            return
        music, voice = music_var.get(), voice_var.get()
        if not Path(music).is_file() or not Path(voice).is_file():
            messagebox.showerror("Dialogue ducking", "Choose existing music and dialogue files.", parent=window)
            return
        try:
            controls = {"threshold_db": float(threshold_var.get()),
                        "ratio": float(ratio_var.get()),
                        "attack_ms": float(attack_var.get()),
                        "release_ms": float(release_var.get())}
        except ValueError:
            messagebox.showerror("Dialogue ducking", "Enter numeric controls.", parent=window)
            return
        render_button.configure(state="disabled")
        status_var.set("Rendering ducked music…")
        def work():
            record_id = None
            if job_store is not None:
                record = job_store.create("dialogue-duck", Path(music).name, [],
                                          source=music)
                record_id = record["id"]
                job_store.begin(record_id)
                job_store.append_log(record_id, f"Ducking {music} against {voice} controls={controls}")
            try:
                output = render_ducked(ffmpeg, music, voice, **controls)
                if record_id:
                    job_store.finish(record_id, "succeeded", output=str(output))
                results.put(("done", output))
            except Exception as exc:
                if record_id:
                    job_store.finish(record_id, "failed", error=exc)
                results.put(("error", exc))
        threading.Thread(target=work, daemon=True).start()
        window.after(100, poll)

    def preview():
        if not state["output"]:
            return
        from transcribe import find_ffplay, preview_at
        player = find_ffplay(ffmpeg)
        if not player:
            messagebox.showerror("Dialogue ducking", "ffplay not found.", parent=window)
            return
        try:
            preview_at(player, state["output"], 0)
        except OSError as exc:
            messagebox.showerror("Dialogue ducking", str(exc), parent=window)

    row = ttk.Frame(body)
    row.pack(fill="x", pady=5)
    render_button = ttk.Button(row, text="Render new music WAV", command=render)
    render_button.pack(side="left")
    ttk.Button(row, text="Preview result", command=preview).pack(side="left", padx=8)
