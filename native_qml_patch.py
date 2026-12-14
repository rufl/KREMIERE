"""In-place patch of Kdenlive's embedded QML resources.

Kdenlive loads timeline/monitor QML from Qt resources compiled into
kdenlive.exe (``qrc:/qt/qml/org/kde/kdenlive/...``); loose copies under
``bin/org/kde/kdenlive/`` are never read for those URLs, and QML import-path
shadowing does not apply (no addImportPath call, direct qrc: loads). The
only route to the hardcoded accent colors below is patching the resource
segments inside the executable itself.

Safety properties:
- Same-length byte swaps only, so plain (uncompressed) entries keep their
  length and zstd entries keep their decompressed length.
- zstd entries are recompressed to fit the exact slot byte length:
  exact frame, in-frame empty-block flush padding (3 bytes each), or a
  trailing zstd skippable frame. Zero padding crashes Qt's resource
  reader (verified live: access violation on project load); never
  reintroduce it. Entries with no fit are skipped, never truncated.
- Fail-closed gates: the loose QML file next to the exe must hash to the
  recorded original for a known Kdenlive build, every swapped literal
  must occur the recorded number of times, and a zstd frame must
  decompress byte-identically to the loose file before it is patched.
- Original segments are backed up before the first write; restore
  verifies the patched segment hash before writing anything back.
- Never raises for expected conditions (not writable, missing zstd,
  version mismatch): returns a JSON-safe status dict for the launcher
  record, mirroring native_appearance.install_style_plugin.
"""
import ctypes
import ctypes.util
import hashlib
import json
import os
import pathlib

