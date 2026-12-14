import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest

import native_qml_patch as nqp

FAKE_NAME = "ResizeHandle.qml"
FAKE_CONTENT = (b"import QtQuick\nRectangle {\n"
                b"    border.color: \"#ff0000\"\n"
                b"    width: 12; height: 12\n"
                b"    // filler filler filler filler filler filler filler\n"
                b"}\n")
FAKE_PATCHED = FAKE_CONTENT.replace(b"#ff0000", b"#ffffff")


def _kdenlive_zstd():
    candidate = pathlib.Path("C:/Program Files/Kdenlive/bin")
    if (candidate / "libzstd.dll").is_file():
        return nqp._Zstd(candidate)
    provider = nqp._Zstd()
    return provider if provider.available else None


class NativeQmlPatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="kremiere-binpatch-"))
        self._saved = nqp.QML_PATCHES[FAKE_NAME]
        nqp.QML_PATCHES[FAKE_NAME] = {
            "sha256": hashlib.sha256(FAKE_CONTENT).hexdigest(),
            "swaps": [(b"#ff0000", b"#ffffff", 1)],
        }
        self.loose_dir = self.tmp / "loose"
        self.loose_dir.mkdir()
        (self.loose_dir / FAKE_NAME).write_bytes(FAKE_CONTENT)
        self.exe = self.tmp / "kdenlive.exe"
        self.backup = self.tmp / "backup"

    def tearDown(self):
        nqp.QML_PATCHES[FAKE_NAME] = self._saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _entry(self, result):
        return next(e for e in result["entries"] if e["file"] == FAKE_NAME)

    def test_same_length_swaps_invariant(self):
        for name, spec in nqp.QML_PATCHES.items():
            for old, new, count in spec["swaps"]:
                self.assertEqual(len(old), len(new), (name, old))
                self.assertGreaterEqual(count, 1)

    def test_plain_apply_idempotent_and_restore(self):
        original = b"PKHDR" + FAKE_CONTENT + b"SUFFIX"
        self.exe.write_bytes(original)
        result = nqp.apply_qml_patch(self.exe, self.backup,
                                     loose_dir=self.loose_dir)
        self.assertEqual(result["status"], "applied")
        self.assertEqual(self._entry(result)["kind"], "plain")
        patched_exe = self.exe.read_bytes()
        self.assertEqual(patched_exe, b"PKHDR" + FAKE_PATCHED + b"SUFFIX")
        self.assertTrue((self.backup / nqp.MANIFEST_NAME).is_file())
        again = nqp.apply_qml_patch(self.exe, self.backup,
                                    loose_dir=self.loose_dir)
        self.assertEqual(again["status"], "already")
        self.assertEqual(self.exe.read_bytes(), patched_exe)
        restored = nqp.restore_qml_patch(self.exe, self.backup)
        self.assertEqual(restored["status"], "restored")
        self.assertEqual(self.exe.read_bytes(), original)
        self.assertFalse((self.backup / nqp.MANIFEST_NAME).exists())
    def test_incremental_swap_applies_on_patched_exe(self):
        content = (b"Rectangle {\n"
                   b'    a: "#ff0000"\n    b: "#00ff00"\n}\n')
        (self.loose_dir / FAKE_NAME).write_bytes(content)
        nqp.QML_PATCHES[FAKE_NAME] = {
            "sha256": hashlib.sha256(content).hexdigest(),
            "swaps": [(b"#ff0000", b"#ffffff", 1)],
        }
        original = b"PKHDR" + content + b"SUFFIX"
        self.exe.write_bytes(original)
        first = nqp.apply_qml_patch(self.exe, self.backup,
                                    loose_dir=self.loose_dir)
        self.assertEqual(first["status"], "applied")
        self.assertIn(b"#ffffff", self.exe.read_bytes())
        # New swap arrives in a later version; exe holds the old patch.
        # Simulate a prior apply whose exe write was blocked: the
        # manifest records a segment hash the exe does not hold.
        manifest = json.loads(
            (self.backup / nqp.MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["entries"][0]["patched_sha256"] = "0" * 64
        (self.backup / nqp.MANIFEST_NAME).write_text(
            json.dumps(manifest), encoding="utf-8")
        nqp.QML_PATCHES[FAKE_NAME]["swaps"].append(
            (b"#00ff00", b"#0000ff", 1))
        second = nqp.apply_qml_patch(self.exe, self.backup,
                                     loose_dir=self.loose_dir)
        self.assertEqual(second["status"], "applied")
        self.assertEqual(self._entry(second)["status"], "patched")
        data = self.exe.read_bytes()
        self.assertIn(b"#ffffff", data)
        self.assertIn(b"#0000ff", data)
        restored = nqp.restore_qml_patch(self.exe, self.backup)
        self.assertEqual(restored["status"], "restored")
        self.assertEqual(self.exe.read_bytes(), original)


    def test_version_gate_skips_and_leaves_exe_untouched(self):
        original = b"PKHDR" + FAKE_CONTENT + b"SUFFIX"
        self.exe.write_bytes(original)
        nqp.QML_PATCHES[FAKE_NAME] = {
            "sha256": "0" * 64,
            "swaps": [(b"#ff0000", b"#ffffff", 1)],
        }
        result = nqp.apply_qml_patch(self.exe, self.backup,
                                     loose_dir=self.loose_dir)
        self.assertEqual(self._entry(result)["status"],
                         "skipped-version-mismatch")
        self.assertEqual(self.exe.read_bytes(), original)
        self.assertFalse((self.backup / nqp.MANIFEST_NAME).exists())

    def test_restore_refuses_tampered_segment(self):
        self.exe.write_bytes(b"PKHDR" + FAKE_CONTENT + b"SUFFIX")
        nqp.apply_qml_patch(self.exe, self.backup, loose_dir=self.loose_dir)
        tampered = bytearray(self.exe.read_bytes())
        tampered[5] ^= 0xFF
        self.exe.write_bytes(bytes(tampered))
        result = nqp.restore_qml_patch(self.exe, self.backup)
        self.assertEqual(result["status"], "refused")
        self.assertEqual(self.exe.read_bytes(), bytes(tampered))
    def test_zstd_apply_idempotent_and_restore(self):
        provider = _kdenlive_zstd()
        if provider is None:
            self.skipTest("no libzstd provider available")

        # Compressed sizes can vary by libzstd version. Find a small valid
        # source segment whose patched form can fit its original resource
        # slot, then exercise the complete apply/already/restore transaction.
        prefix = (b"import QtQuick\nRectangle {\n"
                  b"    border.color: \"#ff0000\"\n"
                  b"    // ")
        fixture = patched = frame = None
        for filler_len in range(32, 2049):
            candidate = prefix + b"x" * filler_len + b"\n}\n"
            candidate_patched = candidate.replace(b"#ff0000", b"#ffffff")
            candidate_frame = provider.compress(candidate, level=19)
            if nqp._segment_for("zstd", candidate_patched,
                                len(candidate_frame), provider) is not None:
                fixture, patched, frame = candidate, candidate_patched, candidate_frame
                break
        self.assertIsNotNone(fixture, "could not build a provider-compatible zstd fixture")
        nqp.QML_PATCHES[FAKE_NAME] = {
            "sha256": hashlib.sha256(fixture).hexdigest(),
            "swaps": [(b"#ff0000", b"#ffffff", 1)],
        }
        (self.loose_dir / FAKE_NAME).write_bytes(fixture)
        original = b"PKHDR" + frame + b"SUFFIX"
        self.exe.write_bytes(original)
        result = nqp.apply_qml_patch(self.exe, self.backup,
                                     loose_dir=self.loose_dir, zstd=provider)
        self.assertEqual(result["status"], "applied")
        self.assertEqual(self._entry(result)["kind"], "zstd")
        segment = self.exe.read_bytes()[5:5 + len(frame)]
        got = provider.decompress_frame(segment + bytes(64), 0,
                                        len(patched))
        self.assertIsNotNone(got)
        self.assertEqual(got[0], patched)
        again = nqp.apply_qml_patch(self.exe, self.backup,
                                    loose_dir=self.loose_dir, zstd=provider)
        self.assertEqual(again["status"], "already")
        restored = nqp.restore_qml_patch(self.exe, self.backup)
        self.assertEqual(restored["status"], "restored")
        self.assertEqual(self.exe.read_bytes(), original)

    def test_zstd_too_large_is_skipped(self):
        provider = _kdenlive_zstd()
        if provider is None:
            self.skipTest("no libzstd provider available")
        frame = provider.compress(FAKE_CONTENT, level=19)
        original = b"PKHDR" + frame + b"SUFFIX"
        self.exe.write_bytes(original)

        class Oversized:
            available = True

            def compress(self_inner, data, level=19, params=None):
                return bytes(len(frame) + 16)

            def decompress_frame(self_inner, buf, offset, cap):
                return provider.decompress_frame(buf, offset, cap)

        result = nqp.apply_qml_patch(self.exe, self.backup,
                                     loose_dir=self.loose_dir,
                                     zstd=Oversized())
        self.assertEqual(self._entry(result)["status"], "skipped-too-large")
        self.assertEqual(self.exe.read_bytes(), original)


    def test_fcs_grown_variants_keep_content_size(self):
        provider = _kdenlive_zstd()
        if provider is None:
            self.skipTest("no libzstd provider available")
        frame = provider.compress(FAKE_CONTENT, level=19)
        self.assertTrue(nqp._frame_has_content_size(frame))
        variants = nqp._fcs_grown_variants(frame, len(FAKE_CONTENT))
        self.assertEqual(variants[0][0], 0)
        self.assertGreater(len(variants), 1)
        for growth, grown in variants:
            self.assertEqual(len(grown), len(frame) + growth)
            self.assertTrue(nqp._frame_has_content_size(grown))
            got = provider.decompress_frame(grown + bytes(16), 0,
                                            len(FAKE_CONTENT))
            self.assertIsNotNone(got)
            self.assertEqual(got[0], FAKE_CONTENT)
        fcsless = provider.compress(FAKE_CONTENT, level=19,
                                     params={200: 0})
        if not nqp._frame_has_content_size(fcsless):
            self.assertIsNone(nqp._fit_frame(provider, FAKE_PATCHED,
                                             len(fcsless), 19, {200: 0}))

    def test_real_spec_matches_installed_loose_files(self):
        loose = pathlib.Path("C:/Program Files/Kdenlive/bin/org/kde/kdenlive")
        if not loose.is_dir():
            self.skipTest("no installed Kdenlive loose QML to check against")
        nqp.QML_PATCHES[FAKE_NAME] = self._saved
        for name, spec in nqp.QML_PATCHES.items():
            content = (loose / name).read_bytes()
            self.assertEqual(hashlib.sha256(content).hexdigest(),
                             spec["sha256"], name)
            self.assertIsNotNone(nqp.patch_content(name, content), name)

if __name__ == "__main__":
    unittest.main()
