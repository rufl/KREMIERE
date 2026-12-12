"""Multicam audio sync by waveform cross-correlation (standard library only).

Each clip is decoded to 8 kHz mono WAV with ffmpeg, reduced to a 10 ms RMS
envelope, and the reference/other envelopes are cross-correlated with a
pure-Python FFT. A second, finer pass correlates decimated waveforms around
the coarse lag. Results are offsets (CSV/JSON), or apply them as source slips
in a project copy via the GUI button. Sync uses the first
``seconds`` of each file, so clips should start at roughly the same moment.
"""
from __future__ import annotations

import cmath
import csv
import io
import json
import math
import tempfile
import wave
from array import array
from pathlib import Path

SAMPLE_RATE = 8000
ENVELOPE_HOP = 80  # 10 ms at 8 kHz


def _run(args, timeout=3600):
    from processes import run_external
    import subprocess
    return run_external(args, stdin=subprocess.DEVNULL, capture_output=True,
                        text=True, errors="replace", timeout=timeout)


def extract_wav(ffmpeg, source, dest, seconds=None):
    source = Path(source).expanduser().resolve()
    if not source.is_file():
        raise ValueError(f"Media file not found: {source}")
    args = [str(ffmpeg), "-y", "-v", "error", "-i", str(source)]
    if seconds:
        args += ["-t", f"{seconds:.3f}"]
    args += ["-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "wav", str(dest)]
    result = _run(args)
    if result.returncode != 0 or not Path(dest).is_file():
        raise RuntimeError(f"ffmpeg audio extraction failed:\n{(result.stderr or '')[-2000:]}")
    return Path(dest)


def read_wav(path):
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValueError(f"Expected 16-bit WAV, got {width * 8}-bit: {path}")
    samples = array("h")
    samples.frombytes(frames)
    if channels > 1:  # defensive: extraction forces mono, but tolerate others
        samples = array("h", (samples[i] for i in range(0, len(samples), channels)))
    return rate, [value / 32768.0 for value in samples]


def envelope(samples, hop=ENVELOPE_HOP):
    values = []
    for start in range(0, len(samples), hop):
        chunk = samples[start:start + hop]
        if not chunk:
            break
        values.append(math.sqrt(sum(v * v for v in chunk) / len(chunk)))
    return values


def _fft(values, invert=False):
    n = len(values)
    j = 0
    a = list(values)
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    length = 2
    while length <= n:
        angle = 2 * math.pi / length * (1 if invert else -1)
        wlen = complex(math.cos(angle), math.sin(angle))
        for i in range(0, n, length):
            w = 1 + 0j
            half = length // 2
            for k in range(i, i + half):
                u = a[k]
                v = a[k + half] * w
                a[k] = u + v
                a[k + half] = u - v
                w *= wlen
        length <<= 1
    if invert:
        a = [v / n for v in a]
    return a


def _prefix_squares(values):
    prefix = [0.0]
    total = 0.0
    for value in values:
        total += value * value
        prefix.append(total)
    return prefix


def correlate_lag(ref, other):
    """Lag (other delayed by this many steps vs ref) maximizing correlation.

    Positive lag means ``other[i + lag] ~= ref[i]``: other's content starts
    later, so align it by moving it earlier by ``lag`` steps. Also returns a
    normalized coefficient in [-1, 1] for the winning lag (overlap energies).
    """
    if not ref or not other:
        raise ValueError("Empty audio for sync.")
    size = 1
    while size < len(ref) + len(other):
        size <<= 1
    ref_fft = _fft([complex(v, 0) for v in ref] + [0j] * (size - len(ref)))
    other_fft = _fft([complex(v, 0) for v in other] + [0j] * (size - len(other)))
    product = [o * r.conjugate() for o, r in zip(other_fft, ref_fft)]
    corr = _fft(product, invert=True)
    ref_sq = _prefix_squares(ref)
    other_sq = _prefix_squares(other)

    def energy(prefix, start, stop, length):
        lo = max(0, start)
        hi = min(length, stop)
        return prefix[hi] - prefix[lo] if hi > lo else 0.0

    best_lag = 0
    best_score = -2.0
    # lag d: ref[i] aligns with other[i + d]
    min_overlap = max(100, min(len(ref), len(other)) // 4)
    for lag in range(-(len(other) - 1), len(ref)):
        overlap = min(len(ref), len(other) - lag) - max(0, -lag)
        if overlap < min_overlap:
            continue
        value = corr[lag % size].real
        ref_e = energy(ref_sq, max(0, -lag), min(len(ref), len(other) - lag), len(ref))
        other_e = energy(other_sq, max(0, lag), min(len(other), len(ref) + lag), len(other))
        denom = math.sqrt(ref_e * other_e)
        score = value / denom if denom > 0 else 0.0
        if score > best_score:
            best_score = score
            best_lag = lag
    return best_lag, max(-1.0, min(1.0, best_score))


def _refine(ref_samples, other_samples, coarse_seconds, rate):
    """Refine a coarse lag (seconds) on decimated waveforms near the start."""
    decimation = 8
    coarse = int(round(coarse_seconds * rate))
    window_start = 2 * rate
    window_len = 3 * rate
    if window_start + window_len > len(ref_samples):
        window_start = max(0, len(ref_samples) - window_len)
    ref_seg = ref_samples[window_start:window_start + window_len:decimation]
    if len(ref_seg) < 100:
        return coarse_seconds

    def score(shift):
        start = window_start + coarse + shift
        seg = other_samples[start:start + window_len:decimation]
        count = min(len(ref_seg), len(seg))
        if count < 100:
            return -2.0
        dot = sum(ref_seg[i] * seg[i] for i in range(count))
        ref_e = math.sqrt(sum(v * v for v in ref_seg[:count]))
        other_e = math.sqrt(sum(v * v for v in seg[:count]))
        denom = ref_e * other_e
        return dot / denom if denom > 0 else -2.0

    best_shift = 0
    best_score = -2.0
    search = ENVELOPE_HOP  # one coarse step either way, in samples
    for shift in range(-search, search + 1, decimation):
        value = score(shift)
        if value > best_score:
            best_score = value
            best_shift = shift
    return (coarse + best_shift) / rate


def sync_files(ffmpeg, reference, other, seconds=180):
    """Return {file, delay_seconds, coefficient} for one clip vs reference."""
    with tempfile.TemporaryDirectory(prefix="kremiere-sync-") as folder:
        folder = Path(folder)
        ref_wav = extract_wav(ffmpeg, reference, folder / "ref.wav", seconds)
        other_wav = extract_wav(ffmpeg, other, folder / "other.wav", seconds)
        ref_rate, ref_samples = read_wav(ref_wav)
        _, other_samples = read_wav(other_wav)
    if not ref_samples or not other_samples:
        raise ValueError(f"No audio decoded from {reference} or {other}.")
    hop_seconds = ENVELOPE_HOP / SAMPLE_RATE
    lag_steps, coefficient = correlate_lag(envelope(ref_samples), envelope(other_samples))
    coarse = lag_steps * hop_seconds
    refined = _refine(ref_samples, other_samples, coarse, ref_rate)
    return {
        "file": str(Path(other).resolve()),
        "delay_seconds": round(refined, 3),
        "coarse_seconds": round(coarse, 3),
        "coefficient": round(coefficient, 3),
    }


def sync_offsets(ffmpeg, reference, others, seconds=180):
    rows = []
    for other in others:
        row = sync_files(ffmpeg, reference, other, seconds)
        row["reference"] = str(Path(reference).resolve())
        rows.append(row)
    return rows


def offsets_csv(rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["file", "delay_seconds", "coefficient", "reference"])
    for row in rows:
        writer.writerow([row["file"], f"{row['delay_seconds']:.3f}",
                         f"{row['coefficient']:.3f}", row.get("reference", "")])
    return buffer.getvalue()


def offsets_json(rows):
    return json.dumps(rows, indent=2, ensure_ascii=False) + "\n"


def show_multicam_sync(parent, ffmpeg=None, media=None, job_store=None):
    import threading
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from ffmpeg_tools import find_ffmpeg
    from job_manager import manual_job

    ffmpeg = ffmpeg or find_ffmpeg()
    window = tk.Toplevel(parent)
    window.title("Multicam audio sync")
    window.geometry("760x460")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Sync clips by audio cross-correlation", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Pick the reference clip (the one already in place) and the other camera/audio "
                            "files. Delay = how much later each clip's content starts vs the reference; "
                            "move that clip earlier by that amount in Kdenlive. Uses the first 3 minutes of each file."),
              wraplength=700).pack(anchor="w", pady=8)
    ref_var = tk.StringVar(value=str(Path(media).resolve()) if media else "")

    def row_for(var, label, command):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, width=16).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Choose", command=command).pack(side="left", padx=6)
        return row

    def choose_ref():
        value = filedialog.askopenfilename(parent=window)
        if value:
            ref_var.set(value)

    row_for(ref_var, "Reference clip", choose_ref)
    others = []

    def choose_others():
        values = filedialog.askopenfilenames(parent=window)
        for value in values:
            if value not in others:
                others.append(value)
        others_var.set("\n".join(others))

    others_var = tk.StringVar()
    row = ttk.Frame(body)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="Clips to sync", width=16).pack(side="left", anchor="n")
    ttk.Entry(row, textvariable=others_var).pack(side="left", fill="x", expand=True)
    ttk.Button(row, text="Choose clips…", command=choose_others).pack(side="left", padx=6)
    status_var = tk.StringVar(value="" if ffmpeg else "FFmpeg not found (see Media tools).")
    ttk.Label(body, textvariable=status_var, wraplength=700).pack(anchor="w", pady=8)
    results = tk.Listbox(body, height=8)
    results.pack(fill="both", expand=True)
    state = {"rows": []}
    buttons = []

    def do_sync():
        if not ffmpeg:
            messagebox.showerror("Multicam sync", "FFmpeg not found.", parent=window)
            return
        reference = ref_var.get()
        if not reference or not others:
            messagebox.showerror("Multicam sync", "Choose a reference clip and at least one clip to sync.", parent=window)
            return
        for button in buttons:
            button.configure(state="disabled")
        status_var.set("Syncing…")

        def work():
            def job(record_id):
                rows = sync_offsets(ffmpeg, reference, list(others))
                if record_id:
                    for r in rows:
                        job_store.append_log(
                            record_id,
                            f"{Path(r['file']).name}: delay {r['delay_seconds']:.3f}s "
                            f"(correlation {r['coefficient']:.2f})")
                return rows
            try:
                rows, _record_id = manual_job(job_store, "multicam-sync",
                                              Path(reference).name, reference, job)
                lines = [f"{Path(r['file']).name}: delay {r['delay_seconds']:.3f}s "
                         f"(correlation {r['coefficient']:.2f})" for r in rows]

                def done():
                    state["rows"] = rows
                    results.delete(0, "end")
                    for line in lines:
                        results.insert("end", line)
                    status_var.set("Done. Nudge each clip earlier by its delay in Kdenlive.")
                    for button in buttons:
                        button.configure(state="normal")
                window.after(0, done)
            except Exception as exc:
                def failed(exc=exc):
                    status_var.set(str(exc))
                    for button in buttons:
                        button.configure(state="normal")
                window.after(0, failed)

    def do_save():
        rows = state["rows"]
        if not rows:
            messagebox.showerror("Multicam sync", "Run a sync first.", parent=window)
            return
        reference = Path(ref_var.get())
        from ffmpeg_tools import unique_output
        csv_path = unique_output(reference.with_name(reference.stem + "_sync_offsets.csv"))
        json_path = unique_output(reference.with_name(reference.stem + "_sync_offsets.json"))
        csv_path.write_text(offsets_csv(rows), encoding="utf-8")
        json_path.write_text(offsets_json(rows), encoding="utf-8")
        status_var.set(f"Saved {csv_path.name} and {json_path.name}.")

    sync_button = ttk.Button(body, text="Sync audio", command=do_sync)
    sync_button.pack(anchor="w", pady=4)
    buttons.append(sync_button)
    save_button = ttk.Button(body, text="Save offsets (CSV + JSON)", command=do_save)
    save_button.pack(anchor="w", pady=2)
    buttons.append(save_button)
    def do_apply():
        rows = state["rows"]
        if not rows:
            messagebox.showerror("Multicam sync", "Run a sync first.", parent=window)
            return
        project = filedialog.askopenfilename(parent=window, filetypes=[("Kdenlive project", "*.kdenlive")])
        if not project:
            return
        try:
            from project_markers import slip_clips
            slips = {row["file"]: row["delay_seconds"] for row in rows}
            output, counts = slip_clips(project, slips)
            detail = ", ".join(f"{Path(p).name}: {n} clip(s)" for p, n in counts.items())
            status_var.set(f"Slipped in project copy {output.name} ({detail}). Open it in Kdenlive and verify sync before use.")
        except (ValueError, OSError) as exc:
            messagebox.showerror("Multicam sync", str(exc), parent=window)

    apply_button = ttk.Button(body, text="Apply slips to project copy…", command=do_apply)
    apply_button.pack(anchor="w", pady=2)
    buttons.append(apply_button)
