"""Launcher regressions use disposable fake installations; never patch a real app."""
import configparser
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import launcher_core as core
import patcher


class LauncherCycleTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="kremiere-launcher-tests-")
        self.root = Path(self.temp.name).resolve()
        self.install = self.root / "kdenlive-test"
        (self.install / "bin").mkdir(parents=True)
        (self.install / "share").mkdir()
        self.exe = self.install / "bin/kdenlive.exe"
        self.exe.write_bytes(b"fake Kdenlive binary for tests")
        (self.install / "share/resource.txt").write_text("original resource", encoding="utf-8")
        self.data, self.gui = self.root / "data", self.root / "gui"
        self.data.mkdir(); self.gui.mkdir()
        self.rc = self.root / "kdenliverc"
        self.original = b"# preserve comments exactly\r\n[Shortcuts]\r\nselect_tool=X\r\ncustom_action=Ctrl+9\r\n[General]\r\ncustom=keep\r\n"
        self.rc.write_bytes(self.original)
        self.profile = {"rc":str(self.rc), "data":str(self.data), "gui":str(self.gui)}
        self.service = core.LauncherService(self.root / "state", running_check=lambda:False, version_reader=lambda _:"26.08.3")

    def tearDown(self):
        self.temp.cleanup()

    def apply(self, **kwargs):
        return self.service.patch(self.exe, self.profile, **kwargs)

    def test_full_backup_patch_and_exact_unpatch(self):
        record = self.apply(screen_size=(1366, 768))
        copy = Path(record["installation_copy"])
        self.assertEqual((copy / "files/bin/kdenlive.exe").read_bytes(), self.exe.read_bytes())
        self.assertEqual((copy / "files/share/resource.txt").read_text(), "original resource")
        self.assertEqual(self.exe.read_bytes(), b"fake Kdenlive binary for tests")
        cp=configparser.ConfigParser(interpolation=None); cp.optionxform=str; cp.read(self.rc, encoding="utf-8")
        self.assertEqual(cp["Shortcuts"]["select_tool"], "V")
        self.assertEqual(cp["Shortcuts"]["custom_action"], "Ctrl+9")
        self.assertTrue(cp.getboolean("startup", "force_breeze"))
        startup=json.loads(cp["unmanaged"]["kdockLayout"])
        self.assertTrue(patcher.valid_kddock_layout(startup))
        self.assertEqual(startup["screenInfo"][0]["geometry"]["width"], 1366)
        self.assertEqual(cp["unmanaged"]["layoutsOrder"].split(",")[0], "premiere_editing_kddock")
        safety=self.service.unpatch()
        self.assertTrue((Path(safety) / "snapshot.json").is_file())
        self.assertEqual(self.rc.read_bytes(), self.original)
        self.assertFalse((self.data / "layouts/premiere_editing_kddock.json").exists())
        self.assertNotIn("active", self.service.state)
        self.assertTrue(copy.is_dir())

    def test_reapply_preserves_first_baseline_and_original_resources(self):
        existing=self.data / "themes/premiere.kxmltheme"; existing.parent.mkdir()
        existing.write_bytes(b"custom original theme")
        a=self.apply(full_backup=False)
        b=self.apply(full_backup=False)
        self.assertEqual(a["baseline"], b["baseline"])
        self.assertNotEqual(a["last_snapshot"], b["last_snapshot"])
        self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(), self.original)
        self.assertEqual(existing.read_bytes(), b"custom original theme")

    def test_failure_after_live_write_restores_baseline(self):
        with patch.object(patcher, "patch_layouts_and_theme", side_effect=OSError("disk write failed")):
            with self.assertRaisesRegex(OSError, "disk write failed"):
                self.apply(full_backup=False)
        self.assertEqual(self.rc.read_bytes(), self.original)
        self.assertFalse((self.gui / "menubar.xml").exists())
        self.assertNotIn("active", self.service.state)

    def test_failed_upgrade_restores_previous_patch_and_record(self):
        active=self.apply(full_backup=False)
        before=self.rc.read_bytes()
        with patch.object(patcher, "patch_layouts_and_theme", side_effect=OSError("write failed")):
            with self.assertRaises(OSError):
                self.apply(full_backup=False)
        self.assertEqual(self.rc.read_bytes(), before)
        self.assertEqual(self.service.state["active"], active)
        self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(), self.original)

    def test_breeze_choice_can_be_disabled_on_reapply(self):
        self.apply(full_backup=False, breeze=True)
        self.apply(full_backup=False, breeze=False)
        cp=configparser.ConfigParser(); cp.read(self.rc, encoding="utf-8")
        self.assertFalse(cp.getboolean("startup", "force_breeze"))
        self.assertFalse(cp.getboolean("startup", "use_dark_breeze"))
        self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(), self.original)

    def test_gui_patch_and_unpatch_callbacks_complete_on_fake_install(self):
        import time
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest("Tcl/Tk is not installed")
        import launcher
        root=tk.Tk(); root.withdraw()
        try:
            app=launcher.LauncherApp(root, self.service, auto_start=False)
            app.exe.set(str(self.exe)); app.rc.set(str(self.rc))
            app.data.set(str(self.data)); app.gui.set(str(self.gui))
            app.backups.set(str(self.root / "gui-backups"))
            def drain():
                deadline=time.monotonic() + 10
                while app.busy and time.monotonic() < deadline:
                    root.update(); time.sleep(0.02)
                self.assertFalse(app.busy)
            with patch("tkinter.messagebox.showerror") as error:
                app.apply_patch(); drain()
                self.assertIn("active", self.service.state)
                self.assertIn("Patch applied", app.status.get())
                app.unpatch(); drain()
                self.assertNotIn("active", self.service.state)
                self.assertEqual(self.rc.read_bytes(), self.original)
                error.assert_not_called()
        finally:
            for pending in root.tk.call("after", "info"):
                root.after_cancel(pending)
            root.destroy()

    def test_apply_latest_fresh_then_noops_when_current(self):
        result=self.service.apply_latest(self.exe, self.profile)
        self.assertEqual(result["status"], "applied")
        self.assertEqual(result["record"]["patcher_version"], patcher.PATCHER_VERSION)
        again=self.service.apply_latest(self.exe, self.profile)
        self.assertEqual(again["status"], "already-current")
        self.assertEqual(again["record"]["patched_utc"], result["record"]["patched_utc"])
        self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(), self.original)

    def test_apply_latest_retries_when_qml_patch_blocked(self):
        first=self.service.apply_latest(self.exe, self.profile)
        self.assertEqual(first["status"], "applied")
        blocked=self.service.state; blocked["active"]["native_qml_patch"]={"status":"blocked-not-writable"}; self.service.save_state(blocked)
        retry=self.service.apply_latest(self.exe, self.profile)
        self.assertEqual(retry["status"], "applied")
        self.assertGreater(retry["record"]["patched_utc"], first["record"]["patched_utc"])
        self.assertEqual(self.service.apply_latest(self.exe, self.profile)["status"], "already-current")
        self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(), self.original)

    def test_detect_auto_applies_newer_patch(self):
        import time
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest("Tcl/Tk is not installed")
        import launcher
        self.apply(full_backup=False)
        stale=self.service.state; stale["active"]["patcher_version"]="0.0.1"; self.service.save_state(stale)
        root=tk.Tk(); root.withdraw()
        try:
            app=launcher.LauncherApp(root, self.service, auto_start=False)
            app.exe.set(str(self.exe)); app.rc.set(str(self.rc))
            app.data.set(str(self.data)); app.gui.set(str(self.gui))
            app.backups.set(str(self.root / "gui-backups")); app.full_copy.set(False)
            def drain():
                deadline=time.monotonic() + 15
                while app.busy and time.monotonic() < deadline:
                    root.update(); time.sleep(0.02)
                self.assertFalse(app.busy)
            with patch("tkinter.messagebox.showerror") as error:
                app.detect(); drain()
                self.assertEqual(self.service.state["active"]["patcher_version"], patcher.PATCHER_VERSION)
                self.assertIn("Patch applied", app.status.get())
                error.assert_not_called()
            self.service.unpatch()
            self.assertEqual(self.rc.read_bytes(), self.original)
        finally:
            for pending in root.tk.call("after", "info"):
                root.after_cancel(pending)
            root.destroy()

    def test_companion_paths_and_selected_workspace_are_rolled_back(self):
        companion=self.install / "bin/glaxnimate.exe"; companion.write_bytes(b"fake companion")
        hub=self.install / "bin/kremiere-launcher.exe"; hub.write_bytes(b"fake hub")
        record=self.service.patch(self.exe,self.profile,full_backup=False,workspace="premiere_color",
                                  companion_config={"paths":{"glaxnimate":str(companion)}},hub_executable=hub)
        self.assertIn("glaxnimatePath",record["companion_bindings"])
        self.assertEqual(record["workspace"],"premiere_color")
        cp=configparser.ConfigParser(interpolation=None); cp.optionxform=str; cp.read(self.rc,encoding="utf-8")
        self.assertEqual(json.loads(cp["unmanaged"]["kdockLayout"])["kdenliveInfo"][0]["id"],"premiere_color_kddock")
        self.service.unpatch(); self.assertEqual(self.rc.read_bytes(),self.original)

    def test_native_palette_restores_original_and_can_be_deselected(self):
        from native_appearance import scheme_path,SCHEME_NAME
        self.original+=b"[UiSettings]\nColorScheme=My Original\n"
        self.rc.write_bytes(self.original)
        palette=scheme_path(self.profile); palette.parent.mkdir()
        palette.write_bytes(b"my existing scheme file")
        self.apply(full_backup=False)
        parser=configparser.ConfigParser(); parser.read(self.rc,encoding="utf-8")
        self.assertEqual(parser.get("UiSettings","ColorScheme"),SCHEME_NAME)
        self.assertIn("[Colors:View]",palette.read_text(encoding="utf-8"))
        self.apply(full_backup=False,neutral_theme=False)
        parser.read(self.rc,encoding="utf-8")
        self.assertEqual(parser.get("UiSettings","ColorScheme"),"My Original")
        self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(),self.original)
        self.assertEqual(palette.read_bytes(),b"my existing scheme file")

    def test_skin_keeps_user_clip_colors_and_restores_on_deselect(self):
        self.original+=b"[unmanaged]\nvideoColor=#ff0000\ntitleColor=#123456\nthumbColor1=#ff00ff\nsafeColor=#123123\n[sdl]\nwindow_background=#535353\nmonitor_background=#aabbcc\n"
        self.rc.write_bytes(self.original)
        self.apply(full_backup=False)
        parser=configparser.ConfigParser(); parser.optionxform=str; parser.read(self.rc,encoding="utf-8")
        self.assertEqual(parser.get("unmanaged","videoColor"),"#ff0000")
        self.assertEqual(parser.get("unmanaged","thumbColor1"),"#ff00ff")
        self.assertEqual(parser.get("unmanaged","thumbColor2"),"#7fbca6")
        self.assertEqual(parser.get("unmanaged","audioColor"),"#34541d")
        self.assertEqual(parser.get("unmanaged","titleColor"),"#123456")
        self.assertEqual(parser.get("unmanaged","imageColor"),"#37626b")
        self.assertEqual(parser.get("unmanaged","slideshowColor"),"#71593a")
        self.assertEqual(parser.get("sdl","window_background"),"#1d1d1d")
        self.assertEqual(parser.get("sdl","monitor_background"),"#aabbcc")
        self.assertEqual(parser.get("unmanaged","safeColor"),"#123123")
        self.assertEqual(parser.get("unmanaged","overlayColor"),"#2f6bdf")
        self.apply(full_backup=False,neutral_theme=False)
        parser=configparser.ConfigParser(); parser.optionxform=str; parser.read(self.rc,encoding="utf-8")
        self.assertEqual(parser.get("unmanaged","videoColor"),"#ff0000")
        self.assertEqual(parser.get("unmanaged","titleColor"),"#123456")
        self.assertIsNone(parser.get("unmanaged","imageColor",fallback=None))
        self.assertIsNone(parser.get("unmanaged","slideshowColor",fallback=None))
        self.assertEqual(parser.get("unmanaged","safeColor"),"#123123")
        self.assertIsNone(parser.get("unmanaged","overlayColor",fallback=None))
        self.assertIsNone(parser.get("unmanaged","audioColor",fallback=None))
        self.assertEqual(parser.get("sdl","window_background"),"#535353")
        self.assertEqual(parser.get("sdl","monitor_background"),"#aabbcc")
        self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(),self.original)

    def test_icon_theme_applied_and_restored(self):
        from native_appearance import kdeglobals_path, icon_theme_dir, ICON_THEME_NAME
        self.apply(full_backup=False)
        kg = kdeglobals_path(self.profile)
        self.assertTrue(kg.is_file())
        parser = configparser.ConfigParser(); parser.optionxform = str; parser.read(kg, encoding="utf-8")
        self.assertEqual(parser.get("Icons", "Theme"), ICON_THEME_NAME)
        theme = icon_theme_dir(self.profile)
        self.assertTrue((theme / "index.theme").is_file())
        self.assertTrue((theme / "actions" / "32" / "media-playback-start.svg").is_file())
        self.assertEqual(self.service.state["active"]["icon_theme"], "applied")
        self.assertEqual(self.service.state["active"]["native_style"]["status"], "skipped-qt-version")
        self.apply(full_backup=False, neutral_theme=False)
        parser = configparser.ConfigParser(); parser.optionxform = str; parser.read(kg, encoding="utf-8")
        self.assertIsNone(parser.get("Icons", "Theme", fallback=None))
        self.assertFalse(theme.exists())
        self.service.unpatch()
        self.assertFalse(kg.is_file())
    def test_native_qml_patch_applied_and_restored(self):
        import hashlib
        import native_qml_patch as nqp
        fake = b'border.color: "#ff0000"\n'
        saved = nqp.QML_PATCHES["ResizeHandle.qml"]
        nqp.QML_PATCHES["ResizeHandle.qml"] = {
            "sha256": hashlib.sha256(fake).hexdigest(),
            "swaps": [(b"#ff0000", b"#ffffff", 1)],
        }
        try:
            loose_dir = self.install / "bin/org/kde/kdenlive"
            loose_dir.mkdir(parents=True)
            (loose_dir / "ResizeHandle.qml").write_bytes(fake)
            original_exe = b"PKHDR" + fake + b"SUFFIX"
            self.exe.write_bytes(original_exe)
            record = self.apply(full_backup=False)
            self.assertEqual(record["native_qml_patch"]["status"], "applied")
            self.assertEqual(self.exe.read_bytes(),
                             b"PKHDR" + fake.replace(b"#ff0000", b"#ffffff") + b"SUFFIX")
            self.assertFalse(self.service.installation_changed(self.exe))
            self.service.unpatch()
            self.assertEqual(self.exe.read_bytes(), original_exe)
            self.assertEqual(self.service.state["last_unpatch"]["native_qml_patch"]["status"], "restored")
        finally:
            nqp.QML_PATCHES["ResizeHandle.qml"] = saved

    def test_user_icon_theme_and_widget_style_are_never_overwritten(self):
        from native_appearance import kdeglobals_path
        kg = kdeglobals_path(self.profile)
        original = "[Icons]\nTheme=MyTheme\n[KDE]\nwidgetStyle=MyStyle\n"
        kg.write_text(original, encoding="utf-8")
        self.apply(full_backup=False)
        parser = configparser.ConfigParser(); parser.optionxform = str; parser.read(kg, encoding="utf-8")
        self.assertEqual(parser.get("Icons", "Theme"), "MyTheme")
        self.assertEqual(parser.get("KDE", "widgetStyle"), "MyStyle")
        self.assertEqual(self.service.state["active"]["icon_theme"], "skipped-user-theme")
        self.service.unpatch()
        self.assertEqual(kg.read_text(encoding="utf-8"), original)

    def test_pre_kdeglobals_baseline_is_accepted_extended_and_restored(self):
        from native_appearance import kdeglobals_path
        backups = self.root / "pre-kglob-backups"; backups.mkdir()
        before = core.snapshot(self.profile, backups, "pre-kglob-baseline")
        manifest = core.read_json(before / "snapshot.json")
        manifest.pop("format_version")
        kg = kdeglobals_path(self.profile)
        manifest["entries"] = [e for e in manifest["entries"] if e["target"] != str(kg)]
        core.save_json(before / "snapshot.json", manifest)
        kg.write_text("[Icons]\nTheme=MyTheme\n", encoding="utf-8")
        self.service.save_state({"active": {"profile": self.profile, "baseline": str(before), "patcher_version": "1.27.0"}})
        record = self.apply(full_backup=False)
        self.assertNotEqual(record["baseline"], str(before))
        parser = configparser.ConfigParser(); parser.optionxform = str; parser.read(kg, encoding="utf-8")
        self.assertEqual(parser.get("Icons", "Theme"), "MyTheme")
        self.service.unpatch()
        self.assertEqual(kg.read_text(encoding="utf-8"), "[Icons]\nTheme=MyTheme\n")

    def test_font_install_writes_per_user_file_and_removes_only_own_bytes(self):
        import sys
        if sys.platform != "win32":
            self.skipTest("Windows per-user font registration path")
        from unittest.mock import patch as mpatch
        import native_appearance as na
        target = self.root / "fonts" / na.FONT_FILE
        with mpatch.object(na, "_font_target_path", return_value=target), \
             mpatch.object(na, "_set_user_font_registration") as register, \
             mpatch.object(na, "_remove_user_font_registration") as unregister:
            self.assertEqual(na.install_font(True), "installed")
            self.assertTrue(target.is_file())
            register.assert_called_once_with(na.FONT_FILE)
            target.write_bytes(b"user modified bytes")
            self.assertEqual(na.install_font(False), "noop")
            self.assertTrue(target.is_file())
            self.assertEqual(na.install_font(True), "installed")
            self.assertNotEqual(target.read_bytes(), b"user modified bytes")
            self.assertEqual(na.install_font(False), "removed")
            self.assertFalse(target.exists())
            unregister.assert_called_once_with(na.FONT_FILE)

    def test_prerelease_dev_scheme_snapshot_is_accepted_and_extended(self):
        from native_appearance import scheme_path,legacy_scheme_path
        backups=self.root/'dev-backups'; backups.mkdir()
        palette=scheme_path(self.profile); palette.parent.mkdir()
        palette.write_bytes(b'dev palette bytes')
        before=core.snapshot(self.profile,backups,'dev-baseline')
        manifest=core.read_json(before/'snapshot.json')
        manifest.pop('format_version')
        for entry in manifest['entries']:
            if entry['target']==str(palette): entry['target']=str(legacy_scheme_path(self.profile))
        core.save_json(before/'snapshot.json',manifest)
        self.service.save_state({'active':{'profile':self.profile,'baseline':str(before),'patcher_version':'1.15.0'}})
        record=self.apply(full_backup=False)
        self.assertNotEqual(record['baseline'],str(before))
        self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(),self.original)
        self.assertEqual(palette.read_bytes(),b'dev palette bytes')

    def test_v114_baseline_extension_preserves_newly_managed_file(self):
        from native_appearance import scheme_path
        backups=self.root/'old-backups'; backups.mkdir()
        before=core.snapshot(self.profile,backups,'old-baseline')
        manifest=core.read_json(before/'snapshot.json')
        manifest.pop('format_version')
        palette=scheme_path(self.profile)
        manifest['entries']=[entry for entry in manifest['entries'] if entry['target']!=str(palette)]
        core.save_json(before/'snapshot.json',manifest)
        self.service.save_state({'active':{'profile':self.profile,'baseline':str(before),'patcher_version':'1.14.1'}})
        palette.parent.mkdir(); palette.write_bytes(b'pre-upgrade palette')
        record=self.apply(full_backup=False)
        self.assertNotEqual(record['baseline'],str(before))
        # The old backup remains unchanged and readable.
        self.assertNotIn('format_version',core.read_json(before/'snapshot.json'))
        self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(),self.original)
        self.assertEqual(palette.read_bytes(),b'pre-upgrade palette')

    def test_modern_backup_cannot_drop_palette_target(self):
        from native_appearance import scheme_path
        active=self.apply(full_backup=False)
        path=Path(active['baseline'])/'snapshot.json'; manifest=core.read_json(path)
        manifest['entries']=[e for e in manifest['entries'] if e['target']!=str(scheme_path(self.profile))]
        core.save_json(path,manifest)
        with self.assertRaisesRegex(RuntimeError,'target list'): self.service.unpatch()

    def test_late_palette_target_error_is_detected_before_any_restore(self):
        from native_appearance import scheme_path
        self.apply(full_backup=False)
        current=self.rc.read_bytes()
        palette=scheme_path(self.profile); palette.unlink(); palette.mkdir()
        with self.assertRaisesRegex(RuntimeError,'directory'): self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(),current)

    def test_palette_failure_restores_all_settings(self):
        from native_appearance import scheme_path
        with patch('native_appearance.apply_palette',side_effect=OSError('palette write failed')):
            with self.assertRaisesRegex(OSError,'palette write'): self.apply(full_backup=False)
        self.assertEqual(self.rc.read_bytes(),self.original)
        self.assertFalse(scheme_path(self.profile).exists())

    def test_running_app_blocks_patch_and_unpatch(self):
        self.service.running_check=lambda:True
        with self.assertRaisesRegex(RuntimeError, "Close Kdenlive"):
            self.apply(full_backup=False)
        self.assertEqual(self.rc.read_bytes(), self.original)
        self.service.running_check=lambda:False; self.apply(full_backup=False)
        self.service.running_check=lambda:True
        with self.assertRaisesRegex(RuntimeError, "Close Kdenlive"):
            self.service.unpatch()
        self.assertIn("active", self.service.state)

    def test_changed_installation_warns_and_repatch_updates_identity(self):
        self.apply(full_backup=False)
        self.assertFalse(self.service.installation_changed(self.exe))
        self.exe.write_bytes(b"new Kdenlive binary")
        self.assertTrue(self.service.installation_changed(self.exe))
        self.apply(full_backup=False)
        self.assertFalse(self.service.installation_changed(self.exe))
        self.service.unpatch()
        self.assertEqual(self.exe.read_bytes(), b"new Kdenlive binary")

    def test_corrupt_backup_prevents_restore_without_partial_changes(self):
        active=self.apply(full_backup=False)
        baseline=Path(active["baseline"])
        manifest=core.read_json(baseline / "snapshot.json")
        saved=next(item for item in manifest["entries"] if item["existed"])
        (baseline / saved["file"]).write_bytes(b"corrupt")
        before=self.rc.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "integrity"):
            self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(), before)
        self.assertIn("active", self.service.state)

    def test_backup_manifest_cannot_restore_an_unrelated_file(self):
        active=self.apply(full_backup=False)
        manifest_path=Path(active["baseline"]) / "snapshot.json"
        manifest=core.read_json(manifest_path)
        unrelated=self.root / "unrelated.txt"; unrelated.write_text("keep")
        manifest["entries"][0]["target"]=str(unrelated)
        core.save_json(manifest_path, manifest)
        with self.assertRaisesRegex(RuntimeError, "target list"):
            self.service.unpatch()
        self.assertEqual(unrelated.read_text(), "keep")

    def test_unrecognized_install_root_does_not_copy_parent(self):
        exe=self.root / "kdenlive.exe"; exe.write_bytes(b"fake")
        with self.assertRaisesRegex(RuntimeError, "recognized"):
            self.service.patch(exe, self.profile)
        self.assertEqual(self.rc.read_bytes(), self.original)

    def test_old_or_unidentified_kdenlive_is_rejected(self):
        for version in (None, "25.12.3", "27.0.0-beta1"):
            self.service.version_reader=lambda _, value=version:value
            with self.subTest(version=version), self.assertRaisesRegex(RuntimeError, "stable Kdenlive"):
                self.apply(full_backup=False)
        self.assertEqual(self.rc.read_bytes(), self.original)

    def test_existing_cli_patch_requires_its_own_rollback(self):
        (self.data / "kremiere.json").write_text('{}')
        with self.assertRaisesRegex(RuntimeError, "older CLI patch"):
            self.apply(full_backup=False)
        self.assertEqual(self.rc.read_bytes(), self.original)

    def test_profile_switch_is_blocked_while_active(self):
        self.apply(full_backup=False)
        other=self.root / "other"; other.mkdir(); (other / "kdenliverc").write_bytes(self.original)
        profile=dict(self.profile, rc=str(other / "kdenliverc"))
        with self.assertRaisesRegex(RuntimeError, "current profile"):
            self.service.patch(self.exe, profile, full_backup=False)

    def test_operation_lock_prevents_second_writer(self):
        self.service._enter_operation()
        try:
            other=core.LauncherService(self.service.state_dir, running_check=lambda:False)
            with self.assertRaisesRegex(RuntimeError, "already running"):
                other.unpatch()
        finally:
            self.service._leave_operation()

    def test_native_paths_separate_settings_from_data(self):
        windows=core.native_profile("win32", {"LOCALAPPDATA":str(self.root)}, self.root)
        self.assertEqual(Path(windows["rc"]), self.root / "kdenliverc")
        self.assertEqual(Path(windows["data"]), self.root / "kdenlive")
        linux=core.native_profile("linux", {"XDG_CONFIG_HOME":str(self.root / "cfg"), "XDG_DATA_HOME":str(self.root / "share")}, self.root)
        self.assertEqual(Path(linux["rc"]), self.root / "cfg/kdenliverc")
        self.assertEqual(Path(linux["data"]), self.root / "share/kdenlive")

    def test_preferred_portable_executable_is_detected(self):
        with patch.object(core, "_registry_paths", return_value=[]), patch.object(core.shutil, "which", return_value=None):
            self.assertEqual(core.detect_installations(self.exe)[0], str(self.exe.resolve()))

    def test_metadata_updates_preserve_active_restore_record(self):
        active=self.apply(full_backup=False)
        self.service.update_metadata(updates={"checked":True}, preferences={"auto_updates":False})
        self.assertEqual(self.service.state["active"], active)
        self.service.unpatch()
        self.assertEqual(self.rc.read_bytes(), self.original)

    def test_corrupt_state_cannot_silently_create_another_baseline(self):
        self.service.state_dir.mkdir()
        (self.service.state_dir / "state.json").write_text("not JSON", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "state is unreadable"):
            self.apply(full_backup=False)
        self.assertEqual(self.rc.read_bytes(), self.original)


