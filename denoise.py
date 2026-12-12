"""RNNoise speech denoise via FFmpeg's arnndn filter (user-supplied model).

Renders a new ``<stem>_denoised.wav`` plus a ``<stem>_denoise.json`` report
beside the source; the source and the Kdenlive timeline are never modified.
The FFmpeg build must include librnnoise (the ``arnndn`` filter) and the
user picks a ``.rnnn`` model file — neither is bundled or downloaded here.
"""
from __future__ import annotations

import json
import math
import threading
from pathlib import Path
from queue import Empty, Queue

from ffmpeg_tools import _check_source, _duration, _run, probe_media, unique_output


def has_arnndn(ffmpeg):
    """True when this FFmpeg build exposes the arnndn filter."""
    try:
        result = _run([str(ffmpeg), "-hide_banner", "-filters"])
    except OSError:
        return False
    if result.returncode != 0:
        return False
    return any("arnndn" in line.split() for line in (result.stdout or "").splitlines())


def _model_option(model):
    escaped = (str(model).replace("\\", "/")
               .replace("'", "\\'").replace(":", "\\:"))
    return f"arnndn=model='{escaped}'"


def build_denoise_args(ffmpeg, source, model, output, mix=1.0):
    """FFmpeg args for one arnndn render (audio WAV out)."""
    filter_text = _model_option(model)
    if mix != 1.0:
        filter_text += f":mix={mix}"
    return [str(ffmpeg), "-y", "-hide_banner", "-i", str(source),
            "-af", filter_text, "-vn", "-c:a", "pcm_s16le", str(output)]


def render_denoised(ffmpeg, source, model, mix=1.0):
    """Denoise ``source`` with RNNoise ``model``; return (output, report)."""
    if not math.isfinite(mix) or not -1.0 <= mix <= 1.0:
        raise ValueError("Mix must be a number between -1 and 1.")
    source = _check_source(source)
    model = Path(model) if model else None
    if model is None or not model.is_file():
        raise ValueError("Choose an RNNoise model file (.rnnn); none is bundled.")
    info = probe_media(ffmpeg, source)
    if not info["has_audio"]:
        raise ValueError("The source has no audio stream to denoise.")
    if not has_arnndn(ffmpeg):
        raise RuntimeError("This FFmpeg build lacks the arnndn filter "
                           "(needs librnnoise); try another FFmpeg build.")
    duration = _duration(ffmpeg, source, info)
    output = unique_output(source.with_name(source.stem + "_denoised.wav"))
    result = _run(build_denoise_args(ffmpeg, source, model, output, mix))
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(
            f"FFmpeg RNNoise denoise failed: {(result.stderr or '')[-1500:]}")
    report = {"source": str(source), "model": str(model), "mix": mix,
              "duration": duration, "output": str(output)}
    report_path = unique_output(source.with_name(source.stem + "_denoise.json"))
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    return output, report


def show_denoise(parent, media=None, job_store=None):
    """Open the RNNoise denoise panel for one media file."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from ffmpeg_tools import find_ffmpeg
    from job_manager import manual_job
    ffmpeg = find_ffmpeg()
    window = tk.Toplevel(parent)
    window.title("RNNoise denoise")
    window.geometry("760x430")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="RNNoise denoise", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Denoise speech with FFmpeg's arnndn filter using your own "
                          ".rnnn model file (not bundled). The FFmpeg build must include "
                          "librnnoise. Renders a new WAV beside the source; import it "
                          "explicitly."),
             wraplength=700).pack(anchor="w", pady=8)
    media_var = tk.StringVar(value=str(Path(media).resolve()) if media else "")
    model_var = tk.StringVar(value="")
    mix_var = tk.StringVar(value="1.0")
    status_var = tk.StringVar(value="Choose media, a .rnnn model, then render.")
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

    def choose_model():
        value = filedialog.askopenfilename(parent=window,
                                           filetypes=[("RNNoise model", "*.rnnn")])
        if value:
            model_var.set(value)

    row_for(media_var, "Media file", choose_media)
    row_for(model_var, "Model (.rnnn)", choose_model)
    row_for(mix_var, "Mix (-1..1)")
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
            output = value
            status_var.set(f"Saved {output.name} plus its denoise report. "
                           "Import it into Kdenlive explicitly.")

    def render():
        if not ffmpeg:
            messagebox.showerror("RNNoise denoise", "FFmpeg not found.", parent=window)
            return
        if not Path(media_var.get()).is_file():
            messagebox.showerror("RNNoise denoise", "Choose an existing media file.", parent=window)
            return
        try:
            mix = float(mix_var.get())
        except ValueError:
            messagebox.showerror("RNNoise denoise", "Enter a numeric mix value.", parent=window)
            return
        render_button.configure(state="disabled")
        status_var.set("Working…")
        window.after(100, poll)

        def work():
            def job(record_id):
                output, report = render_denoised(ffmpeg, media_var.get(),
                                                  model_var.get(), mix=mix)
                if record_id:
                    job_store.append_log(record_id, f"denoised -> {output}")
                return output
            try:
                result, _id = manual_job(job_store, "arnndn-denoise",
                                         Path(media_var.get()).name, media_var.get(), job)
                results.put(("done", result))
            except Exception as exc:
                results.put(("error", exc))

        threading.Thread(target=work, daemon=True).start()

    row = ttk.Frame(body)
    row.pack(fill="x", pady=6)
    render_button = ttk.Button(row, text="Render denoised WAV", command=render)
    render_button.pack(side="left")
