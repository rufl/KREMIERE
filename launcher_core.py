"""Native launcher services. No GUI dependency; patch only user configuration."""
from __future__ import annotations

import configparser
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import patcher

KDENLIVE_DOWNLOAD = "https://kdenlive.org/download/"
KREMIERE_RELEASES = "https://github.com/rufl/KREMIERE/releases"
# Releases list (not /latest): published Kremiere releases may be prereleases
# ("Preview"), which /releases/latest never returns.
KREMIERE_RELEASES_API = "https://api.github.com/repos/rufl/KREMIERE/releases?per_page=20"
KREMIERE_LATEST = "https://api.github.com/repos/rufl/KREMIERE/releases/latest"
KREMIERE_SOURCE = "https://raw.githubusercontent.com/rufl/KREMIERE/main/patcher.py"
_MUTATION_LOCK = threading.Lock()


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def version_tuple(value):
    # Stable versions only: prereleases must never be advertised as stable.
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(value).strip())
    return tuple(map(int, match.groups())) if match else None


def _numeric_tuple(value):
    # Leading numeric triple of any version string (beta suffix tolerated),
    # for comparing an installed beta against stable releases.
    match = re.match(r"v?(\d+)\.(\d+)\.(\d+)", str(value).strip())
    return tuple(map(int, match.groups())) if match else None


def newer(remote, local):
    a, b = version_tuple(remote), _numeric_tuple(local)
    return a is not None and b is not None and a > b


def default_state_dir():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "Kremiere"
    return Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "kremiere"


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is None else default


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    patcher.write_text_atomic(path, json.dumps(value, indent=2) + "\n")


def native_profile(platform=None, environ=None, home=None):
    platform, env, home = platform or sys.platform, os.environ if environ is None else environ, Path(home or Path.home())
    if platform == "win32":
        local = Path(env.get("LOCALAPPDATA", home / "AppData/Local"))
        data, rc, gui_base = local / "kdenlive", local / "kdenliverc", local
    elif platform == "darwin":
        data = home / "Library/Application Support/kdenlive"
        rc, gui_base = home / "Library/Preferences/kdenliverc", data.parent
    else:
        data = Path(env.get("XDG_DATA_HOME", home / ".local/share")) / "kdenlive"
        rc = Path(env.get("XDG_CONFIG_HOME", home / ".config")) / "kdenliverc"
        gui_base = data.parent
    # Honor an existing Qt6 override, otherwise the documented Qt5 user location.
    gui = next((gui_base / name / "kdenlive" for name in ("kxmlgui6", "kxmlgui5")
                if (gui_base / name / "kdenlive/kdenliveui.rc").is_file()),
               gui_base / "kxmlgui5/kdenlive")
    return {"rc": str(rc), "data": str(data), "gui": str(gui)}


def _registry_paths():
    if sys.platform != "win32":
        return []
    import winreg
    paths = []
    key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as parent:
                    for i in range(winreg.QueryInfoKey(parent)[0]):
                        try:
                            with winreg.OpenKey(parent, winreg.EnumKey(parent, i)) as item:
                                name = winreg.QueryValueEx(item, "DisplayName")[0]
                                if "kdenlive" not in name.lower():
                                    continue
                                try:
                                    folder = Path(winreg.QueryValueEx(item, "InstallLocation")[0])
                                    paths.extend([folder / "bin/kdenlive.exe", folder / "kdenlive.exe"])
                                except OSError:
                                    pass
                                try:
                                    icon = winreg.QueryValueEx(item, "DisplayIcon")[0]
                                    icon = re.sub(r",\s*-?\d+$", "", icon).strip('"')
                                    paths.append(Path(icon))
                                except OSError:
                                    pass
                        except OSError:
                            continue
            except OSError:
                continue
    return paths


def is_kdenlive_executable(path):
    p = Path(path)
    name = p.name.lower()
    return p.is_file() and (name in ("kdenlive", "kdenlive.exe") or ("kdenlive" in name and name.endswith(".appimage")))


def detect_installations(preferred=None):
    candidates = [Path(preferred)] if preferred else []
    if os.environ.get("KDENLIVE_EXE"):
        candidates.append(Path(os.environ["KDENLIVE_EXE"]))
    found = shutil.which("kdenlive")
    if found:
        candidates.append(Path(found))
    candidates.extend(_registry_paths())
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if os.environ.get(variable):
            base = Path(os.environ[variable])
            if variable == "LOCALAPPDATA":
                base /= "Programs"
            candidates.extend([base / "kdenlive/bin/kdenlive.exe", base / "kdenlive/kdenlive.exe"])
    candidates.extend([Path("/Applications/kdenlive.app/Contents/MacOS/kdenlive"),
                       Path.home() / "Applications/kdenlive.app/Contents/MacOS/kdenlive"])
    out = []
    for p in candidates:
        if is_kdenlive_executable(p):
            resolved = str(p.resolve())
            if resolved not in out:
                out.append(resolved)
    return out


