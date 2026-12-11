"""Stdlib unittest suite: run `python -m unittest discover -s tests -v`."""
import configparser
import json
import pathlib
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import patcher  # noqa: E402


class CycleTest(unittest.TestCase):
    def setUp(self):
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
        self.assertEqual(editing["panels"]["top_center"], ["source_monitor"])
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

if __name__ == "__main__":
    unittest.main()