# filename -> {sha256 of loose original, swaps: [(old, new, count)]}
# Premiere Pro 26 Darkest tokens: accent #2f6bdf (selected clip label),
# darker accent shade #2456b8 (secondary selection), white #ffffff
# (on-monitor handles, fade handles, audio-zoom playhead).
# Deliberately NOT swapped: Clip.qml "#ff0000" placeholder border
# (missing/waiting/deleting media -- a status indicator, red in Premiere
# too).
QML_PATCHES = {
    "Clip.qml": {
        "sha256": "554bcd6e8e6b3a0bcf5b56a994f9e5c67d5447ed89a035aea07f84e127795ba0",
        "swaps": [(b"#FFCC0000", b"#FF2F6BDF", 1),
                  (b"#FF800000", b"#FF2456B8", 1),
                  (b"#FF66FFFF", b"#FFFFFFFF", 2),
                  (b"#fdbc4b", b"#2f6bdf", 2),
                  (b"#cc0033", b"#2f6bdf", 1),
                  (b"#555555", b"#1d1d1d", 1),
                  (b"'mediumpurple'", b"'#2f6bdf'" + b" " * 5, 4),
                  (b"'green'", b"'#fff'" + b" " * 1, 2),
                  (b"'darkred'", b"'#ffffff'", 1),
                  (b"border.color: 'red'", b"border.color:'#fff'", 1)],
    },
    "MonitorGeometryScene.qml": {
        "sha256": "720cbe35bc663a20c41b618924bd65b1f01fc5180a6e6ac326de90646d081900",
        "swaps": [(b"#ff0000", b"#ffffff", 2),
                  (b"Qt.rgba(1, 0, 0, 0.5)", b'"#ffffff80"' + b" " * 10, 1),
                  (b"Qt.rgba(1, 0, 0, 1)", b'"#ffffff"' + b" " * 10, 1),
                  (b"strokeColor: 'red'", b"strokeColor:'#fff'", 1),
                  (b'strokeColor: "red"', b'strokeColor:"#fff"', 1)],
    },
    "MonitorCornerScene.qml": {
        "sha256": "3f09de1e5315bdb3ec453092a07f4d02ff7962c5541c0f63db5b4f9616596282",
        "swaps": [(b"#ff0000", b"#ffffff", 1),
                  (b"Qt.rgba(1, 0, 0, 0.5)", b"Qt.rgba(1, 1, 1, 0.5)", 1)],
    },
    "MonitorAutomask.qml": {
        "sha256": "bb12bcb6acd841cf17bb728021232d1485e2686ef3e203388bb48a40ef247572",
        "swaps": [(b"#ff0000", b"#ffffff", 1),
                  (b"#FF990000", b"#FF2456B8", 1),
                  (b"#FF006600", b"#FF5794EC", 1),
                  (b'"darkred"', b'"#2456b8"', 1),
                  (b"'darkred'", b"'#2456b8'", 3)],
    },
    "ResizeHandle.qml": {
        "sha256": "f21f70e8f85a43438e307f72ab0c84119241d33dec8b9648717c20b1b5f29eb8",
        "swaps": [(b"#ff0000", b"#ffffff", 1)],
    },
    "RotationHandle.qml": {
        "sha256": "3e8e646c0a62a278fb85e7810b93e9fd7bf83a2290629d2f090810d0c46380f5",
        "swaps": [(b"#ff0000", b"#ffffff", 1)],
    },
    "MonitorSplitTracks.qml": {
        "sha256": "b6eae8260f8cde98cf6e846aefb7f03df2293f156b34a92ef0ffc391be06a245",
        "swaps": [(b"#ff0000", b"#ffffff", 1),
                  (b"#990000", b"#2f6bdf", 1)],
    },
    "AudioZoomBar.qml": {
        "sha256": "028cec0a0e3f169b79794ac875c2b55504427ded7113dfa9794db096fa3ac66c",
        "swaps": [(b"#99FF0000", b"#99FFFFFF", 1),
                  (b"// Normal color for the audio wave",
                   b"// xormal color for the audio wave", 1)],
    },

    # v1.30.0 additions: monitor overlay chrome (timecode/fps/in-out
    # labels, trim labels), subtitle edit field, auto-keyframe dot,
    # clip active-feature badges (#fdbc4b/#cc0033 in Clip.qml above),
    # splash border, audio-view stream label, ruler effect zones.
    "MonitorTrimming.qml": {
        "sha256": "0185a53c3132204825cfdc55e7285ee306b7b6904db563fac9fc300ef3c93357",
        "swaps": [(b"#990000", b"#2f6bdf", 2)],
    },
    "EffectToolBar.qml": {
        "sha256": "fd0d0db3cc6220988dfc05ec20d754aede5cda93669a3f2fa61ad4ede7649cf2",
        "swaps": [(b"#ff3b30", b"#2456b8", 1)],
    },
    "SubTitle.qml": {
        "sha256": "221d9139fd365acd93d02d56ad7c58d6497acf9a07f81c58757a2cfb4833f0b2",
        "swaps": [(b'"#ff6666"', b'"#2456b8"', 1),
                  (b"'#ccccff'", b"'#202020'", 1),
                  (b'"#fff"', b'"#222"', 1),
                  (b"'black'", b"'white'", 1),
                  # v1.34.0 inert comment flips: tuned so the
                  # patched frame fits the 3907-byte slot with a
                  # content-size header (Qt rejects FCS-less
                  # frames; see _frame_has_content_size).
                  (b"2020-2021 Jean-Baptiste Mardelle",
                   b"2020 2021 Jean-Baptiste Mardelle", 1),
                  (b"Jean-Baptiste Mardelle",
                   b"xean-Baptiste Mardelle", 1),
                  (b"2020 Sashmita Raghav",
                   b"2020  ashmita Raghav", 1),
                  (b"// Used for continuous scrolling",
                   b"//  sed for continuous scrolling", 1)],
    },
    "ClipMonitor.qml": {
        "sha256": "72074573adbe2bce79a13cc17b6976a9e0368febc4b38da5de31de8a603fea00",
        "swaps": [(b"#CC222277", b"#CC1d1d1d", 1),
                  (b"#88222277", b"#881d1d1d", 1),
                  (b"#DD006600", b"#DD2f6bdf", 1),
                  (b"#66004400", b"#661d1d1d", 1),
                  (b"#99ff0000", b"#992f6bdf", 1),
                  (b"#228b22", b"#2f6bdf", 1),
                  (b"#770000", b"#5794ec", 1),
                  (b'"darkgreen"', b'"steelblue"', 1),
                  (b"'goldenrod'", b"'#2f6bdf'" + b" " * 2, 1),
                  (b"#80333333", b"#801d1d1d", 1)],
    },
    "ProjectMonitor.qml": {
        "sha256": "2a2235ff5bb92ed8252fe16c268e267fa09d474aaa782fc7a9bf9eeffae9329c",
        "swaps": [(b"#DD006600", b"#DD2f6bdf", 1),
                  (b"#66004400", b"#661d1d1d", 1),
                  (b"#99ff0000", b"#992f6bdf", 1),
                  (b"#228b22", b"#2f6bdf", 1),
                  (b"#770000", b"#5794ec", 1),
                  (b'"darkgreen"', b'"steelblue"', 1)],
    },
    "Splash.qml": {
        "sha256": "a4f24904e3f414b1ef0b5b14c269271d6b61f48d439bcc3e9f6a444075bd63a9",
        "swaps": [(b"#d7566e", b"#2f6bdf", 1),
                  (b"#22FF0000", b"#222456B8", 2),
                  (b"#2200FF00", b"#22202020", 1),
                  # v1.34.0: display branding (window title, logo line,
                  # crash/upgrade sentences). Same length; i18n lookup
                  # falls back to the patched source string.
                  (b"Kdenlive", b"Kremiere", 7)],
    },
    "Simplesplash.qml": {
        "sha256": "5f4ce5362fd7c6ccdad008f2bcd9d5460cfd457e1a14eb01e62f08337b0fc771",
        "swaps": [(b"#d7566e", b"#2f6bdf", 1),
                  (b"#11FF0000", b"#112F6BDF", 1),
                  (b"#2200FF00", b"#22FFFFFF", 1),
                  (b"Kdenlive", b"Kremiere", 3)],
    },
    "AudioView.qml": {
        "sha256": "2191b5c6696292841de960407051a79de138d6e4936ece056e81c7d61b638c09",
        "swaps": [(b"#222277", b"#202020", 1),
                  (b'color: "red"', b'color:"#fff"', 1)],
    },
    "Ruler.qml": {
        "sha256": "4cb1e94b3dca38d437c359f6ec6296595c68cf40e110e032da4432d3ce832faf",
        "swaps": [(b'"blueviolet"', b'"mediumblue"', 1),
                  (b"'darkred'", b"'#666666'", 1),
                  (b"'darkgreen'", b"'#2f6bdf'" + b" " * 2, 1),
                  (b"color: 'orange'", b"color:'#2f6bdf'", 1),
                  (b'color: "orchid"', b'color:"#2f6bdf"', 1)],
    },
    # v1.31.0 additions: canvas-drawn monitor outlines (Qt.rgba red
    # strokes), record-arm track tint, keyframe graph wash/curve,
    # split-preview line, timeline playhead. Where the accent has no
    # same-length Qt.rgba spelling, the replacement is a hex literal
    # padded with trailing spaces to the exact original byte length
    # (valid QML/JS: whitespace after the expression).
    "MonitorRotoScene.qml": {
        "sha256": "14bcd286cefd23598ceb69265ffaf356cf3fb45c7a29a3665025baf1edbfba2a",
        "swaps": [(b"Qt.rgba(1, 0, 0, 0.5)", b"Qt.rgba(1, 1, 1, 0.5)", 1),
                  (b'"yellow"', b'"#fff"  ', 1)],
    },
    "TrackHead.qml": {
        "sha256": "ed42e923a968ce2127b94bee9071b1b0ba997e253b0875faac81cc4b42decce6",
        "swaps": [(b"Qt.rgba(1, 0, 0, 0.16)", b'"#2f6bdf29"' + b" " * 11, 2),
                  # v1.45.0: Premiere track patch/target badges are
                  # blue with white text; Kdenlive derives them from
                  # KDE PositiveText (mint green).
                  (b"trackTarget.bgColor: timeline.targetColor",
                   b'trackTarget.bgColor: "#5794ec"' + b" " * 11, 1),
                  (b"trackLed.bgColor: timeline.targetColor",
                   b'trackLed.bgColor: "#2f6fbd"' + b" " * 11, 1),
                  (b"trackLed.color: timeline.targetTextColor",
                   b'trackLed.color: "#ffffff"' + b" " * 15, 1),
                  (b"color: trackHeadRoot.timeline.targetTextColor",
                   b'color: "#ffffff"' + b" " * 29, 1),
                  # v1.46.0: show the video target tag in the target
                  # column when it is active, matching Premiere/FilmCraft's
                  # patch + target column treatment. Audio target names
                  # retain their native lookup; only video targets use the
                  # existing track tag. The shortened property spelling
                  # plus trailing QML whitespace keeps this byte-neutral.
                  (b"trackTarget.text: trackHeadRoot.isAudio ? timeline.audioTargetName(trackHeadRoot.trackId) : ''",
                   b"trackTarget.text: trackHeadRoot.isAudio ? timeline.audioTargetName(trackId) : trackTag" + b" " * 8, 2),
                  # v1.47.0: keep the target column legible even when a
                  # track is not the active target. The patch column remains
                  # the active-track badge; this makes the target column a
                  # real second badge with the same native click target.
                  (b"                trackTarget.bgColor: activePalette.base\r\n"
                   b"                trackTarget.text: ''",
                   b"                trackTarget.bgColor:activePalette.base\r\n"
                   b"            trackTarget.text:trackTag", 1),
                  # Keep the second column present for normal tracks even
                  # before a target is selected. Locked/disabled rows retain
                  # the native capability gate; the target MouseArea and its
                  # click semantics are otherwise unchanged.
                  (b"        visible: trackHeadRoot.isAudio ? trackHeadRoot.timeline.hasAudioTarget > 0 : trackHeadRoot.timeline.hasVideoTarget",
                   b"        visible:!trackHeadRoot.isLocked&&!trackHeadRoot.isDisabled||timeline.hasVideoTarget||timeline.hasAudioTarget" + b" " * 6, 1),
                  # v1.50.0: Premiere/FilmCraft header order is patch,
                  # target, then name/controls. Kdenlive puts the target
                  # cell first and the active-track (patch) badge after
                  # the expand chevron. Same-length x/anchor rewrites move
                  # the badges without touching any click handler or state:
                  # column margin 0, patch badge at column left, target via
                  # x AFTER the patch, expand chevron via x after both --
                  # cross-node anchors hid the cell in an earlier attempt,
                  # plain x bindings cannot loop. The mini (collapsed)
                  # name and the expanded name field are shifted past all
                  # three badges to match.
                  (b"        anchors.leftMargin: trackTarget.width\r\n",
                   b"        anchors.leftMargin: 0" + b" " * 16 + b"\r\n", 1),
                  (b"            anchors.left: parent.left\r\n"
                   b"            width: trackHeadRoot.collapsedHeight\r\n"
                   b"            height: trackHeadRoot.collapsedHeight\r\n",
                   b"x:trackLed.width+trackTarget.width" + b" " * 3 + b"\r\n"
                   b"            width: trackHeadRoot.collapsedHeight\r\n"
                   b"            height: trackHeadRoot.collapsedHeight\r\n", 1),
                  (b"            anchors.left: expandButton.right\r\n",
                   b"            anchors.left:parent.left" + b" " * 8 + b"\r\n", 1),
                  (b"        anchors.bottom: parent.bottom\r\n"
                   b"        anchors.margins: 1\r\n",
                   b"        anchors.bottom: parent.bottom\r\n"
                   b"x:trackLed.width" + b" " * 10 + b"\r\n", 1),
                  (b"            anchors.left: trackLed.right\r\n"
                   b"            anchors.top: parent.top\r\n"
                   b"            anchors.leftMargin: 2\r\n",
                   b"x:expandButton.x+expandButton.width+2" + b" " * 38 + b"\r\n"
                   b"            anchors.top: parent.top\r\n", 1),
                  (b"            anchors.left: trackHeadColumn.left\r\n"
                   b"            anchors.right: trackHeadColumn.right\r\n"
                   b"            anchors.margins: 2\r\n"
                   b"            anchors.rightMargin: 2\r\n",
                   b"anchors.left:trackHeadColumn.left\r\n"
                   b"anchors.right:trackHeadColumn.right\r\n"
                   b"anchors.leftMargin:trackLed.width+trackTarget.width\r\n"
                   b"            anchors.rightMargin: 2" + b" " * 5 + b"\r\n", 1),
                  # v1.50.0 inert tuning: the geometry rewrites above
                  # recompress ~45 bytes over the 4506-byte slot. The
                  # commented-out TextFieldStyle block and one dead
                  # border comment are x-filled (QML comments, zero
                  # runtime effect) to buy the frame back under slot.
                  (b"/*style: TextFieldStyle {\r\n                        padding.top:0\r\n                        padding.bottom: 0\r\n                        background: Rectangle {\r\n                            radius: 2\r\n                            color: activePalette.window\r\n                            anchors.fill: parent\r\n                        }\r\n                    }*/",
                   b"/*xxxxxx xxxxxxxxxxxxxx x\r\n                        xxxxxxxxxxxxx\r\n                        xxxxxxxxxxxxxxx x\r\n                        xxxxxxxxxxx xxxxxxxxx x\r\n                            xxxxxxx x\r\n                            xxxxxx xxxxxxxxxxxxxxxxxxxx\r\n                            xxxxxxxxxxxxx xxxxxx\r\n                        x\r\n                    x*/", 1),
                  (b"//border.color: selected? 'red' : 'transparent'",
                   b"//" + b"x" * 45, 1),
                  (b"2013-2016 Meltytech LLC", b"x" * 23, 1),
                  (b"2013-2016 Dan Dennedy \x3cdan@dennedy.org\x3e", b"x" * 39, 1),
                  (b"//border.width: selected? 1 : 0", b"//" + b"x" * 29, 1),
                  (b"// Collapse / expand all tracks", b"//" + b"x" * 29, 1),
                  # The original visibility binding made this guard
                  # redundant. With the normal-track target column kept
                  # visible, direct assignment is needed for the first click
                  # to select a video target; the second click still clears
                  # the active target through the preceding branch.
                  (b"                        } else if (trackHeadRoot.timeline.hasVideoTarget) {",
                   b"                        } else {" + b" " * 43, 1),
                  # Inert comment compression tuning: the changed target
                  # expression is byte-neutral but zstd's fixed resource slot
                  # is five bytes tighter than the new frame. Repeating an
                  # existing comment keeps the QML length and runtime logic
                  # unchanged while producing an exact slot fit.
                  (b"// Used to pass modifier state to expand button",
                   b"//" + b"x" * 45, 2),
                  (b"            // Ensure trackheight is large enough to have the vu-meter visible",
                   b"            //" + b"x" * 64, 1)],
    },
    "KeyframeView.qml": {
        "sha256": "3126fb9229b3a28bf09008e4c50e6f993ca4ad58c3b1a15a47f4a5e5c8b9d830",
        "swaps": [(b"Qt.rgba(1,1,0.8, 0.3)", b"Qt.rgba(0,0,0, 0.3)" + b" " * 2, 1),
                  (b"Qt.rgba(0,0,0.8, 0.5)", b"Qt.rgba(0,.4,.9, 0.5)", 1)],
    },
    "MonitorSplit.qml": {
        "sha256": "48a8553e16ad28977f8871fd94fd6e71cb9fb95aa0464ec6e0412d364336ab69",
        "swaps": [(b'color: "red"', b'color:"#fff"', 2)],
    },
    "Timeline.qml": {
        "sha256": "4e7ca3d8b22be42cc397cdae17c44cb7c8b29ad76e1ae7681397f74e6c55032a",
        "swaps": [(b"playhead.color = activePalette.windowText",
                   b'playhead.color = "#5794ec"               ', 1),
                  # v1.42.0: no active-track row tint (Premiere
                  # targeted track shows only in its header badge).
                  (b"highlight.b, 0.2)", b"highlight.b, 0.0)", 1),
                  # v1.48.0: reserve enough header width for the
                  # target, patch, name, and control columns together.
                  (b"readonly property int minHeaderWidth: 6 * collapsedHeight",
                   b"readonly property int minHeaderWidth: 8 * collapsedHeight", 1)],
    },
    # v1.32.0 additions: straggler literal audit -- automask point
    # colors, geometry-scene stroke-only frames, clip fade/composition
    # handles, ruler preview-chunk blocks + effect-zone handle, clip
    # monitor usage bar + job popup, splash alert tints, track
    # effect-zone line.
    "Track.qml": {
        "sha256": "2c2a5e200b1c61a68478ce3df083699121f6d9b732bb075955fb8efebce54799",
        "swaps": [(b"'blueviolet'", b"'#ffffff'" + b" " * 3, 1)],
    },
    # v1.33.0 additions: size-tuned entries. The accent swap alone
    # recompresses a few bytes over the exact slot; a same-length
    # inert comment edit (zero runtime effect -- QML comments) tunes
    # the frame back under the slot (skippable/flush fit). AudioZoomBar
    # above uses the same trick (one flipped comment char).
    "MonitorRuler.qml": {
        "sha256": "89277ba17f19818f9c6abf0d130234c21d156543e912f88151afed508b591d35",
        "swaps": [(b"playhead.color = activePalette.windowText",
                   b'playhead.color = "#5794ec"' + b" " * 15, 1),
                  (b"//onDoubleClicked: timeline.editMarker(clipRoot.binId, model.frame)",
                   b"//" + b"x" * 65, 1)],
    },
    "Composition.qml": {
        "sha256": "c130cc43afdf9bc305a15e1d2c06d9fb81a02138ee66d15300abd12dbf8db448",
        "swaps": [(b"'mediumpurple'", b"'#2456b8'" + b" " * 5, 2),
                  (b"// We set coordinates to ensure the item can be found using childAt in timeline.qml getItemAtPosq",
                   b"//" + b"x" * 95, 1)],
    },
}
ZSTD_MAGIC = bytes.fromhex("28b52ffd")
MANIFEST_NAME = "manifest.json"


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def patch_content(name, content):
    """Return patched bytes, or None when counts/gate do not match."""
    spec = QML_PATCHES[name]
    for old, new, _count in spec["swaps"]:
        assert len(old) == len(new), (name, old, new)
    out = content
    for old, new, count in spec["swaps"]:
        if content.count(old) != count:
            return None
        out = out.replace(old, new)
    return out


