"""Lumetri-style look presets as native MLT lift/gamma/gain in a project copy.

Kdenlive's own "Lift/gamma/gain" effect uses MLT service ``lift_gamma_gain``
with lift_r/g/b, gamma_r/g/b, gain_r/g/b float properties. Presets here are
original Kremiere values with descriptive names (no Adobe preset names or
assets). Applying inserts one filter element per timeline entry for the
chosen bin clip (or every timeline clip) in a *_graded.kdenlive copy; the
source project is never modified. Scope-style readback uses ffmpeg's
signalstats on a single frame.
``apply_lut`` inserts Kdenlive's native **Apply LUT** effect (MLT service
``avfilter.lut3d`` with ``av.file``/``av.interp`` properties, matching the
installed effect XML) referencing a user-supplied .cube file (absolute
path) into a ``*_lut.kdenlive`` copy instead of baking pixels: the grade
stays editable in Kdenlive's Effect Stack and the source project/media
are never modified, but the .cube must travel with the project copy
when shared. Verified against Kdenlive 26.08.3's bundled melt (7.43.0):
the plain MLT ``lut3d`` service does not exist in that build and fails
to load, while ``avfilter.lut3d`` renders the grade.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from project_markers import _load, _save, timeline_entries

# name -> (lift RGB, gamma RGB, gain RGB); identity is (0,0,0),(1,1,1),(1,1,1)
PRESETS = {
    "Neutral punch": ((0.0, 0.0, 0.0), (0.96, 0.96, 0.96), (1.06, 1.06, 1.06)),
    "Warm interview": ((0.012, 0.006, 0.0), (0.98, 1.0, 1.04), (1.05, 1.0, 0.94)),
    "Cool clean": ((0.0, 0.004, 0.012), (1.03, 1.0, 0.97), (0.95, 1.0, 1.06)),
    "Faded film": ((0.045, 0.040, 0.035), (1.02, 1.02, 1.02), (0.97, 0.97, 0.96)),
    "Teal shadows": ((0.0, 0.020, 0.030), (1.0, 0.99, 0.97), (1.02, 1.0, 0.97)),
}
SERVICE = "lift_gamma_gain"
LUT_SERVICE = "avfilter.lut3d"


def _fmt(value):
    return f"{float(value):g}"


def build_filter_element(filter_id, preset):
    lift, gamma, gain = preset
    element = ET.Element("filter", {"id": filter_id})
    props = [("mlt_service", SERVICE), ("kdenlive_id", SERVICE)]
    for prefix, values in (("lift", lift), ("gamma", gamma), ("gain", gain)):
        for channel, value in zip("rgb", values):
            props.append((f"{prefix}_{channel}", _fmt(value)))
    props.append(("kdenlive:collapsed", "0"))
    for name, value in props:
        prop = ET.SubElement(element, "property")
        prop.set("name", name)
        prop.text = value
    return element


def _next_filter_id(root):
    highest = 0
    for element in root.iter("filter"):
        fid = element.get("id") or ""
        if fid.startswith("filter"):
            try:
                highest = max(highest, int(fid[6:]))
            except ValueError:
                pass
    return highest + 1


def apply_preset(project_path, preset_name, media_path=None, output=None):
    """Project copy with the preset filter on matching timeline entries.

    ``media_path=None`` applies to every timeline entry. Returns
    (output_path, entries_graded).
    """
    if preset_name not in PRESETS:
        raise ValueError(f"Unknown preset {preset_name!r}; choose one of {sorted(PRESETS)}.")
    tree, root, source = _load(project_path)
    entries = list(timeline_entries(root, media_path))
    if not entries:
        raise ValueError("No timeline clips match; add the clip to the timeline first.")
    next_id = _next_filter_id(root)
    for entry, _producer in entries:
        entry.append(build_filter_element(f"filter{next_id}", PRESETS[preset_name]))
        next_id += 1
    return _save(tree, source, output, "_graded"), len(entries)


def _validate_lut_path(lut_path):
    """Resolve the user-supplied .cube LUT; no LUT files are bundled."""
    lut = Path(lut_path or "")
    if lut.suffix.lower() != ".cube":
        raise ValueError("The LUT must be a .cube file.")
    if not lut.is_file():
        raise ValueError("Choose an existing .cube LUT file first.")
    return lut.resolve()


def build_lut_filter_element(filter_id, lut):
    element = ET.Element("filter", {"id": filter_id})
    props = [("mlt_service", LUT_SERVICE), ("kdenlive_id", LUT_SERVICE),
             ("av.file", lut.as_posix()), ("av.interp", "tetrahedral"),
             ("kdenlive:collapsed", "0")]
    for name, value in props:
        prop = ET.SubElement(element, "property")
        prop.set("name", name)
        prop.text = value
    return element


def apply_lut(project_path, lut_path, media_path=None, output=None):
    """Project copy with the native Apply LUT effect on matching entries.

    Non-destructive alternative to baking a LUT into rendered pixels:
    ``media_path=None`` applies to every timeline entry, otherwise only
    entries whose producer resolves to ``media_path``. The .cube is
    referenced by absolute path and is not copied. Returns
    (output_path, entries_graded).
    """
    lut = _validate_lut_path(lut_path)
    tree, root, source = _load(project_path)
    entries = list(timeline_entries(root, media_path))
    if not entries:
        raise ValueError("No timeline clips match; add the clip to the timeline first.")
    next_id = _next_filter_id(root)
    for entry, _producer in entries:
        entry.append(build_lut_filter_element(f"filter{next_id}", lut))
        next_id += 1
    return _save(tree, source, output, "_lut"), len(entries)


def parse_signalstats(text):
    """Parse lavfi.signalstats.* values from ffmpeg metadata output."""
    wanted = ("YMIN", "YMAX", "YAVG", "UMIN", "UMAX", "UAVG",
              "VMIN", "VMAX", "VAVG", "YLOW", "YHIGH", "GLOW")
    stats = {}
    for key, value in re.findall(r"signalstats\.(\w+)=([-\d.]+)", text or ""):
        if key in wanted:
            try:
                stats[key] = float(value)
            except ValueError:
                pass
    return stats


def probe_color_stats(ffmpeg, source, at_seconds=0.0):
    """Signalstats for one frame of ``source`` at ``at_seconds``."""
    from ffmpeg_tools import _check_source, _run
    source = _check_source(source)
    result = _run([str(ffmpeg), "-hide_banner", "-ss", f"{float(at_seconds):.3f}",
                   "-i", str(source), "-frames:v", "1",
                   "-vf", "signalstats,metadata=print", "-f", "null", "-"])
    stats = parse_signalstats(result.stderr or "")
    if not stats:
        raise RuntimeError("ffmpeg signalstats returned no statistics (is this a video file?).")
    return stats


def show_color_presets(parent, ffmpeg=None, media=None):
    import threading
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from ffmpeg_tools import find_ffmpeg

    ffmpeg = ffmpeg or find_ffmpeg()
    window = tk.Toplevel(parent)
    window.title("Color presets (project)")
    window.geometry("760x540")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Lift/gamma/gain presets", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Applies Kdenlive's native Lift/gamma/gain effect to timeline clips in a "
                            "project copy (*_graded.kdenlive). Original Kremiere preset values; "
                            "not a Lumetri pipeline (no scopes panel sync, masks, or HDR transforms)."),
              wraplength=700).pack(anchor="w", pady=8)

    def pick_row(label, var, types):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, width=14).pack(side="left")

        def choose():
            value = filedialog.askopenfilename(parent=window, filetypes=types)
            if value:
                var.set(value)

        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Choose", command=choose).pack(side="left", padx=6)
        return row

    project_var = tk.StringVar()
    media_var = tk.StringVar(value=str(media) if media else "")
    lut_var = tk.StringVar()
    pick_row("Project", project_var, [("Kdenlive project", "*.kdenlive")])
    pick_row("Clip (only)", media_var, [("Media", "*.*")])
    pick_row("LUT (.cube)", lut_var, [("Cube LUT", "*.cube")])
    all_var = tk.BooleanVar(value=False)
    ttk.Checkbutton(body, text="Apply to every timeline clip (ignore clip above)",
                    variable=all_var).pack(anchor="w", pady=4)
    preset_var = tk.StringVar(value=next(iter(PRESETS)))
    row = ttk.Frame(body)
    row.pack(fill="x", pady=6)
    ttk.Label(row, text="Preset", width=14).pack(side="left")
    ttk.Combobox(row, textvariable=preset_var, values=list(PRESETS), state="readonly").pack(side="left")
    status_var = tk.StringVar(value="" if ffmpeg else "FFmpeg not found (needed only for frame stats).")
    ttk.Label(body, textvariable=status_var, wraplength=700).pack(anchor="w", pady=8)

    def do_apply():
        project = project_var.get()
        if not project:
            messagebox.showerror("Color presets", "Choose a .kdenlive project first.", parent=window)
            return
        try:
            output, count = apply_preset(project, preset_var.get(),
                                         None if all_var.get() else (media_var.get() or None))
            status_var.set(f"Graded {count} timeline clip(s) -> {output.name}. "
                           "The filter appears in each clip's Effect Stack in Kdenlive.")
        except (ValueError, OSError) as exc:
            messagebox.showerror("Color presets", str(exc), parent=window)


    def do_apply_lut():
        project = project_var.get()
        if not project:
            messagebox.showerror("Color presets", "Choose a .kdenlive project first.", parent=window)
            return
        try:
            output, count = apply_lut(project, lut_var.get(),
                                      None if all_var.get() else (media_var.get() or None))
            status_var.set(f"LUT applied to {count} timeline clip(s) -> {output.name}. "
                           "The Apply LUT (avfilter.lut3d) effect appears in each clip's Effect Stack; keep the "
                           ".cube file alongside the project copy.")
        except (ValueError, OSError) as exc:
            messagebox.showerror("Color presets", str(exc), parent=window)
    def do_measure():
        source = media_var.get()
        if not ffmpeg or not source:
            messagebox.showerror("Color presets", "Choose a video clip and make sure FFmpeg is found.", parent=window)
            return
        status_var.set("Measuring frame…")

        def work():
            try:
                stats = probe_color_stats(ffmpeg, source)
                text = " ".join(f"{k}={stats[k]:g}" for k in ("YMIN", "YAVG", "YMAX", "UAVG", "VAVG") if k in stats)
                window.after(0, lambda: status_var.set(f"Frame stats: {text}"))
            except Exception as exc:  # noqa: BLE001 - shown to user
                window.after(0, lambda exc=exc: status_var.set(str(exc)))

        threading.Thread(target=work, daemon=True).start()

    ttk.Button(body, text="Apply preset to project copy", command=do_apply).pack(anchor="w", pady=4)
    ttk.Button(body, text="Apply LUT to project copy", command=do_apply_lut).pack(anchor="w", pady=2)
    ttk.Button(body, text="Measure frame (signalstats)", command=do_measure).pack(anchor="w", pady=2)