class UpdateTest(unittest.TestCase):
    def test_numeric_version_order_and_prerelease_exclusion(self):
        self.assertTrue(core.newer("26.08.10", "26.08.3"))
        self.assertFalse(core.newer("27.0.0-beta1", "26.08.3"))
        self.assertFalse(core.newer("26.08.3", None))
        self.assertFalse(core.newer("26.08.3", "27.0.0-beta1"))
        self.assertFalse(core.newer("27.0.0", "27.0.0-beta1"))

    def test_independent_official_release_checks(self):
        def fetch(url):
            if url == core.KDENLIVE_DOWNLOAD:
                return '<h2>Kdenlive 26.08.3</h2><h2>Windows</h2><h3>26.08.10</h3>'
            if url == core.KREMIERE_RELEASES_API:
                return json.dumps([{"tag_name":"v99.0.0", "draft":False, "prerelease":False, "html_url":"https://example.invalid/r99"}])
            raise AssertionError(url)
        report=core.check_updates("26.08.3", fetch=fetch)
        self.assertTrue(report["kdenlive"]["newer"])
        self.assertEqual(report["kdenlive"]["version"], "26.08.10")
        self.assertEqual(report["kdenlive"]["local"], "26.08.3")
        self.assertTrue(report["kremiere"]["newer"])
        self.assertEqual(report["kdenlive"]["url"], core.KDENLIVE_DOWNLOAD)
        self.assertEqual(report["kremiere"]["channel"], "release")
        self.assertEqual(report["kremiere"]["url"], "https://example.invalid/r99")
        self.assertFalse(report["kremiere"]["prerelease"])

    def test_preview_release_list_picks_highest_nondraft_tag(self):
        def fetch(url):
            if url == core.KDENLIVE_DOWNLOAD:
                return '<h2>26.08.3</h2>'
            if url == core.KREMIERE_RELEASES_API:
                return json.dumps([
                    {"tag_name":"v1.9.0", "draft":False, "prerelease":False},
                    {"tag_name":"v99.0.0", "draft":True, "prerelease":False},
                    {"tag_name":"v2.0.0", "draft":False, "prerelease":True, "html_url":"https://example.invalid/r2"},
                    {"tag_name":"nightly", "draft":False, "prerelease":False}])
            raise AssertionError(url)
        report=core.check_updates("26.08.3", fetch=fetch)
        self.assertEqual(report["kremiere"]["version"], "2.0.0")
        self.assertTrue(report["kremiere"]["prerelease"])
        self.assertTrue(report["kremiere"]["newer"])

    def test_no_github_release_uses_source_version_without_executing_code(self):
        def fetch(url):
            if url == core.KDENLIVE_DOWNLOAD:
                return '<h2>26.08.3</h2>'
            if url == core.KREMIERE_RELEASES_API:
                raise HTTPError(url, 403, "rate limited", {}, None)
            return 'PATCHER_VERSION = "99.0.0"\nraise RuntimeError("never executed")'
        report=core.check_updates("26.08.3", fetch=fetch)
        self.assertEqual(report["kremiere"]["channel"], "source")
        self.assertTrue(report["kremiere"]["newer"])

    def test_network_failure_is_not_reported_as_up_to_date(self):
        def fetch(_):
            raise TimeoutError("offline")
        report=core.check_updates("26.08.3", fetch=fetch)
        self.assertIn("error", report["kdenlive"])
        self.assertIn("error", report["kremiere"])
        self.assertNotIn("newer", report["kdenlive"])

    def test_changed_html_and_rate_limits_remain_explicit_errors(self):
        def fetch(url):
            if url == core.KDENLIVE_DOWNLOAD:
                return '<h2>Windows</h2><h2>27.0.0-beta1</h2>'
            raise HTTPError(url, 403, "rate limited", {}, None)
        report=core.check_updates(fetch=fetch)
        self.assertIn("error", report["kdenlive"])
        self.assertIn("error", report["kremiere"])