class _Zstd:
    """zstd provider: ctypes libzstd (bundled with Kdenlive) or stdlib."""

    def __init__(self, exe_dir=None):
        self.lib = None
        candidates = []
        if exe_dir is not None:
            candidates += [pathlib.Path(exe_dir) / "libzstd.dll",
                           pathlib.Path(exe_dir) / "libzstd.so",
                           pathlib.Path(exe_dir) / "libzstd.dylib"]
        found = ctypes.util.find_library("zstd")
        if found:
            candidates.append(found)
        candidates += ["libzstd.so.1", "libzstd.dylib"]
        for cand in candidates:
            try:
                self.lib = ctypes.CDLL(str(cand))
                break
            except OSError:
                continue
        if self.lib is not None:
            lib = self.lib
            lib.ZSTD_createCCtx.restype = ctypes.c_void_p
            lib.ZSTD_freeCCtx.restype = ctypes.c_size_t
            lib.ZSTD_CCtx_setParameter.restype = ctypes.c_size_t
            lib.ZSTD_compressBound.restype = ctypes.c_size_t
            lib.ZSTD_compress2.restype = ctypes.c_size_t
            lib.ZSTD_createDStream.restype = ctypes.c_void_p
            lib.ZSTD_freeDStream.restype = ctypes.c_size_t
            lib.ZSTD_initDStream.restype = ctypes.c_size_t
            lib.ZSTD_decompressStream.restype = ctypes.c_size_t
            lib.ZSTD_isError.restype = ctypes.c_uint
            lib.ZSTD_compressStream2.restype = ctypes.c_size_t
            lib.ZSTD_CCtx_setPledgedSrcSize.restype = ctypes.c_size_t
        else:
            try:
                from compression import zstd as _stdlib_zstd  # Python 3.14+
                self.stdlib = _stdlib_zstd
            except ImportError:
                self.stdlib = None

    @property
    def available(self):
        return self.lib is not None or getattr(self, "stdlib", None) is not None

    def _apply_params(self, ctx, level, params):
        lib = self.lib
        lib.ZSTD_CCtx_setParameter(ctypes.c_void_p(ctx), 100, level)
        for param_id, value in (params or {}).items():
            lib.ZSTD_CCtx_setParameter(ctypes.c_void_p(ctx), param_id, value)

    def compress(self, data, level=19, params=None):
        if self.lib is not None:
            lib = self.lib
            bound = lib.ZSTD_compressBound(len(data))
            out = (ctypes.c_char * bound)()
            ctx = lib.ZSTD_createCCtx()
            try:
                self._apply_params(ctx, level, params)
                n = lib.ZSTD_compress2(ctypes.c_void_p(ctx), out, bound,
                                       data, len(data))
            finally:
                lib.ZSTD_freeCCtx(ctypes.c_void_p(ctx))
            if lib.ZSTD_isError(ctypes.c_size_t(n)):
                raise OSError("zstd compress failed")
            return out.raw[:n]
        return self.stdlib.ZstdCompressor(level=level).compress(data)

    def compress_flush(self, data, level, params, flushes):
        """Compress with ``flushes`` empty blocks before the final block.

        Each empty block adds exactly 3 bytes, letting the frame be
        padded in-frame to an exact slot length. Returns None on the
        stdlib provider (no empty-flush API we rely on).
        """
        if self.lib is None:
            return self.compress(data, level=level) if flushes == 0 else None
        lib = self.lib

        class InBuf(ctypes.Structure):
            _fields_ = [("src", ctypes.c_void_p), ("size", ctypes.c_size_t),
                        ("pos", ctypes.c_size_t)]

        class OutBuf(ctypes.Structure):
            _fields_ = [("dst", ctypes.c_void_p), ("size", ctypes.c_size_t),
                        ("pos", ctypes.c_size_t)]

        bound = lib.ZSTD_compressBound(len(data)) + 3 * flushes + 64
        out = (ctypes.c_char * bound)()
        chunk = (ctypes.c_char * 131072)()
        ctx = lib.ZSTD_createCCtx()
        result = bytearray()
        try:
            self._apply_params(ctx, level, params)
            lib.ZSTD_CCtx_setPledgedSrcSize(ctypes.c_void_p(ctx), len(data))
            src = (ctypes.c_char * max(len(data), 1)).from_buffer_copy(data)
            steps = [(data, 1)] + [(b"", 1)] * flushes + [(b"", 2)]
            for payload, mode in steps:
                if payload:
                    ib = InBuf(ctypes.cast(src, ctypes.c_void_p), len(payload), 0)
                else:
                    ib = InBuf(None, 0, 0)
                while True:
                    ob = OutBuf(ctypes.cast(chunk, ctypes.c_void_p), 131072, 0)
                    ret = lib.ZSTD_compressStream2(ctypes.c_void_p(ctx),
                                                   ctypes.byref(ob),
                                                   ctypes.byref(ib), mode)
                    if lib.ZSTD_isError(ctypes.c_size_t(ret)):
                        raise OSError("zstd compress failed")
                    result += chunk.raw[:ob.pos]
                    if mode == 2:
                        if ret == 0:
                            break
                    elif ib.pos >= ib.size:
                        break
            return bytes(result)
        finally:
            lib.ZSTD_freeCCtx(ctypes.c_void_p(ctx))

    def decompress_frame(self, buf, offset, cap):
        """Decompress one frame at ``offset``; (bytes, consumed) or None.

        Returns None when output would exceed ``cap`` or the frame is
        invalid. ``consumed`` is the exact compressed frame length.
        """
        if self.lib is not None:
            return self._decompress_ctypes(buf, offset, cap)
        return self._decompress_stdlib(buf, offset, cap)

    def _decompress_ctypes(self, buf, offset, cap):
        lib = self.lib

        class InBuf(ctypes.Structure):
            _fields_ = [("src", ctypes.c_void_p), ("size", ctypes.c_size_t),
                        ("pos", ctypes.c_size_t)]

        class OutBuf(ctypes.Structure):
            _fields_ = [("dst", ctypes.c_void_p), ("size", ctypes.c_size_t),
                        ("pos", ctypes.c_size_t)]

        window = min(len(buf) - offset, max(cap * 2 + 65536, 1))
        src = (ctypes.c_char * window).from_buffer_copy(buf[offset:offset + window])
        stream = lib.ZSTD_createDStream()
        try:
            lib.ZSTD_initDStream(ctypes.c_void_p(stream))
            ib = InBuf(ctypes.cast(src, ctypes.c_void_p), window, 0)
            chunk = (ctypes.c_char * 65536)()
            out = bytearray()
            ret = 1
            while ret != 0:
                ob = OutBuf(ctypes.cast(chunk, ctypes.c_void_p), 65536, 0)
                ret = lib.ZSTD_decompressStream(ctypes.c_void_p(stream),
                                                ctypes.byref(ob), ctypes.byref(ib))
                if lib.ZSTD_isError(ctypes.c_size_t(ret)) or (ret and ib.pos == ib.size and not ob.pos):
                    return None
                out += chunk.raw[:ob.pos]
                if len(out) > cap:
                    return None
            return bytes(out), ib.pos
        finally:
            lib.ZSTD_freeDStream(ctypes.c_void_p(stream))

    def _decompress_stdlib(self, buf, offset, cap):
        window = min(len(buf) - offset, max(cap * 2 + 65536, 1))
        decomp = self.stdlib.ZstdDecompressor()
        try:
            out = decomp.decompress(memoryview(buf[offset:offset + window]),
                                    max_output_size=cap + 1)
        except Exception:
            return None
        if len(out) > cap or not decomp.eof:
            return None
        return out, window - len(decomp.unused_data)


