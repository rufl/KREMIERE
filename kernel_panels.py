"""Workflow Hub panels driving ``media_kernel.py`` as a background process.

The panels never render in-process: they spawn the media kernel CLI
(``python -m media_kernel ...`` in source mode, ``--kernel ...`` on the
packaged launcher) under a Job manager record and stream its output to
the job log. The kernel writes the JSON report; the panel reads the
resulting output path from it.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from queue import Empty, Queue


def kernel_argv(kernel_args):
    """Argv that runs the media kernel in source or packaged mode."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--kernel", *[str(a) for a in kernel_args]]
    return [sys.executable, "-m", "media_kernel", *[str(a) for a in kernel_args]]


def _run_kernel(job_store, record_id, argv, report_path):
    from processes import spawn_external
    proc = spawn_external(argv, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace")
    tail = []
    for line in proc.stdout:
        line = line.rstrip()
        tail.append(line)
        if record_id and job_store:
            job_store.append_log(record_id, line)
    returncode = proc.wait()
    if returncode != 0:
        raise RuntimeError("media kernel failed: " + "\n".join(tail[-5:]))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    return Path(report["output"])


def _show_kernel_panel(parent, media, job_store, kind, title, blurb,
                       option_label, option_default, build_kernel_args):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from job_manager import manual_job
    window = tk.Toplevel(parent)
    window.title(title)
    window.geometry("760x430")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text=title, style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=blurb, wraplength=700).pack(anchor="w", pady=8)
    media_var = tk.StringVar(value=str(Path(media).resolve()) if media else "")
    option_var = tk.StringVar(value=option_default)
    status_var = tk.StringVar(value="Choose a media file, set the option, then render.")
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

    row_for(media_var, "Media file", choose_media)
    row_for(option_var, option_label)
    ttk.Label(body, textvariable=status_var, wraplength=700).pack(anchor="w", pady=10)

    def poll():
        try:
            kind_result, value = results.get_nowait()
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
        if kind_result == "error":
            status_var.set(str(value))
        else:
            status_var.set(f"Saved {value.name} plus its kernel report. "
                           "Import it into Kdenlive explicitly.")

    def render():
        source = Path(media_var.get())
        if not source.is_file():
            messagebox.showerror(title, "Choose an existing media file.", parent=window)
            return
        try:
            kernel_args = build_kernel_args(option_var.get())
        except ValueError as exc:
            messagebox.showerror(title, str(exc), parent=window)
            return
        render_button.configure(state="disabled")
        status_var.set("Working in the background (media kernel)…")
        window.after(100, poll)

        def work():
            handle = tempfile.NamedTemporaryFile(
                "w", suffix=".json", prefix=".kernel-report-", delete=False,
                dir=str(source.parent), encoding="utf-8")
            report_path = Path(handle.name)
            handle.close()
            try:
                argv = kernel_argv([*kernel_args(source, report_path),
                                    "--report", report_path])

                def job(record_id):
                    return _run_kernel(job_store, record_id, argv, report_path)

                result, _id = manual_job(job_store, kind, source.name,
                                         str(source), job)
                results.put(("done", result))
            except Exception as exc:
                results.put(("error", exc))
            finally:
                try:
                    report_path.unlink(missing_ok=True)
                except OSError:
                    pass

        threading.Thread(target=work, daemon=True).start()

    row = ttk.Frame(body)
    row.pack(fill="x", pady=6)
    render_button = ttk.Button(row, text="Render via media kernel", command=render)
    render_button.pack(side="left")


def parse_slowmo_options(text):
    """Parse '2', '2,source-bitrate', '2,crf=20' or '2,bitrate=8000000'."""
    parts = [part.strip() for part in (text or "").split(",") if part.strip()]
    if not parts:
        raise ValueError("Enter a slow-motion factor such as 2 or "
                         "2,source-bitrate.")
    try:
        factor = float(parts[0])
    except ValueError:
        raise ValueError("Enter a numeric slow-motion factor.") from None
    if factor != factor or factor in (float("inf"), float("-inf")):
        raise ValueError("Slow-motion factor must be finite.")
    extra = ()
    for part in parts[1:]:
        key, sep, value = part.partition("=")
        key = key.strip().lower()
        if extra:
            raise ValueError("Choose only one slow-motion encoding option.")
        if not sep and key in ("source-bitrate", "preserve-source-bitrate",
                               "preserve-bitrate", "source"):
            extra = ("--preserve-source-bitrate",)
        elif sep and key == "crf":
            try:
                crf = int(value.strip())
            except ValueError:
                raise ValueError("CRF must be an integer between 0 and 51.") \
                    from None
            if not 0 <= crf <= 51:
                raise ValueError("CRF must be an integer between 0 and 51.")
            extra = ("--crf", str(crf))
        elif sep and key in ("bitrate", "video-bitrate"):
            try:
                bitrate = int(value.strip())
            except ValueError:
                raise ValueError(
                    "Video bitrate must be a positive integer (bits/s).") \
                    from None
            if bitrate <= 0:
                raise ValueError(
                    "Video bitrate must be a positive integer (bits/s).")
            extra = ("--video-bitrate", str(bitrate))
        else:
            raise ValueError(
                "Slow-motion encoding must be source-bitrate, crf=N or "
                "bitrate=<bits/s>.")
    return factor, extra


