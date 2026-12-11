"""Task recipes and original SVG title assets for source-file round trips."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET

RECIPES = {
    "Color correction / grading": {
        "steps": "1. Use the Color workspace and native Effect Stack with scopes.\n2. Start with Exposure, White Balance, Lift/Gamma/Gain and Curves; add HSL Range as needed. Effect availability depends on your build.\n3. For camera-log conversion, generate a matching input/output .cube in LUTCalc, then choose it in Apply LUT. Keep technical conversion before the creative look.",
        "boundary": "LUTs do not carry masks, tracking or keyframes. This does not add a unified live color panel or validate an HDR display pipeline.",
        "links": [("Native color effects", "https://docs.kdenlive.org/en/effects_and_filters/video_effects/color_image_correction.html"), ("LUTCalc project", "https://github.com/cameramanben/LUTCalc")],
    },
    "Titles / motion graphics": {
        "steps": "1. Create an editable SVG lower third here, then import it above your footage.\n2. Use image Edit Clip to revise it in Inkscape; export a transparent PNG if your installed SVG renderer differs.\n3. For animation, use Project Bin > Create animation (.rawr). Edit the animation from the timeline to preview the underlying footage in Glaxnimate.",
        "boundary": "SVG is a still graphic. Native Transform/keyframes can animate it; .rawr handles vector animation. Neither provides .mogrt parameters or Dynamic Link.",
        "links": [("Glaxnimate round trip", "https://docs.kdenlive.org/en/titles_and_graphics/graphics_and_animations/glaxnimate.html"), ("Inkscape", "https://inkscape.org/")],
    },
    "Transcript cuts / captions": {
        "steps": "1. Configure Whisper/Vosk and a language model in Kdenlive, then open the Captions and Graphics workspace.\n2. Select a Project Bin clip and transcribe in Speech Editor. Select passages to insert ranges or create an edited sequence/playlist. Vosk also supports removing non-speech zones.\n3. Generate timeline captions with native speech recognition. Use Subtitle Edit for SRT/ASS/VTT correction, then import the result.",
        "boundary": "Source-transcript editing is already native. An external SRT supplies captions, not timeline edit decisions; deleting words does not ripple an existing assembled sequence.",
        "links": [("Speech Editor guide", "https://docs.kdenlive.org/en/effects_and_filters/speech_to_text.html"), ("Subtitle Edit", "https://github.com/SubtitleEdit/subtitleedit")],
    },
    "Automatic rough cut": {
        "steps": "1. Configure an installed Auto-Editor CLI in Companion tools.\n2. Choose a video/audio source, then Create rough cut. Review the loudness threshold and speech margin.\n3. Choose an output folder. The Hub requests a separate editable Kdenlive project and records a log plus job parameters. Open the new project separately and review every cut.",
        "boundary": "This cuts by loudness, not meaning or transcript text. It processes the whole source, not a selected timeline range. Older CLI builds may lack Kdenlive export; upstream binaries have their own licensing requirements.",
        "links": [("Auto-Editor CLI", "https://github.com/WyattBlue/auto-editor"), ("CLI reference", "https://auto-editor.com/ref/options")],
    },
    "Audio repair / cleanup": {
        "steps": "1. Use native audio effects/mixer for timeline adjustments.\n2. For detailed repair, prepare a separate audio file and open it in Audacity. Native audio Edit Clip can call the configured editor.\n3. Export a new WAV, import it, and check sync, length, sample rate and loudness before replacing anything.",
        "boundary": "The external editor receives the source file, not track automation, timeline edits or an Essential Sound-style mix state.",
        "links": [("Audacity manual", "https://manual.audacityteam.org/"), ("Default Apps setup", "https://docs.kdenlive.org/en/getting_started/configure_kdenlive/configuration_environment.html")],
    },
    "Stabilization / compositing": {
        "steps": "1. Open a supported camera clip in Gyroflow for gyro-based stabilization; usable motion metadata/profile is required.\n2. Export a new file and import it. Check crop, timing and audio sync.\n3. For node compositing, open Natron, add the source with a Read node, then render and import the output. Existing .ntp projects can be opened directly.",
        "boundary": "These are optional round trips, not a live replacement for timeline effects. Natron is a heavier tool; no automatic project or effect translation is performed.",
        "links": [("Gyroflow documentation", "https://docs.gyroflow.xyz/app/"), ("Natron documentation", "https://natron.readthedocs.io/")],
    },
    "Playback / interchange": {
        "steps": "1. Enable native proxies for difficult media; use timeline preview rendering for expensive effects.\n2. Use native transcode-to-edit-friendly-format for problematic source formats. Keep originals for final delivery.\n3. For editorial interchange, use File > OpenTimelineIO import/export and test a small sequence before a full handoff.",
        "boundary": "OTIO describes editorial structure; do not assume arbitrary effects, graphics, transitions or render settings survive. No direct .prproj or AAF conversion is added by the patch.",
        "links": [("Proxy / transcode commands", "https://docs.kdenlive.org/en/project_and_asset_management/project_bin/project_bin_use_context_menu.html"), ("OTIO import/export", "https://docs.kdenlive.org/en/user_interface/menu/file_menu.html")],
    },
    "Source / Program monitors": {
        "steps": "1. Clip Monitor is the source viewer; Project Monitor is the edited timeline viewer. Keep both visible in the Editing workspace.\n2. Set source in/out points in Clip Monitor and insert/overwrite into the timeline.\n3. Check monitor focus before playback and mark commands: native commands can target the focused monitor.",
        "boundary": "A companion viewer cannot share native playhead/focus/trim state through a filename-only call. Improving this requires Kdenlive UI/engine work rather than another player.",
        "links": [("Native monitor guide", "https://docs.kdenlive.org/en/user_interface/monitors.html"), ("Monitor commands", "https://docs.kdenlive.org/en/user_interface/menu/monitor_menu.html")],
    },
}


def lower_third_svg(name, detail="", accent="#5CC8B2"):
    """Return an original transparent 1080p graphic with editable SVG text."""
    name=name.strip(); detail=detail.strip()
    if not name or len(name)>48 or len(detail)>80:
        raise ValueError("Enter a name (1-48 characters) and a detail of at most 80 characters.")
    # Reject characters XML 1.0 cannot represent; ElementTree escapes all markup.
    if any(not (0x20<=ord(c)<=0xD7FF or 0xE000<=ord(c)<=0xFFFD or 0x10000<=ord(c)<=0x10FFFF) for c in name+detail):
        raise ValueError("Use single-line text without control characters.")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
        raise ValueError("Use a six-digit accent color such as #5CC8B2.")
    svg=ET.Element("svg", {"xmlns":"http://www.w3.org/2000/svg", "width":"1920", "height":"1080", "viewBox":"0 0 1920 1080"})
    ET.SubElement(svg,"title").text="Kremiere lower third"
    ET.SubElement(svg,"desc").text="Original editable graphic. Transparent outside the banner; system sans-serif font, no embedded font or external assets."
    ET.SubElement(svg,"rect",{"id":"banner", "x":"96", "y":"816", "width":"1728", "height":"156", "fill":"#202124"})
    ET.SubElement(svg,"rect",{"id":"accent", "x":"96", "y":"816", "width":"8", "height":"156", "fill":accent.upper()})
    group=ET.SubElement(svg,"g",{"font-family":"sans-serif", "fill":"#FFFFFF"})
    # Conservative single-line fit; Inkscape remains the full typography editor.
    ET.SubElement(group,"text",{"id":"name", "x":"136", "y":"880" if detail else "910", "font-size":f"{min(52, 1500/len(name)):.2f}", "font-weight":"bold"}).text=name
    if detail:
        ET.SubElement(group,"text",{"id":"detail", "x":"136", "y":"936", "font-size":f"{min(32, 1500/len(detail)):.2f}", "fill":"#DEE2E6"}).text=detail
    return '<?xml version="1.0" encoding="UTF-8"?>\n'+ET.tostring(svg,encoding="unicode")+'\n'


def write_lower_third(path, name, detail="", accent="#5CC8B2"):
    from patcher import write_text_atomic
    path=Path(path)
    if path.suffix.lower()!=".svg":
        raise ValueError("Save the lower third as an .svg file.")
    payload=lower_third_svg(name,detail,accent)
    write_text_atomic(path,payload)
    return path


def show_title_builder(parent, on_created):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, colorchooser
    window=tk.Toplevel(parent); window.title("Create editable lower third")
    window.geometry("650x340")
    body=ttk.Frame(window,padding=20); body.pack(fill="both",expand=True)
    fields={}
    for key,label,default in [("name","Name / heading","Your name"),("detail","Role / detail","Your role"),("accent","Accent color","#5CC8B2")]:
        row=ttk.Frame(body); row.pack(fill="x",pady=6)
        ttk.Label(row,text=label,width=18).pack(side="left")
        fields[key]=tk.StringVar(value=default)
        ttk.Entry(row,textvariable=fields[key]).pack(side="left",fill="x",expand=True)
    def pick_color():
        value=colorchooser.askcolor(parent=window,title="Accent color")[1]
        if value: fields["accent"].set(value)
    ttk.Button(body,text="Choose accent",command=pick_color).pack(anchor="w")
    ttk.Label(body,text="Transparent 1920 x 1080 SVG with editable text. Import above footage, use native Transform/keyframes for simple motion, or Edit Clip in Inkscape. Font appearance depends on the system.",wraplength=600).pack(anchor="w",pady=12)
    def save():
        try:
            values={key:value.get() for key,value in fields.items()}
            lower_third_svg(**values)
            target=filedialog.asksaveasfilename(parent=window,defaultextension=".svg",initialfile="lower-third.svg",filetypes=[("SVG graphic","*.svg")])
            if target:
                write_lower_third(target,**values); on_created(str(Path(target).resolve()))
                messagebox.showinfo("Lower third saved","Import this SVG above your footage in Kdenlive. It is now the selected file in the Hub; Open Inkscape to refine it. For motion graphics, use native Create animation with Glaxnimate.",parent=window)
                window.destroy()
        except (ValueError,OSError) as exc:
            messagebox.showerror("Lower third",str(exc),parent=window)
    ttk.Button(body,text="Save editable SVG",command=save).pack(anchor="e")


def show_recipe_panel(parent, root, on_created):
    import tkinter as tk
    from tkinter import ttk
    import webbrowser
    box=ttk.LabelFrame(parent,text="Choose a workflow",padding=12); box.pack(fill="x",pady=(0,12))
    choice=tk.StringVar(value=next(iter(RECIPES)))
    selector=ttk.Combobox(box,textvariable=choice,values=list(RECIPES),state="readonly")
    selector.pack(fill="x")
    steps=ttk.Label(box,wraplength=780,justify="left"); steps.pack(anchor="w",pady=8)
    boundary=ttk.Label(box,wraplength=780,justify="left",style="Muted.TLabel"); boundary.pack(anchor="w",pady=(0,8))
    links=ttk.Frame(box); links.pack(fill="x")
    def update(_=None):
        recipe=RECIPES[choice.get()]; steps.configure(text=recipe["steps"]); boundary.configure(text=recipe["boundary"])
        for child in links.winfo_children(): child.destroy()
        for label,url in recipe["links"]:
            ttk.Button(links,text=label,command=lambda url=url:webbrowser.open(url)).pack(side="left",padx=(0,6))
        if choice.get()=="Titles / motion graphics":
            ttk.Button(links,text="Create lower third",command=lambda:show_title_builder(root,on_created)).pack(side="left")
    selector.bind("<<ComboboxSelected>>",update); update()
    return selector
