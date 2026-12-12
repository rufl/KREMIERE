"""Optional companion integrations and a small display-referred creative LUT tool."""
from __future__ import annotations

import configparser
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import webbrowser

TOOLS = {
    "glaxnimate": {"name":"Glaxnimate", "role":"Motion graphics / animated titles", "url":"https://glaxnimate.org/", "commands":["glaxnimate"], "windows":["glaxnimate/bin/glaxnimate.exe"], "setting":"glaxnimatePath", "suffixes":[".rawr", ".lottie"]},
    "inkscape": {"name":"Inkscape", "role":"SVG graphics / lower thirds", "url":"https://inkscape.org/", "commands":["inkscape"], "windows":["Inkscape/bin/inkscape.exe"], "setting":"defaultimageapp", "suffixes":[".svg", ".png", ".jpg", ".jpeg"]},
    "audacity": {"name":"Audacity", "role":"Audio cleanup / mixing", "url":"https://www.audacityteam.org/", "commands":["audacity"], "windows":["Audacity/Audacity.exe"], "setting":"defaultaudioapp", "suffixes":[".wav", ".flac", ".mp3", ".ogg", ".aiff"]},
    "gyroflow": {"name":"Gyroflow", "role":"Gyro-based video stabilization", "url":"https://gyroflow.xyz/", "commands":["gyroflow", "Gyroflow"], "windows":["Gyroflow/gyroflow.exe"], "suffixes":[".mp4", ".mov", ".mkv", ".gyroflow"]},
    "subtitleedit": {"name":"Subtitle Edit", "role":"Subtitle timing / correction", "url":"https://github.com/SubtitleEdit/subtitleedit", "commands":["subtitleedit", "SubtitleEdit"], "windows":["Subtitle Edit/SubtitleEdit.exe"], "suffixes":[".srt", ".ass", ".vtt"]},
    "autoeditor": {"name":"Auto-Editor CLI", "role":"Loudness-based editable rough cut", "url":"https://github.com/WyattBlue/auto-editor", "commands":["auto-editor"], "windows":["auto-editor/auto-editor.exe"], "suffixes":[]},
    "natron": {"name":"Natron", "role":"Optional node compositing / color", "url":"https://natrongithub.github.io/", "commands":["Natron", "natron"], "windows":["INRIA/Natron-2.5.0/bin/Natron.exe", "Natron/bin/Natron.exe"], "suffixes":[".ntp"]},
}
SPEECH_URL="https://docs.kdenlive.org/en/effects_and_filters/speech_to_text.html"
LUT_URL="https://docs.kdenlive.org/en/effects_and_filters/video_effects/color_image_correction/applylut.html"


def settings_path(state_dir):
    return Path(state_dir) / "companions.json"


