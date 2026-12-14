#!/usr/bin/env python3
"""Kremiere desktop launcher. Build with build_exe.bat or run with Python 3.13."""
from __future__ import annotations

import argparse
import atexit
import base64
import os
import tempfile
import ctypes
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import webbrowser

import patcher
from launcher_core import (LauncherService, check_updates, detect_installations,
                           installed_version, native_profile, newer, is_kdenlive_executable, KDENLIVE_DOWNLOAD,
                           KREMIERE_RELEASES)


def resource_dir():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent))


def register_private_font():
    encoded = resource_dir() / "assets/fonts/SourceSans3-Regular.ttf.b64"
    if sys.platform != "win32" or not encoded.is_file():
        return
    # Transport encoding preserves the exact upstream font bytes and works on
    # source mounts that do not retain arbitrary binary assets.
    raw = base64.b64decode(encoded.read_text(encoding="ascii"), validate=True)
    fd, name = tempfile.mkstemp(prefix="kremiere-font-", suffix=".ttf")
    os.close(fd)
    local = Path(name); local.write_bytes(raw)
    add = ctypes.windll.gdi32.AddFontResourceExW
    add.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
    add.restype = ctypes.c_int
    add(str(local), 0x10, None)
    def cleanup():
        remove = ctypes.windll.gdi32.RemoveFontResourceExW
        remove.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
        remove(str(local), 0x10, None)
        local.unlink(missing_ok=True)
    atexit.register(cleanup)


