"""Stdlib unittest suite: run `python -m unittest discover -s tests -v`."""
import configparser
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import patcher  # noqa: E402


class CycleTest(unittest.TestCase):
    def setUp(self):
        default_exe = patch("patcher.default_menu_executable", return_value=None)
        default_exe.start()
        self.addCleanup(default_exe.stop)
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.cfg = self.tmp / "kdenlive"; self.cfg.mkdir()
        self.gui = self.tmp / "kxmlgui5" / "kdenlive"; self.gui.mkdir(parents=True)
        # Pre-existing user config that must survive apply+rollback.
        rc = self.cfg / "kdenliverc"
        rc.write_text("[Shortcuts]\nfile_save=Ctrl+S\nedit_undo=Ctrl+Z\ntool_selection=X\nmy_custom=Ctrl+Q\n\n[General]\nfoo=bar\n", encoding="utf-8")
        self.rc_orig = rc.read_text(encoding="utf-8")
        # Existing .rc with a custom menu: merge must preserve it.
        root = ET.Element("kxmlguiversion", {"version": "1"})
        mb = ET.SubElement(root, "Menubar")
        for name in ("file", "edit", "myplugin"):
            m = ET.SubElement(mb, "Menu", {"name": name})
            t = ET.SubElement(m, "Text"); t.text = name
        ET.ElementTree(root).write(str(self.gui / "kdenliveui.rc"), encoding="utf-8", xml_declaration=True)
        self.rcgui_orig = (self.gui / "kdenliveui.rc").read_text(encoding="utf-8")

    def run_apply(self):
        return patcher.apply(cfg_override=str(self.cfg), kxmlgui_override=str(self.gui))

    def test_apply_verify_idempotent_rollback(self):
        self.assertEqual(self.run_apply(), 0)
        self.assertEqual(patcher.verify(str(self.cfg), str(self.gui)), 0)

        # Custom menu preserved, Premiere menus added.
        menus = [m.get("name") for m in ET.parse(str(self.gui / "kdenliveui.rc")).getroot().find("Menubar").findall("Menu")]
        self.assertIn("myplugin", menus)
        for m in ("clip", "sequence", "markers", "graphics"):
            self.assertIn(m, menus)
        self.assertLess(menus.index("clip"), menus.index("sequence"))

        # Only pre-existing actions remapped; custom key untouched.
        cp = configparser.ConfigParser(interpolation=None); cp.optionxform = str
        cp.read(str(self.cfg / "kdenliverc"), encoding="utf-8")
        self.assertEqual(cp.get("Shortcuts", "tool_selection"), "V")
        self.assertEqual(cp.get("Shortcuts", "my_custom"), "Ctrl+Q")
        self.assertEqual(cp.get("General", "foo"), "bar")

        # Idempotent: second apply produces identical file contents.
        snapshot = {str(p): p.read_bytes() for p in self.cfg.rglob("*") if p.is_file() and p.name != "kremiere.json"}
        snapshot.update({str(p): p.read_bytes() for p in self.gui.rglob("*") if p.is_file()})
        self.assertEqual(self.run_apply(), 0)
        for path, data in snapshot.items():
            self.assertEqual(pathlib.Path(path).read_bytes(), data, path)

        # Rollback restores originals and removes created files.
        self.assertEqual(patcher.rollback(str(self.cfg), str(self.gui)), 0)
        self.assertEqual((self.gui / "kdenliveui.rc").read_text(encoding="utf-8"), self.rcgui_orig)
        text = (self.cfg / "kdenliverc").read_text(encoding="utf-8")
        self.assertIn("tool_selection=X", text)
        self.assertFalse((self.cfg / "layouts" / "premiere_editing.json").exists())
        self.assertFalse((self.cfg / "premiere_shortcuts.json").exists())

    def test_fresh_install_creates_menubar(self):
        (self.gui / "kdenliveui.rc").unlink()
        self.assertEqual(self.run_apply(), 0)
        self.assertTrue((self.gui / "menubar.xml").is_file())
        self.assertEqual(patcher.verify(str(self.cfg), str(self.gui)), 0)

    def test_native_editor_upgrade_reapply_and_rollback(self):
        (self.gui / "kdenliveui.rc").unlink()
        self.run_apply()  # Legacy profile containing only menubar.xml.
        stock = self.tmp / "app/share/kxmlgui5/kdenlive/kdenliveui.rc"
        stock.parent.mkdir(parents=True)
        stock.write_text('<kpartgui name="kdenlive" version="250"><MenuBar>'
                         '<Menu name="view"><ActionList name="dock_actions"/></Menu>'
                         '<Menu name="monitor"><Menu name="monitor_config_overlay"><text>Overlay</text>'
                         '<Action name="custom_overlay"/></Menu></Menu></MenuBar>'
                         '<ToolBar name="timelineToolBar"/></kpartgui>', encoding="utf-8")
        with patch("patcher.default_menu_executable", return_value=self.tmp / "app/bin/kdenlive"):
            self.run_apply()
            path = self.gui / "kdenliveui.rc"
            contents = path.read_bytes()
            root = ET.fromstring(contents)
            self.assertEqual(root.get("version"), "250")
            self.assertIsNotNone(root.find("ToolBar[@name='timelineToolBar']"))
            window = root.find("MenuBar/Menu[@name='window']")
            self.assertEqual(len(root.findall(".//ActionList[@name='dock_actions']")), 1)
            self.assertIsNotNone(window.find("ActionList[@name='dock_actions']"))
            spaces = window.find("Menu[@name='premiere_workspaces']")
            self.assertIsNotNone(spaces.find("Action[@name='load_layout6']"))
            self.assertIsNotNone(spaces.find("Action[@name='manage_layout']"))
            self.assertIsNotNone(root.find(".//Menu[@name='premiere_export']/Action[@name='project_render']"))
            self.assertIsNotNone(root.find(".//Menu[@name='view']/Menu[@name='monitor_config_overlay']/Action[@name='custom_overlay']"))
            self.run_apply()
            self.assertEqual(path.read_bytes(), contents)
            patcher.rollback(str(self.cfg), str(self.gui))
            self.assertFalse(path.exists())

    def test_verify_fails_before_apply(self):
        self.assertEqual(patcher.verify(str(self.cfg), str(self.gui)), 1)

    def test_malformed_configs_left_untouched_not_crash(self):
        bad_rc = self.cfg / "kdenliverc"
        bad_rc.write_text("no section header\ntool_selection=X\n", encoding="utf-8")
        bad_xml = self.gui / "kdenliveui.rc"
        bad_xml.write_bytes(b"not xml at all")
        self.assertEqual(self.run_apply(), 0)
        self.assertEqual(bad_xml.read_bytes(), b"not xml at all")
        self.assertIn("no section header", bad_rc.read_text(encoding="utf-8"))

    def test_fresh_menubar_has_core_actions(self):
        (self.gui / "kdenliveui.rc").unlink()
        self.assertEqual(self.run_apply(), 0)
        mb = ET.parse(str(self.gui / "menubar.xml")).getroot().find("Menubar")
        by_name = {m.get("name"): m for m in mb.findall("Menu")}
        file_actions = [a.get("name") for a in by_name["file"].findall("Action")]
        self.assertIn("file_new", file_actions)
        self.assertIn("file_save", file_actions)

    def test_rollback_removes_orphan_menubar_without_manifest(self):
        (self.gui / "kdenliveui.rc").unlink()
        self.assertEqual(self.run_apply(), 0)
        (self.cfg / "kremiere.json").unlink()
        self.assertEqual(patcher.rollback(str(self.cfg), str(self.gui)), 0)
        self.assertFalse((self.gui / "menubar.xml").exists())

    def test_backups_prune_keeps_latest(self):
        for _ in range(3):
            patcher.make_backup(self.cfg, self.gui)
        root = patcher.backup_root(self.cfg)
        self.assertGreaterEqual(len(list(root.iterdir())), 3)
        self.assertEqual(patcher.list_backups(str(self.cfg), str(self.gui), keep=1), 0)
        self.assertEqual(len(list(root.iterdir())), 1)

    def test_v136_menubar_premiere_contents(self):
        (self.gui / "kdenliveui.rc").unlink()
        self.assertEqual(self.run_apply(), 0)
        mb = ET.parse(str(self.gui / "menubar.xml")).getroot().find("Menubar")
        by_name = {m.get("name"): m for m in mb.findall("Menu")}
        def actions(menu):
            return [a.get("name") for a in by_name[menu].findall("Action")]
        # Premiere File: Open Recent + Save variants + Revert.
        for a in ("file_open_recent", "file_save_copy", "file_revert", "project_settings"):
            self.assertIn(a, actions("file"))
        self.assertGreaterEqual(len(by_name["file"].findall("Separator")), 3)
        # Premiere Edit: Delete (Clear) + Duplicate selected clip.
        for a in ("delete_selected_item", "duplicate_clip"):
            self.assertIn(a, actions("edit"))
        # Premiere Sequence: settings flat; tracks/render-zone in submenus (v1.37).
        self.assertIsNotNone(by_name["sequence"].find("Menu[@name='premiere_edit_modes']/Action[@name='insert_mode']"))
        # Premiere Markers: clip + sequence marker management, split by separator.
        marks = list(by_name["markers"])
        names = [c.get("name") for c in marks]
        self.assertIn("add_sequence_marker", names)
        self.assertIn("delete_all_sequence_markers", names)
        self.assertIn("delete_all_clip_markers", names)
        sep_at = [i for i, c in enumerate(marks) if c.tag == "Separator"]
        between = marks[names.index("delete_all_clip_markers") + 1:names.index("add_sequence_marker")]
        self.assertTrue(any(c.tag == "Separator" for c in between))
        # Window: panel toggles via the dynamic dock_actions list placeholder.
        lists = [a.get("name") for a in by_name["window"].findall("ActionList")]
        self.assertIn("dock_actions", lists)
        # View: fullscreen flat; monitor overlays in submenu (v1.37 test below).
        self.assertIn("fullscreen", actions("view"))
        self.assertIn("monitor_fullscreen", actions("view"))
    def test_v137_menubar_submenus(self):
        (self.gui / "kdenliveui.rc").unlink()
        self.assertEqual(self.run_apply(), 0)
        mb = ET.parse(str(self.gui / "menubar.xml")).getroot().find("Menubar")
        by_name = {m.get("name"): m for m in mb.findall("Menu")}
        def submenu(menu, sub):
            for m in by_name[menu].findall("Menu"):
                if m.get("name") == sub:
                    return m
            return None
        def sub_actions(menu, sub):
            m = submenu(menu, sub)
            self.assertIsNotNone(m, sub)
            return m, [a.get("name") for a in m.findall("Action")]
        # Sequence > Tracks (native timeline_tracks capsule).
        m, acts = sub_actions("sequence", "timeline_tracks")
        self.assertEqual(m.find("text").text, "Tracks")
        for a in ("master_effects", "insert_track", "delete_track", "switch_track_lock", "fit_all_tracks"):
            self.assertIn(a, acts)
        self.assertGreaterEqual(len(m.findall("Separator")), 3)
        # Sequence > Timeline Preview (native timeline_preview capsule).
        m, acts = sub_actions("sequence", "timeline_preview")
        self.assertEqual(m.find("text").text, "Timeline Preview")
        for a in ("prerender_timeline_zone", "stop_prerender_timeline", "clear_render_timeline_zone"):
            self.assertIn(a, acts)
        # View > Monitor Overlay (native monitor_config_overlay capsule).
        m, acts = sub_actions("view", "monitor_config_overlay")
        self.assertEqual(m.find("text").text, "Monitor Overlay")
        for a in ("monitor_overlay", "monitor_overlay_tc", "monitor_overlay_fps", "monitor_overlay_clipjobs"):
            self.assertIn(a, acts)
    def test_shortcuts_xml_creates_missing_key_and_text_variant(self):
        root = ET.Element("gui", {"name": "kdenlive"})
        sc1 = ET.SubElement(root, "shortcut", {"name": "tool_selection"})
        sc2 = ET.SubElement(root, "shortcut", {"name": "tool_razor"})
        k2 = ET.SubElement(sc2, "key"); k2.text = "X"
        sc3 = ET.SubElement(root, "shortcut", {"name": "my_custom"})
        ET.SubElement(sc3, "key", {"sequence": "Ctrl+Q"})
        ET.ElementTree(root).write(str(self.cfg / "shortcuts.xml"), encoding="utf-8", xml_declaration=True)
        self.assertEqual(self.run_apply(), 0)
        got = ET.parse(str(self.cfg / "shortcuts.xml")).getroot()
        by = {s.get("name"): s for s in got.iter("shortcut")}
        self.assertEqual(by["tool_selection"].find("key").get("sequence"), "V")
        self.assertEqual(by["tool_razor"].find("key").text, "C")
        self.assertEqual(by["my_custom"].find("key").get("sequence"), "Ctrl+Q")

    def test_atomic_no_tmp_leftovers_and_manifest_gate(self):
        self.assertEqual(self.run_apply(), 0)
        leftovers = [str(p) for p in self.tmp.rglob("*.kremiere-tmp")]
        self.assertEqual(leftovers, [])
        self.assertTrue(patcher.already_patched(self.cfg, self.gui))
        (self.cfg / "kremiere.json").unlink()
        self.assertFalse(patcher.already_patched(self.cfg, self.gui))

    def test_detect_warns_on_legacy_residue(self):
        import contextlib
        import io
        (self.cfg / " layouts").mkdir(exist_ok=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            patcher.detect(str(self.cfg), str(self.gui))
        self.assertIn("legacy residue", buf.getvalue())

    def test_five_named_workspaces_with_geometry_and_mapping(self):
        self.assertEqual(self.run_apply(), 0)
        ids = ["premiere_assembly", "premiere_editing", "premiere_effects",
               "premiere_color", "premiere_audio", "premiere_text"]
        for wid in ids:
            p = self.cfg / "layouts" / f"{wid}.json"
            self.assertTrue(p.is_file(), wid)
            data = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(data["id"], wid)
            self.assertIn("kdenlive_mapping", data)
            self.assertIn("unmapped_panels", data)
        editing = json.loads((self.cfg / "layouts" / "premiere_editing.json").read_text(encoding="utf-8"))
        self.assertEqual(editing["panels"]["top_left"][0], "source_monitor")
        self.assertIn("effect_controls", editing["panels"]["top_left"])
        self.assertEqual(editing["panels"]["top_right"], ["program_monitor"])
        self.assertEqual(editing["panels"]["bottom"], ["timeline"])
        self.assertIn("lumetri_color", editing["unmapped_panels"])
        self.assertFalse((self.cfg / "layouts" / "premiere_color_audio.json").exists())

    def test_new_premiere_tool_keys_in_reference(self):
        self.assertEqual(self.run_apply(), 0)
        ref = json.loads((self.cfg / "premiere_shortcuts.json").read_text(encoding="utf-8"))
        self.assertEqual(ref["add_edit"], "Ctrl+K")
        self.assertEqual(ref["lift"], ";")
        self.assertEqual(ref["ripple_trim_head_to_playhead"], "Q")
        self.assertEqual(ref["extend_edit_to_playhead"], "E")
        self.assertEqual(ref["select_clip_at_playhead"], "D")
        self.assertEqual(ref["export_frame"], "Shift+E")
        self.assertEqual(ref["workspace_text"], "Alt+Shift+6")
        self.assertGreaterEqual(len(ref), 40)

    def test_layout_monitor_and_splitter_options(self):
        self.assertEqual(self.run_apply(), 0)
        data = json.loads((self.cfg / "layouts" / "premiere_editing.json").read_text(encoding="utf-8"))
        self.assertEqual(data["monitor_options"]["playback_resolution"], "Full")
        self.assertTrue(data["monitor_options"]["show_safe_margins"])
        self.assertIn("top_row_height_pct", data["splitter"])
        self.assertEqual(data["timeline_options"]["scroll_with_playhead"], "page")
        text = json.loads((self.cfg / "layouts" / "premiere_text.json").read_text(encoding="utf-8"))
        self.assertIn("text_transcript", text["unmapped_panels"])

    def test_context_menu_preserved_and_light_theme_and_views(self):
        root = ET.Element("kxmlguiversion", {"version": "1"})
        mb = ET.SubElement(root, "Menubar")
        ET.SubElement(mb, "Menu", {"name": "file"})
        cm = ET.SubElement(root, "ContextMenu", {"name": "timeline_clip"})
        ET.SubElement(cm, "Action", {"name": "clip_properties"})
        ET.ElementTree(root).write(str(self.gui / "kdenliveui.rc"), encoding="utf-8", xml_declaration=True)
        self.assertEqual(self.run_apply(), 0)
        got = ET.parse(str(self.gui / "kdenliveui.rc")).getroot()
        cms = got.findall("ContextMenu")
        self.assertEqual(len(cms), 1)
        self.assertEqual(cms[0].findall("Action")[0].get("name"), "clip_properties")
        self.assertTrue((self.cfg / "themes" / "premiere_light.kxmltheme").is_file())
        asm = json.loads((self.cfg / "layouts" / "premiere_assembly.json").read_text(encoding="utf-8"))
        self.assertEqual(asm["project_options"]["view"], "icon")
        self.assertTrue(asm["timeline_options"]["filmstrip_thumbnails"])

    def test_json_outputs(self):
        import contextlib
        import io
        self.assertEqual(self.run_apply(), 0)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = patcher.main(["--json", "--config-dir", str(self.cfg),
                               "--kxmlgui-dir", str(self.gui), "verify"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["ok"])
        self.assertEqual(data["passed"], data["total"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            patcher.main(["--json", "--config-dir", str(self.cfg),
                          "--kxmlgui-dir", str(self.gui), "detect"])
        self.assertIn("kdenlive_cfg", json.loads(buf.getvalue()))

    def test_parity_command_and_new_options(self):
        import contextlib
        import io
        self.assertEqual(self.run_apply(), 0)
        data = json.loads((self.cfg / "layouts" / "premiere_editing.json").read_text(encoding="utf-8"))
        self.assertTrue(data["monitor_options"]["button_editor"])
        self.assertTrue(data["timeline_options"]["middle_mouse_pan"])
        self.assertIn("freeform", data["project_options"]["views_available"])
        self.assertTrue(data["effect_controls_options"]["draggable_divider"])
        self.assertTrue(data["transition_options"]["drag_to_slide_resize"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = patcher.main(["--json", "--config-dir", str(self.cfg),
                               "--kxmlgui-dir", str(self.gui), "parity", "--min", "50"])
        self.assertEqual(rc, 0)
        report = json.loads(buf.getvalue())
        self.assertTrue(report["ok"])
        self.assertEqual(set(report["areas"]), {"menus", "shortcuts", "workspaces", "themes"})

    def test_parity_min_gate_fails(self):
        import contextlib
        import io
        self.assertEqual(self.run_apply(), 0)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = patcher.main(["--config-dir", str(self.cfg),
                               "--kxmlgui-dir", str(self.gui), "parity", "--min", "101"])
        self.assertEqual(rc, 1)
        self.assertIn("BELOW MINIMUM", buf.getvalue())

    def test_timecode_and_export_options(self):
        self.assertEqual(self.run_apply(), 0)
        for wid in ("premiere_editing", "premiere_color", "premiere_text"):
            data = json.loads((self.cfg / "layouts" / f"{wid}.json").read_text(encoding="utf-8"))
            self.assertEqual(data["timecode_options"]["timecode_format"], "timecode")
            self.assertEqual(data["timecode_options"]["audio_time_units"], "samples")
            self.assertTrue(data["export_options"]["preview_frame_stepping"])
            self.assertTrue(data["export_options"]["match_source"])
            self.assertEqual(data["timeline_options"]["clip_corners"], "square")
            self.assertEqual(data["workspace_options"]["reset_key"], "Alt+Shift+0")
            self.assertEqual(data["kdenlive_mapping"]["source_monitor"], "Clip Monitor widget")
            self.assertEqual(data["kdenlive_mapping"]["program_monitor"], "Project Monitor widget")

    def test_black_theme_written_and_valid(self):
        self.assertEqual(self.run_apply(), 0)
        black = self.cfg / "themes" / "premiere_black.kxmltheme"
        self.assertTrue(black.is_file())
        root = ET.parse(str(black)).getroot()
        style = root.find("style")
        self.assertEqual(style.get("name"), "premiere_black")
        window = [c for c in style.find("palette").findall("color") if c.get("name") == "window"][0]
        self.assertEqual(window.text, "#141414")

    def test_existing_theme_file_is_updated_and_skin_settings_applied(self):
        themes = self.cfg / "themes"; themes.mkdir(exist_ok=True)
        stale = themes / "premiere.kxmltheme"; stale.write_text("stale", encoding="utf-8")
        self.assertEqual(self.run_apply(), 0)
        text = stale.read_text(encoding="utf-8")
        self.assertIn("#1d1d1d", text)
        self.assertIn("#2f6bdf", text)
        self.assertEqual(patcher.patch_layouts_and_theme(self.cfg, []), 0)
        cp = configparser.ConfigParser(interpolation=None); cp.optionxform = str
        cp.read(self.cfg / "kdenliverc", encoding="utf-8")
        self.assertEqual(cp.get("sdl", "window_background"), "#1d1d1d")
        self.assertEqual(cp.get("sdl", "monitor_background"), "#1d1d1d")
        self.assertEqual(cp.get("unmanaged", "videoColor"), "#265d68")
        self.assertEqual(cp.get("unmanaged", "audioColor"), "#34541d")
        self.assertEqual(cp.get("unmanaged", "thumbColor1"), "#96cdbc")
        self.assertEqual(cp.get("unmanaged", "thumbColor2"), "#7fbca6")
        self.assertEqual(cp.get("unmanaged", "titleColor"), "#721886")
        self.assertEqual(cp.get("unmanaged", "imageColor"), "#37626b")
        self.assertEqual(cp.get("unmanaged", "slideshowColor"), "#71593a")

    def test_real_kddock_layouts_loadable_shape(self):
        self.assertEqual(self.run_apply(), 0)
        for wid in patcher.REAL_LAYOUTS:
            p = self.cfg / "layouts" / f"{wid}_kddock.json"
            self.assertTrue(p.is_file(), wid)
            d = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(d["serializationVersion"], 3)
            self.assertEqual(d["kdenliveInfo"][0]["id"], wid + "_kddock")
            frames = d["mainWindows"][0]["multiSplitterLayout"]["frames"]
            tabs = [t for v in frames.values() for t in v["dockWidgets"]]
            self.assertIn("timeline", tabs)
            self.assertEqual(len(tabs), len(set(tabs)), wid)
            self.assertFalse(set(tabs) & set(d["closedDockWidgets"]), wid)
            self.assertEqual(set(tabs) | set(d["closedDockWidgets"]), set(patcher.KDENLIVE_WIDGETS), wid)

    def test_native_display_applied_and_rollback_restored(self):
        rc = self.cfg / "kdenliverc"
        original = self.rc_orig + "\n[bin]\nhoverPreview=false\ncustomPreference=keep\n\n[timeline]\nautoscroll=false\n"
        rc.write_text(original, encoding="utf-8")
        self.assertEqual(self.run_apply(), 0)
        cp = configparser.ConfigParser(); cp.optionxform = str
        cp.read(rc, encoding="utf-8")
        self.assertTrue(cp.getboolean("bin", "hoverPreview"))
        self.assertEqual(cp.get("bin", "customPreference"), "keep")
        self.assertTrue(cp.getboolean("timeline", "autoscroll"))
        self.assertTrue(cp.getboolean("timeline", "audiothumbnails"))
        self.assertEqual(patcher.rollback(str(self.cfg), str(self.gui)), 0)
        self.assertEqual(rc.read_text(encoding="utf-8"), original)

    def test_v135_editor_defaults_layouts_order_and_workspace_keys(self):
        rc = self.cfg / "kdenliverc"
        original = ("[Shortcuts]\nfile_save=Ctrl+S\nmy_plugin=Alt+Shift+1\n\n"
                    "[unmanaged]\nlayoutsOrder=logging,editing,my_layout\n")
        rc.write_text(original, encoding="utf-8")
        self.assertEqual(self.run_apply(), 0)
        cp = configparser.ConfigParser(); cp.optionxform = str
        cp.read(rc, encoding="utf-8")
        # Premiere defaults: dock tabs on top, 15-min autosave, 1s transition/fade.
        self.assertEqual(cp.get("misc", "tabposition"), "0")
        self.assertEqual(cp.get("misc", "autosave_time"), "15")
        self.assertEqual(cp.get("misc", "transition_duration"), "00:00:01:00")
        self.assertEqual(cp.get("misc", "fade_duration"), "00:00:01:00")
        self.assertFalse(cp.getboolean("unmanaged", "showdescriptioncolumn"))
        # Premiere workspaces lead layoutsOrder; user ids keep relative order.
        order = [i.strip() for i in cp.get("unmanaged", "layoutsOrder").split(",")]
        self.assertTrue(all(i.endswith("_kddock") for i in order[:6]))
        self.assertEqual(order, patcher.PREMIERE_LAYOUT_ORDER + ["logging", "editing", "my_layout"])
        # Workspace keys land on the real dynamic actions; a taken key wins.
        self.assertFalse(cp.has_option("Shortcuts", "load_layout1"))
        for n in range(2, 7):
            self.assertEqual(cp.get("Shortcuts", f"load_layout{n}"), f"Alt+Shift+{n}")
        self.assertEqual(patcher.rollback(str(self.cfg), str(self.gui)), 0)
        self.assertEqual(rc.read_text(encoding="utf-8"), original)

    def test_editing_panel_positions_and_row_coverage(self):
        d = patcher.build_kddock_layout("premiere_editing")
        self.assertTrue(patcher.valid_kddock_layout(d))
        frames = d["mainWindows"][0]["multiSplitterLayout"]["frames"]
        by_widget = {widget: frame["geometry"] for frame in frames.values() for widget in frame["dockWidgets"]}
        self.assertGreater(by_widget["project_bin"]["y"], by_widget["clipmonitor"]["y"])
        self.assertLess(by_widget["project_bin"]["x"], by_widget["timeline"]["x"])
        self.assertNotIn("mixer", by_widget)
        self.assertEqual(by_widget["timeline"]["x"] + by_widget["timeline"]["width"], 1914)
        for wid in patcher.REAL_LAYOUTS:
            layout = patcher.build_kddock_layout(wid)
            self.assertTrue(patcher.valid_kddock_layout(layout), wid)
            rects = [f["geometry"] for f in layout["mainWindows"][0]["multiSplitterLayout"]["frames"].values()]
            self.assertEqual(sum(r["width"] * r["height"] for r in rects), 1914 * 929)
            for i, r in enumerate(rects):
                self.assertGreaterEqual(r["x"], 0)
                self.assertGreaterEqual(r["y"], 0)
                self.assertLessEqual(r["x"] + r["width"], 1914)
                self.assertLessEqual(r["y"] + r["height"], 929)
                for other in rects[i + 1:]:
                    overlap_w = min(r["x"] + r["width"], other["x"] + other["width"]) - max(r["x"], other["x"])
                    overlap_h = min(r["y"] + r["height"], other["y"] + other["height"]) - max(r["y"], other["y"])
                    self.assertFalse(overlap_w > 0 and overlap_h > 0, wid)

    def test_corrupt_real_layout_fails_verify_and_parity(self):
        import contextlib, io
        self.assertEqual(self.run_apply(), 0)
        path = self.cfg / "layouts" / "premiere_editing_kddock.json"
        d=json.loads(path.read_text(encoding="utf-8"))
        frames=d["mainWindows"][0]["multiSplitterLayout"]["frames"]
        del frames[next(iter(frames))]
        self.assertFalse(patcher.valid_kddock_layout(d))
        path.write_text(json.dumps(d), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(patcher.verify(str(self.cfg), str(self.gui)), 1)
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            patcher.parity(str(self.cfg), str(self.gui), as_json=True)
        report=json.loads(out.getvalue())
        self.assertIn("premiere_editing_kddock", report["areas"]["workspaces"]["missing"])
        self.assertIn("not visual", report["measurement"])

    def test_duplicate_widget_rejected(self):
        d=patcher.build_kddock_layout("premiere_editing")
        frames=d["mainWindows"][0]["multiSplitterLayout"]["frames"]
        next(iter(frames.values()))["dockWidgets"].append("timeline")
        self.assertFalse(patcher.valid_kddock_layout(d))

    def test_native_action_ids_and_exported_shortcut_schema(self):
        rc=self.cfg / "kdenliverc"
        rc.write_text(self.rc_orig.replace("tool_selection=X", "tool_selection=X\nselect_tool=X\nmonitor_play=P"), encoding="utf-8")
        scheme=self.cfg / "shortcuts.xml"
        scheme.write_text('<gui><ActionProperties><Action name="razor_tool" shortcut="X"/><Action name="custom" shortcut="Ctrl+9"/></ActionProperties></gui>', encoding="utf-8")
        self.assertEqual(self.run_apply(), 0)
        cp=configparser.ConfigParser(); cp.read(rc, encoding="utf-8")
        self.assertEqual(cp.get("Shortcuts", "select_tool"), "V")
        self.assertEqual(cp.get("Shortcuts", "monitor_play"), "Space")
        self.assertFalse(cp.has_option("Shortcuts", "mark_in"))
        actions=ET.parse(scheme).getroot().findall(".//Action")
        self.assertEqual(actions[0].get("shortcut"), "C")
        self.assertEqual(actions[1].get("shortcut"), "Ctrl+9")
        self.assertEqual(patcher.patch_shortcuts_xml(self.cfg)[1], 0)

    def test_editing_matches_two_monitor_reference(self):
        d = patcher.build_kddock_layout("premiere_editing")
        frames = d["mainWindows"][0]["multiSplitterLayout"]["frames"]
        by_widget = {widget: frame for frame in frames.values() for widget in frame["dockWidgets"]}
        source, program = by_widget["clipmonitor"], by_widget["projectmonitor"]
        self.assertIs(source, by_widget["effect_stack"])
        self.assertEqual(source["dockWidgets"][source["currentTabIndex"]], "clipmonitor")
        self.assertLessEqual(abs(source["geometry"]["width"] - program["geometry"]["width"]), 1)
        self.assertEqual(len([f for f in frames.values() if f["geometry"]["y"] == 0]), 2)
        self.assertNotIn("mixer", by_widget)
        self.assertEqual(by_widget["timeline"]["geometry"]["x"] + by_widget["timeline"]["geometry"]["width"], 1914)

    def test_color_rail_top_zone_and_full_width_strip(self):
        d = patcher.build_kddock_layout("premiere_color")
        split = d["mainWindows"][0]["multiSplitterLayout"]
        frames = split["frames"]
        by_widget = {widget: frame["geometry"] for frame in frames.values() for widget in frame["dockWidgets"]}
        rail, timeline = by_widget["effect_stack"], by_widget["timeline"]
        self.assertEqual(rail["y"], 0)
        self.assertEqual(rail["height"] + timeline["height"], split["layout"]["sizingInfo"]["geometry"]["height"])
        self.assertEqual(rail["x"] + rail["width"], 1914)
        self.assertEqual((timeline["x"], timeline["width"]), (0, 1914))
        self.assertEqual(by_widget["waveform"], rail)
        self.assertEqual(by_widget["projectmonitor"]["x"], 0)
        self.assertGreater(by_widget["projectmonitor"]["width"], 0.6 * 1914)
        self.assertLess(by_widget["projectmonitor"]["width"], 0.7 * 1914)
        self.assertTrue(patcher.valid_kddock_layout(d))

    def test_workspace_fractions_match_adobe_captures(self):
        def widths(wid):
            d = patcher.build_kddock_layout(wid)
            frames = d["mainWindows"][0]["multiSplitterLayout"]["frames"]
            return {w: f["geometry"] for f in frames.values() for w in f["dockWidgets"]}
        text = widths("premiere_text")
        self.assertEqual(text["textedit"]["y"], 0)
        self.assertEqual(text["project_bin"]["x"], 0)
        self.assertGreater(text["project_bin"]["y"], 0)
        self.assertEqual(text["clip_properties"]["height"], text["textedit"]["height"] + text["timeline"]["height"])
        audio = widths("premiere_audio")
        self.assertLess(audio["mixer"]["width"], 0.15 * 1914)
        self.assertGreater(audio["effect_stack"]["width"], 0.25 * 1914)
        assembly = widths("premiere_assembly")
        self.assertGreater(assembly["project_bin"]["width"], 0.35 * 1914)

    def test_layout_screen_sizes_fit_window_and_partition(self):
        for size in [(1024, 720), (1366, 768), (1920, 1080), (2560, 1440), (3840, 2160)]:
            for wid in patcher.REAL_LAYOUTS:
                with self.subTest(size=size, workspace=wid):
                    d = patcher.build_kddock_layout(wid, screen_size=size)
                    window=d["mainWindows"][0]
                    self.assertEqual(window["screenSize"], {"width":size[0], "height":size[1]})
                    g=window["geometry"]
                    self.assertLessEqual(g["x"] + g["width"], size[0])
                    self.assertLessEqual(g["y"] + g["height"], size[1])
                    self.assertTrue(patcher.valid_kddock_layout(d))
                    for frame in window["multiSplitterLayout"]["frames"].values():
                        self.assertGreaterEqual(frame["geometry"]["width"], 80)

    def test_bad_split_offsets_fail_validation(self):
        d = patcher.build_kddock_layout("premiere_color")
        root=d["mainWindows"][0]["multiSplitterLayout"]["layout"]
        top = root["children"][0]["children"][0]
        top["children"][1]["sizingInfo"]["geometry"]["x"] = 0
        self.assertFalse(patcher.valid_kddock_layout(d))

    def test_apply_cli_screen_size_and_dry_run(self):
        import contextlib, io
        args=["--config-dir", str(self.cfg), "--kxmlgui-dir", str(self.gui), "apply", "--screen-size", "1366x768"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(patcher.main(args + ["--dry-run"]), 0)
        self.assertFalse((self.cfg / "layouts").exists())
        self.assertEqual(patcher.main(args), 0)
        path=self.cfg / "layouts" / "premiere_color_kddock.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["screenInfo"][0]["geometry"]["width"], 1366)
        snapshot=path.read_bytes()
        self.assertEqual(patcher.main(args), 0)
        self.assertEqual(path.read_bytes(), snapshot)

    def test_invalid_screen_size_rejected_before_writes(self):
        import contextlib, io
        for value in ["bad", "1920", "800x600", "1366x0", "1920x1080x2"]:
            with self.subTest(value=value), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    patcher.main(["--config-dir", str(self.cfg), "apply", "--screen-size", value])
                self.assertEqual(caught.exception.code, 2)
        self.assertFalse((self.cfg / "layouts").exists())


    def test_native_menubar_preserves_dynamic_actions_and_merges_idempotently(self):
        native=ET.fromstring('<kpartgui name="kdenlive" version="250"><MenuBar><Menu name="file"><Action name="file_new"/></Menu><Menu name="view" noMerge="1"><ActionList name="dock_actions"/></Menu><Menu name="plugin"><text>My plugin</text><Action name="plugin_custom"/></Menu></MenuBar></kpartgui>')
        self.assertIn("clip",patcher.merge_menubar(ET.ElementTree(native)))
        self.assertIsNone(native.find("Menubar"))
        self.assertEqual(native.find("MenuBar/Menu[@name='view']").get("noMerge"),"1")
        self.assertIsNotNone(native.find("MenuBar/Menu/ActionList[@name='dock_actions']"))
        self.assertIsNotNone(native.find("MenuBar/Menu/Action[@name='plugin_custom']"))
        clip=native.find("MenuBar/Menu[@name='clip']")
        self.assertEqual(clip.find("text").text,"&Clip")
        self.assertIsNotNone(clip.find("Action[@name='edit_clip']"))
        self.assertIsNotNone(native.find("MenuBar/Menu[@name='graphics']/Action[@name='add_animation_clip']"))
        self.assertEqual(patcher.merge_menubar(ET.ElementTree(native)),[])
        # Prefer the real native menu if a previous release left an inert sibling.
        ET.SubElement(native,"Menubar")
        self.assertEqual(patcher.find_menubar(native).tag,"MenuBar")
    def test_refine_dissolves_non_premiere_top_level_menus(self):
        native=ET.fromstring('<kpartgui name="kdenlive" version="250"><MenuBar>'
            '<Menu name="file"><text>&amp;File</text><Action name="file_new"/><Action name="file_quit"/></Menu>'
            '<Menu name="edit"><text>Edit</text><Action name="edit_undo"/></Menu>'
            '<Menu name="view"><text>View</text><Action name="fullscreen"/></Menu>'
            '<Menu name="go"><text>Media</text><Menu name="add_media"><text>Add Media</text><Menu name="generators"><text>Generators</text></Menu></Menu><Action name="delete_clip"/><Action name="project_clean"/><Menu name="extract_audio"><text>Extract Audio</text></Menu></Menu>'
            '<Menu name="tool"><text>Tool</text><Action name="razor_tool"/></Menu>'
            '<Menu name="monitor"><text>Monitor</text><Menu name="monitor_config"><text>Monitor Config</text></Menu></Menu>'
            '<Menu name="settings"><Action name="manage_cache"/></Menu>'
            '<Menu name="help"><text>&amp;Help</text></Menu>'
            '<Menu name="plugin"><text>Mine</text><Action name="plugin_custom"/></Menu>'
            '</MenuBar></kpartgui>')
        patcher.refine_native_menus(ET.ElementTree(native))
        bar=native.find("MenuBar")
        top=[m.get("name") for m in bar.findall("Menu")]
        # Premiere order first, unknown custom menu retained, help last;
        # no Media/Tool/Monitor/Settings top-level menus.
        self.assertEqual(top, patcher.PREMIERE_ORDER[:-1]+["plugin"]+["help"])
        edit=bar.find("Menu[@name='edit']")
        self.assertEqual(edit.find("Menu[@name='settings']/text").text,"Preferences")
        self.assertIsNotNone(edit.find("Menu[@name='tool']/Action[@name='razor_tool']"))
        view=bar.find("Menu[@name='view']")
        self.assertEqual(view.find("Menu[@name='monitor']/text").text,"Monitor")
        self.assertIsNotNone(view.find("Menu[@name='monitor']/Menu[@name='monitor_config']"))
        filem=bar.find("Menu[@name='file']")
        self.assertIsNotNone(filem.find("Menu[@name='add_media']/Menu[@name='generators']"))
        self.assertIsNotNone(filem.find("Action[@name='project_clean']"))
        self.assertEqual([c.get("name") for c in filem if c.tag=="Action"][-1],"file_quit")
        clip=bar.find("Menu[@name='clip']")
        self.assertIsNotNone(clip.find("Action[@name='delete_clip']"))
        self.assertIsNotNone(clip.find("Menu[@name='extract_audio']"))
        names=[c.get("name") for c in clip if c.tag=="Action"]
        self.assertEqual(len(names),len(set(names)))
    def test_patch_exe_menubar_roundtrip_restore_and_idempotent(self):
        import native_qml_patch as nqp
        tmp = pathlib.Path(tempfile.mkdtemp())
        bindir = tmp / "bin"; bindir.mkdir()
        import shutil
        import os
        real_exe = shutil.which("kdenlive") or str(
            pathlib.Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            / "Kdenlive/bin/kdenlive.exe")
        if pathlib.Path(real_exe).is_file():
            dll = pathlib.Path(real_exe).parent / "libzstd.dll"
            if dll.is_file():
                shutil.copy2(dll, bindir / "libzstd.dll")
        _x = 42; _pad = bytearray()
        for _i in range(4000):
            _x ^= (_x << 13) & 0xFFFFFFFF; _x ^= _x >> 17; _x ^= (_x << 5) & 0xFFFFFFFF
            _pad.append(65 + _x % 26)
        codec = nqp._Zstd(bindir)
        if not codec.available:
            self.skipTest("zstd provider unavailable")
        stock = (b'<kpartgui name="kdenlive" version="250"><MenuBar>'
            b'<Menu name="file"><text>&amp;File</text><Action name="file_new"/><Action name="file_quit"/></Menu>'
            b'<Menu name="edit"><text>Edit</text><Action name="edit_undo"/></Menu>'
            b'<Menu name="view"><text>View</text><Action name="fullscreen"/></Menu>'
            b'<Menu name="go"><text>Media</text><Menu name="add_media"><text>Add Media</text></Menu><Action name="delete_clip"/></Menu>'
            b'<Menu name="tool"><text>Tool</text><Action name="razor_tool"/></Menu>'
            b'<Menu name="monitor"><text>Monitor</text></Menu>'
            b'<Menu name="settings"><Action name="manage_cache"/></Menu>'
            b'<Menu name="help"><text>' + bytes(_pad) + b'</text></Menu>'
            b'</MenuBar></kpartgui>')
        # Level-1 frame: slot larger than the refined level-19 segment.
        frame = codec.compress(stock, level=1)
        exe = bindir / "kdenlive.exe"
        original = b"MZ" + bytes(10) + len(frame).to_bytes(4, "big") + frame + b"TAIL"
        exe.write_bytes(original)
        backup = tmp / "backup"
        result = patcher.patch_exe_menubar(exe, backup)
        self.assertEqual(result["status"], "applied")
        self.assertTrue((backup / patcher.MENU_MANIFEST_NAME).is_file())
        self.assertTrue((backup / patcher.MENU_ORIG_NAME).is_file())
        offset, slot_len, _raw, root = patcher._menubar_segment(exe.read_bytes(), codec)
        top = [m.get("name") for m in root.find("MenuBar").findall("Menu")]
        self.assertEqual(top, patcher.PREMIERE_ORDER)
        self.assertEqual(patcher.patch_exe_menubar(exe, backup)["status"], "already")
        self.assertEqual(patcher.restore_exe_menubar(exe, backup)["status"], "restored")
        self.assertEqual(exe.read_bytes(), original)
        self.assertEqual(patcher.restore_exe_menubar(exe, backup)["status"],
                         "refused-segment-changed")

    def test_patch_standards_menus_roundtrip_restore_and_idempotent(self):
        import native_qml_patch as nqp
        tmp = pathlib.Path(tempfile.mkdtemp())
        bindir = tmp / "bin"; bindir.mkdir()
        import shutil
        import os
        real_exe = shutil.which("kdenlive") or str(
            pathlib.Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            / "Kdenlive/bin/kdenlive.exe")
        if pathlib.Path(real_exe).is_file():
            dll = pathlib.Path(real_exe).parent / "libzstd.dll"
            if dll.is_file():
                shutil.copy2(dll, bindir / "libzstd.dll")
        codec = nqp._Zstd(bindir)
        if not codec.available:
            self.skipTest("zstd provider unavailable")
        stock = (b'<gui version="1"><MenuBar>'
            b'<Menu name="file"><text>&amp;File</text></Menu>'
            b'<Menu name="game"><text>Game</text></Menu>'
            b'<Menu name="move"><text>Move</text></Menu>'
            b'<Menu name="bookmarks"><text>Bookmarks</text></Menu>'
            b'<Menu name="tools"><text>Tools</text></Menu>'
            b'<Menu name="go"><text>&amp;Go</text><ActionList name="go_actions"/></Menu>'
            b'<Menu name="settings"><text>&amp;Settings</text><Action name="options_configure"/></Menu>'
            b'<Menu name="help"><text>Help</text></Menu>'
            b'</MenuBar></gui>')
        frame = codec.compress(stock, level=1)
        seg = nqp._segment_for("zstd", stock, len(frame) + 64, codec)
        self.assertIsNotNone(seg)
        dll_path = bindir / "libKF6XmlGui.dll"
        original = b"MZ" + bytes(10) + len(seg).to_bytes(4, "big") + seg + b"TAIL"
        dll_path.write_bytes(original)
        exe = bindir / "kdenlive.exe"
        exe.write_bytes(b"MZ")
        backup = tmp / "backup"
        result = patcher.patch_standards_menus(exe, backup)
        self.assertEqual(result["status"], "applied")
        self.assertTrue((backup / patcher.STANDARDS_MANIFEST_NAME).is_file())
        self.assertTrue((backup / patcher.STANDARDS_ORIG_NAME).is_file())
        _off, _slot, _raw, root = patcher._standards_segment(dll_path.read_bytes(), codec)
        top = [m.get("name") for m in root.find("MenuBar").findall("Menu")]
        self.assertNotIn("go", top)
        self.assertNotIn("settings", top)
        self.assertIn("game", top)
        self.assertEqual(patcher.patch_standards_menus(exe, backup)["status"], "already")
        self.assertEqual(patcher.restore_standards_menus(exe, backup)["status"], "restored")
        self.assertEqual(dll_path.read_bytes(), original)
        self.assertEqual(patcher.restore_standards_menus(exe, backup)["status"],
                         "refused-segment-changed")

    def test_patch_toolbar_handler_menu_roundtrip_restore_and_idempotent(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        bindir = tmp / "bin"; bindir.mkdir()
        dll = bindir / "libKF6XmlGui.dll"
        original = b"MZ" + patcher._TOOLBAR_HANDLER_ORIG + b"\x00TAIL"
        dll.write_bytes(original)
        exe = bindir / "kdenlive.exe"; exe.write_bytes(b"MZ")
        backup = tmp / "backup"
        result = patcher.patch_toolbar_handler_menu(exe, backup)
        self.assertEqual(result["status"], "applied")
        self.assertTrue((backup / patcher.TOOLBAR_HANDLER_MANIFEST_NAME).is_file())
        patched = dll.read_bytes()
        self.assertEqual(len(patched), len(original))
        self.assertIn(patcher._TOOLBAR_HANDLER_PATCHED, patched)
        self.assertNotIn(patcher._TOOLBAR_HANDLER_ORIG, patched)
        self.assertEqual(patcher.patch_toolbar_handler_menu(exe, backup)["status"], "already")
        self.assertEqual(patcher.restore_toolbar_handler_menu(exe, backup)["status"], "restored")
        self.assertEqual(dll.read_bytes(), original)
        self.assertEqual(patcher.restore_toolbar_handler_menu(exe, backup)["status"],
                         "refused-segment-changed")

    def test_patch_dock_titles_roundtrip_restore_and_idempotent(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        exe = tmp / "kdenlive.exe"
        backup = tmp / "backup"
        stock = b"MZ" + b"".join(
            patcher._dock_title_anchor(action, old)
            for _name, action, old, _new in patcher._DOCK_TITLE_SPECS
        ) + b"TAIL"
        exe.write_bytes(stock)
        result = patcher.patch_dock_titles(exe, backup)
        self.assertEqual(result["status"], "applied")
        self.assertTrue((backup / patcher.DOCK_TITLE_MANIFEST_NAME).is_file())
        patched = exe.read_bytes()
        self.assertEqual(len(patched), len(stock))
        for _name, action, _old, new in patcher._DOCK_TITLE_SPECS:
            self.assertIn(patcher._dock_title_anchor(action, new), patched)
        self.assertEqual(patcher.patch_dock_titles(exe, backup)["status"], "already")
        self.assertEqual(patcher.restore_dock_titles(exe, backup)["status"], "restored")
        self.assertEqual(exe.read_bytes(), stock)
        self.assertEqual(patcher.restore_dock_titles(exe, backup)["status"], "noop")


    def test_shortcut_review_blocks_conflict_chains_and_keeps_custom_bindings(self):
        bindings={"select_tool":"X","razor_tool":"V","my_plugin":"C"}
        plan=patcher.shortcut_plan(bindings)
        self.assertEqual(plan["changes"],{})
        self.assertEqual(set(plan["skipped_conflicts"]),{"select_tool","razor_tool"})
        self.assertEqual(bindings["my_plugin"],"C")
        plan=patcher.shortcut_plan({"tool_selection":"X","select_tool":"X"})
        self.assertEqual(set(plan["changes"]),{"tool_selection","select_tool"})

    def test_native_shortcut_groups_do_not_conflict_across_schemes(self):
        path=self.cfg/'shortcuts.xml'
        path.write_text('<gui><ActionProperties scheme="A"><Action name="razor_tool" shortcut="X"/><Action name="plugin" shortcut="C"/></ActionProperties><ActionProperties scheme="B"><Action name="razor_tool" shortcut="X"/></ActionProperties></gui>',encoding='utf-8')
        self.assertEqual(patcher.patch_shortcuts_xml(self.cfg)[1],1)
        root=ET.parse(path).getroot()
        self.assertEqual(root.find("ActionProperties[@scheme='A']/Action[@name='razor_tool']").get("shortcut"),"X")
        self.assertEqual(root.find("ActionProperties[@scheme='B']/Action[@name='razor_tool']").get("shortcut"),"C")

    def test_effects_workspace_keeps_bin_beside_timeline(self):
        layout=patcher.build_kddock_layout("premiere_effects",screen_size=(1366,768))
        self.assertTrue(patcher.valid_kddock_layout(layout))
        frames=layout['mainWindows'][0]['multiSplitterLayout']['frames']
        by_widget={name:frame for frame in frames.values() for name in frame['dockWidgets']}
        self.assertLess(by_widget['project_bin']['geometry']['x'],by_widget['timeline']['geometry']['x'])
        self.assertEqual(by_widget['project_bin']['geometry']['y'],by_widget['timeline']['geometry']['y'])
        self.assertIn('mixer',by_widget)

if __name__ == "__main__":
    unittest.main()