def quiet_run(args, **kwargs):
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    from processes import run_external
    return run_external(args, capture_output=True, text=True, timeout=8,
                          creationflags=flags, **kwargs)


def installed_version(executable):
    env = dict(os.environ)
    if sys.platform != "win32":
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        result = quiet_run([str(executable), "--version"], env=env)
        match = re.search(r"kdenlive\s+(\d+\.\d+\.\d+(?:[-\w.]*)?)", result.stdout + result.stderr, re.I)
        return match.group(1) if result.returncode == 0 and match else None
    except (OSError, subprocess.SubprocessError):
        return None


def kdenlive_running():
    if sys.platform == "win32":
        result = quiet_run(["tasklist", "/FI", "IMAGENAME eq kdenlive.exe", "/FO", "CSV", "/NH"])
        if result.returncode:
            raise RuntimeError("Cannot check running applications; close Kdenlive and retry.")
        return any(row and row[0].lower() == "kdenlive.exe" for row in csv.reader(io.StringIO(result.stdout)))
    result = quiet_run(["pgrep", "-x", "kdenlive"])
    if result.returncode not in (0, 1):
        raise RuntimeError("Cannot check whether Kdenlive is running.")
    return result.returncode == 0


def fingerprint(executable):
    p = Path(executable)
    return {"path": str(p.resolve()), "sha256": file_hash(p)}


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def installation_root(executable):
    exe = Path(executable).resolve()
    root = exe.parent.parent if exe.parent.name.lower() == "bin" else exe.parent
    # Never infer a backup root such as /usr/bin, Downloads or an entire drive.
    if "kdenlive" not in root.name.lower() or not (root / "share").is_dir():
        raise RuntimeError("Full installation backup needs a recognized Kdenlive folder containing share/. You can use settings-only backup for other packages.")
    return root


def copy_installation(executable, backups):
    root, backups = installation_root(executable), Path(backups).resolve()
    if backups.is_relative_to(root):
        raise RuntimeError("Installation backups must be outside the installation folder.")
    backups.mkdir(parents=True, exist_ok=True)
    identity = fingerprint(executable)
    location = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:8]
    dest = backups / ("installation-" + identity["sha256"][:12] + "-" + location)
    manifest_path = dest / "installation-backup.json"
    if manifest_path.is_file() and read_json(manifest_path).get("executable") == identity:
        return dest
    if dest.exists():
        raise RuntimeError("An incomplete installation backup exists; choose a different backup folder.")
    size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    if shutil.disk_usage(backups).free < size + 32 * 1024 * 1024:
        raise RuntimeError("Not enough space for the installation backup. Choose another backup folder.")
    partial = Path(tempfile.mkdtemp(prefix="installation-pending-", dir=backups))
    # Keep partial copies for diagnosis on failure; no patching occurs on failure.
    shutil.copytree(root, partial / "files", symlinks=True)
    relative_exe = Path(executable).resolve().relative_to(root)
    if file_hash(partial / "files" / relative_exe) != identity["sha256"]:
        raise RuntimeError("Installation changed during backup; close Kdenlive/updater and retry.")
    save_json(partial / "installation-backup.json", {"created_utc": utc_now(), "source": str(root), "executable": identity})
    partial.rename(dest)
    return dest


def managed_files(profile):
    data, gui, rc = (Path(profile[k]).resolve() for k in ("data", "gui", "rc"))
    paths = [rc, data / "shortcuts.xml", gui / "kdenliveui.rc", gui / "menubar.xml", data / "premiere_shortcuts.json"]
    paths += [data / "layouts" / (d["id"] + ".json") for d in patcher.LAYOUTS]
    paths += [data / "layouts" / (wid + "_kddock.json") for wid in patcher.REAL_LAYOUTS]
    paths += [data / "themes" / name for name in ("premiere.kxmltheme", "premiere_light.kxmltheme", "premiere_black.kxmltheme")]
    from native_appearance import scheme_path, previous_scheme_path, kdeglobals_path
    paths.append(scheme_path(profile))
    paths.append(previous_scheme_path(profile))
    paths.append(kdeglobals_path(profile))
    return list(dict.fromkeys(paths))


