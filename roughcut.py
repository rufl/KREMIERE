"""Optional Auto-Editor CLI handoff into a separate Kdenlive project."""
from pathlib import Path
import json
import math
import subprocess
import tempfile
import xml.etree.ElementTree as ET


def prepare_job(executable, media, destination, threshold=.04, margin=.2):
    executable=Path(executable).expanduser().resolve()
    media=Path(media).expanduser().resolve(); destination=Path(destination).resolve()
    if not executable.is_file() or not media.is_file():
        raise ValueError("Select an installed Auto-Editor CLI and an existing source clip.")
    if media.suffix.lower() not in {".mp4", ".mov", ".mkv", ".mxf", ".avi", ".webm", ".mts", ".m2ts", ".wav", ".flac"}:
        raise ValueError("Choose a video or audio source for the rough cut.")
    if not destination.is_dir():
        raise ValueError("Choose an existing destination folder.")
    if not (math.isfinite(threshold) and 0<threshold<1 and math.isfinite(margin) and 0<=margin<=10):
        raise ValueError("Use a loudness threshold between 0 and 1 and a margin of 0-10 seconds.")
    folder=Path(tempfile.mkdtemp(prefix="kremiere-roughcut-",dir=destination))
    output=folder/"rough-cut.kdenlive"
    command=[str(executable),str(media),"--edit",f"audio:threshold={threshold:g}","--margin",f"{margin:g}s","--export","kdenlive","--output",str(output),"--no-open"]
    manifest={"source":str(media),"output":str(output),"command":command,"threshold":threshold,"margin_seconds":margin,"status":"prepared","kind":"source-loudness-roughcut"}
    write_manifest(folder,manifest)
    return folder,manifest


def write_manifest(folder, manifest):
    from patcher import write_text_atomic
    write_text_atomic(Path(folder)/"job.json",json.dumps(manifest,indent=2)+"\n")


def start_job(folder, manifest):
    from processes import spawn_external
    # The child owns its log handle; the parent does not accumulate unbounded output.
    with (Path(folder)/"auto-editor.log").open("wb") as log:
        process=spawn_external(manifest["command"],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,close_fds=True)
    manifest["status"]="running"; manifest["pid"]=process.pid
    write_manifest(folder,manifest)
    return process


def finish_job(folder, manifest, returncode):
    output=Path(manifest["output"])
    valid=False
    if returncode==0 and output.is_file():
        try: valid=ET.parse(output).getroot().tag=="mlt"
        except (OSError,ET.ParseError): pass
    manifest["returncode"]=returncode
    manifest["status"]="exported" if valid else "failed"
    write_manifest(folder,manifest)
    return valid


def show_roughcut(parent, executable, media):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    if not media:
        messagebox.showerror("Rough cut","Choose a source clip in the Hub first.",parent=parent); return
    window=tk.Toplevel(parent); window.title("Create editable rough cut")
    window.geometry("680x390")
    body=ttk.Frame(window,padding=20); body.pack(fill="both",expand=True)
    ttk.Label(body,text="Auto-Editor CLI > new Kdenlive project",style="Title.TLabel").pack(anchor="w")
    ttk.Label(body,text="Cuts low-loudness regions from the whole source. This is not word editing. A unique job folder holds the new project, log and parameters; your current sequence is not changed. Review pacing, sync and missing media before using the result.",wraplength=630).pack(anchor="w",pady=12)
    fields={}
    for key,label,default in [("threshold","Loudness threshold (0-1)","0.04"),("margin","Keep around speech (seconds)","0.2")]:
        row=ttk.Frame(body); row.pack(fill="x",pady=5)
        ttk.Label(row,text=label,width=34).pack(side="left")
        fields[key]=tk.StringVar(value=default); ttk.Entry(row,textvariable=fields[key],width=12).pack(side="left")
    status=tk.StringVar(value="Requires an installed Auto-Editor CLI with --export kdenlive support.")
    ttk.Label(body,textvariable=status,wraplength=630).pack(anchor="w",pady=12)
    def run():
        try:
            threshold=float(fields["threshold"].get()); margin=float(fields["margin"].get())
            if not (math.isfinite(threshold) and 0<threshold<1 and math.isfinite(margin) and 0<=margin<=10):
                raise ValueError("Use a threshold between 0 and 1 and a margin of 0-10 seconds.")
            destination=filedialog.askdirectory(parent=window,title="Choose folder for a new rough-cut job")
            if not destination: return
            folder,manifest=prepare_job(executable,media,destination,threshold,margin)
            process=start_job(folder,manifest)
            button.configure(state="disabled")
            status.set(f"Working in {folder}. Closing this window lets the external job continue; inspect its log/project afterwards.")
            def poll():
                code=process.poll()
                if code is None: window.after(300,poll); return
                button.configure(state="normal")
                try:
                    success=finish_job(folder,manifest,code)
                    status.set(f"{'Exported; open the new project separately in Kdenlive' if success else 'Failed; inspect auto-editor.log'}: {folder}")
                    if success:
                        messagebox.showinfo("Rough cut exported",f"Open this new project separately in Kdenlive:\n{manifest['output']}\n\nKeep the source media at its current path. Live Kdenlive acceptance is still required.",parent=window)
                except OSError as exc: status.set(str(exc))
            window.after(300,poll)
        except (OSError,ValueError) as exc:
            messagebox.showerror("Rough cut",str(exc),parent=window)
    button=ttk.Button(body,text="Create new rough-cut project",command=run); button.pack(anchor="e")