class NativePaletteTest(unittest.TestCase):
    def test_default_text_and_selection_colors_have_readable_contrast(self):
        from native_appearance import scheme_text
        parser=configparser.ConfigParser(); parser.read_string(scheme_text())
        def luminance(rgb):
            values=[int(c)/255 for c in rgb.split(',')]
            linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in values]
            return sum(v*w for v,w in zip(linear,[.2126,.7152,.0722]))
        for group in ['Window','View','Button','Selection','Tooltip']:
            values=parser['Colors:'+group]
            a,b=sorted([luminance(values['ForegroundNormal']),luminance(values['BackgroundNormal'])])
            self.assertGreaterEqual((b+.05)/(a+.05),4.5)

    def test_scheme_id_form_written_by_kdenlive_is_recognized_on_deselect(self):
        # Live-observed: KColorSchemeManager saves the scheme ID
        # (KremierePremiereDark), not the display name.
        import tempfile, native_appearance
        with tempfile.TemporaryDirectory() as name:
            root=Path(name); data=root/"kdenlive"; data.mkdir()
            rc=root/"kdenliverc"
            rc.write_text("[UiSettings]\nColorScheme=KremierePremiereDark\n", encoding="utf-8")
            native_appearance.apply_palette(rc, {"data":str(data)}, False, "My Original")
            parser=configparser.ConfigParser(); parser.read(rc,encoding="utf-8")
            self.assertEqual(parser.get("UiSettings","ColorScheme"),"My Original")
            rc.write_text("[UiSettings]\nColorScheme=KremierePremiereDark\n", encoding="utf-8")
            native_appearance.apply_palette(rc, {"data":str(data)}, False, None)
            parser=configparser.ConfigParser(); parser.read(rc,encoding="utf-8")
            self.assertIsNone(parser.get("UiSettings","ColorScheme",fallback=None))

    def test_premiere_dark_tokens_exact_and_concordant_across_surfaces(self):
        import native_appearance, patcher, theme
        parser=configparser.ConfigParser(); parser.read_string(native_appearance.scheme_text())
        self.assertEqual(parser['Colors:Window']['BackgroundNormal'],'29,29,29')
        self.assertEqual(parser['Colors:Window']['ForegroundNormal'],'209,209,209')
        self.assertEqual(parser['Colors:View']['BackgroundNormal'],'29,29,29')
        self.assertEqual(parser['Colors:Button']['BackgroundNormal'],'42,42,42')
        self.assertEqual(parser['Colors:Selection']['BackgroundNormal'],'47,107,223')
        self.assertEqual(parser['Colors:Header']['BackgroundNormal'],'32,32,32')
        self.assertEqual(parser['Colors:Window']['ForegroundInactive'],'110,110,110')
        self.assertEqual(parser['Colors:Window']['ForegroundLink'],'64,150,243')
        scheme=native_appearance.scheme_text()
        self.assertIn("[Colors:Header][Inactive]",scheme)
        self.assertIn("[ColorEffects:Inactive]",scheme)
        self.assertEqual(parser['WM']['activeBackground'],'42,42,42')
        self.assertEqual(parser['WM']['inactiveBackground'],'29,29,29')
        self.assertEqual(theme.BG,native_appearance.hex_color(native_appearance.PANEL))
        self.assertEqual(theme.ACCENT,native_appearance.hex_color(native_appearance.ACCENT))
        self.assertEqual(theme.TEXT,native_appearance.hex_color(native_appearance.TEXT))
        self.assertEqual(theme.FIELD,native_appearance.hex_color(native_appearance.FIELD))
        palettes={name:dict(roles) for name,roles in patcher.THEME_PALETTES.items()}
        self.assertEqual(palettes['premiere_dark']['window'],theme.BG)
        self.assertEqual(palettes['premiere_dark']['highlight'],theme.ACCENT)
        self.assertEqual(palettes['premiere_dark']['text'],theme.TEXT)
        self.assertEqual(palettes['premiere_dark']['base'],theme.FIELD)
        self.assertEqual(palettes['premiere_black']['window'],'#141414')