def validate_profile(profile):
    profile = {key: str(Path(profile[key]).expanduser().absolute()) for key in ("rc", "data", "gui")}
    rc, data, gui = (Path(profile[k]) for k in ("rc", "data", "gui"))
    if rc.name not in ("kdenliverc", "kdenlive-appimagerc") or not rc.is_file():
        raise RuntimeError("Select the real kdenliverc file. Run Kdenlive once if it has not created settings yet.")
    if data.resolve() == gui.resolve() or data.resolve() == rc.parent.resolve():
        raise RuntimeError("Settings file, data folder and KXMLGUI folder must be separate locations.")
    for value in profile.values():
        path = Path(value)
        if path.resolve() != path:
            raise RuntimeError("Symbolic-link profiles are not supported; choose the real native paths.")
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.read(rc, encoding="utf-8")  # Refuse malformed settings before any backup/patch.
    raw_targets = [rc, data / "shortcuts.xml", gui / "kdenliveui.rc", gui / "menubar.xml",
                   data / "premiere_shortcuts.json", data / "layouts", data / "themes"]
    from native_appearance import scheme_path
    raw_targets.append(scheme_path(profile).parent)
    if any(path.is_symlink() for path in raw_targets):
        raise RuntimeError("Symbolic-link patch targets are not supported.")
    for target in managed_files(profile):
        if target.is_symlink() or target.is_dir():
            raise RuntimeError(f"Expected a file, found a folder: {target}")
    return profile


def snapshot(profile, backups, label):
    dest = Path(tempfile.mkdtemp(prefix=label + "-", dir=backups))
    entries = []
    for index, target in enumerate(managed_files(profile)):
        entry = {"target": str(target), "existed": target.is_file()}
        if entry["existed"]:
            name = f"{index:03d}.bin"
            shutil.copy2(target, dest / name)
            entry.update(file=name, sha256=file_hash(dest / name))
        entries.append(entry)
    save_json(dest / "snapshot.json", {"format_version":2, "created_utc": utc_now(), "profile": profile, "entries": entries})
    return dest


def checked_snapshot(dest, profile, allow_legacy=False):
    dest=Path(dest).resolve()
    manifest=read_json(dest/"snapshot.json")
    allowed={str(p) for p in managed_files(profile)}
    from native_appearance import scheme_path, legacy_scheme_path, previous_scheme_path, kdeglobals_path
    scheme=str(scheme_path(profile)); legacy_scheme=str(legacy_scheme_path(profile)); previous_scheme=str(previous_scheme_path(profile))
    kglob=str(kdeglobals_path(profile).resolve())
    allowed={str(p) for p in managed_files(profile)}
    legacy_no_scheme=allowed-{scheme,previous_scheme}
    legacy_old_scheme=legacy_no_scheme|{legacy_scheme}
    legacy_prev_scheme=legacy_no_scheme|{previous_scheme}
    legacy_prev_and_old=legacy_no_scheme|{legacy_scheme,previous_scheme}
    entries=manifest.get("entries",[])
    targets={entry.get("target") for entry in entries}
    # Snapshots predating the scheme (or using a dev scheme filename) stay
    # readable on upgrade (allow_legacy, used by extend_baseline) or when
    # pre-release; exact target-set matching applies either way. Snapshots
    # taken before kdeglobals became managed (v1.28) lack that target; both
    # the with-kdeglobals and without-kdeglobals variants are accepted.
    legacy_sets={frozenset(s) for s in (allowed,legacy_no_scheme,legacy_old_scheme,legacy_prev_scheme,legacy_prev_and_old)}
    legacy_sets|={frozenset(s-{kglob}) for s in list(legacy_sets)}
    valid_targets=targets==allowed or frozenset(targets) in legacy_sets and (allow_legacy or "format_version" not in manifest)
    if not valid_targets or len(entries)!=len(targets):
        raise RuntimeError("Backup target list does not match this profile; nothing restored.")
    for entry in entries:
        if entry["existed"]:
            saved=(dest/entry["file"]).resolve()
            if saved.parent!=dest or file_hash(saved)!=entry["sha256"]:
                raise RuntimeError("Backup integrity check failed; nothing restored.")
    return manifest


