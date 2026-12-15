#!/usr/bin/env python3
"""KREMIERE: restructure Kdenlive to match Adobe Premiere Pro conventions.

Writes user-level config plus narrowly gated, reversible native resource/string
patches: KXMLGUI menu overrides, shortcut remaps, workspace layout JSON, theme
overlay, embedded QML accents and dock action labels. Stdlib only. Idempotent;
backs up before patching; rollback restores.
"""
from __future__ import annotations

import argparse
import configparser
import io
import json
import os
import pathlib
import shutil
import copy
import hashlib
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

PATCHER_VERSION = "1.55.0"
PATCHER_VERSION = "1.56.0"
MARKER_ATTR = "kremiere_premiere"

# Premiere Pro defaults -> Kdenlive action ids that already exist in a user's
# config. Only remapped when the action is already present (never invented).
# Values are QKeySequence strings as stored in kdenliverc [Shortcuts].
PREMIERE_SHORTCUTS = {
    # File / edit (mostly identical; listed for reference + kdenliverc parity)
    "file_new": "Ctrl+N",
    "file_open": "Ctrl+O",
    "file_save": "Ctrl+S",
    "file_save_as": "Ctrl+Shift+S",
    "edit_undo": "Ctrl+Z",
    "edit_redo": "Ctrl+Shift+Z",
    "edit_cut": "Ctrl+X",
    "edit_copy": "Ctrl+C",
    "edit_paste": "Ctrl+V",
    # Timeline transport (Premiere conventions)
    "play_pause": "Space",              # Kdenlive: play_zone / monitor play
    "play_reverse": "Ctrl+Space",
    "next_frame": "Right",
    "previous_frame": "Left",
    "next_edit_point": "PgDown",
    "previous_edit_point": "PgUp",
    # Mark in/out + insert/overwrite (Premiere I/O, comma/period)
    "set_in_point": "I",
    "set_out_point": "O",
    "insert_clip": ",",
    "overwrite_clip": ".",
    # Lift / extract / add-edit / ripple-to-playhead (Premiere: ; ' Ctrl+K Q W E)
    "lift": ";",
    "extract": "'",
    "add_edit": "Ctrl+K",
    "ripple_trim_head_to_playhead": "Q",
    "ripple_trim_tail_to_playhead": "W",
    "extend_edit_to_playhead": "E",
    # Navigation/selection (Premiere defaults, Windows Ctrl for Cmd)
    "go_to_next_edit_point": "Down",
    "go_to_previous_edit_point": "Up",
    "go_to_next_edit_point_any_track": "Shift+Down",
    "go_to_previous_edit_point_any_track": "Shift+Up",
    "go_to_selected_clip_start": "Shift+Home",
    "go_to_selected_clip_end": "Shift+End",
    "select_clip_at_playhead": "D",
    "select_next_clip": "Ctrl+Down",
    "select_previous_clip": "Ctrl+Up",
    "extend_prev_edit_to_playhead": "Shift+Q",
    "extend_next_edit_to_playhead": "Shift+W",
    # Nudge/slip/move selection; shuttle; track heights; work area
    "nudge_selection_left": "Ctrl+Left",
    "nudge_selection_right": "Ctrl+Right",
    "nudge_selection_left_5": "Ctrl+Shift+Left",
    "nudge_selection_right_5": "Ctrl+Shift+Right",
    "move_selection_up_track": "Alt+Up",
    "move_selection_down_track": "Alt+Down",
    "slip_selection_left": "Ctrl+Alt+Left",
    "slip_selection_right": "Ctrl+Alt+Right",
    "shuttle_reverse": "J",
    "shuttle_stop": "K",
    "shuttle_forward": "L",
    "increase_track_height": "Ctrl+=",
    "decrease_track_height": "Ctrl+-",
    "expand_all_tracks": "Shift+=",
    "minimize_all_tracks": "Shift+-",
    "set_work_area_in": "Alt+[",
    "set_work_area_out": "Alt+]",
    # Monitors (FilmCraft monitors.md table, Windows keys)
    "zoom_monitor_fit": "Ctrl+Shift+0",
    "zoom_monitor_100": "Ctrl+Shift+1",
    "play_in_to_out": "Shift+Space",
    "go_to_in_point": "Shift+I",
    "go_to_out_point": "Shift+O",
    "export_frame": "Shift+E",
    "toggle_fullscreen_monitor": "Ctrl+`",
    # Panels + workspaces
    "maximize_active_panel": "Shift+`",
    "focus_next_panel": "`",
    "workspace_assembly": "Alt+Shift+1",
    "workspace_editing": "Alt+Shift+2",
    "workspace_effects": "Alt+Shift+3",
    "workspace_color": "Alt+Shift+4",
    "workspace_audio": "Alt+Shift+5",
    "workspace_text": "Alt+Shift+6",
    # Audio clip gain / scrub
    "increase_clip_volume": "]",
    "decrease_clip_volume": "[",
    "increase_clip_volume_many": "Shift+]",
    "decrease_clip_volume_many": "Shift+[",
    "toggle_scrub_audio": "Shift+S",
    # Tools: Premiere single keys (PDF helpbook Tool Bar: V/A/B/C/Y/H/Z).
    # Kdenlive action names vary by version; applied only where the
    # action id already exists in the user's config. ripple_tool,
    # slip_tool and select_track verified in 26.08.3 kdenliveui.rc.
    "tool_selection": "V",
    "tool_razor": "C",
    "tool_hand": "H",
    "tool_zoom": "Z",
    "ripple_tool": "B",
    "slip_tool": "Y",
    "select_track": "A",
}

# Native IDs verified against KDE/kdenlive data/shortcuts/Premiere.
# Map only directly equivalent commands; trim modes are not interchangeable.
NATIVE_SHORTCUT_ALIASES = {
    "select_tool": "tool_selection", "razor_tool": "tool_razor",
    "monitor_play": "play_pause", "monitor_pause": "shuttle_stop",
    "monitor_seek_backward": "shuttle_reverse", "monitor_seek_forward": "shuttle_forward",
    "monitor_seek_backward-one-frame": "previous_frame",
    "monitor_seek_forward-one-frame": "next_frame",
    "mark_in": "set_in_point", "mark_out": "set_out_point",
    "seek_zone_start": "go_to_in_point", "seek_zone_end": "go_to_out_point",
    "insert_to_in_point": "insert_clip", "overwrite_to_in_point": "overwrite_clip",
    "cut_timeline_clip": "add_edit",
    "seek_clip_start": "go_to_previous_edit_point", "seek_clip_end": "go_to_next_edit_point",
    "remove_lift": "lift", "remove_extract": "extract",
    "monitor_play_zone": "play_in_to_out", "extract_frame": "export_frame",
    "monitor_fullscreen": "toggle_fullscreen_monitor",
}
PREMIERE_SHORTCUTS.update({native: PREMIERE_SHORTCUTS[reference]
                           for native, reference in NATIVE_SHORTCUT_ALIASES.items()})
NATIVE_WORKFLOW_SHORTCUTS = {
    "group_clip": "Ctrl+G",
    "ungroup_clip": "Ctrl+Shift+G", "paste_effects": "Ctrl+Alt+V", "edit_item_speed": "Ctrl+R",
    "add_clip": "Ctrl+I",
}
PREMIERE_SHORTCUTS.update(NATIVE_WORKFLOW_SHORTCUTS)

# v1.35.0: real workspace activation. LayoutManagement creates dynamic
# actions load_layout1..N and the toolbar switcher shows the first five
# entries of layoutsOrder, so Premiere workspaces must lead that order
# (Assembly/Editing/Effects/Color/Audio/Captions, per docs/PARITY.md).
PREMIERE_LAYOUT_ORDER = ["premiere_assembly_kddock", "premiere_editing_kddock",
                         "premiere_effects_kddock", "premiere_color_kddock",
                         "premiere_audio_kddock", "premiere_text_kddock"]
LOAD_LAYOUT_SHORTCUTS = {f"load_layout{i + 1}": f"Alt+Shift+{i + 1}" for i in range(6)}
PREMIERE_SHORTCUTS.update(LOAD_LAYOUT_SHORTCUTS)


# Premiere Pro menu order. Existing Kdenlive menus keep their actions;
# missing Premiere menus are inserted in this relative order.
PREMIERE_MENUS = [
    ("file", "&File"),
    ("edit", "&Edit"),
    ("clip", "&Clip"),
    ("sequence", "&Sequence"),
    ("markers", "&Markers"),
    ("graphics", "&Graphics"),
    ("view", "&View"),
    ("window", "&Window"),
    ("help", "&Help"),
]
# Functional action identifiers checked against Kdenlive v26.08.3 kdenliveui.rc.
# Existing menus and their dynamic ActionLists remain intact.
MENUBAR_ACTIONS = {
    # Premiere Pro contents mapped to Kdenlive actions verified in the
    # 26.08.3 kdenliveui.rc. Tokens: "separator" emits a Separator,
    # "list:NAME" emits an ActionList placeholder (dynamic actions).
    "file": ["file_new", "file_open", "file_open_recent", "separator",
             "file_save", "file_save_as", "file_save_copy", "file_revert", "separator",
             "add_clip", "project_settings", "archive_project", "separator",
             ("premiere_export", "Export", ["project_render", "export_project"]), "file_quit"],
    "edit": ["edit_undo", "edit_redo", "separator",
             "edit_cut", "edit_copy", "edit_paste", "paste_effects", "separator",
             "delete_selected_item", "duplicate_clip", "separator", "project_find"],
    "clip": ["edit_item_speed", "edit_item_duration", "clip_switch", "show_clip_properties",
             "separator", "renamefile", "replace_clip", "reload_clip", "edit_clip",
             "separator", "clip_enable_all", "clip_disable_all", "duplicate_clip", "save_to_bin"],
    "sequence": ["insert_to_in_point", "overwrite_to_in_point", "remove_lift", "remove_extract",
                 "cut_timeline_clip", "separator",
                 ("timeline_tracks", "Tracks", ["master_effects", "insert_track", "delete_track",
                    "switch_target_stream", "fit_all_tracks", "separator", "select_track",
                    "select_all_tracks", "unselect_all_tracks", "separator",
                    "switch_track_disabled", "switch_all_track_disabled",
                    "switch_track_lock", "switch_all_track_lock", "separator",
                    "switch_active_target", "switch_all_targets", "activate_all_targets"]),
                 ("premiere_edit_modes", "Editing Mode", ["normal_mode", "overwrite_mode", "insert_mode"]),
                 "separator",
                 ("timeline_preview", "Timeline Preview", ["prerender_timeline_zone",
                    "stop_prerender_timeline", "set_render_timeline_zone",
                    "unset_render_timeline_zone", "clear_render_timeline_zone"])],
    "markers": ["add_marker_guide_quickly", "add_clip_marker", "edit_clip_marker",
                "delete_clip_marker", "delete_all_clip_markers", "separator",
                "add_sequence_marker", "edit_sequence_marker", "delete_sequence_marker",
                "delete_all_sequence_markers"],
    "graphics": ["add_text_clip", "add_text_template_clip", "add_animation_clip",
                 "add_color_clip", "separator", "add_subtitle"],
    "view": ["view_zoom_in", "view_zoom_out", "zoom_fit", "separator",
             "fullscreen", "monitor_fullscreen", "separator",
             ("monitor_config_overlay", "Monitor Overlay", ["monitor_overlay",
                "monitor_overlay_tc", "monitor_overlay_fps", "monitor_overlay_markers",
                "monitor_overlay_audiothumb", "monitor_overlay_clipjobs"])],
    "window": [("premiere_workspaces", "Workspaces", [*LOAD_LAYOUT_SHORTCUTS, "separator",
                    "load_layouts", "save_layout", "manage_layout"]), "separator",
               "show_titlebars", "list:dock_actions"],
    "help": ["help_contents", "help_about_app"],
}

PREMIERE_ORDER = [name for name, _ in PREMIERE_MENUS]