class LauncherApp:
    def __init__(self, root, service=None, auto_start=True):
        import tkinter as tk
        from tkinter import ttk, font
        self.tk, self.ttk, self.root = tk, ttk, root
        self.service = service or LauncherService()
        self.events = queue.Queue(); self.busy = False
        self.current_version = None; self.buttons = []; self.changed_installation = False; self._auto_applied = False
        self.settings = self.service.state.get("preferences", {})
        active = self.service.state.get("active", {})
        profile = active.get("profile") or native_profile()
        root.title("Kremiere Launcher")
        self.window_width=min(980, root.winfo_screenwidth() - 70)
        self.window_height=min(780, root.winfo_screenheight() - 100)
        root.geometry(f"{self.window_width}x{self.window_height}")
        root.minsize(min(820, self.window_width), min(580, self.window_height))
        root.configure(bg="#1d1d1d")
        from theme import apply_theme
        family=apply_theme(root); self.font_family=family
        self.exe = tk.StringVar(value=self.service.state.get("preferred_exe", ""))
        self.rc = tk.StringVar(value=profile["rc"])
        self.data = tk.StringVar(value=profile["data"])
        self.gui = tk.StringVar(value=profile["gui"])
        self.backups = tk.StringVar(value=self.settings.get("backups", str(self.service.state_dir / "backups")))
        self.size = tk.StringVar(value=self.settings.get("screen_size", "1920x1080"))
        self.workspace = tk.StringVar(value=active.get("workspace", self.settings.get("workspace", "premiere_editing")))
        self.workspace_choices={"Editing":"premiere_editing", "Assembly":"premiere_assembly", "Effects":"premiere_effects", "Color":"premiere_color", "Audio":"premiere_audio", "Captions and Graphics":"premiere_text"}
        self.workspace_label=tk.StringVar(value=next((label for label,wid in self.workspace_choices.items() if wid==self.workspace.get()),"Editing"))
        self.full_copy = tk.BooleanVar(value=self.settings.get("full_backup", sys.platform == "win32"))
        self.breeze = tk.BooleanVar(value=self.settings.get("breeze", True))
        self.neutral_theme = tk.BooleanVar(value=self.settings.get("neutral_theme", True))
        self.mode_bar = tk.BooleanVar(value=self.settings.get("premiere_mode_bar", True))
        self.auto_updates = tk.BooleanVar(value=self.settings.get("auto_updates", True))
        self.advanced = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Detecting Kdenlive…" if auto_start else "Ready")
        self.patch_status = tk.StringVar(value="")
        self.update_status = tk.StringVar(value="Updates have not been checked this session.")
        self._build()
        self.refresh_patch_status()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)
        if auto_start:
            root.after(150, self.detect)
        root.after(24 * 60 * 60 * 1000, self.periodic_updates)

    def _build(self):
        tk, ttk = self.tk, self.ttk
        self.canvas=tk.Canvas(self.root, bg="#1d1d1d", highlightthickness=0)
        scroll=ttk.Scrollbar(self.root, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y"); self.canvas.pack(side="left", fill="both", expand=True)
        outer = ttk.Frame(self.canvas, padding=(28, 22))
        window=self.canvas.create_window((0, 0), window=outer, anchor="nw")
        outer.bind("<Configure>", lambda _:self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda event:self.canvas.itemconfigure(window, width=event.width))
        self.root.bind("<MouseWheel>", lambda event:self.canvas.yview_scroll(int(-event.delta / 120), "units"))
        self.root.bind("<Button-4>", lambda _:self.canvas.yview_scroll(-1, "units"))
        self.root.bind("<Button-5>", lambda _:self.canvas.yview_scroll(1, "units"))
        ttk.Label(outer, text="Kremiere", style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Back up. Apply your editing workspace. Restore whenever you need.", style="Muted.TLabel").pack(anchor="w", pady=(2, 15))
        ttk.Label(outer, textvariable=self.status, style="Status.TLabel", wraplength=890).pack(anchor="w", pady=(0, 5))
        self.progress=ttk.Progressbar(outer, mode="indeterminate")
        self.progress.pack(fill="x", pady=(0, 8))
        row=ttk.Frame(outer); row.pack(fill="x", pady=(3, 10))
        ttk.Entry(row, textvariable=self.exe).pack(side="left", fill="x", expand=True)
        self.button(row, "Browse…", self.browse_exe).pack(side="left", padx=(8, 0))
        self.button(row, "Detect", self.detect).pack(side="left", padx=(8, 0))
        ttk.Label(outer, textvariable=self.patch_status, wraplength=890).pack(anchor="w", pady=(0, 12))
        options=ttk.Frame(outer); options.pack(fill="x")
        ttk.Label(options, text="Reference screen size").pack(side="left")
        ttk.Entry(options, textvariable=self.size, width=15).pack(side="left", padx=(12, 0))
        ttk.Label(options, text="logical pixels", style="Muted.TLabel").pack(side="left", padx=10)
        workspaces=ttk.Frame(outer); workspaces.pack(fill="x", pady=(8, 0))
        ttk.Label(workspaces, text="Start workspace").pack(side="left")
        self.workspace_chooser=ttk.Combobox(workspaces, textvariable=self.workspace_label, values=list(self.workspace_choices), state="readonly", width=20)
        self.workspace_chooser.pack(side="left", padx=12)
        self.workspace_chooser.bind("<<ComboboxSelected>>", lambda _:self.workspace.set(self.workspace_choices[self.workspace_label.get()]))
        self.button(workspaces, "Preview changes", self.preview_changes).pack(side="left")
        self.button(workspaces, "Companion tools", self.companion_setup).pack(side="left", padx=8)
        ttk.Checkbutton(outer, text="Keep a full installation copy as well as a settings backup", variable=self.full_copy).pack(anchor="w", pady=(10, 4))
        ttk.Checkbutton(outer, text="Use Kdenlive’s native Breeze icons with dark-theme colors", variable=self.breeze).pack(anchor="w")
        ttk.Checkbutton(outer, text="Dark skin: native color scheme, monitor surround and timeline clip colors (your own colors are kept)", variable=self.neutral_theme).pack(anchor="w", pady=(4, 0))
        ttk.Checkbutton(outer, text="Optional Premiere top rail: Home (house icon) / Import / Edit / Export (reuses native Kdenlive actions; the vertical Tool Bar left of the timeline tracks is always shown)", variable=self.mode_bar).pack(anchor="w", pady=(4, 0))
        ttk.Checkbutton(outer, text="Check for Kdenlive and Kremiere updates when this launcher opens", variable=self.auto_updates).pack(anchor="w", pady=(4, 8))
        ttk.Checkbutton(outer, text="Show configuration and backup paths", variable=self.advanced, command=self.toggle_advanced).pack(anchor="w")
        self.path_frame=ttk.Frame(outer)
        for title, variable, kind in [("Settings file", self.rc, "file"), ("Layout/data folder", self.data, "dir"), ("KXMLGUI folder", self.gui, "dir"), ("Backup folder", self.backups, "dir")]:
            row=ttk.Frame(self.path_frame); row.pack(fill="x", pady=2)
            ttk.Label(row, text=title, width=20).pack(side="left")
            ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
            self.button(row, "…", lambda v=variable, k=kind: self.browse_path(v, k)).pack(side="left", padx=(6, 0))
        self.action_frame=ttk.Frame(outer); self.action_frame.pack(fill="x", pady=(18, 12))
        self.button(self.action_frame, "Back up & patch", self.apply_patch, "Primary.TButton").pack(side="left")
        self.button(self.action_frame, "Unpatch / restore settings", self.unpatch).pack(side="left", padx=8)
        self.button(self.action_frame, "Open Kdenlive", self.open_kdenlive).pack(side="left")
        updates=ttk.Frame(outer); updates.pack(fill="x", pady=(3, 8))
        ttk.Label(updates, textvariable=self.update_status, wraplength=610, style="Muted.TLabel").pack(side="left", fill="x", expand=True)
        self.button(updates, "Check updates", self.updates).pack(side="right")
        links=ttk.Frame(outer); links.pack(fill="x", pady=(0, 10))
        self.button(links, "Kdenlive downloads", lambda: webbrowser.open(KDENLIVE_DOWNLOAD)).pack(side="left")
        self.button(links, "Kremiere project", lambda: webbrowser.open("https://github.com/rufl/KREMIERE")).pack(side="left", padx=8)
        self.button(links, "Licenses", self.font_license).pack(side="left")
        self.button(links, "Workflow Hub", self.open_hub).pack(side="left", padx=8)
        ttk.Label(outer, text=f"Launcher font: {self.font_family} · Kremiere {patcher.PATCHER_VERSION} · Independent project", style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        self.log=tk.Text(outer, height=6, bg="#0e0e0e", fg="#c5cbd3", insertbackground="white", relief="flat", font=(self.font_family, 10), wrap="word", padx=10, pady=8)
        self.log.pack(fill="both", expand=True)
        self.log.configure(state="disabled")

    def button(self, parent, label, command, style="TButton"):
        button=self.ttk.Button(parent, text=label, command=command, style=style)
        self.buttons.append(button); return button

    def companion_setup(self):
        from workflows import show_tool_setup
        show_tool_setup(self.root, self.service.state_dir)

    def open_hub(self):
        from workflows import show_hub
        window=self.tk.Toplevel(self.root)
        show_hub(window, self.service.state_dir)

    def preview_changes(self):
        from launcher_core import managed_files
        from workflows import native_bindings, load_settings
        profile={"rc":self.rc.get(), "data":self.data.get(), "gui":self.gui.get()}
        window=self.tk.Toplevel(self.root); window.title("Kremiere — change preview")
        window.geometry("850x600")
        text=self.tk.Text(window, wrap="word", padx=18, pady=18, bg="#0e0e0e", fg="#d1d1d1", font=(self.font_family,11))
        text.pack(fill="both", expand=True)
        text.insert("end", "No files changed by this preview.\n\n")
        text.insert("end", f"Workspace: {self.workspace_label.get()}\nReference screen: {self.size.get()}\nSettings backup: mandatory\nInstallation copy: {self.full_copy.get()}\n\nManaged files (existing copies are saved first):\n")
        for path in managed_files(profile):
            text.insert("end", str(path) + "\n")
        hub=sys.executable if getattr(sys, "frozen", False) else None
        text.insert("end", "\nAvailable native companion bindings (existing choices preserved by default):\n")
        for key, path in native_bindings(load_settings(self.service.state_dir), hub).items():
            text.insert("end", key + " → " + path + "\n")
        import configparser
        parser=configparser.ConfigParser(interpolation=None,strict=False); parser.optionxform=str
        try:
            parser.read(profile["rc"],encoding="utf-8")
            plan=patcher.shortcut_plan(dict(parser.items("Shortcuts")) if parser.has_section("Shortcuts") else {})
            text.insert("end", "\nKeyboard review: "+plan["scope"]+"\n")
            for action,key in plan["changes"].items(): text.insert("end", f"{action}: {key}\n")
            for action,others in plan["skipped_conflicts"].items(): text.insert("end", f"Skipped {action}: key already used by {', '.join(others)}\n")
        except (OSError,configparser.Error) as exc:
            text.insert("end", "\nKeyboard review unavailable: "+str(exc)+"\n")
        text.insert("end", f"\nDark skin selected: {self.neutral_theme.get()}\n")
        text.insert("end", "\nModels and companion applications are never installed automatically. Source media is not rewritten.\n")
        text.configure(state="disabled")

    def font_license(self):
        window=self.tk.Toplevel(self.root); window.title("Kremiere — third-party licenses")
        window.geometry("780x590")
        choices={"Source Sans 3 — SIL OFL 1.1":resource_dir()/"assets/fonts/LICENSE.md"}
        folder=resource_dir()/"runtime-licenses"
        if not folder.is_dir(): folder=resource_dir()/"licenses"
        if folder.is_dir():
            choices.update({path.name:path for path in sorted(folder.iterdir()) if path.is_file()})
        value=self.tk.StringVar(value=next(iter(choices)))
        chooser=self.ttk.Combobox(window,textvariable=value,values=list(choices),state="readonly")
        chooser.pack(fill="x",padx=12,pady=10)
        text=self.tk.Text(window,wrap="word",padx=15,pady=15,bg="#0e0e0e",fg="#d1d1d1")
        text.pack(fill="both",expand=True)
        def display(_=None):
            path=choices[value.get()]
            text.configure(state="normal"); text.delete("1.0","end")
            text.insert("1.0",path.read_text(encoding="utf-8-sig",errors="replace") if path.is_file() else "License file missing; rebuild with its assets included.")
            text.configure(state="disabled")
        chooser.bind("<<ComboboxSelected>>",display); display()

    def toggle_advanced(self):
        if self.advanced.get():
            self.path_frame.pack(before=self.action_frame, fill="x", pady=(8, 0))
            self.root.geometry(f"{self.window_width}x{min(940, self.root.winfo_screenheight() - 100)}")
        else:
            self.path_frame.pack_forget(); self.root.geometry(f"{self.window_width}x{self.window_height}")

    def write_log(self, text):
        self.log.configure(state="normal"); self.log.insert("end", str(text) + "\n")
        self.log.see("end"); self.log.configure(state="disabled")

    def work(self, message, task, done=None):
        if self.busy:
            return
        self.busy=True; self.status.set(message); self.progress.start(12)
        for button in self.buttons:
            button.configure(state="disabled")
        def worker():
            try:
                self.events.put((True, task(), done))
            except Exception as exc:
                self.events.put((False, str(exc), None))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        from tkinter import messagebox
        try:
            ok, value, done = self.events.get_nowait()
        except queue.Empty:
            self.root.after(100, self.poll); return
        self.busy=False; self.progress.stop()
        for button in self.buttons:
            button.configure(state="normal")
        if ok:
            if done:
                done(value)
        else:
            self.status.set("Action did not complete. See details below.")
            self.write_log(value); messagebox.showerror("Kremiere", value, parent=self.root)
        self.refresh_patch_status(); self.root.after(100, self.poll)

    def preferences(self):
        return {"backups": self.backups.get(), "screen_size": self.size.get(), "full_backup": self.full_copy.get(), "breeze": self.breeze.get(), "neutral_theme": self.neutral_theme.get(), "premiere_mode_bar": self.mode_bar.get(), "auto_updates": self.auto_updates.get(), "workspace": self.workspace.get()}

    def refresh_patch_status(self):
        active=self.service.state.get("active")
        if active:
            warnings = []
            if self.changed_installation:
                warnings.append("Kdenlive changed since patching. Unpatch or reapply before launch.")
            if newer(patcher.PATCHER_VERSION, active["patcher_version"]):
                warnings.append("A newer Kremiere patch is installed locally; it applies automatically on detect.")
            if str((active.get("native_qml_patch") or {}).get("status", "")).startswith("blocked"):
                warnings.append("Embedded QML patch was not writable; run the launcher as administrator so it can retry.")
            self.patch_status.set(f"{active['status'].capitalize()} · Kdenlive {active['kdenlive_version']} · patch {active['patcher_version']}\nOriginal settings backup: {active['baseline']}" + ("\n" + " ".join(warnings) if warnings else ""))
        else:
            self.patch_status.set("No launcher patch is active. Your current settings become the restore baseline.")

    def browse_exe(self):
        from tkinter import filedialog
        chosen=filedialog.askopenfilename(title="Select Kdenlive executable", parent=self.root)
        if chosen:
            self.exe.set(chosen); self.detect()

    def browse_path(self, variable, kind):
        from tkinter import filedialog
        chosen=(filedialog.askopenfilename if kind == "file" else filedialog.askdirectory)(parent=self.root)
        if chosen:
            variable.set(chosen)

    def detect(self):
        preferred=self.exe.get()
        def task():
            found=detect_installations(preferred)
            if not found:
                return None
            exe=found[0]
            return exe, installed_version(exe), self.service.installation_changed(exe)
        def done(result):
            if result:
                exe, version, changed=result; self.exe.set(exe); self.current_version=version; self.changed_installation=changed
                if not self.service.state.get("active") and exe.lower().endswith(".appimage"):
                    candidate=Path(self.rc.get()).with_name("kdenlive-appimagerc")
                    if candidate.is_file():
                        self.rc.set(str(candidate))
                self.status.set(f"Kdenlive {version or '(version unavailable)'} detected." + (" Installation changed since patching; back up & patch again before launch." if changed else ""))
            else:
                self.status.set("Kdenlive was not found. Browse to a portable install or use Kdenlive downloads.")
            active = self.service.state.get("active") or {}
            qml_blocked = str((active.get("native_qml_patch") or {}).get("status", "")).startswith("blocked")
            if (result and active and not self._auto_applied and not changed
                    and (qml_blocked or newer(patcher.PATCHER_VERSION, active.get("patcher_version", "")))):
                self._auto_applied = True
                message = f"Kremiere {patcher.PATCHER_VERSION} patch needs applying (active patch {active.get('patcher_version')}); applying latest patch."
                self.status.set(message); self.write_log(message)
                self.apply_patch(); return
            if self.auto_updates.get():
                self.root.after(200, self.updates)
        self.work("Looking for Kdenlive…", task, done)

    def apply_patch(self):
        from tkinter import messagebox
        try:
            size=patcher.parse_screen_size(self.size.get())
        except argparse.ArgumentTypeError as exc:
            messagebox.showerror("Screen size", str(exc), parent=self.root); return
        exe=self.exe.get(); profile={"rc":self.rc.get(), "data":self.data.get(), "gui":self.gui.get()}
        full, breeze, backups=self.full_copy.get(), self.breeze.get(), self.backups.get()
        preferences=self.preferences()
        from workflows import load_settings
        companions=load_settings(self.service.state_dir)
        hub=str(Path(sys.executable).resolve()) if getattr(sys, "frozen", False) else None
        workspace=self.workspace.get()
        neutral_theme=self.neutral_theme.get()
        mode_bar=self.mode_bar.get()
        def task():
            record=self.service.patch(exe, profile, screen_size=size, full_backup=full, breeze=breeze, backups=backups, workspace=workspace, companion_config=companions, hub_executable=hub, neutral_theme=neutral_theme, mode_bar=mode_bar)
            self.service.update_metadata(preferences=preferences)
            return record
        def done(record):
            self.changed_installation=False
            self.status.set("Patch applied. Open Kdenlive to use the selected workspace.")
            self.write_log("Original settings saved: " + record["baseline"])
            if record["installation_copy"]:
                self.write_log("Installation copy: " + record["installation_copy"])
            self.write_log("Native layout loading still needs confirmation in the installed Kdenlive version.")
        self.work("Backing up and patching… Keep Kdenlive closed.", task, done)

    def unpatch(self):
        def done(safety):
            self.status.set("Original settings restored. Kdenlive is unpatched by this launcher.")
            self.write_log("Pre-restore safety copy: " + safety)
        self.work("Saving current settings and restoring the original backup…", self.service.unpatch, done)

    def open_kdenlive(self):
        from tkinter import messagebox
        exe=Path(self.exe.get())
        if not is_kdenlive_executable(exe):
            messagebox.showerror("Kdenlive", "Detect or select Kdenlive first.", parent=self.root); return
        if self.service.installation_changed(exe):
            messagebox.showwarning("Installation changed", "Kdenlive changed since this profile was patched. Unpatch or back up & patch again before launching it.", parent=self.root); return
        from processes import spawn_external
        env=dict(os.environ)
        profile=(self.service.state.get("active") or {}).get("profile") or {}
        data_dir=profile.get("data")
        if data_dir and (Path(data_dir)/"styles"/"kremiere.dll").is_file():
            existing=env.get("QT_PLUGIN_PATH","")
            env["QT_PLUGIN_PATH"]=str(Path(data_dir)/"styles")+(os.pathsep+existing if existing else "")
        qmlpatch=(self.service.state.get("active") or {}).get("native_qml_patch") or {}
        if qmlpatch.get("status") in ("applied", "already"):
            # Embedded QML patches are same-length edits: Qt's disk cache
            # (keyed on resource timestamp/size) keeps serving the stale
            # compiled QML. Bypass it so the patched resources load.
            env["QML_DISABLE_DISK_CACHE"]="1"
        spawn_external([str(exe)], close_fds=True, env=env)
        self.status.set("Opened Kdenlive.")

    def updates(self):
        version=self.current_version
        def task():
            report=check_updates(version)
            successful=self.service.state.get("last_successful_updates", {})
            for app in ("kdenlive", "kremiere"):
                if "error" not in report[app]:
                    successful[app]=dict(report[app], checked_utc=report["checked_utc"])
            self.service.update_metadata(updates=report, last_successful_updates=successful)
            return report
        def done(report):
            messages=[]; fresh=[]
            for app in ("kdenlive", "kremiere"):
                item=report[app]
                if "error" in item:
                    last=self.service.state.get("last_successful_updates", {}).get(app)
                    suffix=f"; last known {last['version']} ({last['checked_utc'][:10]})" if last else ""
                    messages.append(f"{app.capitalize()}: check unavailable{suffix}")
                    self.write_log(app + " update check: " + item["error"])
                    continue
                local=item.get("local")
                installed=f"installed {local}" if local else "installed version unknown"
                preview=" preview" if item.get("prerelease") else ""
                if item["newer"]:
                    message=f"New {app.capitalize()}{preview} version: {item['version']} ({installed})"
                    messages.append(message); fresh.append(message)
                else:
                    qualifier=" (source channel)" if item.get("channel") == "source" else ""
                    messages.append(f"{app.capitalize()} latest: {item['version']}{qualifier} ({installed})")
            self.update_status.set(" · ".join(messages))
            if fresh:
                self.status.set(f"{' · '.join(fresh)}. Nothing was installed automatically.")
            elif not self.exe.get():
                self.status.set("Kdenlive was not found. Browse to a portable install or use Kdenlive downloads.")
            else:
                self.status.set("Update check finished. No updates were installed.")
        self.work("Checking official update sources…", task, done)

    def periodic_updates(self):
        if self.auto_updates.get() and not self.busy:
            self.updates()
        self.root.after(24 * 60 * 60 * 1000, self.periodic_updates)

    def close(self):
        from tkinter import messagebox
        if self.busy:
            messagebox.showinfo("Operation running", "Wait for the current operation to finish before closing.", parent=self.root); return
        try:
            self.service.update_metadata(preferences=self.preferences(), preferred_exe=self.exe.get())
        except RuntimeError:
            pass  # Another launcher owns the lock; never overwrite its active transaction.
        self.root.destroy()


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "--kernel":
        from media_kernel import main as kernel_main
        return kernel_main(argv[1:])
    if argv and argv[0] == "--mcp":
        from mcp_server import main as mcp_main
        return mcp_main()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", nargs="?", help="source media sent by Kdenlive Edit Clip; opens the Workflow Hub")
    parser.add_argument("--workflows", action="store_true", help="open the companion Workflow Hub")
    parser.add_argument("--verify-workflows", action="store_true", help="initialize the Workflow Hub without launching companion tools")
    parser.add_argument("--install-desktop", action="store_true", help="install a user-local Linux application-menu entry for this launcher")
    parser.add_argument("--verify-ui", action="store_true", help="initialize the desktop UI without applying patches and report bundled font availability")
    parser.add_argument("--status", action="store_true", help="print detected installations and saved launcher state without opening a window")
    parser.add_argument("--check-updates", action="store_true", help="print official update information without opening a window")
    parser.add_argument("--apply-latest", action="store_true", help="apply the bundled patch with saved launcher preferences (no window); no-op when already current")
    parser.add_argument("--output", type=Path, help="write diagnostic JSON to this file (also works in the windowed executable)")
    args=parser.parse_args(argv)
    def report(value):
        if args.output:
            from launcher_core import save_json
            save_json(args.output, value)
        elif sys.stdout is not None:
            print(json.dumps(value, indent=2))
    if args.install_desktop:
        if not sys.platform.startswith("linux"):
            parser.error("--install-desktop is for Linux")
        from desktop import install_desktop
        command=[sys.executable] if getattr(sys, "frozen", False) else [sys.executable, str(Path(__file__).resolve())]
        report({"desktop_entry":str(install_desktop(command))}); return 0
    if args.status:
        service=LauncherService(); found=detect_installations(service.state.get("preferred_exe"))
        report({"patcher_version":patcher.PATCHER_VERSION, "installations":found, "profile":native_profile(), "state":service.state,
                "bundled_font":(resource_dir() / "assets/fonts/SourceSans3-Regular.ttf.b64").is_file(),
                "font_license":(resource_dir() / "assets/fonts/LICENSE.md").is_file()}); return 0
    if args.check_updates:
        found=detect_installations(); version=installed_version(found[0]) if found else None
        report(check_updates(version)); return 0
    if args.apply_latest:
        service=LauncherService()
        found=detect_installations(service.state.get("preferred_exe"))
        if not found:
            report({"patcher_version":patcher.PATCHER_VERSION, "status":"error", "error":"Kdenlive executable not found"}); return 1
        try:
            result=service.apply_latest(found[0], (service.state.get("active") or {}).get("profile"))
        except Exception as exc:
            report({"patcher_version":patcher.PATCHER_VERSION, "status":"error", "error":str(exc)}); return 1
        record=result["record"]
        report({"patcher_version":patcher.PATCHER_VERSION, "status":result["status"],
                "kdenlive_version":record.get("kdenlive_version"), "executable":record.get("executable"),
                "baseline":record.get("baseline"), "workspace":record.get("workspace")}); return 0
    try:
        import tkinter as tk
    except ImportError:
        print("Tkinter is required. Use the packaged Kremiere launcher or Python 3.13 with Tcl/Tk installed.", file=sys.stderr); return 1
    register_private_font()
    root=tk.Tk()
    if args.verify_ui or args.verify_workflows:
        root.withdraw()
        if args.verify_workflows:
            from theme import apply_theme
            from workflows import show_hub
            apply_theme(root); show_hub(root, LauncherService().state_dir, args.media)
            from workflow_recipes import RECIPES, write_lower_third
            import tempfile
            with tempfile.TemporaryDirectory(prefix="kremiere-svg-check-") as temp:
                svg=write_lower_third(Path(temp)/"title.svg", "Test & title", "Editable SVG")
                exported=svg.is_file()
            result={"patcher_version":patcher.PATCHER_VERSION, "workflow_hub_initialized":True,
                    "workflow_recipes":len(RECIPES), "svg_title_exported":exported}
        else:
            app=LauncherApp(root, auto_start=False)
            import configparser
            from native_appearance import SCHEME_NAME, scheme_text
            palette=configparser.ConfigParser(); palette.read_string(scheme_text())
            result={"patcher_version":patcher.PATCHER_VERSION, "gui_initialized":True, "native_palette":SCHEME_NAME, "native_palette_groups":len(palette.sections()),
                    "font_family":app.font_family, "font_license":(resource_dir() / "assets/fonts/LICENSE.md").is_file(),
                    "runtime_licenses":[path.name for path in (resource_dir()/"runtime-licenses").glob("*") if path.is_file()]}
        root.update(); report(result)
        for pending in root.tk.call("after", "info"):
            root.after_cancel(pending)
        root.destroy(); return 0
    if args.workflows or args.media:
        from theme import apply_theme
        from workflows import show_hub
        apply_theme(root)
        show_hub(root, LauncherService().state_dir, args.media)
    else:
        LauncherApp(root)
    root.mainloop(); return 0


if __name__ == "__main__":
    raise SystemExit(main())