def extend_baseline(baseline, current, profile, backups):
    """Keep old baseline bytes; capture newly managed files before first touching them."""
    previous=checked_snapshot(baseline,profile,allow_legacy=True)
    latest=checked_snapshot(current,profile)
    old={e["target"]:e for e in previous["entries"]}
    if set(old)=={e["target"] for e in latest["entries"]}:
        return str(baseline)
    dest=Path(tempfile.mkdtemp(prefix="extended-baseline-",dir=backups))
    entries=[]
    for index,fresh in enumerate(latest["entries"]):
        entry=dict(old.get(fresh["target"],fresh))
        source=Path(baseline) if fresh["target"] in old else Path(current)
        if entry["existed"]:
            filename=f"{index:03d}.bin"
            shutil.copy2(source/entry["file"],dest/filename)
            entry["file"]=filename
        entries.append(entry)
    save_json(dest/"snapshot.json",dict(previous,format_version=2,entries=entries,extended_from=str(baseline)))
    checked_snapshot(dest,profile)
    return str(dest)


def _baseline_rc_parser(baseline,profile):
    manifest=checked_snapshot(baseline,profile)
    entry=next(e for e in manifest["entries"] if e["target"]==str(Path(profile["rc"]).resolve()))
    parser=configparser.ConfigParser(interpolation=None,strict=False); parser.optionxform=str
    if entry["existed"]: parser.read(Path(baseline)/entry["file"],encoding="utf-8")
    return parser


def baseline_scheme(baseline,profile):
    return _baseline_rc_parser(baseline,profile).get("UiSettings","ColorScheme",fallback=None)


def baseline_skin_values(baseline,profile):
    parser=_baseline_rc_parser(baseline,profile)
    return {(group,key):parser.get(group,key,fallback=None)
            for group,values in patcher.SKIN_DISPLAY_SETTINGS.items() for key in values}


def _baseline_kdeglobals_parser(baseline,profile):
    from native_appearance import kdeglobals_path
    manifest=checked_snapshot(baseline,profile)
    target=str(kdeglobals_path(profile).resolve())
    parser=configparser.ConfigParser(interpolation=None,strict=False); parser.optionxform=str
    entry=next((e for e in manifest["entries"] if e["target"]==target),None)
    if entry is not None and entry["existed"]: parser.read(Path(baseline)/entry["file"],encoding="utf-8")
    return parser


def baseline_icon_theme(baseline,profile):
    return _baseline_kdeglobals_parser(baseline,profile).get("Icons","Theme",fallback=None)


def baseline_widget_style(baseline,profile):
    return _baseline_kdeglobals_parser(baseline,profile).get("KDE","widgetStyle",fallback=None)


def restore_snapshot(dest, profile):
    dest=Path(dest).resolve()
    entries=checked_snapshot(dest,profile)["entries"]
    for entry in entries:
        target=Path(entry["target"])
        if target.is_symlink() or target.resolve()!=target:
            raise RuntimeError("Backup target changed to a symbolic link; restore refused.")
        if target.is_dir():
            raise RuntimeError("Backup target changed to a directory; restore refused.")
    for entry in entries:
        target=Path(entry["target"])
        if entry["existed"]:
            target.parent.mkdir(parents=True, exist_ok=True)
            # Use a unique sibling for atomic, byte-preserving restoration.
            fd, name = tempfile.mkstemp(prefix=".kremiere-restore-", dir=target.parent)
            os.close(fd)
            tmp = Path(name)
            try:
                shutil.copy2(dest / entry["file"], tmp)
                os.replace(tmp, target)
            finally:
                if tmp.exists():
                    tmp.unlink()
        elif target.is_file():
            target.unlink()


def patch_preferences(rc, breeze, editing_layout=None, mode_bar=True):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    parser.read(rc, encoding="utf-8")
    count = 0
    if parser.has_section("Shortcuts"):
        plan=patcher.shortcut_plan(dict(parser.items("Shortcuts")))
        for action,sequence in plan["changes"].items():
            parser.set("Shortcuts",action,sequence); count+=1
    preferences = {group: dict(values) for group, values in patcher.NATIVE_DISPLAY_SETTINGS.items()}
    if editing_layout is not None:
        # Verified in KDE/kdenlive v26.08.3: [unmanaged] kdockLayout is read
        # during startup. Store one compact KConfig-escaped JSON string.
        serialized = json.dumps(editing_layout, ensure_ascii=False, separators=(",", ":"))
        preferences.setdefault("unmanaged", {})["kdockLayout"] = serialized.replace("\\", "\\\\")
        ids = [wid + "_kddock" for wid in patcher.REAL_LAYOUTS]
        old = parser.get("unmanaged", "layoutsOrder", fallback="logging,editing,audio,effects,color")
        retained = [value for value in old.split(",") if value not in ids]
        preferences["unmanaged"]["layoutsOrder"] = ",".join(ids + retained)
    preferences["startup"] = {"force_breeze": "true" if breeze else "false",
                              "use_dark_breeze": "true" if breeze else "false"}
    # The native style plugin reads this KConfig key and creates a small,
    # optional Premiere-like mode bar from existing Kdenlive actions. It is
    # deliberately off when the native dark theme is disabled, because the
    # bar is part of the Kremiere widget chrome rather than the XMLGUI menu.
    preferences.setdefault("unmanaged", {})["premiereModeBar"] = "true" if mode_bar else "false"
    for group, values in preferences.items():
        if not parser.has_section(group):
            parser.add_section(group)
        for key, value in values.items():
            if parser.get(group, key, fallback=None) != value:
                parser.set(group, key, value); count += 1
    if count:
        out = io.StringIO(); parser.write(out)
        patcher.write_text_atomic(Path(rc), out.getvalue())
    return count