def _locate(exe, content, zstd):
    """Find ``content`` in ``exe`` plain or as one zstd frame.

    Returns (offset, slot_len, kind) or None.
    """
    at = exe.find(content)
    if at >= 0:
        return at, len(content), "plain"
    if zstd is None or not zstd.available:
        return None
    i = exe.find(ZSTD_MAGIC)
    while i >= 0:
        got = zstd.decompress_frame(exe, i, len(content))
        if got is not None and got[0] == content:
            return i, got[1], "zstd"
        i = exe.find(ZSTD_MAGIC, i + 1)
    return None


def _frame_has_content_size(frame):
    # Zstd frame header descriptor (byte 4): FCS flag in bits 7-6,
    # single-segment flag in bit 5. Single-segment frames always carry
    # a 1-byte content size; otherwise FCS flag 0 means no content
    # size field. Qt's resource loader sizes its output buffer from
    # the frame content size and rejects FCS-less frames at runtime.
    if 5 > len(frame):
        return False
    desc = frame[4]
    return (desc >> 6) != 0 or ((desc >> 5) % 2) == 1


def _fcs_grown_variants(frame, content_size):
    # Yield (growth, frame) with the Frame_Content_Size field widened
    # to 2/4/8 bytes (growths of 0/2/6 bytes from a 2-byte field, or
    # 1/3/7 from a 1-byte single-segment field). Block data is
    # untouched; only the header descriptor + FCS field change, so
    # decompression output is identical. Lets exact slot fits land
    # on pad=1/pad=2 frame sizes that skippable/flush padding cannot.
    if 5 > len(frame):
        return []
    desc = frame[4]
    fcs_flag = desc >> 6
    single = (desc >> 5) % 2
    dict_size = (0, 1, 2, 4)[desc % 4]
    if fcs_flag == 0:
        cur_size = 1 if single else 0
    else:
        cur_size = (2, 4, 8)[fcs_flag - 1]
    fcs_off = 5 + (0 if single else 1) + dict_size
    if fcs_off + cur_size > len(frame):
        return []
    out = []
    for target_size, target_flag in ((2, 1), (4, 2), (8, 3)):
        if target_size > cur_size:
            # 2-byte FCS stores size-256; skip when unrepresentable.
            if target_size == 2 and 256 > content_size:
                continue
            stored = content_size - 256 if target_size == 2 else content_size
            new_desc = (target_flag * 64) + (32 if single else 0) + (desc % 32)
            grown = (frame[:4] + bytes((new_desc,)) + frame[5:fcs_off]
                     + stored.to_bytes(target_size, "little")
                     + frame[fcs_off + cur_size:])
            out.append((target_size - cur_size, grown))
    return [(0, frame)] + out