def show_slowmo(parent, media=None, job_store=None):
    """Open the optical-flow slow-motion panel (media kernel)."""

    def build(option_text):
        factor, extra = parse_slowmo_options(option_text)
        return lambda source, _report: ["slowmo", source, "--factor",
                                        repr(factor), *extra]

    _show_kernel_panel(
        parent, media, job_store, "media-kernel-slowmo",
        "Optical-flow slow motion",
        "Renders slower (factor > 1) or faster playback with FFmpeg "
        "minterpolate optical-flow frames; audio follows pitch-preserved. "
        "Default encoding preserves the source video bitrate reported by "
        "ffprobe; append ',crf=N' for quality mode (CRF is not a fixed "
        "bitrate) or ',bitrate=<bits/s>' for an explicit target. Runs the "
        "media kernel in the background and renders a new "
        "<stem>_slowmo.mkv beside the source. Requires an FFmpeg build with "
        "the minterpolate filter (Kdenlive-bundled builds have it). Import "
        "the result explicitly.",
        "Factor[,encoding]", "2.0,source-bitrate", build)


def show_stabilize(parent, media=None, job_store=None):
    """Open the video stabilization panel (media kernel)."""

    def build(option_text):
        try:
            smoothing = int(option_text)
        except ValueError:
            raise ValueError("Enter an integer smoothing value.")
        return lambda source, _report: ["stabilize", source,
                                        "--smoothing", str(smoothing)]

    _show_kernel_panel(
        parent, media, job_store, "media-kernel-stabilize",
        "Stabilize video",
        "Two-pass FFmpeg vidstab stabilization (smoothing 0..300, default "
        "10). Runs the media kernel in the background and renders a new "
        "<stem>_stabilized.mkv beside the source. Requires an FFmpeg build "
        "with the vidstab filters (Kdenlive-bundled builds have them). "
        "Import the result explicitly.",
        "Smoothing (0..300)", "10", build)


def show_track_reframe(parent, media=None, job_store=None):
    """Open the tracked-reframe panel (media kernel)."""

    def build(option_text):
        from media_kernel import _parse_ratio
        ratio = _parse_ratio(option_text)
        return lambda source, _report: ["trackreframe", source,
                                        "--ratio", f"{ratio[0]}:{ratio[1]}"]

    _show_kernel_panel(
        parent, media, job_store, "media-kernel-trackreframe",
        "Tracked reframe",
        "Tracks the subject starting at the first frame's center and "
        "renders a crop at the target ratio following it (batch render, "
        "not live). Runs the media kernel in the background at a 256px "
        "tracking width and renders a new <stem>_reframed.mkv beside "
        "the source. Import the result explicitly.",
        "Ratio (W:H)", "9:16", build)


def show_canon_log3(parent, media=None, job_store=None):
    """Open the Canon C-Log 3 to Rec.709 panel (media kernel)."""

    def build(option_text):
        from media_kernel import _validate_lut
        lut = _validate_lut(option_text)
        return lambda source, _report: ["clog3", source, "--lut", str(lut)]

    _show_kernel_panel(
        parent, media, job_store, "media-kernel-clog3",
        "Canon C-Log 3 to Rec.709",
        "Converts Canon C-Log 3 (C-Gamut) footage to Rec.709 with Canon's "
        "official .cube LUT (user-supplied, not bundled; the Lumetri "
        "input-LUT step). Runs the media kernel in the background and "
        "renders a new <stem>_709.mkv beside the source. Requires an "
        "FFmpeg build with the lut3d filter. Import the result "
        "explicitly; the timeline is not modified.",
        "Canon .cube LUT path", "", build)


def show_grade(parent, media=None, job_store=None):
    """Open the parametric grade panel (media kernel, DaVinci-style)."""

    def build(option_text):
        from media_kernel import parse_grade_params
        preset, overrides = parse_grade_params(option_text)

        def make(source, _report):
            args = ["grade", source]
            if preset:
                args += ["--preset", preset]
            for key, value in overrides.items():
                args += [f"--{key}", value]
            return args

        return make

    _show_kernel_panel(
        parent, media, job_store, "media-kernel-grade",
        "Parametric grade (no LUT)",
        "DaVinci-style primaries without LUT dependence: exposure, "
        "contrast, saturation, temperature, lift/gamma/gain. Enter a "
        "preset (warm/cool/vivid/muted) or key=value overrides, e.g. "
        "'temperature=0.3,saturation=1.2'. Runs the media kernel in "
        "the background and renders a new <stem>_graded.mkv beside "
        "the source. Import the result explicitly.",
        "Preset or key=value params", "warm", build)