class LauncherService:
    def __init__(self, state_dir=None, running_check=kdenlive_running, version_reader=installed_version):
        self.state_dir = Path(state_dir or default_state_dir())
        self.running_check, self.version_reader = running_check, version_reader

    @property
    def state(self):
        path = self.state_dir / "state.json"
        if not path.exists():
            return {}
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                raise ValueError("state is not an object")
            return value
        except (OSError, ValueError) as exc:
            raise RuntimeError("Launcher state is unreadable. Keep the backup folder intact and recover state.json before patching again.") from exc

    def save_state(self, state):
        save_json(self.state_dir / "state.json", state)

    def update_metadata(self, **fields):
        if "active" in fields:
            raise ValueError("Patch state is managed by patch/unpatch only.")
        self._enter_operation()
        try:
            state = self.state
            state.update(fields)
            self.save_state(state)
        finally:
            self._leave_operation()

    def _closed(self):
        if self.running_check():
            raise RuntimeError("Close Kdenlive before patching or restoring settings.")

    def _enter_operation(self):
        if not _MUTATION_LOCK.acquire(blocking=False):
            raise RuntimeError("Another patch/restore operation is already running.")
        stream = None
        try:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            stream = (self.state_dir / "operation.lock").open("a+b")
            stream.seek(0, 2)
            if stream.tell() == 0:
                stream.write(b"0"); stream.flush()
            stream.seek(0)
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._operation_file = stream
        except Exception:
            if stream:
                stream.close()
            _MUTATION_LOCK.release()
            raise RuntimeError("Cannot acquire launcher lock. Another launcher may be modifying this profile.")

    def _leave_operation(self):
        # OS locks are released even if the launcher process crashes.
        self._operation_file.close()
        _MUTATION_LOCK.release()

    def patch(self, executable, profile, screen_size=(1920, 1080), full_backup=True, breeze=True, backups=None,
              workspace="premiere_editing", companion_config=None, hub_executable=None, neutral_theme=True,
              mode_bar=True):
        self._enter_operation()
        try:
            self._closed()
            if workspace not in patcher.REAL_LAYOUTS:
                raise ValueError("Choose a known Kremiere workspace.")
            exe = Path(executable)
            if not is_kdenlive_executable(exe):
                raise RuntimeError("Select a Kdenlive executable first.")
            version = self.version_reader(exe)
            if version_tuple(version) is None or version_tuple(version) < (26, 8, 0):
                raise RuntimeError("This launcher requires stable Kdenlive 26.08 or newer (KDDockWidgets layouts); no files changed.")
            profile = validate_profile(profile)
            backups = Path(backups or self.state_dir / "backups").resolve()
            if any(backups == Path(profile[k]).resolve() for k in ("data", "gui")):
                raise RuntimeError("Choose a separate backup folder.")
            backups.mkdir(parents=True, exist_ok=True)
            identity = fingerprint(exe)
            state = self.state
            active = state.get("active")
            if active and active["profile"] != profile:
                raise RuntimeError("Unpatch the current profile before selecting another profile.")
            if not active and (Path(profile["data"]) / "kremiere.json").is_file():
                raise RuntimeError("An older CLI patch is present. Use patcher.py rollback for that profile before creating a launcher baseline.")
            install_copy = str(copy_installation(exe, backups)) if full_backup else None
            current = snapshot(profile, backups, "before-patch")
            # Persist a recovery record before the first live write (also survives a crash).
            baseline = extend_baseline(active["baseline"], current, profile, backups) if active else str(current)
            record = {"profile": profile, "baseline": baseline, "last_snapshot": str(current),
                      "executable": identity, "kdenlive_version": version, "patcher_version": patcher.PATCHER_VERSION,
                      "installation_copy": install_copy, "workspace": workspace, "neutral_theme":neutral_theme,
                      "premiere_mode_bar": bool(mode_bar and neutral_theme), "status": "patching", "patched_utc": utc_now()}
            state["active"] = record
            self.save_state(state)
            try:
                data, gui = Path(profile["data"]), Path(profile["gui"])
                data.mkdir(parents=True, exist_ok=True); gui.mkdir(parents=True, exist_ok=True)
                settings=configparser.ConfigParser(interpolation=None,strict=False); settings.optionxform=str
                settings.read(profile["rc"],encoding="utf-8")
                record["shortcut_review"]=patcher.shortcut_plan(dict(settings.items("Shortcuts")) if settings.has_section("Shortcuts") else {})
                patcher.patch_menubar(gui, force=False, executable=exe)
                patch_preferences(Path(profile["rc"]), breeze,
                                  patcher.build_kddock_layout(workspace, screen_size=screen_size),
                                  mode_bar=bool(mode_bar and neutral_theme))
                from native_appearance import apply_palette
                apply_palette(Path(profile["rc"]), profile, neutral_theme, baseline_scheme(baseline,profile))
                patcher.patch_skin_display(Path(profile["rc"]), neutral_theme, baseline_skin_values(baseline,profile))
                from native_appearance import apply_icon_theme, install_style_plugin, install_font
                record["icon_theme"] = apply_icon_theme(profile, neutral_theme, baseline_icon_theme(baseline,profile))
                style_result = install_style_plugin(profile, exe, neutral_theme, baseline_widget_style(baseline,profile))
                record["native_style"] = style_result
                font_was_ours = bool(active and str(active.get("native_font", "")).startswith("installed"))
                if neutral_theme and style_result["status"] in ("applied", "applied-plugin-user-style-kept"):
                    record["native_font"] = install_font(True)
                elif font_was_ours:
                    record["native_font"] = install_font(False)
                else:
                    record["native_font"] = "noop"
                try:
                    from native_qml_patch import apply_qml_patch
                    binpatch = apply_qml_patch(exe, backups / "binpatch",
                                               enabled=bool(neutral_theme))
                except Exception:
                    binpatch = {"status": "error"}
                record["native_qml_patch"] = binpatch
                if binpatch.get("status") in ("applied", "already"):
                    identity = fingerprint(exe)
                    record["executable"] = identity
                try:
                    menubar_patch = patcher.patch_exe_menubar(
                        exe, backups / "binpatch", enabled=bool(neutral_theme))
                except Exception:
                    menubar_patch = {"status": "error"}
                record["exe_menubar"] = menubar_patch
                if menubar_patch.get("status") in ("applied", "already"):
                    identity = fingerprint(exe)
                    record["executable"] = identity
                try:
                    standards_patch = patcher.patch_standards_menus(
                        exe, backups / "binpatch", enabled=bool(neutral_theme))
                except Exception:
                    standards_patch = {"status": "error"}
                record["standards_menus"] = standards_patch
                if standards_patch.get("status") in ("applied", "already"):
                    identity = fingerprint(exe)
                    record["executable"] = identity
                try:
                    toolbar_patch = patcher.patch_toolbar_handler_menu(
                        exe, backups / "binpatch", enabled=bool(neutral_theme))
                except Exception:
                    toolbar_patch = {"status": "error"}
                record["toolbar_handler_menu"] = toolbar_patch
                if toolbar_patch.get("status") in ("applied", "already"):
                    identity = fingerprint(exe)
                    record["executable"] = identity
                try:
                    dock_title_patch = patcher.patch_dock_titles(
                        exe, backups / "binpatch", enabled=bool(neutral_theme))
                except Exception:
                    dock_title_patch = {"status": "error"}
                record["dock_titles"] = dock_title_patch
                if dock_title_patch.get("status") in ("applied", "already"):
                    identity = fingerprint(exe)
                    record["executable"] = identity
                from workflows import configure_native
                record["companion_bindings"] = configure_native(Path(profile["rc"]), companion_config or {}, hub_executable, active.get("companion_bindings") if active else None)
                patcher.patch_shortcuts_xml(data)
                patcher.patch_layouts_and_theme(data, [], screen_size=screen_size)
                self._closed()
                if fingerprint(exe) != identity:
                    raise RuntimeError("Kdenlive changed while patching; retry after its updater finishes.")
            except Exception:
                try:
                    bp = record.get("native_qml_patch") or {}
                    if bp.get("status") == "applied" and bp.get("backup_dir"):
                        from native_qml_patch import restore_qml_patch
                        restore_qml_patch(exe, Path(bp["backup_dir"]))
                        patcher.restore_exe_menubar(exe, Path(bp["backup_dir"]))
                        patcher.restore_standards_menus(exe, Path(bp["backup_dir"]))
                        patcher.restore_toolbar_handler_menu(exe, Path(bp["backup_dir"]))
                        patcher.restore_dock_titles(exe, Path(bp["backup_dir"]))
                except Exception:
                    pass
                restore_snapshot(current, profile)
                if active:
                    state["active"] = active
                else:
                    state.pop("active", None)
                self.save_state(state)
                raise
            record["status"] = "patched"
            state["active"] = record; state["preferred_exe"] = str(exe.resolve())
            self.save_state(state)
            return record
        finally:
            self._leave_operation()

    def apply_latest(self, executable, profile=None):
        """Patch with saved preferences; no-op when already current on this exe."""
        state = self.state
        active = state.get("active")
        profile = profile or (active or {}).get("profile") or native_profile()
        exe = Path(executable)
        qml_status = str((active or {}).get("native_qml_patch", {}).get("status", "")) if active else ""
        menu_status = str((active or {}).get("exe_menubar", {}).get("status", "")) if active else ""
        std_status = str((active or {}).get("standards_menus", {}).get("status", "")) if active else ""
        tb_status = str((active or {}).get("toolbar_handler_menu", {}).get("status", "")) if active else ""
        dock_status = str((active or {}).get("dock_titles", {}).get("status", "")) if active else ""
        if (active and active.get("patcher_version") == patcher.PATCHER_VERSION
                and not qml_status.startswith("blocked")
                and not menu_status.startswith("blocked")
                and not std_status.startswith("blocked")
                and not tb_status.startswith("blocked")
                and not dock_status.startswith("blocked")
                and not self.installation_changed(exe)):
            return {"status": "already-current", "record": active}
        prefs = state.get("preferences", {})
        from workflows import load_settings
        companions = load_settings(self.state_dir)
        hub = str(Path(sys.executable).resolve()) if getattr(sys, "frozen", False) else None
        record = self.patch(exe, profile,
                            screen_size=patcher.parse_screen_size(prefs.get("screen_size", "1920x1080")),
                            full_backup=prefs.get("full_backup", sys.platform == "win32"),
                            breeze=prefs.get("breeze", True), backups=prefs.get("backups"),
                            workspace=prefs.get("workspace") or (active or {}).get("workspace", "premiere_editing"),
                            companion_config=companions, hub_executable=hub,
                            neutral_theme=prefs.get("neutral_theme", True),
                            mode_bar=prefs.get("premiere_mode_bar",
                                              (active or {}).get("premiere_mode_bar", True)))
        return {"status": "applied", "record": record}

    def unpatch(self):
        self._enter_operation()
        try:
            self._closed()
            state = self.state
            active = state.get("active")
            if not active:
                raise RuntimeError("No launcher patch is active.")
            backup_root = Path(active["baseline"]).parent
            # Preserve later user changes before reverting the baseline.
            safety = snapshot(active["profile"], backup_root, "before-unpatch")
            restore_snapshot(active["baseline"], active["profile"])
            try:
                from native_appearance import cleanup_native
                cleanup_result = cleanup_native(active["profile"], active)
            except Exception:
                cleanup_result = "failed"
            try:
                from native_qml_patch import restore_qml_patch
                bp = active.get("native_qml_patch") or {}
                if bp.get("backup_dir"):
                    binpatch_result = restore_qml_patch(
                        Path(active["executable"]["path"]), Path(bp["backup_dir"]))
                else:
                    binpatch_result = {"status": "noop"}
            except Exception:
                binpatch_result = {"status": "failed"}
            try:
                _menu_rec = active.get("exe_menubar") or {}
                _menu_dir = _menu_rec.get("backup_dir") or bp.get("backup_dir")
                menu_restore = (patcher.restore_exe_menubar(
                    Path(active["executable"]["path"]), Path(_menu_dir))
                    if _menu_dir else {"status": "noop"})
            except Exception:
                menu_restore = {"status": "failed"}
            try:
                _std_rec = active.get("standards_menus") or {}
                _std_dir = _std_rec.get("backup_dir") or bp.get("backup_dir")
                standards_restore = (patcher.restore_standards_menus(
                    Path(active["executable"]["path"]), Path(_std_dir))
                    if _std_dir else {"status": "noop"})
            except Exception:
                standards_restore = {"status": "failed"}
            try:
                _tb_rec = active.get("toolbar_handler_menu") or {}
                _tb_dir = _tb_rec.get("backup_dir") or bp.get("backup_dir")
                toolbar_restore = (patcher.restore_toolbar_handler_menu(
                    Path(active["executable"]["path"]), Path(_tb_dir))
                    if _tb_dir else {"status": "noop"})
            except Exception:
                toolbar_restore = {"status": "failed"}
            try:
                _dock_rec = active.get("dock_titles") or {}
                _dock_dir = _dock_rec.get("backup_dir") or bp.get("backup_dir")
                dock_restore = (patcher.restore_dock_titles(
                    Path(active["executable"]["path"]), Path(_dock_dir))
                    if _dock_dir else {"status": "noop"})
            except Exception:
                dock_restore = {"status": "failed"}
            state.pop("active")
            state["last_unpatch"] = {"created_utc": utc_now(), "safety_snapshot": str(safety), "native_cleanup": cleanup_result, "native_qml_patch": binpatch_result, "exe_menubar": menu_restore, "standards_menus": standards_restore, "toolbar_handler_menu": toolbar_restore, "dock_titles": dock_restore}
            self.save_state(state)
            return str(safety)
        finally:
            self._leave_operation()

    def installation_changed(self, executable):
        active = self.state.get("active")
        if not active:
            return False
        try:
            return fingerprint(executable) != active["executable"]
        except OSError:
            return True