class LauncherAssetsTest(unittest.TestCase):
    def test_icon_assets_are_dark_mode_safe_and_cover_track_controls(self):
        assets = Path(__file__).resolve().parents[1] / "assets/icons"
        svg_names = {p.name for p in assets.glob("*.svg")}
        required = {
            "go-down.svg", "go-next.svg", "lock.svg", "unlock.svg",
            "tools-wizard.svg", "audio-volume-high.svg", "audio-off.svg",
            "kdenlive-show-video.svg", "kdenlive-hide-video.svg",
        }
        self.assertTrue(required <= svg_names)
        for path in assets.glob("*.svg"):
            self.assertNotIn("currentColor", path.read_text(encoding="utf-8"), path.name)
        provenance = json.loads((assets / "PROVENANCE.json").read_text(encoding="utf-8"))
        self.assertEqual(
            set(provenance["kremiere_authored_dark_fallbacks"]),
            {"go-down", "go-next", "unlock", "tools-wizard",
             "kdenlive-show-video", "kdenlive-hide-video"},
        )

    def test_font_matches_provenance_and_keeps_original_license(self):
        import base64, hashlib
        assets=Path(__file__).resolve().parents[1] / "assets/fonts"
        manifest=json.loads((assets / "PROVENANCE.json").read_text(encoding="utf-8-sig"))
        raw=base64.b64decode((assets / "SourceSans3-Regular.ttf.b64").read_text(encoding="ascii"), validate=True)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), manifest["font_sha256"])
        self.assertEqual(hashlib.sha256((assets / "LICENSE.md").read_bytes()).hexdigest(), manifest["license_sha256"])
        self.assertIn("SIL OPEN FONT LICENSE", (assets / "LICENSE.md").read_text(encoding="utf-8"))

    def test_gui_initializes_and_advanced_paths_remain_scrollable(self):
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest("Tcl/Tk is not installed in this Python")
        import launcher
        launcher.register_private_font()
        with tempfile.TemporaryDirectory(prefix="kremiere-gui-test-") as temp:
            root=tk.Tk(); root.withdraw()
            try:
                app=launcher.LauncherApp(root, core.LauncherService(temp), auto_start=False)
                root.update()
                self.assertEqual(app.full_copy.get(), core.sys.platform == "win32")
                self.assertTrue(app.auto_updates.get())
                self.assertEqual(app.workspace_label.get(), "Editing")
                app.workspace_label.set("Color")
                app.workspace_chooser.event_generate("<<ComboboxSelected>>")
                root.update()
                self.assertEqual(app.workspace.get(), "premiere_color")
                app.advanced.set(True); app.toggle_advanced(); root.update()
                self.assertEqual(app.path_frame.winfo_manager(), "pack")
                self.assertTrue(app.canvas.cget("scrollregion"))
                if core.sys.platform == "win32":
                    self.assertEqual(app.font_family, "Source Sans 3")
            finally:
                for pending in root.tk.call("after", "info"):
                    root.after_cancel(pending)
                root.destroy()


if __name__ == "__main__":
    unittest.main()