def candidate_locations():
    """(cfg_dir, kxmlgui_dir) candidates, most-specific first."""
    local = os.environ.get("LOCALAPPDATA")
    roaming = os.environ.get("APPDATA")
    xdg = os.environ.get("XDG_CONFIG_HOME") or str(pathlib.Path.home() / ".config")
    out = []
    if local:
        out.append((pathlib.Path(local) / "kdenlive",
                    pathlib.Path(local) / "kxmlgui5" / "kdenlive"))
    if roaming:
        out.append((pathlib.Path(roaming) / "kdenlive",
                    pathlib.Path(roaming) / "kxmlgui5" / "kdenlive"))
    out.append((pathlib.Path(xdg) / "kdenlive",
                pathlib.Path(xdg) / "kxmlgui5" / "kdenlive"))
    return out


def resolve_dirs(cfg_override=None, kxmlgui_override=None):
    if cfg_override or kxmlgui_override:
        cfg = pathlib.Path(cfg_override) if cfg_override else candidate_locations()[0][0]
        gui = pathlib.Path(kxmlgui_override) if kxmlgui_override else cfg.parent / "kxmlgui5" / "kdenlive"
        return cfg, gui
    env_cfg, env_gui = os.environ.get("KREMIERE_KDENLIVE_CFG"), os.environ.get("KREMIERE_KXMLGUI_DIR")
    if env_cfg or env_gui:
        return resolve_dirs(env_cfg, env_gui)
    for cfg, gui in candidate_locations():
        if cfg.is_dir():
            return cfg, gui
    return candidate_locations()[0]


def detect(cfg_override=None, kxmlgui_override=None, quiet=False):
    cfg, gui = resolve_dirs(cfg_override, kxmlgui_override)
    info = {
        "kdenlive_cfg": str(cfg), "kxmlgui": str(gui),
        "kdenlive_cfg_exists": cfg.is_dir(), "kxmlgui_exists": gui.is_dir(),
    }
    if quiet:
        return info
    print(f"Kdenlive config: {cfg} (exists={info['kdenlive_cfg_exists']})")
    print(f"KXMLGUI:         {gui} (exists={info['kxmlgui_exists']})")
    if cfg.is_dir():
        for name in ("kdenliverc", "shortcuts.xml", "kdenliveui.rc"):
            for base in (cfg, gui):
                if (base / name).is_file():
                    print(f"  found {name}: {base / name}")
                    break
        legacy = [cfg / " layouts", cfg / " themes", cfg / ".backup"]
        legacy += sorted(cfg.glob(".kremiere_backup*"))
        for p in legacy:
            if p.exists():
                print(f"  WARN legacy residue: {p} (pre-1.1 KREMIERE; safe to remove)")
    return info


def backup_root(cfg):
    return cfg.parent / ".kremiere_backups"


def make_backup(cfg, gui):
    """Snapshot cfg+gui (excl. our own backup dirs). Returns dest Path or None."""
    if not cfg.is_dir():
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest = backup_root(cfg) / stamp
    suffix = 1
    while dest.exists():
        suffix += 1
        dest = backup_root(cfg) / f"{stamp}_{suffix}"
    for src, label in ((cfg, "kdenlive_cfg"), (gui, "kxmlgui")):
        if src.is_dir():
            shutil.copytree(src, dest / label,
                            ignore=shutil.ignore_patterns(
                                ".kremiere_backups", ".kremiere_backup*"))
    manifest = {"version": PATCHER_VERSION,
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "kdenlive_cfg": str(cfg), "kxmlgui": str(gui)}
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Backup: {dest}")
    return dest


def latest_backup(cfg):
    root = backup_root(cfg)
    if not root.is_dir():
        return None
    dirs = sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.name)
    return dirs[-1] if dirs else None


# ---------- KXMLGUI menubar ----------

def find_menubar(root):
    native = root.find("MenuBar")
    return native if native is not None else root.find("Menubar")

def _add_menu_items(menu, name):
    emitted = 0
    for item in MENUBAR_ACTIONS.get(name, []):
        if item == "separator":
            ET.SubElement(menu, "Separator")
            continue
        if isinstance(item, tuple):
            # Nested submenu (native capsule name, Premiere label); children
            # are plain action ids / "separator", all verified in 26.08.3 rc.
            sub_name, sub_text, sub_items = item
            submenu = ET.SubElement(menu, "Menu", {"name": sub_name})
            st = ET.SubElement(submenu, "text"); st.text = sub_text
            for sub in sub_items:
                if sub == "separator":
                    ET.SubElement(submenu, "Separator")
                else:
                    ET.SubElement(submenu, "Action", {"name": sub})
            emitted += 1
            continue
        if item.startswith("list:"):
            ET.SubElement(menu, "ActionList", {"name": item[5:]})
        else:
            ET.SubElement(menu, "Action", {"name": item})
        emitted += 1
        if emitted == 1 and name in ("clip", "sequence"):
            ET.SubElement(menu, "Separator")


def build_menubar_tree():
    root = ET.Element("kxmlguiversion", {"version": "1", MARKER_ATTR: "1"})
    menubar = ET.SubElement(root, "Menubar")
    for name, text in PREMIERE_MENUS:
        menu = ET.SubElement(menubar, "Menu", {"name": name})
        t = ET.SubElement(menu, "text" if menubar.tag == "MenuBar" else "Text"); t.text = text
        _add_menu_items(menu, name)
    return ET.ElementTree(root)

def already_patched(cfg, gui):
    if not (cfg / "kremiere.json").is_file():
        return False
    for cand in ("kdenliveui.rc", "menubar.xml"):
        p = gui / cand
        if p.is_file():
            r = _parse_ok_xml(p)
            return r is not None and r.get(MARKER_ATTR) == "1"
    return False


def merge_menubar(tree):
    """Insert missing Premiere menus (Premiere relative order); keep the rest."""
    root = tree.getroot()
    root.set(MARKER_ATTR, "1")
    menubar = find_menubar(root)
    if menubar is None:
        menubar = ET.SubElement(root, "MenuBar" if root.tag in ("gui", "kpartgui") else "Menubar")
    existing = [m.get("name") for m in menubar.findall("Menu")]
    added = []
    for name, text in PREMIERE_MENUS:
        if name in existing:
            continue
        menu = ET.Element("Menu", {"name": name})
        t = ET.SubElement(menu, "text" if menubar.tag == "MenuBar" else "Text"); t.text = text
        _add_menu_items(menu, name)
        # insertion index: after last present menu that precedes it in Premiere order
        idx = len(menubar)
        for i, child in enumerate(list(menubar)):
            c = child.get("name")
            if c in PREMIERE_ORDER and PREMIERE_ORDER.index(c) > PREMIERE_ORDER.index(name):
                idx = i; break
        menubar.insert(idx, menu); existing.insert(idx, name); added.append(name)
    return added
def write_text_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".kremiere-tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_xml(tree, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".kremiere-tmp")
    tree.write(str(tmp), encoding="utf-8", xml_declaration=True)
    os.replace(tmp, path)


def native_menu_source(executable):
    """Read the selected installation's XML, including Qt's Windows resource."""
    if not executable:
        return None
    exe = pathlib.Path(executable)
    share = exe.parent.parent / "share"
    for folder in ("kxmlgui5", "kxmlgui6"):
        source = share / folder / "kdenlive/kdenliveui.rc"
        if source.is_file():
            return ET.parse(source)
    if exe.suffix.lower() != ".exe" or not exe.is_file():
        return None

    from native_qml_patch import _Zstd
    data = exe.read_bytes()
    codec = _Zstd(exe.parent)
    if not codec.available:
        return None
    located = _menubar_segment(data, codec)
    if located is None:
        return None
    return ET.ElementTree(located[3])


def default_menu_executable():
    on_path = shutil.which("kdenlive")
    if on_path or sys.platform != "win32":
        return on_path
    return pathlib.Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Kdenlive/bin/kdenlive.exe"


def refine_native_menus(tree):
    root = tree.getroot()
    bar = root.find("MenuBar")
    # Keep the installed version, toolbars and containers to which Kdenlive
    # connects signals. In particular there must be just one monitor overlay.
    templates = build_menubar_tree().getroot().find("Menubar")
    for template in templates:
        name = template.get("name")
        menu = bar.find(f"Menu[@name='{name}']")
        if menu is None:
            menu = ET.SubElement(bar, "Menu", {"name": name})
        is_empty = not any(node.tag in ("Menu", "Action", "ActionList") for node in menu)
        for item in template:
            key = item.get("name")
            if not key:
                if item.tag == "Text" and menu.find("text") is None:
                    ET.SubElement(menu, "text").text = item.text
                elif is_empty and item.tag == "Separator":
                    menu.append(item)
                continue
            if item.tag == "Menu":
                sub = menu.find(f"Menu[@name='{key}']")
                if sub is None:
                    # Move the actual native capsule, with all its children.
                    for parent in bar.iter("Menu"):
                        sub = parent.find(f"Menu[@name='{key}']")
                        if sub is not None:
                            parent.remove(sub)
                            break
                    if sub is None:
                        sub = item
                    menu.append(sub)
                label = sub.find("text")
                if label is None:
                    label = ET.SubElement(sub, "text")
                label.text = item.findtext("text")
            elif menu.find(f"{item.tag}[@name='{key}']") is None:
                menu.append(item)
    # The window menu owns workspace commands and the dynamic dock list.
    # A second dock_actions placeholder would confuse plugActionList().
    for parent_name, action_names in (
        ("view", {"load_layouts", "save_layout", "manage_layout", "show_titlebars", "dock_actions"}),
        ("window", {"load_layouts", "save_layout", "manage_layout"}),
        ("file", {"project_render", "export_project"}),
    ):
        menu = bar.find(f"Menu[@name='{parent_name}']")
        for item in list(menu):
            if item.tag in ("Action", "ActionList") and item.get("name") in action_names:
                menu.remove(item)
        while len(menu) and menu[-1].tag == "Separator":
            menu.remove(menu[-1])
    # Premiere has no Media/Tool/Monitor/Settings top-level menus.
    # Relocate their contents instead of dropping them: subtree
    # moves preserve the container names Kdenlive C++ resolves via
    # factory()->container() (generators, monitor_config, ...).
    # Unknown user-customized top-level menus are retained.
    def _bar_menu(menu_name):
        return bar.find(f"Menu[@name='{menu_name}']")

    def _reparent_as_submenu(src_name, dst_name, label):
        src = _bar_menu(src_name)
        dst = _bar_menu(dst_name)
        if src is None or dst is None or src.get("deleted") == "true":
            return
        bar.remove(src)
        text = src.find("text")
        if text is None:
            text = ET.Element("text")
            src.insert(0, text)
        text.text = label
        dst.append(src)

    def _append_unique(dst_name, items):
        dst = _bar_menu(dst_name)
        if dst is None or not items:
            return
        present = {c.get("name") for c in dst
                   if c.tag in ("Action", "ActionList", "Menu")}
        fresh = [i for i in items if i.get("name") not in present]
        if not fresh:
            return
        if len(dst) and dst[-1].tag != "Separator":
            dst.append(ET.Element("Separator"))
        for item in fresh:
            dst.append(item)

    media = _bar_menu("go")
    if media is not None:
        file_items, clip_items = [], []
        for item in list(media):
            if item.tag == "Separator":
                continue
            if item.get("name") in ("add_media", "project_adjust_profile",
                                    "project_clean"):
                file_items.append(item)
            else:
                clip_items.append(item)
        bar.remove(media)
        _append_unique("file", file_items)
        _append_unique("clip", clip_items)
    file_menu = _bar_menu("file")
    if file_menu is not None:
        quit_action = file_menu.find("Action[@name='file_quit']")
        if quit_action is not None:
            file_menu.remove(quit_action)
            if len(file_menu) and file_menu[-1].tag != "Separator":
                file_menu.append(ET.Element("Separator"))
            file_menu.append(quit_action)
    _reparent_as_submenu("monitor", "view", "Monitor")
    _reparent_as_submenu("tool", "edit", "Tools")
    # Keep the name "settings": KDE standards merge still finds the
    # container and plugs options_configure (Preferences) into it.
    _reparent_as_submenu("settings", "edit", "Preferences")
    # One Premiere placement per action: drop later duplicates created
    # where stock submenus and templates both carry the same action.
    # Keep the copy closest to the Premiere location (preferred top
    # menu, then top-menu priority, then shallowest).
    _top_priority = {name: i for i, name in enumerate(
        ("file", "edit", "clip", "sequence", "markers", "graphics",
         "view", "window", "help"))}
    _prefer_top = {"normal_mode": "sequence", "overwrite_mode": "sequence",
                   "insert_mode": "sequence", "add_subtitle": "graphics"}
    _occurrences = {}
    _order = [0]
    def _collect(menu, top_name, depth):
        for child in menu:
            if child.tag == "Action" and child.get("name"):
                _order[0] += 1
                _occurrences.setdefault(child.get("name"), []).append(
                    (top_name, depth, _order[0], menu, child))
            elif child.tag == "Menu":
                _collect(child, top_name, depth + 1)
    for _top in bar.findall("Menu"):
        _collect(_top, _top.get("name"), 1)
    for _name, _hits in _occurrences.items():
        if len(_hits) < 2:
            continue
        def _score(hit, _name=_name):
            return (0 if hit[0] == _prefer_top.get(_name, hit[0]) else 1,
                    _top_priority.get(hit[0], 99), hit[1], hit[2])
        _keep = min(_hits, key=_score)
        for _hit in _hits:
            if _hit is not _keep:
                _hit[3].remove(_hit[4])
    # Put Premiere menus first. Retain unknown custom menus.
    ordered = [bar.find(f"Menu[@name='{name}']") for name in PREMIERE_ORDER]
    bar[:] = ordered[:-1] + [item for item in bar if item not in ordered] + ordered[-1:]
    properties = next((node for node in root.findall("ActionProperties")
                       if node.get("scheme", "Default") == "Default"), None)
    if properties is None:
        properties = ET.SubElement(root, "ActionProperties")
    for name, label in (("load_layouts", "All Workspaces"), ("save_layout", "Save as New Workspace..."),
                        ("manage_layout", "Edit Workspaces..."), ("project_render", "Media..."),
                        ("options_configure", "Preferences..."),
                        ("add_clip", "Import...")):
        action = properties.find(f"Action[@name='{name}']")
        if action is None:
            action = ET.SubElement(properties, "Action", {"name": name})
        action.attrib.setdefault("text", label)
    root.set(MARKER_ATTR, "1")