class _DownloadHeadings(HTMLParser):
    """Stable version tokens inside h2/h3 headings ("Kdenlive 26.08.4",
    bare "26.08.4"); tokens carrying a -beta/-rc suffix are not stable."""

    def __init__(self):
        super().__init__(); self.tag = None; self.text = []; self.versions = []

    def handle_starttag(self, tag, attrs):
        if tag in ("h2", "h3"):
            self.tag = tag; self.text = []

    def handle_data(self, data):
        if self.tag:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == self.tag and self.tag:
            for match in re.finditer(r"(\d+)\.(\d+)\.(\d+)(?![\w.-])", "".join(self.text)):
                self.versions.append(".".join(match.groups()))
            self.tag = None


def _latest_kremiere_release(fetch):
    """Highest non-draft release tag from the releases list, prereleases
    included (Kremiere publishes "Preview" releases). Returns
    (version, prerelease, html_url)."""
    releases = json.loads(fetch(KREMIERE_RELEASES_API))
    best = None
    for release in releases if isinstance(releases, list) else []:
        if not isinstance(release, dict) or release.get("draft"):
            continue
        tag = version_tuple(release.get("tag_name"))
        if tag and (best is None or tag > best[0]):
            best = (tag, release)
    if best is None:
        raise ValueError("No published Kremiere release was found.")
    release = best[1]
    return ".".join(map(str, best[0])), bool(release.get("prerelease")), release.get("html_url") or KREMIERE_RELEASES


