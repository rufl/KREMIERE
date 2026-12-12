"""Background melt render queue: render projects/media without freezing Kdenlive.

Uses melt (ships beside Kdenlive's ffmpeg). Jobs run sequentially on a worker
thread; each writes a new output file beside the input plus a ``.log`` text
file with the command and melt output tail. Sources are never overwritten.
Queue list is per-session; when opened from the Hub with a job store, each
render is also recorded durably in the Job manager (status, log, cancel).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path

# label -> (output suffix, extra melt consumer properties)
RENDER_PRESETS = {
    "MP4 (H.264/AAC)": (".mp4", ["vcodec=libx264", "acodec=aac", "strict=experimental"]),
    "MKV (H.264/AAC)": (".mkv", ["vcodec=libx264", "acodec=aac", "strict=experimental"]),
    "Audio WAV": (".wav", ["acodec=pcm_s16le"]),
}


def find_melt(ffmpeg=None):
    """Locate melt: Kdenlive bin (ffmpeg sibling), PATH, then install dirs."""
    from ffmpeg_tools import find_ffmpeg, _is_windows
    ffmpeg = ffmpeg or find_ffmpeg()
    candidates = []
    if ffmpeg:
        name = "melt.exe" if _is_windows() else "melt"
        candidates.append(Path(ffmpeg).with_name(name))
    found = shutil.which("melt")
    if found:
        candidates.append(Path(found))
    name = "melt.exe" if _is_windows() else "melt"
    roots = []
    if _is_windows():
        for variable in ("ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(variable):
                roots.append(Path(os.environ[variable]) / "Kdenlive" / "bin" / name)
        roots.append(Path.home() / "AppData" / "Local" / "Programs" / "Kdenlive" / "bin" / name)
    else:
        roots.append(Path("/usr/bin") / name)
    candidates.extend(roots)
    return next((p for p in candidates if p.is_file()), None)


def render_output_path(source, preset_name):
    from ffmpeg_tools import unique_output
    suffix = RENDER_PRESETS[preset_name][0]
    source = Path(source)
    return unique_output(source.with_name(source.stem + "_render" + suffix))


def build_render_args(melt, source, output, preset_name):
    _suffix, props = RENDER_PRESETS[preset_name]
    return [str(melt), str(source), "-consumer",
            f"avformat:{output}", *props]


class RenderJob:
    def __init__(self, source, preset_name, melt):
        self.source = Path(source).expanduser().resolve()
        self.preset = preset_name
        self.output = render_output_path(self.source, preset_name)
        self.log = self.output.with_suffix(self.output.suffix + ".log")
        self.args = build_render_args(melt, self.source, self.output, preset_name)
        self.status = "queued"
        self.proc = None
        self.returncode = None
        self.record_id = None


def run_job(job, melt, on_status=None, store=None):
    """Run one job blocking; returns job with terminal status. Stop via proc.

    With store, the run is recorded durably via job_manager (output streams
    to job.log); without, the legacy capture-tail log behavior is kept.
    """
    if store is not None:
        from job_manager import run_record
        if job.record_id is None:
            record = store.create("melt-render", f"{job.preset} {job.source.name}",
                                  job.args, source=str(job.source),
                                  output=str(job.output), log=str(job.log))
            job.record_id = record["id"]
        else:
            record = store.get(job.record_id)
        job.status = "rendering"
        if on_status:
            on_status(job)
        record = run_record(store, record)
        job.returncode = record["returncode"]
        job.status = {"succeeded": "done", "cancelled": "cancelled"}.get(
            record["status"], "failed")
        if on_status:
            on_status(job)
        return job
    from processes import clean_environment, external_dll_search
    job.status = "rendering"
    if on_status:
        on_status(job)
    try:
        with external_dll_search():
            proc = subprocess.Popen(job.args, env=clean_environment(),
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, errors="replace")
        job.proc = proc
        output_text, _ = proc.communicate()
        job.returncode = proc.returncode
        job.status = "done" if proc.returncode == 0 and job.output.is_file() and job.output.stat().st_size > 0 else "failed"
        job.log.write_text(" ".join(job.args) + "\n\n" + (output_text or "")[-8000:], encoding="utf-8")
    except OSError as exc:
        job.status = "failed"
        job.log.write_text(f"{exc}\n", encoding="utf-8")
    finally:
        if on_status:
            on_status(job)
    return job


def show_render_queue(parent, ffmpeg=None, job_store=None):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from ffmpeg_tools import find_ffmpeg

    melt = find_melt(ffmpeg or find_ffmpeg())
    window = tk.Toplevel(parent)
    window.title("Render queue (melt)")
    window.geometry("820x480")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Background render queue", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Renders .kdenlive projects or media files with melt (headless, Kdenlive stays "
                            "responsive). Outputs are new *_render files beside each input, with a .log beside each."
                            + (" Renders opened from the Hub are recorded in Job manager.")),
              wraplength=740).pack(anchor="w", pady=8)

    state = {"jobs": [], "running": False, "proc_job": None}
    source_var = tk.StringVar()
    preset_var = tk.StringVar(value=next(iter(RENDER_PRESETS)))
    row = ttk.Frame(body)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="Project / media", width=16).pack(side="left")
    ttk.Entry(row, textvariable=source_var).pack(side="left", fill="x", expand=True)

    def choose():
        value = filedialog.askopenfilename(parent=window)
        if value:
            source_var.set(value)

    ttk.Button(row, text="Choose", command=choose).pack(side="left", padx=6)
    row = ttk.Frame(body)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="Preset", width=16).pack(side="left")
    ttk.Combobox(row, textvariable=preset_var, values=list(RENDER_PRESETS), state="readonly").pack(side="left")
    status_var = tk.StringVar(value="" if melt else "melt not found (install Kdenlive or add melt to PATH).")
    ttk.Label(body, textvariable=status_var, wraplength=740).pack(anchor="w", pady=6)
    listing = tk.Listbox(body, height=10)
    listing.pack(fill="both", expand=True)

    def refresh():
        listing.delete(0, "end")
        for job in state["jobs"]:
            listing.insert("end", f"{job.status:10s} {job.preset:16s} {job.source.name} -> {job.output.name}")

    def add_job():
        source = source_var.get()
        if not source or not Path(source).is_file():
            messagebox.showerror("Render queue", "Choose an existing project or media file.", parent=window)
            return
        if not melt:
            messagebox.showerror("Render queue", "melt not found.", parent=window)
            return
        state["jobs"].append(RenderJob(source, preset_var.get(), melt))
        refresh()

    def remove_selected():
        selected = listing.curselection()
        if not selected:
            return
        index = selected[0]
        if state["jobs"][index].status == "rendering":
            return
        del state["jobs"][index]
        refresh()

    def on_status(job):
        window.after(0, refresh)

    def worker():
        for job in state["jobs"]:
            if job.status != "queued":
                continue
            state["proc_job"] = job
            run_job(job, melt, on_status, store=job_store)
        state["running"] = False
        state["proc_job"] = None

        def finish():
            refresh()
            status_var.set("Queue finished. Each output has a .log file beside it.")
            start_button.configure(state="normal")

        window.after(0, finish)

    def start():
        if state["running"]:
            return
        if not any(job.status == "queued" for job in state["jobs"]):
            messagebox.showinfo("Render queue", "Add a job first (or all jobs are finished).", parent=window)
            return
        state["running"] = True
        start_button.configure(state="disabled")
        status_var.set("Rendering in background…")
        threading.Thread(target=worker, daemon=True).start()

    def cancel_rendering():
        job = state.get("proc_job")
        if job is None:
            return
        if job_store is not None and job.record_id and job_store.cancel(job.record_id):
            status_var.set("Cancelling render...")
            return
        if getattr(job, "proc", None) is not None and job.proc.poll() is None:
            job.proc.terminate()
            status_var.set("Cancelling render...")

    row = ttk.Frame(body)
    row.pack(fill="x", pady=8)
    ttk.Button(row, text="Add to queue", command=add_job).pack(side="left")
    start_button = ttk.Button(row, text="Start rendering", command=start)
    start_button.pack(side="left", padx=8)
    ttk.Button(row, text="Remove selected", command=remove_selected).pack(side="left")
    ttk.Button(row, text="Cancel rendering", command=cancel_rendering).pack(side="left", padx=8)
