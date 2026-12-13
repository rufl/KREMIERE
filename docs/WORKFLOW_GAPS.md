# Bridging the remaining editing gaps

Reviewed 2026-12-13. Kremiere v1.27.0 (v1.19.0 was the first GitHub release
since v1.14.1; v1.15.0–v1.18.0 were on `main` but unreleased).
Companion applications remain optional and separately installed. This is a practical capability
map, not a claim of Premiere compatibility or a measured fidelity percentage.

## Priority: 1:1 Premiere Pro GUI, UI and UX

The requirement set on 2026-12-13 is a **1:1 interface and interaction match**.
The user confirmed **Premiere Pro 26, Darkest, Editing workspace** as the
reference. This takes priority over adding more companion/media features.
The current patcher has not met it. The
[acceptance contract](APPEARANCE.md#11-gui-ui-and-ux-requirement) defines
reference pinning, surface coverage, paired tasks and display checks.

| Gap to close | Required engineering | Acceptance evidence still needed |
|---|---|---|
| One authoritative reference | Pin exact Premiere 26 build, contrast, locale, reset Editing workspace, screen size and DPI | Same-state captures; existing mixed-version research is not a baseline |
| Chrome, typography, icons and controls | Extend configuration where supported; implement native Qt style/chrome and per-action asset integration where needed | Aligned screenshot comparisons for geometry, text, icons and control states |
| Timeline and monitor drawing | Change Kdenlive native/custom UI rendering for ruler, playhead, headers, clips, waveforms, overlays and transport controls | Populated timeline/monitor comparisons; rc clip colors do not cover these surfaces |
| Editing and panel behavior | Native action, focus, trim, selection, drag/drop, parameter and undo integration | Paired editing tasks with matching feedback and timeline results |
| Workspace and dialog coverage | Match Editing and its flows first; expand other workspaces against the same pinned version | Visual/task acceptance, resize/restart and platform/DPI checks |

Kdenlive remains the editor and render engine. Its UI source changes are now
in scope where configuration cannot deliver 1:1. This repository currently has
no native Kdenlive patch set/build pipeline; that is work to add, rather than a
shipped capability. Keep rollback/version compatibility in the native plan.
External tools can produce media, but do not close an unmatched live panel or
editing interaction.

## What the main UI can actually call

Kdenlive's native image/audio **Edit Clip** commands can open Inkscape/Audacity;
its animation editor path connects Glaxnimate. Native video **Edit Clip** can call
the packaged Kremiere launcher with a source filename and open the Workflow Hub.
Existing custom editor choices are preserved by default. These settings are
included in patch backups and restored by unpatch. See [setup](COMPANIONS.md).

The filename interface does not expose the current playhead, a selected timeline
range, unsaved edits, effect parameters, track routing or render jobs. We cannot
turn an independent application into a dock with synchronized state just by
adding a command. The source-mode Python launcher still lacks this single-binary
native bridge, and Flatpak external-app dispatch is not certified.

## Capability and interchange map

| Need | Use first | Optional focused tool / interchange | Remaining gap |
|---|---|---|---|
| Basic color, curves, selective corrections | Native Effect Stack and scopes in Color workspace | LUTCalc generates camera/gamut .cube files; native Apply LUT consumes them | No single Lumetri-style panel, automatic camera detection or validated HDR monitoring |
| Repeatable creative look | Bundled exposure/contrast/saturation/tint LUT builder | 17-point .cube output | Display-referred, clipped transform; no masks, tracking or keyframes in a LUT |
| Lower thirds and title styling | Native titles; new original SVG lower-third generator | Inkscape image Edit Clip, SVG or transparent PNG | Font rendering varies; no .mogrt parameters or responsive-design engine |
| Animated vector graphics / callouts | Native Create animation and timeline Edit Clip | Glaxnimate .rawr; native integration supplies timeline background preview | Not Dynamic Link or a full Essential Graphics replacement |
| Interview / transcript assembly | Native Speech Editor in Captions and Graphics workspace | Configured Whisper/Vosk; use native source-transcript controls | Existing assembled sequences are not automatically ripple-edited from text |
| Automatic first-pass cuts | Hub action: Auto-Editor CLI (editable project); built-in Hub FFmpeg silence trim (rendered copy, no extra install) | `--export kdenlive` to a separate project, with log and job parameters | Loudness/silence-based, not semantic editing; actual installed CLI/Kdenlive acceptance pending |
| Captions and correction | Native subtitle tracks and speech recognition; Hub transcribe panel (user whisper.cpp binary + model) for SRT files, clickable preview, range renders | Subtitle Edit, SRT/ASS/VTT | Caption text is not an edit-decision list; panel needs a user-installed whisper-cli and model |
| Audio restoration and loudness | Native audio effects and mixer; Hub FFmpeg tools measure/normalize loudness, render denoised/dehummed WAV copies and duck a separate music stem against dialogue | Audacity, a separate WAV output | No shared track automation or automatic source/timeline replacement; RNNoise needs a user-supplied model |
| Source media QC and search | Hub media review: black/frozen/silence scans, loudness, searchable ranges from a matching SRT, JSON report; Hub project media index searches a folder across sources with saved JSON/SQLite snapshots (v1.20.0) | ffplay preview of a range | Source-media times; no timeline/unsaved-state inspection; rebuild the index after media changes; no visual AI yet |
| Stabilization | Native stabilization where suitable | Gyroflow, new video render with compatible motion data/profile | Metadata dependent; inspect crop, timing and sync |
| Advanced compositing | Native effects/compositions | Natron Read nodes, .ntp projects, new render or image sequence | Heavier optional app; no shared live effect graph |
| Smooth playback / difficult media | Native proxies, preview rendering and edit-friendly transcodes | External FFmpeg only for a specific unsupported conversion | Do not add a second media pipeline merely to duplicate native functions |
| Scene/chapter markers | Hub scene detection (FFmpeg `scdet`) writes chapter SRT + cut CSV, and can write scene cuts as timeline guide markers into a copy of the project (`.kdenlive` MLT XML) | Review the chapter file against footage | Project copy only (source project never modified); marker types use Kdenlive's default categories |
| Editorial interchange | Native OpenTimelineIO import/export | .otio timeline exchange | Effect/graphics/render fidelity requires testing; no general .prproj/AAF translator |
| Source / Program operation | Native Clip / Project Monitor | No extra player needed | Focus, trim and transport behavior require native Kdenlive improvements |

Native color options are documented in the [color-effects index](https://docs.kdenlive.org/en/effects_and_filters/video_effects/color_image_correction.html).
Choose effects available in your installed build; a tutorial name is not a guarantee
that every distribution ships the same MLT/frei0r filters.
[LUTCalc](https://github.com/cameramanben/LUTCalc) provides log/gamut LUT generation
and preview tools. Its source carries GPLv2; it is linked, not bundled. Follow
upstream instructions for local/browser operation. The Hub does not upload media
or preselect a camera transform. Match input encoding, output space and range,
then check charts/scopes before production use.

The [Glaxnimate integration guide](https://docs.kdenlive.org/en/titles_and_graphics/graphics_and_animations/glaxnimate.html)
explains native background preview and animation duration handling. This is the
strongest existing live graphics round trip; preserve it rather than replacing
it with a generic process launch.

Kdenlive's [Speech Editor guide](https://docs.kdenlive.org/en/effects_and_filters/speech_to_text.html)
documents source selection, transcript-driven sequence/playlist creation and
Vosk non-speech removal. This corrects the older blanket "no text-based editing"
roadmap entry. Recognition engines/models need user setup.

Native [OTIO import/export](https://docs.kdenlive.org/en/user_interface/menu/file_menu.html)
provides a more useful editorial interchange route than promising arbitrary XML
compatibility. Verify a small multitrack example with markers first. Effects,
fonts, transitions and render settings need separate inspection.

## Changes implemented in v1.14.1

- Eight task recipes in the Hub: color, graphics, transcript, rough cut, audio,
  stabilization/compositing, playback/interchange and monitor operation. Each
  identifies the handoff steps and the capability that remains outside it.
- Original editable lower-third SVG export: name, detail and accent color,
  transparent 1920 x 1080 canvas, escaped text, no embedded/proprietary assets.
  Import above footage and use native Transform/keyframes for simple motion.
  Inkscape remains the typography/layout editor; the generator is a starting asset.
- Optional Auto-Editor CLI discovery and a **Create rough cut** action. It requests
  a new `.kdenlive` project from the whole source using explicit loudness/margin
  values. A unique output folder stores `job.json`, `auto-editor.log` and the new
  project. An explicit process exit and XML-root check distinguish export success
  from failure; they do not prove the project loads correctly in Kdenlive.
- No installed program/model is downloaded or updated. Existing project files are
  not selected as rough-cut destinations. The native source filename is passed as
  a separate argument, never shell text.

[Auto-Editor](https://github.com/WyattBlue/auto-editor) currently documents
`--export kdenlive`; older builds may not support it. Its repository is under the
Unlicense, while upstream notes separate licensing for some distributed binaries
and proprietary app assets. Choose the open-source CLI build; Kremiere bundles
none of its code or binaries. This is loudness-based first-pass editing, not
word-level sequence editing. Open the exported project separately and inspect
media paths, frame rate, cut points, audio sync and all tracks.

When the rough-cut window closes, its external process continues. If the Hub
closes before completion, `job.json` may still say `running`; inspect the log and
output manually. Reopening or reapplying a patch does not cancel external jobs.

[whisper.cpp](https://github.com/ggml-org/whisper.cpp) is a credible small-runtime
offline caption runner driven through the Hub transcribe panel.
SRT output alone cannot replace the Speech Editor's native range insertion.
The Hub transcription panel therefore stays a caption/preview tool: it drives
a user-installed whisper-cli + model to produce SRT files, a clickable
transcript with range renders, and clip markers in a project copy.

## Changes implemented in v1.16.0

Hub **Media tools** (`ffmpeg_tools.py`) uses a discovered ffmpeg — PATH first,
then Kdenlive's install directory; nothing is downloaded or bundled. Loudness
measure and two-pass `loudnorm` normalize to presets (Streaming −14, Podcast
−16, EBU R128 −23 LUFS) render a new WAV; silence detection renders a trimmed
copy (WAV/MKV, sources untouched); scene detection writes chapter SRT/CSV.
Generated-media integration tests verify loudness accuracy (within 2 LU),
audio and video silence trims, and scene cuts, and skip when ffmpeg is absent.

## Changes implemented in v1.17.0

Gap-plan build-out, all inside the Kdenlive + ffmpeg workflow (no new full
apps, nothing downloaded or bundled):

- **Denoise/dehum** in Media tools: `afftdn` noise-floor presets (Light/
  Standard/Strong) plus optional 50/60 Hz hum notch harmonics, rendered to a
  new WAV.
- **Transcribe/captions panel** (`transcribe.py`): drives a user-installed
  whisper.cpp `whisper-cli` + model file; clickable segment/word list with
  ffplay preview, SRT export, rendered range clips, and transcript markers
  written onto the bin clip in a project copy.
- **Scene markers into project** (`project_markers.py`): scene cuts become
  timeline guide markers in a `*_marked.kdenlive` copy (Gen ≥1.1 sequence
  tractor guides, legacy main_bin guides, and bin-clip markers supported;
  schema cross-checked against Kdenlive's own test project and OTIO adapter,
  marked copy rendered by melt).
- **Static auto-reframe**: 9:16/1:1/4:5/21:9 center crop or cropdetect-based
  crop (letterbox removal) rendered to a new MKV. Motion-tracked reframing
  shipped in v1.22.0 as the kernel `trackreframe` command (batch render;
  subject starts at the first frame's center).
- **Multicam audio sync** (`multicam.py`): pure-stdlib FFT cross-correlation
  (10 ms envelope + waveform refinement) over the first 3 minutes of each
  clip; reports per-clip delay and saves CSV/JSON offsets. v1.18.0 also applies
  the delays as source slips (entry in/out) in a `*_synced.kdenlive` copy,
  refusing slips before source start or past source end; timeline positions
  are unchanged. 130 tests, generated-media cases included.
- **Color presets into project** (`color_presets.py`, v1.18.0): original
  lift/gamma/gain preset values written as Kdenlive's native
  `lift_gamma_gain` MLT filter (parameter names taken from Kdenlive's own
  effect XML) onto timeline entries in a `*_graded.kdenlive` copy, plus
  ffmpeg `signalstats` frame readback. A graded real sample project was
  rendered by bundled melt. Still not a live Lumetri panel: no masks,
  scopes sync, or HDR/log transforms.
- **Background render queue** (`render_queue.py`, v1.18.0): sequential melt
  jobs (MP4/MKV/WAV presets) from the Hub, new output + log file per job;
  Kdenlive's own proxy/render settings remain the native route for projects.
- **B-roll suggestions** (`broll.py`, v1.18.0): scene-cut windows plus SRT
  segments matching user keywords, listed for preview/range render. No
  automatic timeline placement (that needs native timeline APIs).

## Changes implemented in v1.19.0

- **Media review** (`media_review.py`): source-based FFmpeg QC for black/frozen
  frames, silence and loudness. Matching SRT text and QC events form a
  searchable timecoded review list with preview and a new JSON report.
  This does not inspect unsaved timeline state or silently change clips.
- **Dialogue ducking** (`audio_duck.py`): FFmpeg sidechain compression renders
  a new music-only WAV from separate dialogue and music stems aligned at
  time zero. Threshold, ratio, attack and release are adjustable in the Hub.
  It does not create live track-volume keyframes or follow timeline edits.
  Generated-media tests cover both tools (174 tests then); live
Kdenlive return and real-footage acceptance remain pending.

## Changes implemented in v1.26.0

- **Job manager output return**: `manual_job` records `(Path, report)` panel
  results (music fit, TTS, ducking) as job output; the Job manager panel
  gains **Reveal output** (selects the file in the OS file manager) and
  **Copy output path**. Importing into Kdenlive remains explicit/manual.
- **Durable MCP jobs**: background kernel jobs on the MCP server persist
  their records to a JSON job store (`KREMIERE_MCP_JOBS` or a tempdir
  default), so `media_kernel_job_status` survives a server restart; a job
  still `running` when the server died reports as `interrupted`. Saves
  retry briefly against Windows file-sharing contention.

## Changes implemented in v1.26.1

- **LUT service fix (live acceptance)**: project-copy LUT injection
  wrote plain MLT ``lut3d``, absent from the melt 7.43.0 bundled with
  installed Kdenlive 26.08.3 (grade silently missing on render).
  ``apply_lut`` now writes the native Apply LUT effect
  (``avfilter.lut3d``, ``av.file``/``av.interp=tetrahedral``).
  Verified 2026-12-13 by installed-melt renders of (a) the synthetic
  fixture copy and (b) a genuine gen-5 KDE test-suite project, plus
  end-to-end Piper TTS synthesis with a real voice in TEMP. Details
  in the Canon C-Log 3 bullet below.

## Changes implemented in v1.42.0

- **Full-screenshot review** (user capture of the live 1.39.1
  install, 1080p30 session): (a) the blue full-width V1 row is
  Kdenlive's active-track tint (`selectedTrackColor` = highlight
  at 0.2 alpha in `Timeline.qml`); Premiere shows no row tint, so
  the binpatch now swaps that alpha to 0.0 (targeted track still
  reads from its header). (b) The green "In Point" monitor label
  is stock `#228b22`: although the source swap to accent exists
  since v1.29.0, direct `kdenlive.exe` launches load Kdenlive's
  embedded compiled QML units and bypass patched sources;
  launcher launches set `QML_DISABLE_DISK_CACHE=1` and show the
  accent label. A/B-verified on a patched exe with an isolated
  profile (label sampled `#234624` direct vs `#283c63` env).
  Documented in `docs/LAUNCHER.md`; patching compiled units is
  not attempted (fragile bytecode edits).
- Remaining screenshot gaps, native-painted and unchanged:
  workspace-switcher tab spacing (v1.40.0 compaction pending
  apply), monitor transport icon density, mint per-track header
  chips (project-level track colors), timeline toolbar strip.

## Changes implemented in v1.41.0

- **Reference video review** ("Premiere Pro Tutorial For Beginners
  (2026 Update)", Collin Michael, 2026-09-16, 22m25s; watched via
  downloaded 720p frames at chapter timestamps): the video walks
  the Premiere 2026 Editing workspace end to end (Import/Edit/
  Export pages, Source/Program monitors, Lumetri Color, text/
  graphics, PiP via adjustment layer, export). Panel backgrounds
  sampled `#181818`–`#272727`, consistent with shipped `#1d1d1d`;
  timeline filmstrip thumbnails + waveforms already enabled
  (`videothumbnails`/`audiothumbnails`, filmstrip timeline
  option). Flat timeline body samples: video `#265d68`, audio
  `#34541d`, text clip `#721886`, adjustment layer `#5e106f`
  (Kdenlive has no adjustment-clip color key; adjustment clips
  paint with the video/title colors by type).
- **Clip body retint** (`[unmanaged] videoColor/audioColor/
  titleColor`): `#3d5a73/#2e5941/#5b3d73` -> the sampled values
  above. Kdenlive's QML clip painter uses these as flat base
  colors (`getColor()`), so sampled rendered colors map 1:1.
  Remaining visible gaps are native-painted and unchanged:
  track-header target badges/icons, Lumetri gradient slider
  tracks, Effects-panel category names (MLT metadata), and the
  Import/Edit/Export page strip.

## Changes implemented in v1.40.0

- **Reference video review** ("What's New in Premiere | 2026 Updates",
  Adobe Video, 2026-01-20, 3m48s; watched via downloaded frames +
  captions): sampled panel/effects backgrounds `#1b1b1b`–`#222222`
  match shipped `#1d1d1d` (no palette change); the vivid timeline
  purple is per-clip label color, not clip-body color, so body
  colors are unchanged. Feature mapping: AI object masks and
  redesigned shape masks (ellipse/pen, bezier, tracking) ->
  Kdenlive rotoscoping/geometry effects in the Effect Stack (no
  QAction exists, so no menu/shortcut parity is addable via
  config; monitor overlay handles already use the patched accent);
  interactive video/audio fade handles -> native timeline fade
  handles (accent-patched, 1s default since v1.35.0); effects
  panel organization/naming -> native MLT effect names, not
  renameable via config; Firefly/Frame.io/Stock panels -> Hub
  companion workflows (external, by design).
- **Workspace switcher compaction** (style plugin): upstream
  `LayoutSwitcher` shows at most 5 layouts in the menu-bar corner
  (source-verified), so Captions and Graphics (#6 in
  `layoutsOrder`) is reached via Window > Workspaces or
  Alt+Shift+6. Switcher buttons (`layoutid` property) now use 8pt
  text and a reduced size hint so the switcher fits/shows at
  narrower window widths instead of being clipped by the corner
  widget.

## Changes implemented in v1.39.0

- **Launcher applies the latest patch**: `LauncherService.apply_latest()`
  patches with saved preferences and no-ops when the active record is already
  at the bundled version on the same executable. GUI detection auto-applies
  once per session when bundled `PATCHER_VERSION` is newer than the active
  patch (not when the installation changed); `kremiere-launcher
  --apply-latest` is the headless form. Original baseline preservation and
  failure rollback are unchanged.

## Changes implemented in v1.36.0

- **Premiere menu contents + dialog polish**: menubar lists now follow
  Premiere (File: Open Recent/Save Copy/Revert/Project Settings; Edit:
  Delete/Duplicate; Sequence: tracks + settings + render zone; Markers:
  clip/sequence sections; View: fullscreen + overlays; Window: panel
  toggles via `dock_actions`), all ids verified in 26.08.3 rc. Style
  plugin adds grey menu selection, accent focus frame/progress/sliders.
  Verified: 304 tests pass (3 skipped); real-binary launch with rebuilt
  plugin renders custom controls. Editor menubar visual capture and
  C++-painted surfaces remain open.

## Changes implemented in v1.37.0

- **Menu submenus + dialog widget polish round 2**: Sequence > Tracks
  and Timeline Preview, View > Monitor Overlay (native capsule menus,
  Premiere labels); style plugin draws dark menu frames, accent tab
  underlines, header borders and custom arrows, grey menubar hover,
  Link colour fixed to #4096f3. Verified: patcher tests incl. new
  submenu test; real-binary launch 35s alive, no KXmlGui errors.
  Editor visual capture of the opened submenus and C++-painted
  timeline/monitor surfaces remain open.

## Changes implemented in v1.35.0

- **Editor defaults + workspace activation (config-side)**: dock tabs
  on top (`tabposition=0`), 15-min autosave, 1s default transition/fade,
  bin description column off; `[unmanaged] layoutsOrder` leads with the
  six Premiere workspaces so they surface in the toolbar switcher,
  and `Alt+Shift+1..6` bind to the real dynamic `load_layout1..6`
  actions. Verified: 303 tests pass (3 skipped); disposable profile
  launched on the real 26.08.3 binary with keys surviving intact.
  Visual switcher/keybinding confirmation and C++-painted
  timeline/monitor surfaces remain open; splash branding unchanged.

## Changes implemented in v1.34.0

- **Embedded QML frames are now FCS-safe (binary patching fix)**:
  `native_qml_patch.py` previously could fall through its fit search
  to zstd frames without a content-size field (contentSizeFlag=0)
  for 6 files. Qt's resource loader cannot size its output buffer
  for such frames and rejects them at runtime: with the QML disk
  cache disabled the splash QML failed to load (empty root object,
  launch crash); with it enabled a stale compiled-QML cache masked
  the defect and the patched resources silently did not load.
  Fixes: the fit search now rejects FCS-less frames outright
  (`_frame_has_content_size`), gains a deep parameter sweep
  (hashLog/chainLog/targetLength/windowLog/strategy) and FCS-field
  widening (+2/+6-byte fits, `_fcs_grown_variants`), and
  `SubTitle.qml` gets four inert comment flips so its patched
  frame fits the 3907-byte slot. The launcher also sets
  `QML_DISABLE_DISK_CACHE=1` while the embedded patch is active so
  patched resources are what actually load. Verified 2026-12-13 on
  the real 26.08.3 executable: offline fit check 25 of 25 segments
  FCS-valid and decompressing byte-identical to the patched loose
  content; a patched disposable copy launches through splash to
  the main window with a test-suite project and zero QML errors;
  restore is byte-identical. 302 tests pass (3 skipped). Splash
  branding swaps (Kdenlive to Kremiere in `Splash.qml` /
  `Simplesplash.qml`) are present in the patched frames (offline
  byte check); the window title still comes from C++, so it still
  reads "Kdenlive". Per-scene GUI captures and the C++-painted
  timeline/monitor surfaces remain open.

## Changes implemented in v1.33.0

- **Embedded QML patch completed (binary patching)**: `native_qml_patch.py`
  now covers 25 QML files and all 25 patch on the real 26.08.3
  executable (previously skipped: `AudioZoomBar.qml`,
  `MonitorRuler.qml`, `Composition.qml`). Technique: where the
  accent swap alone recompresses a few bytes over the exact slot
  (measured deltas: +1 to +12 bytes), a same-length inert edit to a
  QML comment (zero runtime effect) tunes the frame back under the
  slot for a skippable/flush fit -- one flipped comment character
  for `AudioZoomBar.qml`, one neutralized comment line each for
  `MonitorRuler.qml` and `Composition.qml`. Playheads are now
  focus blue `#5794ec` in both timeline and monitor rulers, the
  audio-zoom-bar playhead is white, and the composition
  (transition) body is dark accent instead of `mediumpurple`.
  Verified on disposable copies: per-segment decompression checks
  (25 of 25, restore hash-identical) and a patched copy launching
  to the main window with a test-suite project. Per-scene GUI
  captures and the C++-painted timeline/monitor surfaces remain
  open.

## Changes implemented in v1.32.0

- **Embedded QML patch extended (binary patching)**: `native_qml_patch.py`
  now covers 23 QML files (22 patched on the real 26.08.3 executable;
  `AudioZoomBar.qml` still has no exact-fit frame for an acceptable
  playhead color and stays skipped). A straggler-literal audit of all
  loose QML (context-classified: opacity-0 drag handles, commented
  code, debug-only and recording indicators kept) added gated swaps:
  automask negative/positive mask-point colors to dark/focus accent
  and its `darkred` hint chips to accent; geometry-scene
  stroke-only frames to white; clip fade-in/out handles to white
  and composition-add handles from `mediumpurple` to accent; ruler
  preview-chunk blocks (dirty to grey, rendered/working to accent)
  and the effect-zone handle to accent; clip-monitor usage bar to
  accent and render-job popup to dark panel; splash/Simplesplash
  alert tints (`#22FF0000`/`#2200FF00` family) to dark accent/grey;
  track effect-zone line to white (only fitting target). An
  embedded-resource inventory (all zstd frames in `kdenlive.exe`)
  found no other color surfaces: the only non-QML frames are the
  kpartgui menu XML and an effects list. `Composition.qml`'s
  `mediumpurple` body has no exact-fit frame at any searched
  setting and stays unpatched, as does `MonitorRuler.qml`'s monitor
  playhead (only off-token white fits). Verified on disposable
  copies: per-segment decompression checks (22 of 23, restore
  hash-identical) and a patched copy launching to the main window
  with a test-suite project. Per-scene GUI captures and the
  C++-painted timeline/monitor surfaces remain open.

## Changes implemented in v1.31.0

- **Embedded QML patch extended (binary patching)**: `native_qml_patch.py`
  now covers 22 QML files (21 patched on the real 26.08.3 executable;
  `AudioZoomBar.qml` still has no exact-fit frame and stays skipped).
  A non-hex audit (canvas `Qt.rgba` literals and named colors) found
  the remaining hardcoded accents: monitor geometry/automask/corner/
  roto canvas outlines were red strokes — now white (`#ffffff` /
  `#ffffff80`); the record-arm track tint (`TrackHead.qml`) is accent;
  the keyframe graph wash is black and its curve is accent blue;
  the split-preview line and its label are white; the timeline
  playhead is focus blue (`#5794ec`, replacing the palette
  `windowText` assignment); monitor safe-margin labels go from
  `darkgreen` to `steelblue`; the audio-view stream indicator line
  is white. Where no same-length `Qt.rgba` spelling of the accent
  exists, the replacement is a hex literal padded with trailing
  spaces to the exact original byte length (valid QML/JS).
  `MonitorRuler.qml`'s monitor playhead was skipped: only an
  off-token white fits its segment exactly. Kept deliberately: the
  audio-meter/scope colors and the missing-media status reds.
  Verified on disposable copies: per-segment decompression checks
  (21 of 22, restore hash-identical) and a patched copy launching to
  the main window with a test-suite project. Per-scene GUI captures
  and the C++-painted timeline/monitor surfaces remain open.

## Changes implemented in v1.30.0

- **Embedded QML patch extended (binary patching)**: `native_qml_patch.py`
  now covers 17 QML files (16 patched on the real 26.08.3 executable;
  `AudioZoomBar.qml` still has no exact-fit frame and stays skipped).
  A full hex/named-color audit of every loose QML file in the install
  classified the remaining literals by role. Accent-mapped: clip
  active-feature badges (effects-stack/proxy amber `#fdbc4b`, remap
  crimson `#cc0033`) and effect-name chip (`#555555` to panel), monitor
  trim labels, timecode/fps overlay chromes, in/out-point labels,
  auto-keyframe indicator, splash border, ruler master-effect zones
  (`blueviolet` to `mediumblue`), subtitle edit field, audio-view
  stream label.
  Kept deliberately: the audio meter green/amber/red scale and the
  record-button reds (both match Premiere). Dropped-frame overlay
  chrome was accent-mapped; missing-media status red stays.
  Verified on disposable copies: per-segment decompression checks
  (16 of 17, restore hash-identical) and a patched copy launching to
  the main window with a test-suite project. Per-scene GUI captures
  (geometry/automask/corner/trim scenes activate on tool use) and the
  C++-painted timeline/monitor surfaces remain open.

## Changes implemented in v1.29.0

- **Embedded QML accent patch (binary patching)**: `native_qml_patch.py`
  patches the hardcoded accent colors that live in QML resources compiled
  into `kdenlive.exe`. Audit of Kdenlive 26.08.3 (Windows) proved the
  loose QML copies under `bin/org/kde/kdenlive/` and QML import-path
  shadowing cannot reach these surfaces: every timeline/monitor root
  loads by direct `qrc:` URL and the engine never calls
  `addImportPath`. Same-length swaps only (selected clip label red to
  Premiere accent `#2f6bdf`/`#2456b8`, on-monitor handle borders and
  fade handles to white, active split-track to accent), gated on the
  loose file sha256 and exact token counts, with original segments
  backed up under the launcher backups dir and hash-verified restore
  on unpatch. Zstd entries are recompressed to the exact original slot
  length (exact frame, in-frame empty-block flush padding, or trailing
  skippable frame). Zero padding was verified live to crash Qt's
  resource reader (access violation on project load) and is never used.
  `AudioZoomBar.qml` has no exact-fit frame at any searched
  level/strategy/window setting and is skipped (`skipped-too-large`);
  the missing-media placeholder red in `Clip.qml` is kept deliberately.
  Verified: unit tests on disposable fixtures, segment-by-segment
  decompression checks on a copy of the real 26.08.3 executable
  (7 of 8 entries patched, restore hash-identical), and a patched copy
  launching to the main window with a test-suite project loaded.
  Geometry/automask/corner scenes activate on tool use and have no
  per-scene GUI capture yet. Installing into `Program Files` needs
  write access there; without it the patcher records
  `blocked-not-writable` and the rest of the skin still applies.

## Changes implemented in v1.28.0

- **Native skin layer**: Spectrum icon theme (`kremiere`, 47 mapped
  actions, user theme preserved as baseline), bundled MinGW Qt 6.12
  widget-style plugin (Premiere Darkest palette/font/metrics/scrollbars/
  check-radio-focus; install gated on Qt 6.12.0 + Itanium exports,
  `skipped-qt-version`/`skipped-qt-abi` otherwise), per-user Source Sans 3
  install, and `kdeglobals` as a managed snapshot file. Headless-host
  verified under Kdenlive's real Qt runtime; live GUI capture and
  `force_breeze` interaction still pending (machine in active use).
  Timeline/monitor custom painting remains upstream Kdenlive work.
- **Gosslens assessed, not onboard**: `myzonerocks/gosslens` (Zig,
  Apache-2.0) perception engine — `goss_engine_autocut_plan` (beat/shot/
  section-aware cut planner) overlaps `music_fit` beat-snap and
  `roughcut` shot picking; its tracking/reframe overlaps `reframe`;
  ONNX classification overlaps `media_index`. Blockers: no Windows
  prebuilt C library in the v0.16.8 release (linux-x86_64/macOS only),
  engine needs a Zig 0.17.1 source build, and KREMIERE's ffmpeg/ffprobe
  wrappers already cover the deterministic parts. Revisit if a Windows
  build appears or a source-build spike is scheduled; do not vendor the
  repo wholesale.

## Changes implemented in v1.27.0

- **Monitor guide colors skinned**: `[unmanaged] safeColor` now
  `#ffffff` (Premiere-white safe-zone borders; Kdenlive kcfg default is
  amber `#ffcc00`) and `overlayColor` now `#2f6bdf` (Premiere accent blue
  on-monitor handles; default cyan `#00ffff`), with the same
  never-overwrite-user-custom gating and deselect restore as clip colors.
- **Editing layout**: native mixer leaf removed from the bottom row
  (Premiere Editing has no mixer panel; meters live in the timeline
  panel). Timeline spans 80% full-bleed; mixer remains accessible as a
  closed dock. No live GUI capture this session (machine in active use);
  geometry and skin keys are unit-tested, visual acceptance pending.

## Candidate small CLIs — assessed, not yet onboard

Verified locally 2026-12-11: Kdenlive's bundled ffmpeg 8.1 (system ffmpeg 9.1
also checked) already provides `loudnorm`, `silencedetect`, `scdet`, `vidstab`,
`arnndn` and `minterpolate` filters plus libx264/aac encoders, so the onboard
tools above need no new installs. Still missing, smallest viable bridge first:

- **Auto captions runner** — shipped in v1.17.0 as the Hub transcribe panel
  (user whisper.cpp binary + model): SRT export, clickable preview, range
  renders, clip markers. Live transcription with a real model still pending.
- **Text-to-speech voiceover** (Premiere TTS) — shipped in v1.25.0 as
  the Hub Piper panel (`tts.py`): user-installed `piper` binary + voice
  `.onnx` (config auto-detected or explicit), text on stdin, spoken WAV
  + JSON report out, registered in the Job manager. Nothing bundled or
  downloaded by the product; real synthesis verified 2026-12-13 (TEMP-only
  en_GB-alan-low voice: 4.15 s WAV, mean -14.6 dB); listening acceptance pending.
- **RNNoise speech denoise** (Premiere Enhance Speech) — `afftdn` denoise
  shipped in v1.17.0; user-model `arnndn` panel shipped in v1.21.0.
  Deferred: real-speech acceptance.
- **Optical-flow slow motion / stabilization** — shipped in v1.22.0 as
  the media-kernel CLI (`slowmo` via `minterpolate` with per-build
  `vsb`/`vsbmc` probe, `stabilize` via two-pass vidstab), driven by Hub
  panels as background jobs. Slow-mo encoding is explicit: preserve the
  ffprobe-reported source video bitrate, target an explicit bits/s rate,
  or use CRF quality mode (CRF does not preserve a fixed bitrate). Render
  cost/quality on real footage acceptance pending.
- **Canon C-Log 3 input conversion** (Lumetri Input LUT equivalent) —
  shipped in v1.22.0 as the kernel `clog3` command: user-supplied
  Canon `.cube` LUT applied via `lut3d`, rendered `<stem>_709.mkv`.
  Real C-Log3 footage acceptance pending. Non-baked project-copy
  injection shipped in v1.24.0 as ``color_presets.apply_lut``:
  native **Apply LUT** (``avfilter.lut3d`` / ``av.file``) filter elements
  referencing the user ``.cube`` by absolute path in a ``*_lut.kdenlive``
  copy (source untouched). Installed melt 7.43.0 (Kdenlive 26.08.3)
  render of the copy verified 2026-12-13 (plain MLT ``lut3d`` service is
  absent there — that was the original bug, now fixed). Verified
  2026-12-13 on a genuine gen-5 project (KDE kdenlive-test-suite
  ``avfilter-eq.kdenlive`` with its resource pointed at a generated
  clip): ``apply_lut`` graded exactly the one ``playlist0`` timeline
  entry (source hash unchanged, ``main_bin`` untouched) and the
  installed melt rendered the copy with the LUT applied (signalstats
  VAVG 124.2->138.1). GUI load of the synthetic unit-test fixture is
  rejected for missing gen-5 bin linkage (fixture limitation only);
  Effect Stack visual recognition in the GUI remains the only live
  item.
- **Parametric color grade** (DaVinci primaries, no LUT) — shipped
  in v1.22.0 as the kernel `grade` command: lift/gamma/gain curve,
  exposure/contrast/saturation, temperature and presets. Animated
  lower thirds shipped as the kernel `lowerthird` command below.
- **Transitions (xfade/glitch/hardcut renders)** — shipped after
  v1.21.0 as the kernel `transition` command: dissolve, directional
  wipes/slides (passagens), glitch (pixelize xfade + rgbashift/noise
  windowed to the transition), hardcut concat; acrossfade when both
  clips carry audio, second clip normalized to the first's size/fps.
- **Animated lower thirds (presets)** — shipped in v1.22.0 as the
  kernel `lowerthird` command: ready-made fade/slide-left/slide-up/
  pop/static presets (no After Effects work), name+role lines on a
  bar with accent strip, six positions, `--start`/`--duration` window
  validated to fit the source. Next in the target profile: Optimised
  Media (proxy copies) as kernel renders — shipped below.
- **Optimised Media proxies** — shipped in v1.22.0 as the kernel
  `proxy` command: scaled copies by `--scale`/`--width` for smoother
  editing, audio copied when present; encoder auto picks the first
  hardware H.264 encoder `doctor` lists (NVENC/QSV/AMF/VideoToolbox)
  at a derived bitrate and falls back to libx264 CRF when the hardware
  encode fails. Next in the target profile: an MCP wrapper over the
  kernel CLI (OpenEdit-style tool surface for agents) — shipped below.
- **MCP tool surface** — shipped in v1.22.0 as `mcp_server.py`: a
  stdlib stdio MCP server with one typed tool per kernel command
  (doctor first); each call spawns the kernel and returns its JSON
  report. Background jobs shipped in v1.24.0: render tools accept
  ``background=true`` and return a ``job_id`` immediately;
  ``media_kernel_job_status`` polls running/succeeded/failed (or
  ``interrupted`` when the server restarted mid-job). Records persist
  to a JSON job store in v1.26.0 (see v1.26.0 section above) —
  no longer session-only. Next in the target profile:
  real-footage quality acceptance of the kernel renders; golden-frame
  regression tests shipped in v1.23.0 (see reliability bullet below).
- **Kernel reliability (doctor + verification)** — shipped in
  v1.22.0: `doctor` probes the FFmpeg build per command (filters,
  vsb spelling, encoders incl. hardware); every kernel render verifies
  its output (streams + duration tolerance) before reporting success
  and stamps an immutable source revision into the JSON report,
  written atomically. Hardware-encode approval shipped with the
  proxies above. Golden-frame regression tests (v1.23.0;
  `tests/test_kernel_golden.py`) pin per-command frame behaviour
  (centroids, channel means, durations) on a synthetic scene;
  real-footage acceptance remains.
- **Auto-ducking / Remix** — source-stem ducking is available in the Hub;
  automatic timeline keyframes still need dialogue/music track routing.
  Music duration fit (trim/loop to target, optional aubiotrack beat snap,
  loop crossfade joins) shipped in v1.21.0/v1.24.0; musical-phrase loop
  points and Remix-style structure detection remain.
- **Tracked Auto Reframe** — static center/cropdetect reframe shipped in
  v1.17.0; motion-tracked batch reframe shipped in v1.22.0 as the
  media-kernel `trackreframe` command (template tracker, smoothed/clamped
  path, rendered crop — batch, not live). Real-footage acceptance pending.
- **AI upscale** — realesrgan-ncnn single binary + models; heavyweight,
  unverified here.

None of these should be bundled silently: each needs a user-provided
binary/model path, the new-file-only discipline, and real-media acceptance.

## Work that would make the next real difference

1. **Installed-app acceptance:** exercise video Edit Clip, SVG rendering/reload,
   .rawr background preview, and Auto-Editor output on native Windows and Linux
   Kdenlive. Current tests validate the launcher/UI/contracts with test doubles.
2. **Durable job tracking and return:** model source, selected range, frame rate,
   audio channels, expected outputs and cancellation. Job manager records
   panel outputs (including `(Path, report)` results), reveals the file in
   the OS file manager, and copies its path for explicit import; do not
   silently relink every use of a shared source.
3. **Native color workflow:** validate a reusable grouped effect stack against
   installed filter IDs and build-specific parameter schemas. A unified dock needs
   a Kdenlive extension/fork with native parameter/keyframe access.
4. **Transcript timeline bridge:** represent word timestamps as source time,
   sequence time, edit decisions and ripple operations; test linked audio, gaps,
   nested sequences and undo. Filename/SRT handoffs alone do not provide this.
5. **Template parameters:** native title-template support or a documented graphics
   manifest can expose text/color/duration. Implement it with original templates;
   avoid claiming .mogrt/After Effects expression compatibility.

These are engineering requirements, not closed "not applicable" items. The config patcher
can organize and launch tools now; synchronized live panels and timeline mutation
need a supported native API or narrowly scoped Kdenlive code changes.