def patch_menubar(gui, force, executable=None):
    """Returns (path, changed, detail). Prefers existing kdenliveui.rc."""
    gui.mkdir(parents=True, exist_ok=True)
    native = gui / "kdenliveui.rc"
    tree = None
    if native.is_file():
        try:
            tree = ET.parse(native)
        except ET.ParseError as exc:
            return native, False, f"unparseable ({exc}); left untouched"
    else:
        tree = native_menu_source(executable or default_menu_executable())
    if tree is not None and tree.getroot().find("MenuBar") is not None:
        before = ET.tostring(tree.getroot())
        refine_native_menus(tree)
        if not native.exists() or before != ET.tostring(tree.getroot()):
            write_xml(tree, native)
            return native, True, "updated native editor menus"
        return native, False, "native editor menus up to date"
    for cand in ("kdenliveui.rc", "menubar.xml"):
        p = gui / cand
        if p.is_file():
            try:
                tree = ET.parse(str(p))
            except ET.ParseError as e:
                return p, False, f"unparseable ({e}); left untouched"
            already = tree.getroot().get(MARKER_ATTR) == "1"
            added = merge_menubar(tree)
            if not added and already and not force:
                return p, False, "already merged"
            if added or force:
                write_xml(tree, p)
                return p, True, f"added menus: {', '.join(added) or '(forced)'}"
            return p, False, "no changes needed"
    p = gui / "menubar.xml"
    write_xml(build_menubar_tree(), p)
    return p, True, "created menubar.xml"


# ---------- Embedded menu definition (exe segment) ----------
# KXMLGUI unions the profile kdenliveui.rc over the exe resource rc,
# so removing top-level menus requires patching the resource segment
# itself (same zstd slot mechanics as the QML binpatch).

MENU_MANIFEST_NAME = "menu-manifest.json"
MENU_ORIG_NAME = "kdenliveui.orig.bin"


def _menubar_segment(data, codec):
    from native_qml_patch import ZSTD_MAGIC
    offset = data.find(ZSTD_MAGIC, 4)
    while offset >= 0:
        size = int.from_bytes(data[offset - 4:offset], "big")
        if 0 < size <= 131072 and offset + size <= len(data):
            frame = codec.decompress_frame(data[offset:offset + size], 0, 131072)
            # Patched segments pad to the slot with a skippable frame:
            # consumed frame may be shorter than the prefixed size.
            tail = data[offset + frame[1]:offset + size] if frame and frame[1] <= size else b"x"
            if frame and frame[1] <= size and b'<kpartgui name="kdenlive"' in frame[0] \
                    and (not tail or tail.startswith(b"\x5e\x2a\x4d\x18")):
                try:
                    root = ET.fromstring(frame[0])
                except ET.ParseError:
                    root = None
                if root is not None and root.tag == "kpartgui" and root.find("MenuBar") is not None:
                    return offset, size, frame[0], root
        offset = data.find(ZSTD_MAGIC, offset + 4)
    return None


_TOP_TITLES = {"file": "File", "edit": "Edit", "clip": "Clip",
               "sequence": "Sequence", "markers": "Markers",
               "graphics": "Graphics", "view": "View", "window": "Window",
               "help": "Help"}


def _menubar_compact_bytes(root):
    """Serialized form that must fit the stock compressed slot.

    Slot budget forces plain top-menu titles (no & mnemonics):
    a missing <text> renders as a literal "No text" menu title.
    Submenu separators and the options_configure AP rename are
    dropped here; the profile rc re-adds the rename via AP merge.
    Top-level separators are kept."""
    root = copy.deepcopy(root)
    root.attrib.pop("translationDomain", None)
    root.attrib.pop("version", None)
    bar = root.find("MenuBar")
    if bar is not None:
        for menu in bar.findall("Menu"):
            text = menu.find("text")
            if text is None:
                text = ET.Element("text")
                menu.insert(0, text)
            title = _TOP_TITLES.get(menu.get("name"))
            if title is None:
                title = (text.text or "").replace("&amp;", "").replace("&", "")
                if not title:
                    title = (menu.get("name") or "").replace("_", " ").title()
            text.text = title
            # Submenu separators dropped (slot budget); top-level kept.
            for sub in menu.iter("Menu"):
                if sub is menu:
                    continue
                for child in list(sub):
                    if child.tag == "Separator":
                        sub.remove(child)
        # Leading/trailing/doubled top-level separators carry no meaning.
        for menu in bar.findall("Menu"):
            kids = list(menu)
            while kids and kids[0].tag == "Separator":
                menu.remove(kids[0]); kids.pop(0)
            while kids and kids[-1].tag == "Separator":
                menu.remove(kids[-1]); kids.pop()
            prev = None
            for child in list(menu):
                if child.tag == "Separator" and prev == "Separator":
                    menu.remove(child)
                else:
                    prev = child.tag
    props = next((x for x in root.findall("ActionProperties")
                  if x.get("scheme", "Default") == "Default"), None)
    if props is not None:
        action = props.find("Action[@name='options_configure']")
        if action is not None:
            props.remove(action)
    raw = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    raw = re.sub(rb">\s+<", b"><", raw).strip()
    raw = raw.replace(b" />", b"/>")
    raw = re.sub(rb"^<\?xml[^>]*\?>", b"", raw)
    raw = re.sub(rb"<!DOCTYPE[^>]*>", b"", raw)
    return raw + b"\n"