def load_settings(state_dir):
    try:
        value=json.loads(settings_path(state_dir).read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(state_dir, settings):
    from launcher_core import save_json
    save_json(settings_path(state_dir), settings)


def discover_tools(config=None):
    configured=(config or {}).get("paths", {})
    result={}
    for key, info in TOOLS.items():
        candidates=[]
        if configured.get(key):
            candidates.append(Path(configured[key]))
        for name in info["commands"]:
            found=shutil.which(name)
            if found:
                candidates.append(Path(found))
        if sys.platform == "win32":
            for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
                if os.environ.get(variable):
                    base=Path(os.environ[variable])
                    if variable == "LOCALAPPDATA":
                        base /= "Programs"
                    candidates.extend(base / relative for relative in info["windows"])
        result[key]=next((str(p.resolve()) for p in candidates if p.is_file()), None)
    return result


def native_bindings(config, hub_executable=None):
    """Return real [env] keys, leaving unavailable tools entirely untouched."""
    found=discover_tools(config)
    bindings={info["setting"]:found[key] for key, info in TOOLS.items() if info.get("setting") and found[key]}
    if config.get("video_hub", True) and hub_executable and Path(hub_executable).is_file():
        bindings["defaultvideoapp"]=str(Path(hub_executable).resolve())
    return bindings


def configure_native(rc, config, hub_executable=None, previous_bindings=None):
    if not config.get("enabled", True):
        return {}
    import patcher
    parser=configparser.ConfigParser(interpolation=None, strict=False); parser.optionxform=str
    parser.read(rc, encoding="utf-8")
    applied={}
    if not parser.has_section("env"):
        parser.add_section("env")
    for key, path in native_bindings(config, hub_executable).items():
        current=parser.get("env", key, fallback="").strip()
        previous=(previous_bindings or {}).get(key)
        owned=previous is not None and current == previous.replace("\\", "\\\\")
        if config.get("replace_existing", False) or not current or owned:
            # KConfig escapes backslashes in string values. Qt receives an actual path,
            # never a shell command or a string containing extra arguments.
            parser.set("env", key, path.replace("\\", "\\\\")); applied[key]=path
    if applied:
        import io
        out=io.StringIO(); parser.write(out)
        patcher.write_text_atomic(Path(rc), out.getvalue())
    return applied


def tool_command(tool, executable, media=None):
    if tool == "autoeditor":
        raise ValueError("Use Create rough cut to choose output and review parameters.")
    if tool not in TOOLS or not Path(executable).is_file():
        raise ValueError("Select an installed companion executable first.")
    command=[str(Path(executable).resolve())]
    if media:
        path=Path(media).expanduser().resolve()
        if not path.is_file():
            raise ValueError("The selected media file no longer exists.")
        if path.suffix.lower() in TOOLS[tool]["suffixes"]:
            command.append(str(path))
    return command


def transform_rgb(rgb, exposure=0., contrast=1., saturation=1., warmth=0.):
    values=(exposure, contrast, saturation, warmth, *rgb)
    if not all(math.isfinite(x) for x in values):
        raise ValueError("Color values must be finite.")
    if not (-2 <= exposure <= 2 and .5 <= contrast <= 1.5 and 0 <= saturation <= 2 and -.5 <= warmth <= .5):
        raise ValueError("Creative look controls are outside supported limits.")
    r,g,b=[(v * 2**exposure - .5) * contrast + .5 for v in rgb]
    r *= 2**warmth; b *= 2**(-warmth)
    luma=.2126*r + .7152*g + .0722*b
    return tuple(min(1., max(0., luma+(value-luma)*saturation)) for value in (r,g,b))


def write_cube(path, size=17, **controls):
    if size not in (17, 33):
        raise ValueError("Use a 17 or 33 point cube.")
    import patcher
    lines=['TITLE "Kremiere Creative Look"', '# Display-referred RGB creative transform; not log/HDR conversion.', f'LUT_3D_SIZE {size}', 'DOMAIN_MIN 0.0 0.0 0.0', 'DOMAIN_MAX 1.0 1.0 1.0']
    for blue in range(size):
        for green in range(size):
            for red in range(size):
                values=transform_rgb((red/(size-1), green/(size-1), blue/(size-1)), **controls)
                lines.append(' '.join(f'{v:.8f}' for v in values))
    patcher.write_text_atomic(Path(path), '\n'.join(lines)+'\n')
    return size**3


def show_tool_setup(parent, state_dir):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    window=tk.Toplevel(parent); window.title("Companion workflows")
    window.geometry("920x630")
    config=load_settings(state_dir); found=discover_tools(config); paths={}
    body=ttk.Frame(window, padding=18); body.pack(fill="both", expand=True)
    ttk.Label(body, text="Connect optional tools through Kdenlive’s native Edit Clip and animation commands.", wraplength=860).pack(anchor="w", pady=(0, 10))
    for key, info in TOOLS.items():
        row=ttk.Frame(body); row.pack(fill="x", pady=5)
        ttk.Label(row, text=info["name"], width=15).pack(side="left")
        value=tk.StringVar(value=found[key] or ""); paths[key]=value
        ttk.Entry(row, textvariable=value).pack(side="left", fill="x", expand=True)
        def browse(variable=value):
            chosen=filedialog.askopenfilename(parent=window, title="Select companion executable")
            if chosen:
                variable.set(chosen)
        ttk.Button(row, text="Browse", command=browse).pack(side="left", padx=5)
        ttk.Button(row, text="Website", command=lambda url=info["url"]:webbrowser.open(url)).pack(side="left")
    enabled=tk.BooleanVar(value=config.get("enabled", True))
    hub=tk.BooleanVar(value=config.get("video_hub", True))
    replace=tk.BooleanVar(value=config.get("replace_existing", False))
    ttk.Checkbutton(body, text="Connect available tools when applying the patch", variable=enabled).pack(anchor="w", pady=(12, 0))
    ttk.Checkbutton(body, text="Use Kremiere Workflow Hub for video Edit Clip (packaged launcher)", variable=hub).pack(anchor="w")
    ttk.Checkbutton(body, text="Replace my existing external-editor choices", variable=replace).pack(anchor="w")
    ttk.Label(body, text="Existing choices are preserved by default. Saving here stores preferences; Back up & patch applies them. No tools or speech models are downloaded.", wraplength=850).pack(anchor="w", pady=10)
    def save():
        for value in paths.values():
            if value.get() and not Path(value.get()).is_file():
                messagebox.showerror("Missing tool", "A selected executable does not exist.", parent=window); return
        save_settings(state_dir, {"enabled":enabled.get(), "video_hub":hub.get(), "replace_existing":replace.get(), "paths":{key:value.get() for key,value in paths.items() if value.get()}})
        window.destroy()
    ttk.Button(body, text="Save companion preferences", command=save).pack(anchor="e")


def show_hub(root, state_dir, media=None):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    root.title("Kremiere Workflow Hub"); root.geometry(f"900x{min(740, root.winfo_screenheight()-100)}")
    canvas=tk.Canvas(root, bg="#1d1d1d", highlightthickness=0)
    scroll=ttk.Scrollbar(root, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set); scroll.pack(side="right", fill="y"); canvas.pack(side="left", fill="both", expand=True)
    frame=ttk.Frame(canvas, padding=24)
    item=canvas.create_window((0,0), window=frame, anchor="nw")
    frame.bind("<Configure>", lambda _:canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda event:canvas.itemconfigure(item, width=event.width))
    root.bind("<MouseWheel>", lambda event:canvas.yview_scroll(int(-event.delta/120), "units"))
    root.bind("<Button-4>", lambda _:canvas.yview_scroll(-1, "units"))
    root.bind("<Button-5>", lambda _:canvas.yview_scroll(1, "units"))
    ttk.Label(frame, text="Companion workflows", style="Title.TLabel").pack(anchor="w")
    selected=tk.StringVar(value=str(Path(media).resolve()) if media else "")
    row=ttk.Frame(frame); row.pack(fill="x", pady=12)
    ttk.Entry(row, textvariable=selected).pack(side="left", fill="x", expand=True)
    def choose():
        value=filedialog.askopenfilename(parent=root)
        if value:
            selected.set(value)
    ttk.Button(row, text="Choose media", command=choose).pack(side="left", padx=6)
    ttk.Label(frame, text="A round trip uses source media, not the current timeline selection or its effects. Save a new render and import it back into Kdenlive. Animation editing uses the native .rawr integration.", wraplength=830).pack(anchor="w", pady=(0, 12))
    from workflow_recipes import show_recipe_panel
    show_recipe_panel(frame, root, selected.set)
    tools_frame=ttk.Frame(frame); tools_frame.pack(fill="x")
    def refresh():
        for widget in tools_frame.winfo_children():
            widget.destroy()
        found=discover_tools(load_settings(state_dir))
        for key, info in TOOLS.items():
            row=ttk.Frame(tools_frame); row.pack(fill="x", pady=4)
            ttk.Label(row, text=info["name"], width=15).pack(side="left")
            ttk.Label(row, text=info["role"], width=44).pack(side="left")
            if found[key]:
                def launch(tool=key, exe=found[key]):
                    try:
                        if tool == "autoeditor":
                            from roughcut import show_roughcut
                            show_roughcut(root, exe, selected.get() or None)
                        else:
                            from processes import spawn_external
                            spawn_external(tool_command(tool, exe, selected.get() or None), close_fds=True)
                    except (OSError, ValueError) as exc:
                        messagebox.showerror("Companion", str(exc), parent=root)
                ttk.Button(row, text="Create rough cut" if key == "autoeditor" else "Open tool", command=launch).pack(side="right")
            else:
                ttk.Button(row, text="Not installed — website", command=lambda url=info["url"]:webbrowser.open(url)).pack(side="right")
    refresh()
    from ffmpeg_tools import find_ffmpeg as _find_ffmpeg
    ttk.Label(frame, text=f"Media tools (FFmpeg) — loudness, silence trim, scene chapters, denoise, reframe: {_find_ffmpeg() or 'FFmpeg not found'}", font=("TkDefaultFont", 14)).pack(anchor="w", pady=(12, 4))
    def media_tools():
        from ffmpeg_tools import show_media_tools
        show_media_tools(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Open media tools", command=media_tools).pack(anchor="w", pady=6)
    def transcript_tools():
        from transcribe import show_transcript
        show_transcript(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Transcribe / captions panel", command=transcript_tools).pack(anchor="w", pady=2)
    def multicam_tools():
        from multicam import show_multicam_sync
        show_multicam_sync(root, None, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Multicam audio sync", command=multicam_tools).pack(anchor="w", pady=2)
    def color_presets():
        from color_presets import show_color_presets
        show_color_presets(root, None, selected.get() or None)
    ttk.Button(frame, text="Color presets (lift/gamma/gain)", command=color_presets).pack(anchor="w", pady=2)
    _job_store = {}
    def job_store():
        if "store" not in _job_store:
            from job_manager import JobStore
            _job_store["store"] = JobStore(Path(state_dir) / "jobs")
        return _job_store["store"]
    def render_queue():
        from render_queue import show_render_queue
        show_render_queue(root, job_store=job_store())
    ttk.Button(frame, text="Render queue (melt, background)", command=render_queue).pack(anchor="w", pady=2)
    def job_manager():
        from job_manager import show_job_manager
        show_job_manager(root, job_store())
    ttk.Button(frame, text="Job manager (durable status, logs, cancel)", command=job_manager).pack(anchor="w", pady=2)
    def broll_tools():
        from broll import show_broll
        show_broll(root, None, selected.get() or None)
    ttk.Button(frame, text="B-roll suggestions", command=broll_tools).pack(anchor="w", pady=2)
    def media_review():
        from media_review import show_media_review
        show_media_review(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Media QC and range search", command=media_review).pack(anchor="w", pady=2)
    def media_index():
        from media_index import show_media_index
        show_media_index(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Project media search (folder index)", command=media_index).pack(anchor="w", pady=2)
    def dialogue_duck():
        from audio_duck import show_audio_duck
        show_audio_duck(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Dialogue ducking (music WAV)", command=dialogue_duck).pack(anchor="w", pady=2)
    def music_fit():
        from music_fit import show_music_fit
        show_music_fit(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Fit music to duration", command=music_fit).pack(anchor="w", pady=2)
    def text_to_speech():
        from tts import show_tts
        show_tts(root, job_store=job_store())
    ttk.Button(frame, text="Text to speech (Piper WAV)", command=text_to_speech).pack(anchor="w", pady=2)
    def denoise_tools():
        from denoise import show_denoise
        show_denoise(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="RNNoise denoise (speech WAV)", command=denoise_tools).pack(anchor="w", pady=2)
    def media_kernel_slowmo():
        from kernel_panels import show_slowmo
        show_slowmo(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Optical-flow slow-mo (media kernel)", command=media_kernel_slowmo).pack(anchor="w", pady=2)
    def media_kernel_stabilize():
        from kernel_panels import show_stabilize
        show_stabilize(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Stabilize video (media kernel)", command=media_kernel_stabilize).pack(anchor="w", pady=2)
    def media_kernel_trackreframe():
        from kernel_panels import show_track_reframe
        show_track_reframe(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Tracked reframe (media kernel)", command=media_kernel_trackreframe).pack(anchor="w", pady=2)
    def media_kernel_canon_log3():
        from kernel_panels import show_canon_log3
        show_canon_log3(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Canon C-Log 3 to Rec.709 (media kernel)", command=media_kernel_canon_log3).pack(anchor="w", pady=2)
    def media_kernel_grade():
        from kernel_panels import show_grade
        show_grade(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Parametric grade (media kernel)", command=media_kernel_grade).pack(anchor="w", pady=2)
    def media_kernel_transition():
        from kernel_panels import show_transition
        show_transition(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Transitions (media kernel)", command=media_kernel_transition).pack(anchor="w", pady=2)
    def media_kernel_lowerthird():
        from kernel_panels import show_lowerthird
        show_lowerthird(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Lower third (media kernel)", command=media_kernel_lowerthird).pack(anchor="w", pady=2)
    def media_kernel_proxy():
        from kernel_panels import show_proxy
        show_proxy(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Optimised Media proxy (media kernel)", command=media_kernel_proxy).pack(anchor="w", pady=2)
    def transcript_cleanup():
        from transcript_cleanup import show_transcript_cleanup
        show_transcript_cleanup(root, selected.get() or None, job_store=job_store())
    ttk.Button(frame, text="Transcript cleanup (filler/pause cuts)", command=transcript_cleanup).pack(anchor="w", pady=2)
    controls={}
    ttk.Separator(frame).pack(fill="x", pady=14)
    ttk.Label(frame, text="Creative Look → .cube LUT", font=("TkDefaultFont", 14)).pack(anchor="w")
    for key, label, default in [("exposure","Exposure stops (-2…2)",0.),("contrast","Contrast (0.5…1.5)",1.),("saturation","Saturation (0…2)",1.),("warmth","Warm tint (-0.5…0.5)",0.)]:
        row=ttk.Frame(frame); row.pack(fill="x", pady=2)
        ttk.Label(row, text=label, width=30).pack(side="left")
        value=tk.StringVar(value=str(default)); controls[key]=value
        ttk.Entry(row, textvariable=value, width=12).pack(side="left")
    ttk.Label(frame, text="Small display-referred look builder, not Lumetri or a log/HDR color-management pipeline. Apply the saved file using Kdenlive’s native Apply LUT effect.", wraplength=830).pack(anchor="w", pady=8)
    def export():
        try:
            values={key:float(value.get()) for key,value in controls.items()}
            transform_rgb((.5,.5,.5), **values)
            target=filedialog.asksaveasfilename(parent=root, defaultextension=".cube", filetypes=[("3D LUT", "*.cube")])
            if target:
                write_cube(target, **values)
                messagebox.showinfo("Look saved", "In Kdenlive, add Apply LUT to a clip and choose the saved .cube file. This does not modify source media.", parent=root)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Creative Look", str(exc), parent=root)
    row=ttk.Frame(frame); row.pack(fill="x", pady=8)
    ttk.Button(row, text="Save creative LUT", command=export).pack(side="left")
    ttk.Button(row, text="Apply LUT guide", command=lambda:webbrowser.open(LUT_URL)).pack(side="left", padx=8)
    ttk.Button(row, text="Native transcript editing guide", command=lambda:webbrowser.open(SPEECH_URL)).pack(side="left")
    ttk.Label(frame, text="Captions and Graphics workspace: View → Speech Editor. Recognize speech, select transcript sections, then insert source ranges into the timeline. Models are configured in Kdenlive; this is not timeline-wide text deletion.", wraplength=830).pack(anchor="w", pady=8)
    row=ttk.Frame(frame); row.pack(fill="x")
    def setup():
        show_tool_setup(root, state_dir)
    ttk.Button(row, text="Configure companion paths", command=setup).pack(side="left")
    ttk.Button(row, text="Refresh tools", command=refresh).pack(side="left", padx=8)