def show_transition(parent, media=None, job_store=None):
    """Open the transitions panel (media kernel): join two clips."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from job_manager import manual_job
    window = tk.Toplevel(parent)
    window.title("Transitions (xfade / glitch / hardcut)")
    window.geometry("760x430")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Transitions (xfade / glitch / hardcut)",
              style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text="Join a first clip into a second with a named "
              "transition: dissolve, wipe-left/right/up/down, "
              "slide-left/right/up/down, glitch or hardcut. Option format: "
              "name[,duration[,offset]] e.g. 'glitch,0.5'; offset defaults "
              "to the end of the first clip minus the duration. The second "
              "clip is normalized to the first clip's size/fps. Runs the "
              "media kernel in the background and renders a new "
              "<first-stem>_transition.mkv. Import it explicitly.",
              wraplength=700).pack(anchor="w", pady=8)
    a_var = tk.StringVar(value=str(Path(media).resolve()) if media else "")
    b_var = tk.StringVar(value="")
    option_var = tk.StringVar(value="dissolve")
    status_var = tk.StringVar(value="Choose both clips, set the transition, "
                             "then render.")
    results = Queue()

    def row_for(var, label, choose=None):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, width=16).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x",
                                              expand=True)
        if choose:
            ttk.Button(row, text="Choose", command=choose).pack(side="left",
                                                                 padx=6)
        return row

    def make_chooser(var):
        def choose():
            value = filedialog.askopenfilename(parent=window)
            if value:
                var.set(value)
        return choose

    row_for(a_var, "First clip", make_chooser(a_var))
    row_for(b_var, "Second clip", make_chooser(b_var))
    row_for(option_var, "Transition")
    ttk.Label(body, textvariable=status_var, wraplength=700).pack(anchor="w",
                                                                  pady=10)

    def poll():
        try:
            kind_result, value = results.get_nowait()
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
        if kind_result == "error":
            status_var.set(str(value))
        else:
            status_var.set(f"Saved {value.name} plus its kernel report. "
                           "Import it into Kdenlive explicitly.")

    def render():
        from media_kernel import parse_transition_params
        a_path, b_path = Path(a_var.get()), Path(b_var.get())
        if not a_path.is_file():
            messagebox.showerror("Transitions",
                                 "Choose an existing first clip.",
                                 parent=window)
            return
        if not b_path.is_file():
            messagebox.showerror("Transitions",
                                 "Choose an existing second clip.",
                                 parent=window)
            return
        try:
            name, duration, offset = parse_transition_params(option_var.get())
        except ValueError as exc:
            messagebox.showerror("Transitions", str(exc), parent=window)
            return
        render_button.configure(state="disabled")
        status_var.set("Working in the background (media kernel)…")
        window.after(100, poll)

        def work():
            handle = tempfile.NamedTemporaryFile(
                "w", suffix=".json", prefix=".kernel-report-", delete=False,
                dir=str(a_path.parent), encoding="utf-8")
            report_path = Path(handle.name)
            handle.close()
            try:
                args = ["transition", str(a_path), str(b_path),
                        "--transition", name, "--duration", str(duration),
                        "--crf", "18"]
                if offset is not None:
                    args += ["--offset", str(offset)]
                argv = kernel_argv([*args, "--report", report_path])

                def job(record_id):
                    return _run_kernel(job_store, record_id, argv, report_path)

                result, _id = manual_job(job_store,
                                         "media-kernel-transition",
                                         a_path.name, str(a_path), job)
                results.put(("done", result))
            except Exception as exc:
                results.put(("error", exc))
            finally:
                try:
                    report_path.unlink(missing_ok=True)
                except OSError:
                    pass

        threading.Thread(target=work, daemon=True).start()

    row = ttk.Frame(body)
    row.pack(fill="x", pady=6)
    render_button = ttk.Button(row, text="Render via media kernel",
                               command=render)
    render_button.pack(side="left")


def show_lowerthird(parent, media=None, job_store=None):
    """Open the lower-third panel (media kernel): animated GC presets."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from job_manager import manual_job
    window = tk.Toplevel(parent)
    window.title("Lower third (animated presets)")
    window.geometry("760x520")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Lower third (animated presets)",
              style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text="Burn a ready-made animated lower third into a "
              "copy of the clip: name and role lines on a bar with an "
              "accent strip. Presets: fade, slide-left, slide-up, pop "
              "(slide-up + quick fade) or static. Position: bottom-left/"
              "center/right or top-left/center/right. Start and duration "
              "bound the visible window inside the source. Runs the media "
              "kernel in the background and renders a new "
              "<stem>_lowerthird.mkv. Import it explicitly.",
              wraplength=700).pack(anchor="w", pady=8)
    media_var = tk.StringVar(value=str(Path(media).resolve())
                             if media else "")
    name_var = tk.StringVar(value="")
    title_var = tk.StringVar(value="")
    preset_var = tk.StringVar(value="fade")
    position_var = tk.StringVar(value="bottom-left")
    start_var = tk.StringVar(value="1")
    duration_var = tk.StringVar(value="4")
    status_var = tk.StringVar(value="Set the name, preset and window, "
                             "then render.")
    results = Queue()

    def row_for(var, label, choose=None):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, width=16).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x",
                                              expand=True)
        if choose:
            ttk.Button(row, text="Choose", command=choose).pack(side="left",
                                                                 padx=6)
        return row

    def choose_media():
        value = filedialog.askopenfilename(parent=window)
        if value:
            media_var.set(value)

    row_for(media_var, "Media file", choose_media)
    row_for(name_var, "Name")
    row_for(title_var, "Title / role")
    row_for(preset_var, "Preset")
    row_for(position_var, "Position")
    row_for(start_var, "Start (seconds)")
    row_for(duration_var, "Duration (seconds)")
    ttk.Label(body, textvariable=status_var, wraplength=700).pack(anchor="w",
                                                                  pady=10)

    def poll():
        try:
            kind_result, value = results.get_nowait()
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
        if kind_result == "error":
            status_var.set(str(value))
        else:
            status_var.set(f"Saved {value.name} plus its kernel report. "
                           "Import it into Kdenlive explicitly.")

    def render():
        media_path = Path(media_var.get())
        if not media_path.is_file():
            messagebox.showerror("Lower third",
                                 "Choose an existing media file.",
                                 parent=window)
            return
        if not name_var.get().strip():
            messagebox.showerror("Lower third", "Enter the name line.",
                                 parent=window)
            return
        try:
            start = float(start_var.get())
            duration = float(duration_var.get())
        except ValueError:
            messagebox.showerror(
                "Lower third",
                "Start and duration must be numbers (seconds).",
                parent=window)
            return
        render_button.configure(state="disabled")
        status_var.set("Working in the background (media kernel)…")
        window.after(100, poll)

        def work():
            handle = tempfile.NamedTemporaryFile(
                "w", suffix=".json", prefix=".kernel-report-", delete=False,
                dir=str(media_path.parent), encoding="utf-8")
            report_path = Path(handle.name)
            handle.close()
            try:
                args = ["lowerthird", str(media_path),
                        "--name", name_var.get().strip(),
                        "--title", title_var.get().strip(),
                        "--preset", preset_var.get().strip().lower(),
                        "--position", position_var.get().strip().lower(),
                        "--start", str(start),
                        "--duration", str(duration), "--crf", "18"]
                argv = kernel_argv([*args, "--report", report_path])

                def job(record_id):
                    return _run_kernel(job_store, record_id, argv, report_path)

                result, _id = manual_job(job_store,
                                         "media-kernel-lowerthird",
                                         media_path.name,
                                         str(media_path), job)
                results.put(("done", result))
            except Exception as exc:
                results.put(("error", exc))
            finally:
                try:
                    report_path.unlink(missing_ok=True)
                except OSError:
                    pass

        threading.Thread(target=work, daemon=True).start()

    row = ttk.Frame(body)
    row.pack(fill="x", pady=6)
    render_button = ttk.Button(row, text="Render via media kernel",
                               command=render)
    render_button.pack(side="left")


def show_proxy(parent, media=None, job_store=None):
    """Open the Optimised Media proxy panel (media kernel)."""

    def build(option_text):
        from media_kernel import parse_proxy_options
        scale, width, encoder = parse_proxy_options(option_text)

        def make(source, _report):
            args = ["proxy", str(source), "--encoder", encoder,
                    "--crf", "23"]
            if width is not None:
                args += ["--width", str(width)]
            else:
                args += ["--scale", str(scale)]
            return args

        return make

    _show_kernel_panel(
        parent, media, job_store, "media-kernel-proxy",
        "Optimised Media proxy",
        "Renders a scaled-down proxy copy for smoother editing "
        "(Premiere-style Optimised Media): a value <= 1 is a scale "
        "factor (0.5 = half resolution), above 1 a target width in "
        "pixels; append ',<encoder>' to choose auto (first hardware "
        "H.264 encoder present, else libx264), libx264, h264_nvenc, "
        "h264_qsv, h264_amf or h264_videotoolbox. Audio is copied when "
        "present. Runs the media kernel in the background and renders "
        "a new <stem>_proxy.mkv beside the source. Import the result "
        "explicitly.",
        "Scale/width[,encoder]", "0.5", build)