def _fit_frame(zstd, patched, slot_len, level, params):
    frame = zstd.compress(patched, level=level, params=params)
    if not _frame_has_content_size(frame):
        return None
    for growth, near in _fcs_grown_variants(frame, len(patched)):
        pad = slot_len - len(near)
        if pad == 0:
            return near
        if pad >= 8:
            header = (0x184D2A5E).to_bytes(4, "little")
            header += (pad - 8).to_bytes(4, "little")
            return near + header + bytes(pad - 8)
        if pad > 0 and pad % 3 == 0 and hasattr(zstd, "compress_flush"):
            flushed = zstd.compress_flush(patched, level, params, pad // 3)
            if flushed is not None and _frame_has_content_size(flushed):
                for _g, full in _fcs_grown_variants(flushed, len(patched)):
                    if len(full) == slot_len:
                        return full
    return None

def _segment_for(kind, patched, slot_len, zstd):
    if kind == "plain":
        return patched
    candidates = [(level, None) for level in (19, 22, 20, 21)]
    # ZSTD_c_windowLog=101, ZSTD_c_minMatch=105, ZSTD_c_strategy=107.
    # Search runs in order of preference (frames closest to
    # Kdenlive's own rcc output first) and stops at the first
    # exact/skippable/flush fit. FCS-less frames (contentSizeFlag=0)
    # are never emitted: Qt cannot size its output buffer for them
    # and rejects them at runtime (see _frame_has_content_size).
    for level in (19, 22):
        for strategy in (7, 8, 9, 6):
            for window_log in (23, 21, 19, 17, 15):
                candidates.append((level, {101: window_log, 107: strategy}))
    for level in (19, 22):
        for strategy in (8, 9):
            for min_match in (3, 4):
                candidates.append((level, {105: min_match, 107: strategy}))
    # Deep sweep: ZSTD_c_hashLog=102, ZSTD_c_chainLog=103,
    # ZSTD_c_targetLength=106. Needed when patched content
    # compresses a few bytes over the slot under default tables
    # (e.g. EffectToolBar.qml fits exactly only here).
    for level in (19, 22):
        for strategy in (9, 8):
            for chain_log in (22, 24):
                for hash_log in (19, 21):
                    for target_length in (64, 1024):
                        for window_log in (23, 15):
                            candidates.append((level, {
                                101: window_log, 102: hash_log,
                                103: chain_log, 106: target_length,
                                107: strategy}))
    for level, params in candidates:
        fitted = _fit_frame(zstd, patched, slot_len, level, params)
        if fitted is not None:
            return fitted
    return None


def _write_exe(exe_path, data):
    tmp = exe_path.with_suffix(".tmp-kremiere-binpatch")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, exe_path)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def _is_patched_variant(segment, kind, loose, spec, zstd):
    """True when ``segment`` decompresses to ``loose`` with any
    subset of the spec swaps applied (inverse-swap equals loose)."""
    if kind == "plain":
        content = segment
    else:
        got = zstd.decompress_frame(segment + bytes(64), 0, len(loose))
        if not got:
            return False
        content = got[0]
    if len(content) != len(loose):
        return False
    restored = content
    for old, new, _count in spec["swaps"]:
        restored = restored.replace(new, old)
    return restored == loose