def _load_menu_manifest(backup_dir):
    path = pathlib.Path(backup_dir) / MENU_MANIFEST_NAME
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def patch_exe_menubar(executable, backup_dir, enabled=True):
    """Rewrite the exe-embedded kdenliveui.rc segment in place.

    Backup (manifest + original segment) is written before the exe.
    Statuses mirror the QML binpatch: applied/already/blocked-*/
    skipped-*."""
    exe = pathlib.Path(executable).resolve()
    backup_dir = pathlib.Path(backup_dir)
    result = {"status": "noop", "backup_dir": str(backup_dir)}
    if not enabled:
        result["status"] = "disabled"
        return result
    if not exe.is_file() or exe.suffix.lower() != ".exe":
        result["status"] = "skipped-not-exe"
        return result
    from native_qml_patch import _Zstd, _segment_for, _sha256, _write_exe
    codec = _Zstd(exe.parent)
    if not codec.available:
        result["status"] = "skipped-zstd-unavailable"
        return result
    data = exe.read_bytes()
    located = _menubar_segment(data, codec)
    if located is None:
        result["status"] = "skipped-not-found"
        return result
    offset, slot_len, raw, root = located
    current = bytes(data[offset:offset + slot_len])
    existing = _load_menu_manifest(backup_dir)
    if existing and existing.get("patched_sha256") == _sha256(current):
        result.update(status="already", offset=offset, slot_len=slot_len)
        return result
    tree = ET.ElementTree(copy.deepcopy(root))
    refine_native_menus(tree)
    patched = _menubar_compact_bytes(tree.getroot())
    if patched == raw:
        result.update(status="already", offset=offset, slot_len=slot_len)
        return result
    new_segment = _segment_for("zstd", patched, slot_len, codec)
    if new_segment is None:
        result["status"] = "skipped-too-large"
        return result
    reuse_orig = None
    if existing and existing.get("offset") == offset:
        orig_file = backup_dir / str(existing.get("orig_file", ""))
        if orig_file.is_file() and _sha256(orig_file.read_bytes()) == existing.get("orig_sha256"):
            reuse_orig = orig_file.read_bytes()
    orig_segment = reuse_orig if reuse_orig is not None else current
    manifest = {"exe_path": str(exe), "offset": offset, "slot_len": slot_len,
                "kind": "zstd", "orig_sha256": _sha256(orig_segment),
                "patched_sha256": _sha256(new_segment),
                "orig_file": MENU_ORIG_NAME,
                "exe_sha256_before": _sha256(data)}
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        if reuse_orig is None:
            (backup_dir / MENU_ORIG_NAME).write_bytes(orig_segment)
        (backup_dir / MENU_MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    except OSError:
        result["status"] = "blocked-backup-unwritable"
        return result
    new_data = data[:offset] + new_segment + data[offset + slot_len:]
    try:
        _write_exe(exe, new_data)
    except OSError:
        result["status"] = "blocked-not-writable"
        return result
    result.update(status="applied", offset=offset, slot_len=slot_len,
                  patched_sha256=manifest["patched_sha256"])
    return result


def restore_exe_menubar(executable, backup_dir):
    """Write the original menu segment back; refuse on any drift
    from the recorded patched segment (e.g. Kdenlive updated)."""
    exe = pathlib.Path(executable).resolve()
    backup_dir = pathlib.Path(backup_dir)
    result = {"status": "noop", "backup_dir": str(backup_dir)}
    manifest = _load_menu_manifest(backup_dir)
    if manifest is None or not exe.is_file():
        return result
    from native_qml_patch import _sha256, _write_exe
    try:
        offset, slot_len = int(manifest["offset"]), int(manifest["slot_len"])
        orig_file = backup_dir / str(manifest["orig_file"])
        orig_segment = orig_file.read_bytes()
        data = exe.read_bytes()
    except (OSError, KeyError, TypeError, ValueError):
        result["status"] = "refused-manifest-unreadable"
        return result
    if _sha256(orig_segment) != manifest.get("orig_sha256"):
        result["status"] = "refused-backup-corrupt"
        return result
    if _sha256(bytes(data[offset:offset + slot_len])) != manifest.get("patched_sha256"):
        result["status"] = "refused-segment-changed"
        return result
    try:
        _write_exe(exe, data[:offset] + orig_segment + data[offset + slot_len:])
    except OSError:
        result["status"] = "blocked-not-writable"
        return result
    result["status"] = "restored"
    return result

# ---------- KDE standards menus (libKF6XmlGui ui_standards.rc segment) ----------
STANDARDS_MANIFEST_NAME = "standards-manifest.json"
STANDARDS_ORIG_NAME = "ui_standards.orig.bin"


def _standards_segment(data, codec):
    from native_qml_patch import ZSTD_MAGIC
    offset = data.find(ZSTD_MAGIC, 4)
    while offset >= 0:
        size = int.from_bytes(data[offset - 4:offset], "big")
        if 0 < size <= 131072 and offset + size <= len(data):
            frame = codec.decompress_frame(data[offset:offset + size + 65536], 0, 131072)
            if frame and frame[1] <= size and b"MenuBar" in frame[0]:
                try:
                    root = ET.fromstring(frame[0])
                except ET.ParseError:
                    root = None
                if root is not None and root.tag in ("kpartgui", "gui"):
                    bar = root.find("MenuBar")
                    names = {m.get("name") for m in bar.findall("Menu")} if bar is not None else set()
                    if {"game", "move", "bookmarks", "tools"} <= names:
                        return offset, size, frame[0], root
        offset = data.find(ZSTD_MAGIC, offset + 4)
    return None


def _standards_dll(executable):
    parent = pathlib.Path(executable).resolve().parent
    for cand in sorted(parent.glob("libKF6XmlGui.*")):
        if cand.is_file() and cand.suffix.lower() not in (".pdb", ".exp", ".lib"):
            return cand
    return None


def _standards_compact_bytes(root):
    root = copy.deepcopy(root)
    bar = root.find("MenuBar")
    if bar is not None:
        for name in ("go", "settings"):
            menu = bar.find(f"Menu[@name='{name}']")
            if menu is not None:
                bar.remove(menu)
    raw = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    raw = re.sub(rb">\s+<", b"><", raw).strip()
    raw = raw.replace(b" />", b"/>")
    raw = re.sub(rb"^<\?xml[^>]*\?>", b"", raw)
    raw = re.sub(rb"<!DOCTYPE[^>]*>", b"", raw)
    return raw + b"\n"


def _load_standards_manifest(backup_dir):
    path = pathlib.Path(backup_dir) / STANDARDS_MANIFEST_NAME
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def patch_standards_menus(executable, backup_dir, enabled=True):
    """Remove go/settings from KF6 ui_standards.rc embedded in
    libKF6XmlGui (KXMLGUI re-merges them over kdenliveui.rc).
    Same slot/manifest mechanics as patch_exe_menubar."""
    exe = pathlib.Path(executable).resolve()
    backup_dir = pathlib.Path(backup_dir)
    result = {"status": "noop", "backup_dir": str(backup_dir)}
    if not enabled:
        result["status"] = "disabled"
        return result
    dll = _standards_dll(exe)
    if dll is None:
        result["status"] = "skipped-not-found"
        return result
    from native_qml_patch import _Zstd, _segment_for, _sha256, _write_exe
    codec = _Zstd(dll.parent)
    if not codec.available:
        result["status"] = "skipped-zstd-unavailable"
        return result
    data = dll.read_bytes()
    located = _standards_segment(data, codec)
    if located is None:
        result["status"] = "skipped-not-found"
        return result
    offset, slot_len, raw, root = located
    current = bytes(data[offset:offset + slot_len])
    existing = _load_standards_manifest(backup_dir)
    if existing and existing.get("patched_sha256") == _sha256(current):
        result.update(status="already", offset=offset, slot_len=slot_len)
        return result
    patched = _standards_compact_bytes(root)
    if patched == raw:
        result.update(status="already", offset=offset, slot_len=slot_len)
        return result
    new_segment = _segment_for("zstd", patched, slot_len, codec)
    if new_segment is None:
        result["status"] = "skipped-too-large"
        return result
    reuse_orig = None
    if existing and existing.get("offset") == offset:
        orig_file = backup_dir / str(existing.get("orig_file", ""))
        if orig_file.is_file() and _sha256(orig_file.read_bytes()) == existing.get("orig_sha256"):
            reuse_orig = orig_file.read_bytes()
    orig_segment = reuse_orig if reuse_orig is not None else current
    manifest = {"dll_path": str(dll), "offset": offset, "slot_len": slot_len,
                "kind": "zstd", "orig_sha256": _sha256(orig_segment),
                "patched_sha256": _sha256(new_segment),
                "orig_file": STANDARDS_ORIG_NAME,
                "dll_sha256_before": _sha256(data)}
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        if reuse_orig is None:
            (backup_dir / STANDARDS_ORIG_NAME).write_bytes(orig_segment)
        (backup_dir / STANDARDS_MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    except OSError:
        result["status"] = "blocked-backup-unwritable"
        return result
    try:
        _write_exe(dll, data[:offset] + new_segment + data[offset + slot_len:])
    except OSError:
        result["status"] = "blocked-not-writable"
        return result
    result.update(status="applied", offset=offset, slot_len=slot_len,
                  patched_sha256=manifest["patched_sha256"])
    return result


def restore_standards_menus(executable, backup_dir):
    exe = pathlib.Path(executable).resolve()
    backup_dir = pathlib.Path(backup_dir)
    result = {"status": "noop", "backup_dir": str(backup_dir)}
    manifest = _load_standards_manifest(backup_dir)
    if manifest is None:
        return result
    dll = pathlib.Path(str(manifest.get("dll_path", "")))
    if not dll.is_file():
        dll = _standards_dll(exe)
    if dll is None or not dll.is_file():
        return result
    from native_qml_patch import _sha256, _write_exe
    try:
        offset, slot_len = int(manifest["offset"]), int(manifest["slot_len"])
        orig_segment = (backup_dir / str(manifest["orig_file"])).read_bytes()
        data = dll.read_bytes()
    except (OSError, KeyError, TypeError, ValueError):
        result["status"] = "refused-manifest-unreadable"
        return result
    if _sha256(orig_segment) != manifest.get("orig_sha256"):
        result["status"] = "refused-backup-corrupt"
        return result
    if _sha256(bytes(data[offset:offset + slot_len])) != manifest.get("patched_sha256"):
        result["status"] = "refused-segment-changed"
        return result
    try:
        _write_exe(dll, data[:offset] + orig_segment + data[offset + slot_len:])
    except OSError:
        result["status"] = "blocked-not-writable"
        return result
    result["status"] = "restored"
    return result

# ---------- KDE ToolBarHandler client (libKF6XmlGui string) ----------
# ToolBarHandler is its own XMLGUI client whose generated doc is a
# bare <Menu name="settings"> with no <text>. It builds before the
# main client, so with the standards settings menu removed it
# renders as a literal "No text" top-level menu holding only
# "Toolbars Shown". Length-neutral string rewrite marks that menu
# deleted="true"; the builder then creates no container for it.
TOOLBAR_HANDLER_MANIFEST_NAME = "toolbar-handler-manifest.json"
_TOOLBAR_HANDLER_ORIG = b'<Menu name="settings">        <ActionList name="%1" />'
_TOOLBAR_HANDLER_PATCHED = b'<Menu  deleted="true">        <ActionList name="%1" />'


def patch_toolbar_handler_menu(executable, backup_dir, enabled=True):
    exe = pathlib.Path(executable).resolve()
    backup_dir = pathlib.Path(backup_dir)
    result = {"status": "noop", "backup_dir": str(backup_dir)}
    if not enabled:
        result["status"] = "disabled"
        return result
    dll = _standards_dll(exe)
    if dll is None:
        result["status"] = "skipped-not-found"
        return result
    from native_qml_patch import _write_exe
    try:
        data = dll.read_bytes()
    except OSError:
        result["status"] = "skipped-not-found"
        return result
    if _TOOLBAR_HANDLER_PATCHED in data and _TOOLBAR_HANDLER_ORIG not in data:
        result.update(status="already", offset=data.find(_TOOLBAR_HANDLER_PATCHED))
        return result
    if data.count(_TOOLBAR_HANDLER_ORIG) != 1:
        result["status"] = "skipped-not-found"
        return result
    offset = data.find(_TOOLBAR_HANDLER_ORIG)
    manifest = {"dll_path": str(dll), "offset": offset,
                "orig": _TOOLBAR_HANDLER_ORIG.decode("ascii"),
                "patched": _TOOLBAR_HANDLER_PATCHED.decode("ascii")}
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        (backup_dir / TOOLBAR_HANDLER_MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    except OSError:
        result["status"] = "blocked-backup-unwritable"
        return result
    patched = data[:offset] + _TOOLBAR_HANDLER_PATCHED + data[offset + len(_TOOLBAR_HANDLER_ORIG):]
    try:
        _write_exe(dll, patched)
    except OSError:
        result["status"] = "blocked-not-writable"
        return result
    result.update(status="applied", offset=offset)
    return result


def restore_toolbar_handler_menu(executable, backup_dir):
    exe = pathlib.Path(executable).resolve()
    backup_dir = pathlib.Path(backup_dir)
    result = {"status": "noop", "backup_dir": str(backup_dir)}
    path = backup_dir / TOOLBAR_HANDLER_MANIFEST_NAME
    if not path.is_file():
        return result
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        offset = int(manifest["offset"])
        orig = str(manifest["orig"]).encode("ascii")
        patched = str(manifest["patched"]).encode("ascii")
        dll = pathlib.Path(str(manifest.get("dll_path", "")))
        if not dll.is_file():
            dll = _standards_dll(exe)
        data = dll.read_bytes()
    except (OSError, KeyError, TypeError, ValueError, UnicodeEncodeError):
        result["status"] = "refused-manifest-unreadable"
        return result
    if dll is None or not dll.is_file():
        return result
    if data[offset:offset + len(patched)] != patched:
        result["status"] = "refused-segment-changed"
        return result
    from native_qml_patch import _write_exe
    try:
        _write_exe(dll, data[:offset] + orig + data[offset + len(patched):])
    except OSError:
        result["status"] = "blocked-not-writable"
        return result
    result["status"] = "restored"
    return result


# ---------- Native dock action titles (kdenlive.exe string table) ----------
# KDDockWidgets paints its tab titles from the native action strings; the
# dock objects expose no supported title property through the style plugin.
# These are deliberately narrow, length-neutral replacements in Kdenlive's
# action table. The UTF-16 action id immediately before each title is the
# fail-closed anchor, and NUL padding makes the shorter Premiere names
# terminate cleanly without moving any executable bytes.
DOCK_TITLE_MANIFEST_NAME = "dock-title-manifest.json"
_DOCK_TITLE_SPECS = (
    ("source_monitor", "clipmonitor", b"Clip Monitor", b"Source" + b"\x00" * 6),
    ("program_monitor", "projectmonitor", b"Project Monitor", b"Program" + b"\x00" * 8),
    ("project_bin", "project_bin", b"Project Bin", b"Project" + b"\x00" * 4),
    ("effect_stack", "effect_stack", b"Effect/Composition Stack", b"Effect Controls" + b"\x00" * 9),
    ("undo_history", "undo_history", b"Undo History", b"History" + b"\x00" * 5),
    ("subtitles", "subtitles", b"Subtitles", b"Captions" + b"\x00" * 1),
    ("mixer", "mixer", b"Audio Mixer", b"Track Mixer"),
)


def _dock_title_anchor(action_id, title):
    # Kdenlive stores the action id as a UTF-16 string followed by an
    # additional NUL before the adjacent Latin-1 title string.
    return action_id.encode("utf-16le") + b"\x00\x00" + title


def _load_dock_title_manifest(backup_dir):
    path = pathlib.Path(backup_dir) / DOCK_TITLE_MANIFEST_NAME
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def patch_dock_titles(executable, backup_dir, enabled=True):
    """Rename native dock action strings to Premiere panel names.

    Per-entry incremental since v1.51: specs already patched by an
    earlier release stay patched and are recorded in the manifest
    alongside newly patched ones (offsets locatable via the new
    anchors, original bytes known from the spec table), so the
    manifest-driven restore reverts every rename from any release.
    Any spec in neither state refuses the whole pass unwritten.
    """
    exe = pathlib.Path(executable).resolve()
    backup_dir = pathlib.Path(backup_dir)
    result = {"status": "noop", "backup_dir": str(backup_dir), "entries": []}
    if not enabled:
        result["status"] = "disabled"
        return result
    if not exe.is_file() or exe.suffix.lower() != ".exe":
        result["status"] = "skipped-not-found"
        return result
    try:
        data = exe.read_bytes()
    except OSError:
        result["status"] = "skipped-not-found"
        return result

    planned = []
    recorded = []
    ambiguous = False
    for name, action_id, old, new in _DOCK_TITLE_SPECS:
        item = {"title": name, "status": "pending"}
        result["entries"].append(item)
        old_needle = _dock_title_anchor(action_id, old)
        new_needle = _dock_title_anchor(action_id, new)
        old_count = data.count(old_needle)
        new_count = data.count(new_needle)
        prefix_len = len(action_id.encode("utf-16le")) + 2
        hashes = {"length": len(old),
                  "old_sha256": hashlib.sha256(old).hexdigest(),
                  "patched_sha256": hashlib.sha256(new).hexdigest(),
                  "old_hex": old.hex(), "new_hex": new.hex()}
        if old_count == 1 and new_count == 0:
            offset = data.find(old_needle) + prefix_len
            item.update(status="patched", offset=offset, **hashes)
            planned.append((item, offset, old, new))
            recorded.append(item)
        elif old_count == 0 and new_count == 1:
            offset = data.find(new_needle) + prefix_len
            item.update(status="already", offset=offset, **hashes)
            recorded.append(item)
        else:
            item["status"] = "skipped-not-found"
            ambiguous = True

    if ambiguous:
        result["status"] = "skipped-not-found"
        return result
    if not planned:
        result["status"] = "already"
        return result
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        manifest_entries = []
        for entry in recorded:
            old = next(o for n_, _a, o, _nw in _DOCK_TITLE_SPECS if n_ == entry["title"])
            orig_file = f"dock-title-{entry['title']}.orig.bin"
            (backup_dir / orig_file).write_bytes(old)
            manifest_entries.append({**entry, "orig_file": orig_file})
        manifest = {"exe_path": str(exe),
                    "exe_sha256_before": hashlib.sha256(data).hexdigest(),
                    "entries": manifest_entries}
        (backup_dir / DOCK_TITLE_MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    except OSError:
        result["status"] = "blocked-backup-unwritable"
        return result

    new_data = bytearray(data)
    for _item, offset, _old, new in planned:
        new_data[offset:offset + len(new)] = new
    try:
        from native_qml_patch import _write_exe
        _write_exe(exe, bytes(new_data))
    except OSError:
        result["status"] = "blocked-not-writable"
        return result
    result["status"] = "applied"
    return result


def restore_dock_titles(executable, backup_dir):
    """Restore dock title bytes only when every patched string still matches."""
    exe = pathlib.Path(executable).resolve()
    backup_dir = pathlib.Path(backup_dir)
    result = {"status": "noop", "backup_dir": str(backup_dir), "entries": []}
    manifest = _load_dock_title_manifest(backup_dir)
    if manifest is None or not exe.is_file():
        return result
    try:
        data = bytearray(exe.read_bytes())
    except OSError:
        result["status"] = "refused-manifest-unreadable"
        return result
    planned = []
    for entry in manifest.get("entries", []):
        item = {"title": entry.get("title"), "status": "pending"}
        result["entries"].append(item)
        try:
            offset = int(entry["offset"])
            orig = (backup_dir / str(entry["orig_file"])).read_bytes()
            new = bytes.fromhex(str(entry["new_hex"]))
        except (OSError, KeyError, TypeError, ValueError):
            item["status"] = "refused-manifest-unreadable"
            continue
        if hashlib.sha256(orig).hexdigest() != entry.get("old_sha256"):
            item["status"] = "refused-backup-corrupt"
            continue
        if hashlib.sha256(new).hexdigest() != entry.get("patched_sha256"):
            item["status"] = "refused-manifest-unreadable"
            continue
        if bytes(data[offset:offset + len(new)]) != new:
            item["status"] = "refused-segment-changed"
            continue
        item["status"] = "restored"
        planned.append((offset, orig))
    if any(item["status"] != "restored" for item in result["entries"]):
        result["status"] = "refused"
        return result
    for offset, orig in planned:
        data[offset:offset + len(orig)] = orig
    try:
        from native_qml_patch import _write_exe
        _write_exe(exe, bytes(data))
    except OSError:
        result["status"] = "blocked-not-writable"
        return result
    (backup_dir / DOCK_TITLE_MANIFEST_NAME).unlink(missing_ok=True)
    result["status"] = "restored"
    return result


# ---------- Shortcuts ----------

def shortcut_plan(bindings):
    """Review stored bindings only; do not claim access to unstored runtime defaults."""
    candidates={a:PREMIERE_SHORTCUTS[a] for a in bindings if a in PREMIERE_SHORTCUTS and bindings[a]!=PREMIERE_SHORTCUTS[a]}
    blocked={}
    def keys(sequence):
        return {key.strip().casefold() for key in sequence.split("; ") if key.strip() and key.strip().lower()!="none"}
    while True:
        effective=dict(bindings,**{a:k for a,k in candidates.items() if a not in blocked})
        additions={}
        for action,wanted in candidates.items():
            if action in blocked: continue
            new_keys=keys(wanted)-keys(bindings[action])
            canonical=NATIVE_SHORTCUT_ALIASES.get(action,action)
            collisions=[other for other,value in effective.items()
                        if other!=action and NATIVE_SHORTCUT_ALIASES.get(other,other)!=canonical
                        and new_keys & keys(value)]
            if collisions: additions[action]=collisions
        if not additions: break
        blocked.update(additions)
    return {"changes":{a:k for a,k in candidates.items() if a not in blocked},
            "skipped_conflicts":blocked,"scope":"stored bindings only; runtime defaults and panel contexts require live checks"}


def remap_kdenliverc(cfg):
    """Remap only actions already present in [Shortcuts]. Returns (path,count)."""
    rc = cfg / "kdenliverc"
    if not rc.is_file():
        return None, 0
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str  # preserve case of action ids
    try:
        cp.read(str(rc), encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError, OSError) as e:
        print(f"  WARN: kdenliverc unparseable ({e}); shortcuts left untouched")
        return rc, 0
    if not cp.has_section("Shortcuts"):
        return rc, 0
    changed = 0
    plan=shortcut_plan(dict(cp.items("Shortcuts")))
    for action,seq in plan["changes"].items():
        cp.set("Shortcuts", action, seq); changed += 1
    # Dynamic load_layoutN actions are absent from stored bindings until
    # customized; insert missing ones unless the key is already taken.
    used = {k.strip().casefold() for _, v in cp.items("Shortcuts")
            for k in v.split("; ") if k.strip() and k.strip().lower() != "none"}
    for action, seq in LOAD_LAYOUT_SHORTCUTS.items():
        if not cp.has_option("Shortcuts", action) and seq.casefold() not in used:
            cp.set("Shortcuts", action, seq); used.add(seq.casefold()); changed += 1
    if changed:
        # ConfigParser rewrites lose comments/formatting: acceptable only
        # because make_backup() already snapshotted kdenliverc first.
        tmp = rc.with_name(rc.name + ".kremiere-tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            cp.write(fh)
        os.replace(tmp, rc)
    return rc, changed


def patch_shortcuts_xml(cfg):
    p = cfg / "shortcuts.xml"
    if not p.is_file():
        return None, 0
    try:
        tree = ET.parse(str(p))
    except ET.ParseError:
        return p, 0
    root = tree.getroot()
    root.set(MARKER_ATTR, "1")
    changed = 0
    legacy=list(root.iter("shortcut"))
    bindings={sc.get("name"): (sc.find("key").get("sequence",sc.find("key").text or "") if sc.find("key") is not None else "") for sc in legacy}
    plan=shortcut_plan(bindings)
    for sc in legacy:
        name=sc.get("name")
        if name not in plan["changes"]: continue
        want=plan["changes"][name]; key=sc.find("key")
        if key is None: ET.SubElement(sc,"key",{"sequence":want})
        elif key.get("sequence") is not None: key.set("sequence",want)
        else: key.text=want
        changed+=1
    # Review each native scheme separately; don't compare keys across schemes.
    for group in root.findall(".//ActionProperties"):
        actions=group.findall("Action")
        plan=shortcut_plan({a.get("name"):a.get("shortcut","") for a in actions})
        for action in actions:
            if action.get("name") in plan["changes"]:
                action.set("shortcut",plan["changes"][action.get("name")]); changed+=1
    if changed:
        write_xml(tree, p)
    return p, changed


# ---------- Layouts + theme ----------

BASE_MAPPING = {
    "project_bin": "Project Bin",
    "effect_controls": "Effect Stack",
    "source_monitor": "Clip Monitor widget",
    "program_monitor": "Project Monitor widget",
    "timeline": "Timeline",
    "effects": "Effects",
    "transitions": "Transitions",
    "history": "History",
    "audio_mixer": "Audio Mixer",
    "markers": "Timeline guides/markers (partial)",
    "text_transcript": "Speech Editor + Subtitles (source-transcript editing; timeline editing partial)",
    "scopes": "Waveform/Vectorscope/RGB Parade/Histogram widgets",
    "lumetri_color": "unmapped: use Effects/Composite (no color panel)",
    "essential_graphics": "unmapped: use Subtitles/Titles (partial)",
    "audio_clip_mixer": "Audio Parameters (partial)",
    "essential_sound": "unmapped: use Effect Stack/Audio Mixer (partial)"
}


def premiere_layout(wid, name, panels, unmapped=(), reference="", splitter=None, project_view="list"):
    """One Premiere-named workspace: panel geometry + Kdenlive dock mapping."""
    return {"id": wid, "name": name, "kremiere_version": PATCHER_VERSION,
            "reference_geometry": reference, "panels": panels,
            "splitter": splitter or {"top_row_height_pct": 55,
                                     "left_column_width_pct": 25,
                                     "right_column_width_pct": 20},
            "kdenlive_mapping": dict(BASE_MAPPING),
            "unmapped_panels": list(unmapped),
            "project_options": {"view": project_view, "hover_scrub": True,
                                "views_available": ["list", "icon", "freeform"],
                                "thumbnail_size": "medium"},
            "monitor_options": {"playback_resolution": "Full",
                                "paused_resolution": "Full",
                                "high_quality_playback": True,
                                "display_mode": "composite",
                                "magnification": "Fit",
                                "show_safe_margins": True,
                                "show_guides": False,
                                "snap_in_program_monitor": True,
                                "transparency_grid": False,
                                "loop_playback": False, "button_editor": True},
            "timeline_options": {"show_audio_waveforms": True,
                                 "show_video_thumbnails": True, "snap_to_playhead": True,
                                 "linked_selection": True,
                                 "track_height": "medium",
                                 "scroll_with_playhead": "page",
                                 "show_work_area_bar": True,
                                 "sync_lock_by_default": False,
                                 "filmstrip_thumbnails": True,
                                 "middle_mouse_pan": True, "clip_corners": "square"},
            "effect_controls_options": {"draggable_divider": True,
                                        "show_row_lines": True,
                                        "keyframe_indicators": True},
            "transition_options": {"drag_to_slide_resize": True,
                                   "drag_cut_moves_both": True,
                                   "ab_preview_sliders": True},
            "timecode_options": {"timecode_format": "timecode",
                                 "drop_frame": "auto",
                                 "audio_time_units": "samples",
                                 "show_timecodes_on_clips": False},
            "export_options": {"preview_reduced_resolution": True,
                               "preview_frame_stepping": True,
                               "preview_range_navigation": True,
                               "preview_audio": True,
                               "match_source": True,
                               "render_at_maximum_depth": False},
            "workspace_options": {"reset_key": "Alt+Shift+0",
                                  "lockable": True, "save_changes": True},
            "shortcuts_mode": "premiere", "theme": "premiere_dark",
            "options_status": "reference_only; native settings are listed in NATIVE_DISPLAY_SETTINGS"}


LAYOUTS = [
    premiere_layout("premiere_editing", "Editing", {
        "top_left": ["source_monitor", "effect_controls", "scopes"],
        "top_right": ["program_monitor"],
        "bottom_left": ["project_bin", "effects", "transitions", "markers"],
        "bottom": ["timeline"],
        },
        unmapped=("lumetri_color", "essential_graphics"),
        splitter={"top_row_height_pct": 55, "left_column_width_pct": 50,
                  "right_column_width_pct": 0},
        reference="Source/Effect Controls/Scopes tab group upper-left (recent default capture); Program upper-right; Project bin bottom-left; timeline bottom-center/right full-bleed (no mixer panel in Premiere Editing; native mixer stays a closed dock)"),
    premiere_layout("premiere_assembly", "Assembly", {
        "top_left": ["project_bin"],
        "top_center": ["source_monitor"],
        "top_right": ["program_monitor"],
        "bottom": ["timeline"]},
        reference="Large Project bin top-left; large Source | Program monitors top; timeline bottom (no effects browser; selects/assembly cutting)",
        project_view="icon"),
    premiere_layout("premiere_effects", "Effects", {
        "top_left": ["effect_controls"],
        "top_right": ["program_monitor"],
        "right": ["effects", "transitions"],
        "bottom_left": ["project_bin"],
        "bottom": ["timeline"], "bottom_right": ["audio_mixer"]},
        splitter={"top_row_height_pct": 50, "left_column_width_pct": 25,
                  "right_column_width_pct": 20},
        reference="Effect Controls top-left enlarged; Program Monitor center; Effects/Transitions browser right; taller timeline"),
    premiere_layout("premiere_color", "Color", {
        "top_left": ["program_monitor"],
        "top_right": ["lumetri_color", "scopes"],
        "bottom": ["timeline"]},
        unmapped=("lumetri_color",),
        splitter={"top_row_height_pct": 59, "left_column_width_pct": 66,
                  "right_column_width_pct": 34},
        reference="Color Mode (Premiere 27): maximized Program/Color Monitor (66%), right controls rail in the top zone (Color Management/Properties) mapped to native Effect Stack + scopes tabs, full-width bottom strip (controls + clip filmstrip; timeline is the native analogue)"),
    premiere_layout("premiere_audio", "Audio", {
        "top_left": ["project_bin"],
        "top_center": ["audio_clip_mixer", "audio_mixer"],
        "top_right": ["program_monitor"],
        "right_full_height": ["essential_sound"],
        "bottom": ["timeline"]},
        unmapped=("audio_clip_mixer", "essential_sound"),
        splitter={"top_row_height_pct": 62, "left_column_width_pct": 29,
                  "right_column_width_pct": 29},
        reference="Project top-left; clip/track mixer column left-center; Program Monitor center; full-height right rail (Essential Sound) mapped to native Effect Stack; timeline bottom"),
    premiere_layout("premiere_text", "Captions and Graphics", {
        "left": ["text_transcript"],
        "top_right": ["program_monitor"],
        "right_full_height": ["properties", "essential_graphics"],
        "bottom_left": ["project_bin"],
        "bottom": ["timeline"]},
        unmapped=("text_transcript", "properties", "essential_graphics"),
        splitter={"top_row_height_pct": 59, "left_column_width_pct": 29,
                  "right_column_width_pct": 29},
        reference="Captions and Graphics workspace (Adobe annotated capture): Text/transcript panel top-left (29%), Program Monitor center (42%), Properties/Graphics Templates rail full-height right (29%) mapped to native Clip Properties/Effect Stack tabs, Project panel bottom-left, timeline bottom-center")
]

# Real Kdenlive dock layouts (KDDockWidgets serialization v3, as written by
# Kdenlive's Manage Layouts export; widget uniqueNames per KDE/kdenlive
# data/layouts/editing.json). Rows: (tabbed dock widgets, width fraction).
KDENLIVE_WIDGETS = ["clip_properties", "timeline", "project_bin", "library",
    "textedit", "subtitles", "timeremap", "markers", "screengrab",
    "audiospectrum", "clipmonitor", "projectmonitor", "notes_widget",
    "media_browser", "onlineresources", "effect_stack", "effect_list",
    "transition_list", "undo_history", "mixer", "vectorscope", "waveform",
    "rgb_parade", "histogram"]
REAL_LAYOUTS = {
    # Recent default-workspace capture: two upper groups, Source active;
    # Effect Controls and Lumetri scopes share its tab group (no History tab).
    "premiere_editing": {"top": [(["clipmonitor", "effect_stack", "clip_properties", "waveform", "vectorscope", "rgb_parade", "histogram"], .50),
                                 (["projectmonitor"], .50)],
                       "bottom": [(["project_bin", "media_browser", "effect_list", "transition_list", "markers"], .20),
                                  (["timeline"], .80)]},
    "premiere_assembly": {"top": [(["project_bin", "media_browser"], .40),
                                  (["clipmonitor"], .30), (["projectmonitor"], .30)],
                          "bottom": [(["timeline"], 1.0)]},
    "premiere_effects": {"top": [(["effect_stack", "clip_properties"], .30),
                                 (["projectmonitor"], .40),
                                 (["effect_list", "transition_list"], .30)],
                         "bottom": [(["project_bin", "media_browser"], .26),
                                    (["timeline"], .66), (["mixer"], .08)]},
    # Premiere 27 Color Mode screenshot: Program monitor 66% top-left,
    # controls rail 34% in the top zone only, full-width bottom strip
    # (controls + filmstrip; timeline is the native analogue).
    # Effect Stack is the Color Management/Properties analogue, not Lumetri.
    "premiere_color": {"top": [(["projectmonitor"], .66),
                               (["effect_stack", "clip_properties", "waveform",
                                 "vectorscope", "rgb_parade", "histogram"], .34)],
                       "bottom": [(["timeline"], 1.0)]},
    # Recent Audio workspace screenshot: Project top-left, mixer column
    # left-center, Program center, Essential Sound full-height right rail,
    # timeline bottom. Effect Stack is the Essential Sound analogue.
    "premiere_audio": {"top": [(["project_bin", "media_browser"], .25),
                               (["mixer"], .17), (["projectmonitor"], .58)],
                       "bottom": [(["timeline"], 1.0)],
                       "right_sidebar": {"tabs": ["effect_stack", "clip_properties"], "width_pct": 29}},
    # Adobe Captions and Graphics capture: Text panel top-left (29%),
    # Program center (42%), Properties/Graphics rail full-height right
    # (29%, Clip Properties/Effect Stack analogue), Project bottom-left,
    # timeline bottom-center.
    "premiere_text": {"top": [(["textedit", "subtitles"], .41),
                              (["projectmonitor"], .59)],
                      "bottom": [(["project_bin"], .41), (["timeline"], .59)],
                      "right_sidebar": {"tabs": ["clip_properties", "effect_stack"], "width_pct": 29}},
}

def _sizing(w, h, pct, x=0, y=0):
    return {"geometry": {"height": h, "width": w, "x": x, "y": y},
            "maxSizeHint": {"height": 524317, "width": 524327},
            "minSize": {"height": 60, "width": 80},
            "percentageWithinParent": pct}


def parse_screen_size(value):
    try:
        width, height = (int(part) for part in value.lower().split("x"))
        if width < 1024 or height < 720:
            raise ValueError
        return width, height
    except (ValueError, AttributeError):
        raise argparse.ArgumentTypeError("screen size must be WIDTHxHEIGHT, at least 1024x720")


def build_kddock_layout(wid, screen_size=(1920, 1080)):
    spec = REAL_LAYOUTS[wid]
    data = next(d for d in LAYOUTS if d["id"] == wid)
    top_pct = data["splitter"]["top_row_height_pct"] / 100.0
    screen_w, screen_h = screen_size
    if screen_w < 1024 or screen_h < 720:
        raise ValueError("screen size must be at least 1024x720")
    # Logical pixels. Reserve the same window and toolbar insets as the upstream
    # reference, but constrain the window to the requested screen dimensions.
    W, H = screen_w - 6, screen_h - 151
    sidebar = spec.get("right_sidebar")
    side_w = round(W * sidebar["width_pct"] / 100) if sidebar else 0
    content_w = W - side_w
    frames, visible = {}, []
    next_id = [2000]

    def leaf(tabs, x, y, w, h, pct, local_x=0):
        fid = str(next_id[0]); next_id[0] += 1
        frames[fid] = {"currentTabIndex": 0, "dockWidgets": list(tabs),
                       "geometry": {"height": h, "width": w, "x": x, "y": y},
                       "id": fid, "isNull": False,
                       "mainWindowUniqueName": "KdenliveKDDock",
                       "objectName": tabs[0], "options": 0}
        visible.extend(tabs)
        return {"guestId": fid, "isContainer": False, "isVisible": True,
                "sizingInfo": _sizing(w, h, pct, x=local_x)}

    def row(frames_spec, y, h):
        # Respect our serialized 80px minimum on narrow screens. Rebalance the
        # largest region when a slim native mixer would fall below that floor.
        widths = [round(content_w * frac) for _, frac in frames_spec]
        widths[-1] = content_w - sum(widths[:-1])
        widths = [max(80, width) for width in widths]
        excess = sum(widths) - content_w
        if excess > 0:
            widest = max(range(len(widths)), key=widths.__getitem__)
            widths[widest] -= excess
        leaves, x = [], 0
        for (tabs, _), w in zip(frames_spec, widths):
            leaves.append(leaf(tabs, x, y, w, h, w / content_w, local_x=x))
            x += w
        return leaves

    top_h = round(H * top_pct)
    top = {"children": row(spec["top"], 0, top_h), "isContainer": True,
           "isVisible": False, "orientation": 1,
           "sizingInfo": _sizing(content_w, top_h, top_pct)}
    bot_h = H - top_h
    bot = {"children": row(spec["bottom"], top_h, bot_h), "isContainer": True,
           "isVisible": False, "orientation": 1,
           "sizingInfo": _sizing(content_w, bot_h, 1.0 - top_pct, y=top_h)}
    vbox = {"children": [top, bot], "isContainer": True, "isVisible": False,
            "orientation": 2, "sizingInfo": _sizing(content_w, H, content_w / W)}
    children = [vbox]
    if sidebar:
        children.append(leaf(sidebar["tabs"], content_w, 0, side_w, H,
                             side_w / W, local_x=content_w))
    root = {"children": children, "isContainer": True, "isVisible": False,
            "orientation": 1, "sizingInfo": _sizing(W, H, 0.0)}
    all_docks = [{"lastCloseReason": 0,
                  "lastPosition": {"lastFloatingGeometry": {"height": 0, "width": 0, "x": 0, "y": 0},
                                   "lastOverlayedGeometries": [],
                                   "placeholders": [{"isFloatingWindow": False, "itemIndex": 0,
                                                     "mainWindowUniqueName": "KdenliveKDDock"}],
                                   "tabIndex": 0, "wasFloating": False},
                  "uniqueName": n} for n in KDENLIVE_WIDGETS]
    return {"kdenliveInfo": [{"layoutVersion": 1, "displayName": data["name"],
                              "id": wid + "_kddock", "default": False, "vertical": False}],
            "allDockWidgets": all_docks,
            "closedDockWidgets": [n for n in KDENLIVE_WIDGETS if n not in visible],
            "floatingWindows": [],
            "mainWindows": [{"affinities": None,
                             "geometry": {"height": screen_h - 81, "width": screen_w - 4, "x": 1, "y": 31},
                             "isVisible": True,
                             "multiSplitterLayout": {"frames": frames, "layout": root},
                             "normalGeometry": {"height": 0, "width": 0, "x": 0, "y": 0},
                             "options": 0, "screenIndex": 0,
                             "screenSize": {"height": screen_h, "width": screen_w},
                             "uniqueName": "KdenliveKDDock", "windowState": 0}],
            "screenInfo": [{"devicePixelRatio": 1.0,
                            "geometry": {"height": screen_h, "width": screen_w, "x": 0, "y": 0},
                            "index": 0, "name": ""}],
            "serializationVersion": 3}


def valid_kddock_layout(d):
    """Check tree/frame references and widget coverage, not just file presence."""
    try:
        if d["serializationVersion"] != 3:
            return False
        split = d["mainWindows"][0]["multiSplitterLayout"]
        frames = split["frames"]
        guests = []
        def visit(node):
            g = node["sizingInfo"]["geometry"]
            if g["width"] <= 0 or g["height"] <= 0 or g["x"] < 0 or g["y"] < 0:
                raise ValueError("invalid node geometry")
            if node["isContainer"]:
                horizontal = node["orientation"] == 1
                if node["orientation"] not in (1, 2) or not node["children"]:
                    raise ValueError("invalid split")
                edge = 0
                for child in node["children"]:
                    cg = child["sizingInfo"]["geometry"]
                    if horizontal:
                        if cg["x"] != edge or cg["y"] != 0 or cg["height"] != g["height"]:
                            raise ValueError("horizontal split does not tile its parent")
                        edge += cg["width"]
                    else:
                        if cg["y"] != edge or cg["x"] != 0 or cg["width"] != g["width"]:
                            raise ValueError("vertical split does not tile its parent")
                        edge += cg["height"]
                    visit(child)
                if edge != g["width" if horizontal else "height"]:
                    raise ValueError("split extent does not match its parent")
            else:
                guests.append(node["guestId"])
        visit(split["layout"])
        if len(guests) != len(set(guests)) or set(guests) != set(frames):
            return False
        visible = []
        for fid, frame in frames.items():
            tabs = frame["dockWidgets"]
            if frame["id"] != fid or not tabs or not 0 <= frame["currentTabIndex"] < len(tabs):
                return False
            if frame["geometry"]["width"] <= 0 or frame["geometry"]["height"] <= 0:
                return False
            visible.extend(tabs)
        closed = d["closedDockWidgets"]
        universe = [dock["uniqueName"] for dock in d["allDockWidgets"]]
        return ("timeline" in visible and len(visible) == len(set(visible))
                and len(closed) == len(set(closed)) and not set(visible) & set(closed)
                and len(universe) == len(set(universe))
                and set(visible) | set(closed) == set(universe) == set(KDENLIVE_WIDGETS))
    except (KeyError, TypeError, IndexError, ValueError):
        return False


# Source: KDE/kdenlive src/kdenlivesettings.kcfg. These are native global
# preferences, not the aspirational per-workspace options in reference JSON.
NATIVE_DISPLAY_SETTINGS = {
    "bin": {"hoverPreview": "true"},
    "timeline": {"videothumbnails": "true", "audiothumbnails": "true", "autoscroll": "true"},
    "unmanaged": {"snaptopoints": "true", "showdescriptioncolumn": "false"},
    # Premiere defaults: dock tabs on top (Kdenlive default is bottom),
    # 15-minute autosave, 1-second default transition/fade duration.
    "misc": {"tabposition": "0", "autosave_time": "15",
             "transition_duration": "00:00:01:00", "fade_duration": "00:00:01:00"},
}


def patch_native_display(cfg):
    rc = cfg / "kdenliverc"
    if not rc.is_file():
        return 0
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(str(rc), encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError, OSError):
        return 0
    changed = 0
    for group, values in NATIVE_DISPLAY_SETTINGS.items():
        if not cp.has_section(group):
            cp.add_section(group)
        for key, value in values.items():
            if cp.get(group, key, fallback=None) != value:
                cp.set(group, key, value)
                changed += 1
    if changed:
        import io
        out = io.StringIO()
        cp.write(out)
        write_text_atomic(rc, out.getvalue())
    return changed


def patch_layouts_order(cfg):
    """Put Premiere workspaces first in [unmanaged] layoutsOrder.

    Kdenlive appends unknown layout ids to this list on load and the
    switcher shows only the first five, so without this the Premiere
    layouts never surface in the toolbar switcher. Other ids keep their
    relative order after the Premiere six. Returns 1 if rewritten.
    """
    rc = cfg / "kdenliverc"
    if not rc.is_file():
        return 0
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(str(rc), encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError, OSError):
        return 0
    if not cp.has_section("unmanaged"):
        cp.add_section("unmanaged")
    current = [i.strip() for i in cp.get("unmanaged", "layoutsOrder", fallback="").split(",") if i.strip()]
    legacy_ids = {wid.removesuffix("_kddock") for wid in PREMIERE_LAYOUT_ORDER}
    ordered = PREMIERE_LAYOUT_ORDER + [i for i in current if i not in PREMIERE_LAYOUT_ORDER and i not in legacy_ids]
    value = ",".join(ordered)
    if cp.get("unmanaged", "layoutsOrder", fallback=None) == value:
        return 0
    cp.set("unmanaged", "layoutsOrder", value)
    import io
    out = io.StringIO()
    cp.write(out)
    write_text_atomic(rc, out.getvalue())
    return 1


THEME_PALETTES = {
    # Premiere 26 "Darkest" measured tokens (FilmCraft), mapped to Qt roles.
    "premiere_dark": [("window", "#1d1d1d"), ("base", "#0e0e0e"),
        ("alternate-base", "#202020"), ("window-text", "#d1d1d1"),
        ("text", "#d1d1d1"), ("button-text", "#d1d1d1"),
        ("highlight", "#2f6bdf"), ("highlighted-text", "#ffffff"),
        ("link", "#4096f3"), ("button", "#2a2a2a"), ("light", "#3a3a3a"),
        ("mid", "#303030"), ("dark", "#1d1d1d"), ("shadow", "#000000")],
    "premiere_light": [("window", "#e8e8e8"), ("base", "#fafafa"),
        ("alternate-base", "#e0e0e0"), ("window-text", "#222222"),
        ("text", "#222222"), ("button-text", "#222222"),
        ("highlight", "#2f6bdf"), ("highlighted-text", "#ffffff"),
        ("link", "#2f6bdf"), ("button", "#e8e8e8"), ("light", "#ffffff"),
        ("mid", "#c8c8c8"), ("dark", "#aaaaaa"), ("shadow", "#000000")],
    "premiere_black": [("window", "#141414"), ("base", "#0e0e0e"),
        ("alternate-base", "#1c1c1c"), ("window-text", "#d1d1d1"),
        ("text", "#d1d1d1"), ("button-text", "#d1d1d1"),
        ("highlight", "#2f6bdf"), ("highlighted-text", "#ffffff"),
        ("link", "#4096f3"), ("button", "#262626"), ("light", "#333333"),
        ("mid", "#1f1f1f"), ("dark", "#121212"), ("shadow", "#000000")],
}


# Premiere-dark skin surfaces KConfig actually repaints (kdenlivesettings.kcfg):
# [sdl] monitor surround and [unmanaged] timeline clip-type colors. Clip
# colors are original dark tints approximating Premiere's default per-type
# clip bodies (video steel blue, audio green, title purple, image teal,
# slideshow warm brown); unset (alpha 0) keeps Kdenlive's palette-derived
# default, so only non-default values count as user choices. Monitor guide
# colors approximate Premiere's white safe-margin borders (safeColor) and
# blue on-monitor effect handles (overlayColor, the Premiere accent token)
# instead of Kdenlive's amber/cyan defaults.
SKIN_DISPLAY_SETTINGS = {
    "sdl": {"window_background": "#1d1d1d", "monitor_background": "#1d1d1d"},
    "unmanaged": {"videoColor": "#265d68", "audioColor": "#34541d",
                  "titleColor": "#721886", "imageColor": "#37626b",
                  "slideshowColor": "#71593a",
                  # Waveform channel colors: render-green #2d9d78 lightened
                  # toward white so they read on the dark audio clip body.
                  "thumbColor1": "#96cdbc", "thumbColor2": "#7fbca6",
                  "safeColor": "#ffffff", "overlayColor": "#2f6bdf"},
}
SKIN_DEFAULTS = {("sdl", "window_background"): "#535353",
                 ("sdl", "monitor_background"): "black",
                 ("unmanaged", "videoColor"): "#00000000",
                 ("unmanaged", "audioColor"): "#00000000",
                 ("unmanaged", "titleColor"): "#00000000",
                 ("unmanaged", "imageColor"): "#00000000",
                 ("unmanaged", "slideshowColor"): "#00000000",
                 ("unmanaged", "thumbColor1"): "#2ac1a0",
                 ("unmanaged", "thumbColor2"): "#2ed172",
                 ("unmanaged", "safeColor"): "#ffcc00",
                 ("unmanaged", "overlayColor"): "#00ffff"}


def patch_skin_display(rc, enabled=True, baseline=None):
    """Apply/restore skin rc keys. ``baseline`` {(group,key): value|None}
    from the pre-patch rc wins over current values when deciding whether a
    key is a user choice that must never be overwritten."""
    rc = pathlib.Path(rc)
    if not rc.is_file():
        return 0
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(str(rc), encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError, OSError):
        return 0
    changed = 0
    for group, values in SKIN_DISPLAY_SETTINGS.items():
        for key, skin_value in values.items():
            current = cp.get(group, key, fallback=None)
            if baseline is not None and (group, key) in baseline:
                original = baseline[(group, key)]
            else:
                original = current
            user_custom = (original is not None and original != skin_value
                           and original != SKIN_DEFAULTS.get((group, key)))
            if user_custom:
                continue
            desired = skin_value if enabled else original
            if desired == current:
                continue
            if not cp.has_section(group):
                cp.add_section(group)
            if desired is None:
                cp.remove_option(group, key)
            else:
                cp.set(group, key, desired)
            changed += 1
    if changed:
        import io
        out = io.StringIO()
        cp.write(out)
        write_text_atomic(rc, out.getvalue())
    return changed


def build_theme_tree(style_name="premiere_dark"):
    root = ET.Element("kxmlguiversion", {"version": "1"})
    style = ET.SubElement(root, "style", {"name": style_name})
    pal = ET.SubElement(style, "palette")
    for role, val in THEME_PALETTES[style_name]:
        c = ET.SubElement(pal, "color", {"name": role}); c.text = val
    return ET.ElementTree(root)


def patch_layouts_and_theme(cfg, created, screen_size=(1920, 1080)):
    changed = 0
    layouts = cfg / "layouts"; layouts.mkdir(exist_ok=True)
    for data in LAYOUTS:
        p = layouts / f"{data['id']}.json"
        payload = json.dumps(data, indent=2) + "\n"
        if p.is_file() and p.read_text(encoding="utf-8") == payload:
            continue
        if not p.exists():
            created.append(p)
        write_text_atomic(p, payload); changed += 1
    for wid in REAL_LAYOUTS:
        p = layouts / f"{wid}_kddock.json"
        payload = json.dumps(build_kddock_layout(wid, screen_size=screen_size), indent=1) + "\n"
        if p.is_file() and p.read_text(encoding="utf-8") == payload:
            continue
        if not p.exists():
            created.append(p)
        write_text_atomic(p, payload); changed += 1
    themes = cfg / "themes"; themes.mkdir(exist_ok=True)
    for fname, style in (("premiere.kxmltheme", "premiere_dark"),
                         ("premiere_light.kxmltheme", "premiere_light"),
                         ("premiere_black.kxmltheme", "premiere_black")):
        theme = themes / fname
        stream = io.BytesIO()
        build_theme_tree(style).write(stream, encoding="utf-8", xml_declaration=True)
        if not (theme.is_file() and theme.read_bytes().replace(b"\r\n", b"\n") == stream.getvalue()):
            if not theme.exists():
                created.append(theme)
            write_xml(build_theme_tree(style), theme)
            changed += 1
    ref = cfg / "premiere_shortcuts.json"
    payload = json.dumps(PREMIERE_SHORTCUTS, indent=2) + "\n"
    if not (ref.is_file() and ref.read_text(encoding="utf-8") == payload):
        if not ref.exists():
            created.append(ref)
        write_text_atomic(ref, payload); changed += 1
    return changed


# ---------- Commands ----------

def apply(cfg_override=None, kxmlgui_override=None, force=False, dry_run=False,
          screen_size=(1920, 1080)):
    cfg, gui = resolve_dirs(cfg_override, kxmlgui_override)
    if not cfg.is_dir():
        print(f"ERROR: config dir not found: {cfg}\nRun Kdenlive once, or pass --config-dir.")
        return 1
    if dry_run:
        print(f"[dry-run] would patch menubar under {gui}, layouts/theme under {cfg}; screen {screen_size[0]}x{screen_size[1]}")
        return 0
    backup = None if (already_patched(cfg, gui) and not force) else make_backup(cfg, gui)
    created = []
    results = []

    gui.mkdir(parents=True, exist_ok=True)
    before = set(gui.iterdir())
    mpath, mchanged, mdetail = patch_menubar(gui, force)
    if mchanged and mpath not in before:
        created.append(mpath)
    results.append(f"menubar: {mdetail}")

    rc, n = remap_kdenliverc(cfg)
    results.append(f"kdenliverc shortcuts remapped: {n}" if rc else "kdenliverc: not found (skipped)")
    sp, n2 = patch_shortcuts_xml(cfg)
    if sp:
        results.append(f"shortcuts.xml remapped: {n2}")

    results.append(f"native display settings changed: {patch_native_display(cfg)}")
    results.append(f"dark skin settings changed: {patch_skin_display(cfg / 'kdenliverc')}")
    n3 = patch_layouts_and_theme(cfg, created, screen_size=screen_size)
    results.append(f"layout/theme files written: {n3}")
    results.append(f"layouts order updated: {patch_layouts_order(cfg)}")

    manifest = cfg / "kremiere.json"
    prev_created, prev_backup = [], None
    if manifest.is_file():
        try:
            prev = json.loads(manifest.read_text(encoding="utf-8"))
            prev_created = prev.get("created_files", []) or []
            prev_backup = prev.get("backup")
        except Exception:
            pass
    payload = json.dumps({
        "version": PATCHER_VERSION, "patched_utc": datetime.now(timezone.utc).isoformat(),
        "backup": str(backup) if backup else prev_backup,
        "created_files": sorted(set(prev_created) | {str(p) for p in created}),
        "patched_files": [str(mpath)] + ([str(rc)] if rc else []) +
                         ([str(sp)] if sp else []),
    }, indent=2)
    write_text_atomic(manifest, payload)
    for r in results:
        print(" ", r)
    print("Apply: OK (backup taken first; rollback with `rollback`)")
    return 0


def _parse_ok_xml(p):
    try:
        return ET.parse(str(p)).getroot()
    except Exception:
        return None


def verify(cfg_override=None, kxmlgui_override=None, as_json=False):
    cfg, gui = resolve_dirs(cfg_override, kxmlgui_override)
    checks = []
    results = []

    def check(name, ok, detail=""):
        checks.append(ok)
        results.append({"name": name, "ok": bool(ok), "detail": detail})
        if not as_json:
            print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}")

    target = next((gui / n for n in ("kdenliveui.rc", "menubar.xml") if (gui / n).is_file()), None)
    root = _parse_ok_xml(target) if target else None
    menus = []
    if root is not None:
        mb = find_menubar(root)
        if mb is not None:
            menus = [m.get("name") for m in mb.findall("Menu")]
    check("menubar valid XML + workspace menus",
          root is not None and all(m in menus for m in ("clip", "sequence", "markers")),
          f"({target.name if target else 'missing'}; menus={menus})")

    for data in LAYOUTS:
        p = cfg / "layouts" / f"{data['id']}.json"
        ok = False
        if p.is_file():
            try:
                ok = json.loads(p.read_text(encoding="utf-8")).get("id") == data["id"]
            except Exception:
                ok = False
        check(f"layout {data['id']}.json", ok)

    theme = cfg / "themes" / "premiere.kxmltheme"
    check("theme valid XML", theme.is_file() and _parse_ok_xml(theme) is not None)
    light = cfg / "themes" / "premiere_light.kxmltheme"
    check("light theme valid XML", light.is_file() and _parse_ok_xml(light) is not None)
    black = cfg / "themes" / "premiere_black.kxmltheme"
    check("black theme valid XML", black.is_file() and _parse_ok_xml(black) is not None)

    for wid in REAL_LAYOUTS:
        p = cfg / "layouts" / f"{wid}_kddock.json"
        ok = False
        if p.is_file():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                ok = d["kdenliveInfo"][0]["id"] == wid + "_kddock" and valid_kddock_layout(d)
            except Exception:
                ok = False
        check(f"real Kdenlive layout {wid}_kddock.json", ok)

    ref = cfg / "premiere_shortcuts.json"
    ok = ref.is_file()
    if ok:
        try:
            ok = len(json.loads(ref.read_text(encoding="utf-8"))) >= 10
        except Exception:
            ok = False
    check("premiere_shortcuts.json reference", ok)

    if as_json:
        print(json.dumps({"checks": results, "passed": sum(checks),
                          "total": len(checks), "ok": all(checks)}))
    else:
        print(f"Verify: {sum(checks)}/{len(checks)} passed")
    return 0 if all(checks) else 1


def rollback(cfg_override=None, kxmlgui_override=None):
    cfg, gui = resolve_dirs(cfg_override, kxmlgui_override)
    dest = latest_backup(cfg)
    if dest is None:
        print("ERROR: no KREMIERE backup found"); return 1

    # Remove files apply() created (recorded in kremiere.json), safely scoped.
    manifest = cfg / "kremiere.json"
    if manifest.is_file():
        try:
            for f in json.loads(manifest.read_text(encoding="utf-8")).get("created_files", []):
                p = pathlib.Path(f)
                if p.is_file() and (p.is_relative_to(cfg) or p.is_relative_to(gui)):
                    p.unlink()
        except Exception as e:
            print(f"WARN: created-file cleanup: {e}")

    for label, target in (("kdenlive_cfg", cfg), ("kxmlgui", gui)):
        snap = dest / label
        if not snap.is_dir():
            continue
        for item in snap.iterdir():
            dst = target / item.name
            if item.is_dir():
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(item, dst)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, dst)
    # Orphan guard: our created menubar.xml may outlive a lost/deleted manifest.
    for name in ("menubar.xml", "kdenliveui.rc"):
        orphan = gui / name
        if orphan.is_file() and not (dest / "kxmlgui" / name).exists():
            r = _parse_ok_xml(orphan)
            if r is not None and r.get(MARKER_ATTR) == "1":
                orphan.unlink()
    if manifest.is_file() and not (dest / "kdenlive_cfg" / "kremiere.json").exists():
        manifest.unlink()
    for d in (cfg / "layouts", cfg / "themes"):
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()
    print(f"Rollback: restored from {dest}")
    return 0


def list_backups(cfg_override=None, kxmlgui_override=None, keep=None, as_json=False):
    cfg, _gui = resolve_dirs(cfg_override, kxmlgui_override)
    root = backup_root(cfg)
    dirs = sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.name) if root.is_dir() else []
    pruned = []
    if keep is not None and keep >= 0 and len(dirs) > keep:
        for d in dirs[: len(dirs) - keep]:
            shutil.rmtree(d); pruned.append(d.name)
        dirs = dirs[len(pruned):]
    if as_json:
        print(json.dumps({"backups": [d.name for d in dirs],
                          "latest": dirs[-1].name if dirs else None,
                          "pruned": pruned}))
        return 0
    if not dirs:
        print(f"No KREMIERE backups under {root}")
        return 0
    latest = dirs[-1]
    for d in dirs:
        print(f"  {d.name}{'  (latest, rollback target)' if d == latest else ''}")
    for name in pruned:
        print(f"Pruned: {name}")
    return 0

def parity(cfg_override=None, kxmlgui_override=None, min_score=0.0, as_json=False):
    cfg, gui = resolve_dirs(cfg_override, kxmlgui_override)
    areas = {}

    def area(name, present, total, missing):
        areas[name] = {"present": present, "total": total,
                       "percent": round(100 * present / total, 1) if total else 0.0,
                       "missing": missing}

    target = next((gui / n for n in ("kdenliveui.rc", "menubar.xml") if (gui / n).is_file()), None)
    root = _parse_ok_xml(target) if target else None
    menus = []
    if root is not None and find_menubar(root) is not None:
        menus = [m.get("name") for m in find_menubar(root).findall("Menu")]
    miss = [m for m in PREMIERE_ORDER if m not in menus]
    area("menus", len(PREMIERE_ORDER) - len(miss), len(PREMIERE_ORDER), miss)
    got = {}
    rc = cfg / "kdenliverc"
    if rc.is_file():
        cp = configparser.ConfigParser(strict=False)
        try:
            cp.read(str(rc), encoding="utf-8")
            if cp.has_section("Shortcuts"):
                got.update(dict(cp.items("Shortcuts")))
        except Exception:
            pass
    sx = cfg / "shortcuts.xml"
    if sx.is_file():
        r = _parse_ok_xml(sx)
        if r is not None:
            for sc in r.iter("shortcut"):
                key = sc.find("key")
                if sc.get("name") and key is not None and key.get("sequence"):
                    got.setdefault(sc.get("name"), key.get("sequence"))
            for action in r.findall(".//ActionProperties/Action"):
                if action.get("name") and action.get("shortcut") is not None:
                    got.setdefault(action.get("name"), action.get("shortcut"))
    miss = [a for a, s in PREMIERE_SHORTCUTS.items() if got.get(a) != s]
    area("shortcuts", len(PREMIERE_SHORTCUTS) - len(miss), len(PREMIERE_SHORTCUTS), miss)
    miss = [d["id"] for d in LAYOUTS if not (cfg / "layouts" / f"{d['id']}.json").is_file()]
    for w in REAL_LAYOUTS:
        try:
            d = json.loads((cfg / "layouts" / f"{w}_kddock.json").read_text(encoding="utf-8"))
            ok_layout = d["kdenliveInfo"][0]["id"] == w + "_kddock" and valid_kddock_layout(d)
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            ok_layout = False
        if not ok_layout:
            miss.append(w + "_kddock")
    area("workspaces", len(LAYOUTS) + len(REAL_LAYOUTS) - len(miss), len(LAYOUTS) + len(REAL_LAYOUTS), miss)
    tnames = ["premiere.kxmltheme", "premiere_light.kxmltheme", "premiere_black.kxmltheme"]
    miss = [t for t in tnames if not (cfg / "themes" / t).is_file()]
    area("themes", len(tnames) - len(miss), len(tnames), miss)
    overall = round(sum(a["percent"] for a in areas.values()) / len(areas), 1)
    ok = overall >= min_score
    if as_json:
        print(json.dumps({"areas": areas, "overall_percent": overall,
                          "min": min_score, "ok": ok,
                          "measurement": "config coverage; not visual or behavioral Premiere parity"}))
    else:
        for name, a in areas.items():
            print(f"  {name}: {a['present']}/{a['total']} ({a['percent']}%)")
            if a["missing"]:
                print(f"    missing: {', '.join(a['missing'][:12])}")
        print("Measurement: config coverage; not visual or behavioral Premiere parity")
        print(f"Parity: {overall}% (min {min_score}%) {'OK' if ok else 'BELOW MINIMUM'}")
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kremiere", description=__doc__)
    ap.add_argument("--config-dir", help="override Kdenlive config dir")
    ap.add_argument("--kxmlgui-dir", help="override kxmlgui5/kdenlive dir")
    ap.add_argument("--json", action="store_true", dest="as_json",
                    help="machine-readable JSON output (detect/verify/backups/parity)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("detect")
    sub.add_parser("backup")
    p = sub.add_parser("apply"); p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--screen-size", type=parse_screen_size, default=(1920, 1080),
                   help="layout reference screen in logical pixels, e.g. 1366x768 (default: 1920x1080)")
    sub.add_parser("verify")
    sub.add_parser("rollback")
    sub.add_parser("uninstall")
    b = sub.add_parser("backups"); b.add_argument("--keep", type=int, default=None)
    pp = sub.add_parser("parity"); pp.add_argument("--min", type=float, default=0.0)
    a = ap.parse_args(argv)
    kw = {"cfg_override": a.config_dir, "kxmlgui_override": a.kxmlgui_dir}
    if a.cmd == "detect":
        info = detect(quiet=a.as_json, **kw)
        if a.as_json:
            print(json.dumps(info))
        return 0
    if a.cmd == "backup":
        cfg, gui = resolve_dirs(a.config_dir, a.kxmlgui_dir)
        return 0 if make_backup(cfg, gui) else 1
    if a.cmd == "apply":
        return apply(force=a.force, dry_run=a.dry_run, screen_size=a.screen_size, **kw)
    if a.cmd == "verify":
        return verify(as_json=a.as_json, **kw)
    if a.cmd in ("rollback", "uninstall"):
        return rollback(**kw)
    if a.cmd == "backups":
        return list_backups(keep=a.keep, as_json=a.as_json, **kw)
    if a.cmd == "parity":
        return parity(min_score=a.min, as_json=a.as_json, **kw)
    return 2


if __name__ == "__main__":
    sys.exit(main())