def fetch_text(url):
    request = Request(url, headers={"User-Agent": "Kremiere-Launcher/" + patcher.PATCHER_VERSION,
                                    "Accept": "application/json,text/html,text/plain"})
    with urlopen(request, timeout=8) as response:
        payload = response.read(2 * 1024 * 1024 + 1)
    if len(payload) > 2 * 1024 * 1024:
        raise RuntimeError("Update response was unexpectedly large.")
    return payload.decode("utf-8")


def check_updates(local_kdenlive=None, fetch=fetch_text):
    report = {"checked_utc": utc_now(), "kdenlive": {}, "kremiere": {}}
    try:
        parser = _DownloadHeadings(); parser.feed(fetch(KDENLIVE_DOWNLOAD))
        if not parser.versions:
            raise ValueError("Could not identify the stable release on the official download page.")
        latest = max(parser.versions, key=version_tuple)
        report["kdenlive"] = {"version": latest, "local": local_kdenlive,
                              "newer": newer(latest, local_kdenlive), "url": KDENLIVE_DOWNLOAD}
    except Exception as exc:
        report["kdenlive"] = {"error": str(exc)}
    try:
        try:
            latest, prerelease, url = _latest_kremiere_release(fetch)
            channel = "release"
        except Exception:
            # API unreachable/rate-limited/no releases: fall back to the
            # published source version (raw file, not the API quota).
            match = re.search(r'^PATCHER_VERSION\s*=\s*"(\d+\.\d+\.\d+)"', fetch(KREMIERE_SOURCE), re.M)
            if not match:
                raise ValueError("No published release or source version was found.")
            latest, prerelease, url = match.group(1), False, "https://github.com/rufl/KREMIERE"
            channel = "source"
        report["kremiere"] = {"version": latest, "local": patcher.PATCHER_VERSION,
                              "newer": newer(latest, patcher.PATCHER_VERSION), "prerelease": prerelease,
                              "channel": channel, "url": url}
    except Exception as exc:
        report["kremiere"] = {"error": str(exc)}
    return report
