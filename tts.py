"""Piper text-to-speech panel: spoken WAV from a user-supplied voice.

Small CLI handoff, not a bundled TTS engine: it drives a user-installed
``piper`` binary with a user-chosen voice model (``.onnx`` plus its
``.onnx.json`` config, or an explicit config file). Nothing is downloaded
or redistributed; dropping a piper release and a voice model on disk is
all the setup there is - the same pattern as the whisper.cpp transcribe
panel. The rendered WAV is a new file; the Kdenlive project and timeline
are never modified, and the result is imported explicitly.
"""
from __future__ import annotations

import json
import math
import shutil
import threading
from pathlib import Path
from queue import Empty, Queue

from ffmpeg_tools import unique_output


def find_piper_cli(configured=None):
    """Locate piper: explicit path first, then PATH."""
    candidates = []
    if configured:
        candidates.append(Path(configured).expanduser())
    found = shutil.which("piper")
    if found:
        candidates.append(Path(found))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _validate_model(model):
    model = Path(model).expanduser().resolve() if model else None
    if not model or model.suffix.lower() != ".onnx" or not model.is_file():
        raise ValueError("Choose a Piper voice model file (.onnx, e.g. en_US-lessac-medium.onnx).")
    return model


def _validate_config(config):
    if not config:
        return None
    config = Path(config).expanduser().resolve()
    if config.suffix.lower() != ".json" or not config.is_file():
        raise ValueError("Choose the voice config file (.onnx.json), or leave it blank to auto-detect.")
    return config


def _validate_length_scale(value):
    try:
        scale = float(value)
    except (TypeError, ValueError):
        raise ValueError("Length scale must be a number (1.0 is the voice default).") from None
    if not math.isfinite(scale) or not 0.1 <= scale <= 10.0:
        raise ValueError("Length scale must be between 0.1 and 10.")
    return scale


def build_synth_args(piper, model, config, length_scale, output):
    """Piper argv: text arrives on stdin, WAV goes to ``--output_file``."""
    args = [str(piper), "--model", str(model), "--output_file", str(output),
            "--length_scale", f"{length_scale:g}"]
    if config:
        args += ["--config", str(config)]
    return args


def synthesize(piper_exe, model, text, output=None, config=None, length_scale=1.0):
    """Speak ``text`` with Piper; return (output_path, report).

    Writes a ``<stem>.json`` report beside the WAV. The voice model and
    config are user-supplied; piper itself stays an external binary.
    """
    from processes import run_external

    text = (text or "").strip()
    if not text:
        raise ValueError("Type or paste the text to speak first.")
    model = _validate_model(model)
    config = _validate_config(config)
    scale = _validate_length_scale(length_scale)
    piper = Path(piper_exe).expanduser().resolve() if piper_exe else find_piper_cli()
    if not piper or not piper.is_file():
        raise ValueError("piper not found. Install Piper TTS and put piper on PATH, "
                         "or choose the executable in this panel.")
    output = unique_output(Path(output).expanduser() if output
                           else Path.cwd() / "tts_output.wav")
    result = run_external(build_synth_args(piper, model, config, scale, output),
                          input=text + "\n", capture_output=True, text=True,
                          errors="replace", timeout=3600)
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(
            f"Piper failed:\n{(result.stderr or result.stdout or '')[-2000:]}")
    report = {"tool": "piper", "piper": str(piper), "model": str(model),
              "config": str(config) if config else None, "length_scale": scale,
              "chars": len(text), "output": str(output), "bytes": output.stat().st_size}
    report_path = unique_output(output.with_suffix(".json"))
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    return output, report


def show_tts(parent, job_store=None):
    """Open the Piper text-to-speech panel (user binary + voice model)."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from job_manager import manual_job

    piper_exe = find_piper_cli()
    window = tk.Toplevel(parent)
    window.title("Text to speech (Piper)")
    window.geometry("760x520")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Text to speech (Piper)", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Renders a spoken WAV from typed text using your own Piper "
                          "binary and voice model (nothing is downloaded or bundled; "
                          "the .onnx.json config beside the model is auto-detected). "
                          "Import the result into Kdenlive explicitly."),
              wraplength=700).pack(anchor="w", pady=8)

    def pick_row(label, var, types):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, width=16).pack(side="left")

        def choose():
            value = filedialog.askopenfilename(parent=window, filetypes=types)
            if value:
                var.set(value)

        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Choose", command=choose).pack(side="left", padx=6)
        return row

    piper_var = tk.StringVar(value=str(piper_exe) if piper_exe else "")
    model_var = tk.StringVar()
    config_var = tk.StringVar()
    scale_var = tk.StringVar(value="1.0")
    pick_row("Piper", piper_var, [("Executable", "*.exe")])
    pick_row("Voice model", model_var, [("Piper voice", "*.onnx")])
    pick_row("Config (optional)", config_var, [("Voice config", "*.json")])
    row = ttk.Frame(body)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="Length scale", width=16).pack(side="left")
    ttk.Entry(row, textvariable=scale_var, width=10).pack(side="left")
    ttk.Label(row, text="(1.0 = default; lower is faster)").pack(side="left", padx=6)
    ttk.Label(body, text="Text to speak", width=16).pack(anchor="w", pady=(6, 2))
    text_widget = tk.Text(body, height=6, wrap="word")
    text_widget.pack(fill="x", pady=4)
    status_var = tk.StringVar(
        value="" if piper_exe else "piper not on PATH - choose the executable above.")
    ttk.Label(body, textvariable=status_var, wraplength=700).pack(anchor="w", pady=8)
    results = Queue()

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
            speak_button.configure(state="normal")
        except tk.TclError:
            return
        if kind == "error":
            status_var.set(str(value))
        else:
            output, report = value
            status_var.set(f"Saved {output.name} ({report['bytes']} bytes, "
                           f"{report['chars']} chars) plus its TTS report. "
                           "Import it into Kdenlive explicitly.")

    def speak():
        text = text_widget.get("1.0", "end")
        model = model_var.get()
        speak_button.configure(state="disabled")
        status_var.set("Working…")
        window.after(100, poll)

        def work():
            def job(record_id):
                output, report = synthesize(piper_var.get() or None, model, text,
                                            config=config_var.get() or None,
                                            length_scale=scale_var.get())
                if record_id:
                    job_store.append_log(record_id, f"spoken -> {output}")
                return output, report

            try:
                result, _id = manual_job(job_store, "text-to-speech",
                                         Path(model).name if model else "tts",
                                         model, job)
                results.put(("done", result))
            except Exception as exc:  # noqa: BLE001 - shown to user
                results.put(("error", exc))

        threading.Thread(target=work, daemon=True).start()

    speak_button = ttk.Button(body, text="Speak to WAV", command=speak)
    speak_button.pack(anchor="w", pady=4)