def apply_qml_patch(exe, backup_dir, loose_dir=None, enabled=True, zstd=None):
    """Patch embedded QML accent colors in ``exe`` (see module docstring).

    ``loose_dir`` defaults to ``
    ``exe``/org/kde/kdenlive (the Windows install layout). With
    ``enabled=False`` an existing manifest is restored instead.
    """
    exe_path = pathlib.Path(exe).resolve()
    backup_dir = pathlib.Path(backup_dir)
    result = {"status": "noop", "backup_dir": str(backup_dir), "entries": []}
    if not enabled:
        if (backup_dir / MANIFEST_NAME).is_file():
            return restore_qml_patch(exe_path, backup_dir)
        return result
    if not exe_path.is_file():
        result["status"] = "skipped-exe-missing"
        return result
    loose_dir = (pathlib.Path(loose_dir) if loose_dir is not None
                 else exe_path.parent / "org" / "kde" / "kdenlive")
    if zstd is None:
        zstd = _Zstd(exe_path.parent)
    try:
        exe_bytes = bytearray(exe_path.read_bytes())
    except OSError:
        result["status"] = "skipped-exe-unreadable"
        return result
    planned = []
    existing = {}
    manifest_path = backup_dir / MANIFEST_NAME
    if manifest_path.is_file():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            existing = {e.get("file"): e for e in loaded.get("entries", [])
                        if e.get("file")}
        except (OSError, ValueError):
            existing = {}
    for name, spec in QML_PATCHES.items():
        entry = {"file": name, "status": "pending"}
        orig_segment = None
        result["entries"].append(entry)
        loose_path = loose_dir / name
        if not loose_path.is_file():
            entry["status"] = "skipped-no-loose-qml"
            continue
        try:
            loose = loose_path.read_bytes()
        except OSError:
            entry["status"] = "skipped-no-loose-qml"
            continue
        if _sha256(loose) != spec["sha256"]:
            entry["status"] = "skipped-version-mismatch"
            continue
        patched = patch_content(name, loose)
        if patched is None:
            entry["status"] = "skipped-token-count"
            continue
        located = _locate(bytes(exe_bytes), patched, zstd)
        if located is not None:
            entry["status"] = "already"
            entry["offset"], entry["slot_len"], entry["kind"] = located
            continue
        located = _locate(bytes(exe_bytes), loose, zstd)
        if located is None:
            # Incremental update: exe segment holds an older patch
            # (neither loose nor newly patched). Reuse the previous
            # manifest offset if the segment is still exactly our
            # recorded patch and the stock segment backup verifies.
            old = existing.get(name)
            orig_segment = None
            if old:
                orig_file = backup_dir / str(old.get("orig_file", ""))
                cur = bytes(exe_bytes[old["offset"]:
                                      old["offset"] + old["slot_len"]])
                if orig_file.is_file():
                    candidate = orig_file.read_bytes()
                    if _sha256(candidate) == old.get("orig_sha256"):
                        if _sha256(cur) == old.get("patched_sha256"):
                            orig_segment = candidate
                        elif _is_patched_variant(cur, old.get("kind"),
                                                 loose, spec, zstd):
                            # A prior apply recorded its new segment
                            # in the manifest but the exe write was
                            # then blocked; segment still holds some
                            # earlier patch of the same loose content.
                            orig_segment = candidate
                        if orig_segment is not None:
                            located = (old["offset"], old["slot_len"],
                                       old.get("kind", "zstd"))
            if orig_segment is None:
                entry["status"] = "skipped-not-found"
                continue
        offset, slot_len, kind = located
        new_segment = _segment_for(kind, patched, slot_len, zstd)
        if new_segment is None:
            entry["status"] = "skipped-too-large" if kind == "zstd" else "skipped-not-found"
            continue
        if orig_segment is None:
            orig_segment = bytes(exe_bytes[offset:offset + slot_len])
        entry.update(status="patched", offset=offset, slot_len=slot_len,
                     kind=kind, orig_sha256=_sha256(orig_segment),
                     patched_sha256=_sha256(new_segment))
        planned.append((entry, offset, slot_len, new_segment, orig_segment))
        orig_segment = None
    if not planned:
        result["status"] = ("already" if any(e["status"] == "already"
                                             for e in result["entries"])
                            else "noop")
        return result
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        manifest_entries = []
        for entry, offset, slot_len, new_segment, orig_segment in planned:
            seg_name = entry["file"] + ".orig.bin"
            (backup_dir / seg_name).write_bytes(orig_segment)
            manifest_entries.append({**entry, "orig_file": seg_name})
        by_file = {e["file"]: e for e in manifest_entries}
        merged = [by_file.get(fname, old_entry)
                  for fname, old_entry in existing.items()]
        merged += [e for e in manifest_entries if e["file"] not in existing]
        manifest = {"exe_path": str(exe_path),
                    "exe_sha256_before": _sha256(bytes(exe_bytes)),
                    "entries": merged}
        (backup_dir / MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    except OSError:
        result["status"] = "blocked-backup-unwritable"
        return result
    for _entry, offset, slot_len, new_segment, _orig in planned:
        exe_bytes[offset:offset + slot_len] = new_segment
    try:
        _write_exe(exe_path, bytes(exe_bytes))
    except OSError:
        result["status"] = "blocked-not-writable"
        return result
    result["status"] = "applied"
    return result


def restore_qml_patch(exe, backup_dir):
    """Write backed-up segments back into ``exe``.

    Refuses (writing nothing) when any current segment differs from the
    recorded patched hash -- e.g. Kdenlive was updated in between.
    """
    exe_path = pathlib.Path(exe).resolve()
    backup_dir = pathlib.Path(backup_dir)
    result = {"status": "noop", "backup_dir": str(backup_dir), "entries": []}
    manifest_path = backup_dir / MANIFEST_NAME
    if not manifest_path.is_file() or not exe_path.is_file():
        return result
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        exe_bytes = bytearray(exe_path.read_bytes())
    except (OSError, ValueError):
        result["status"] = "refused-manifest-unreadable"
        return result
    planned = []
    for entry in manifest.get("entries", []):
        item = {"file": entry.get("file"), "status": "pending"}
        result["entries"].append(item)
        seg_path = backup_dir / str(entry.get("orig_file", ""))
        if not seg_path.is_file():
            item["status"] = "refused-backup-missing"
            continue
        orig_segment = seg_path.read_bytes()
        if _sha256(orig_segment) != entry.get("orig_sha256"):
            item["status"] = "refused-backup-corrupt"
            continue
        offset, slot_len = entry["offset"], entry["slot_len"]
        current = bytes(exe_bytes[offset:offset + slot_len])
        if _sha256(current) != entry.get("patched_sha256"):
            item["status"] = "refused-segment-changed"
            continue
        item["status"] = "restored"
        planned.append((offset, slot_len, orig_segment))
    if any(e["status"] != "restored" for e in result["entries"]):
        result["status"] = "refused"
        return result
    for offset, slot_len, orig_segment in planned:
        exe_bytes[offset:offset + slot_len] = orig_segment
    try:
        _write_exe(exe_path, bytes(exe_bytes))
    except OSError:
        result["status"] = "blocked-not-writable"
        return result
    manifest_path.unlink(missing_ok=True)
    result["status"] = "restored"
    return result
