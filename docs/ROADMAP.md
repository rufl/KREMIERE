# Roadmap and completion

Updated 2026-12-13 for v1.27.0. Completion here describes delivered work, not a
percentage of Premiere fidelity. Historical config-file counts are not a measure
of working UI features.

## First priority: 1:1 Premiere Pro GUI, UI and UX

Requirement set 2026-12-13: reproduce **Premiere Pro 26, Darkest, Editing
workspace** and its interactions 1:1 (user-confirmed reference). Full parity
remains open. Native Kdenlive UI changes are in scope where configuration cannot
deliver it. The [acceptance contract](APPEARANCE.md#11-gui-ui-and-ux-requirement)
governs completion; config artifacts and companion features are not substitutes.

1. **Pin one reference.** Record the exact Premiere 26 build, contrast, locale,
   reset Editing workspace and DPI with same-state captures. Replace mixed-version
   references for acceptance.
2. **Establish native UI delivery.** Pin Kdenlive source/dependencies, introduce
   a reviewable patch set and reproducible Windows build, then Linux; preserve
   installation/settings backup, version checks and rollback. Existing Python
   release builds do not supply a native editor build pipeline.
3. **Match the Editing interface.** Implement chrome, typography, icons,
   controls, docking, Project/Source/Program, tools and the populated timeline.
   Use configuration for supported values and native changes for custom drawing.
4. **Match editing behavior.** Verify focus, selection, drag/drop, transport,
   trim modes, snapping, linked audio, keyframes and undo through paired tasks.
5. **Validate and expand.** Complete Editing and its dialogs with resize/restart,
   multi-monitor and resolution/DPI acceptance, then other workspaces in the same
   reference version. Approximate docks and external Hub results leave the
   corresponding 1:1 gaps open.

UI parity is the next delivery workstream. Preserve existing media tools and
pending quality checks; further feature breadth does not replace this interface
requirement. See the [priority gaps](WORKFLOW_GAPS.md#priority-11-premiere-pro-gui-ui-and-ux).

## Target user editing profile

The primary user edits cuts first: hard cuts and transcript/silence
cleanup, time remapping with optical-flow sync — preserving the
source video bitrate when bitrate is the delivery constraint (CRF
quality mode is separate; CRF alone does not preserve bitrate) — and
**parametric color correction in the DaVinci primary style**
(lift/gamma/gain, exposure, temperature) rather than LUT-dependent
grading — Lumetri-style input LUTs remain available for camera-log
sources (kernel `clog3`). Lower thirds with light motion and text,
plus transition variety, complete the profile. Kernel slices land in
that order: cuts, optical retime, parametric grade, xfade transitions
and animated lower thirds as background kernel commands (all shipped).

Target-user audio (2026-12-12) sharpens the profile: all speed work
is optical-flow (slow, speed-up and timelapse) because it best
preserves bitrate/quality at high resolution — and lower resolutions
should not lose much quality either; color wants DaVinci-style
parameter diversity with fine adjustment instead of LUT/preset
dependence (Lumetri reads as too sensitive to coarse parameters);
text/motion means Premiere-style ready-made presets — the user does
not do After Effects work — with basic animated lower thirds (GC),
shipped as kernel `lowerthird` presets (fade/slide-left/slide-up/
pop/static); effects are almost unused beyond transitions, and the
requested variety is glitch, passes and hard cuts.

## Kernel strategy (concentrate OSS parity work, brute-force the gaps)

Kdenlive stays the live frontend (timeline, monitors, native effects,
project model). The headless kernel (`media_kernel.py` + Hub panels +
Job manager) concentrates what open-source Premiere-parity efforts
already prove out, instead of forking another editor: FilmCraft's
measured-parity discipline (typed commands, golden tests, `doctor`),
OpenEdit's local shape (ingest -> transcribe -> edit graph -> render
-> QC, durable jobs, verified outputs), and Wabcut/Picasso
command-and-recipe ideas (beat markers, chapters, proxies, presets) —
concepts clean-room; GPL code is not reused. FFmpeg/Melt stay the
render engines, and external single-purpose CLIs are absorbed as
kernel commands behind one JSON contract (`doctor` probes,
post-render verification, immutable source revision, atomic reports).

The kernel supplies background media processing: durable cancellable renders,
whole-file QC, chunked passes, retry-with-verification and explicit import-back.
Results return as new files plus JSON reports. These tools supplement the live
editor; they do not satisfy matching panel layout, synchronized state or editing
behavior. Native UI engineering closes those gaps under the requirement above.

Cuts/transcript, optical retime, parametric grade, `clog3`, transitions,
animated lower thirds, proxies, hardware-encoding probes and the MCP wrapper
have shipped. Real-footage quality acceptance remains pending alongside the
higher-priority interface workstream.

```mermaid
flowchart TB
    A[Reversible launcher and settings snapshots] --> B[Six dock layouts and native shortcut mappings]
    B --> C[Native companion hooks and packaged Workflow Hub]
    C --> D[Windows and Linux native builds]
    D --> E[Task recipes, SVG titles and editable rough-cut export]
    E --> F[Installed acceptance: Windows live launch done, companions pending]
    F --> G[Durable jobs, output return and native workflow refinements]
    E --> H[1:1 native UI and editing behavior]
    H --> I[Paired visual and task acceptance]
    classDef done fill:#1f6f43,color:#fff,stroke:none
    classDef pending fill:#9c6c11,color:#fff,stroke:none
    class A,B,C,D,E done
    class F,G,H,I pending
```

| Work | State | Evidence / remaining work |
|---|---|---|
| 1:1 Premiere GUI/UI/UX | Required; not achieved | Premiere 26 / Darkest / Editing confirmed; exact capture set, native UI patch/build work and paired visual/task acceptance remain open; see APPEARANCE.md |
| Reversible settings patching and installation detection | Delivered | Unit/transaction recovery tests; real upgrade/install acceptance remains useful |
| Workspace geometry and native action remaps | Delivered; Windows live acceptance done | Source-grounded KDDockWidgets geometry, live-launched on Kdenlive 26.08.3; DPI/populated-timeline acceptance pending |
| Launcher font and native Breeze preference | Delivered | Licensed Source Sans 3; optional independent icon pack still pending |
| Windows/Linux native distribution | Delivered in v1.14.0 preview | Both OS build/frozen smoke checks; live Kdenlive dispatch not certified |
| Native companion hooks and creative LUT builder | Delivered in v1.14.0 preview | Backed-up Default Apps settings; small display-referred transform |
| Task recipes and original SVG title builder | Implemented in v1.14.1 | GUI initialization and escaped/validated output tests; native SVG reload acceptance pending |
| Editable Auto-Editor handoff | Implemented in v1.14.1 | Explicit command/output/log contract tested with test doubles; live export/load acceptance pending |
| Built-in FFmpeg media tools (loudness, silence trim, scene chapters, denoise/dehum, static reframe, scene markers into project copy) | Implemented in v1.16.0, extended in v1.17.0 | Discovered Kdenlive-bundled/PATH ffmpeg only; generated-media tests pass, skipped without ffmpeg; real-footage acceptance pending |
| Transcribe panel (user whisper.cpp + model) and multicam audio sync | Implemented in v1.17.0 | Stdlib FFT correlation; whisper binary/model user-supplied, live transcription acceptance pending |
| Color presets into project copy, melt render queue, B-roll suggestions | Implemented in v1.18.0 | Native lift/gamma/gain filters (service verified against Kdenlive effect XML; graded sample rendered by melt); melt job integration on generated media; suggestions panel generates no timeline placement |
| Media QC, transcript range search, and source-stem ducking | Implemented in v1.19.0 | Generated-audio/video tests (174 tests) and Hub construction checks pass; live Kdenlive return and real-media acceptance remain |
| Project-wide media search (folder index) | Implemented in v1.20.0 | JSON snapshot index over one folder + same-stem SRTs, cross-file search/preview, per-file errors recorded; SQLite save/load/search; rebuild after changes, no visual AI index yet |
| Optional AI/media CLIs | music Remix, AI upscale | Deferred pending tools | Source-stem dialogue ducking uses FFmpeg sidechain compression; RNNoise denoise added (user-supplied model, FFmpeg `arnndn`); Piper TTS shipped in v1.25.0 as a Hub panel (user binary + voice model, WAV + JSON report; real synthesis verified 2026-12-13); optical-flow slow-mo (source-bitrate-preserving or CRF-quality), vidstab stabilization, tracked reframe, Canon C-Log 3 conversion and parametric DaVinci-style grade shipped as the media-kernel CLI (v1.22.0); the rest still need their CLIs/models and need listening/visual acceptance tests |
| Music duration fit (trim/loop to target, optional aubiotrack beat snap, loop crossfade joins) | Implemented in v1.21.0, crossfade in v1.24.0 | Generated-media tests (289 tests) and Hub construction pass; loop points are not musical phrases, real-music listening acceptance remains |
| RNNoise denoise (user model) | Implemented in v1.21.0 | 289 tests | Verified in a Linux container with a downloaded `std.rnnn` model; needs an FFmpeg build with librnnoise/`arnndn` (absent in some Windows builds, reported clearly) |
| Media kernel CLI (background slow-mo + stabilize + tracked reframe + Canon Log 3 + parametric grade + transitions + animated lower thirds + proxies + doctor) | Shipped in v1.22.0 | 289 tests | Generated-media CLI renders pass on Windows + Linux container; Hub panels launch kernel jobs; every render verified post-render with immutable source revisions; golden-frame regression tests pin frame behaviour; real-footage quality acceptance remains |
| MCP server over the kernel (typed tools for MCP hosts) | Shipped in v1.22.0 | 289 tests | Stdlib stdio server (`mcp_server.py`, launcher `--mcp`); one tool per kernel command spawns the kernel and returns its JSON report; `background=true` jobs + `media_kernel_job_status` polling shipped in v1.24.0; records persist in a JSON job store (`KREMIERE_MCP_JOBS`, default tempdir) in v1.26.0, with `running` at server death reported as `interrupted` |
| Project-copy LUT injection (non-baked native Apply LUT) | Shipped in v1.24.0, service fixed in v1.26.1 | 289 tests | `color_presets.apply_lut` writes Kdenlive's native `avfilter.lut3d` effect (`av.file`/`av.interp`, matching installed effect XML) referencing the user `.cube` by absolute path in a `*_lut.kdenlive` copy; melt render of the copy verified 2026-12-13 on installed Kdenlive 26.08.3 (melt 7.43.0 fail-to-loads plain `lut3d`, the original bug) and on a genuine gen-5 KDE test-suite project (exactly one `playlist0` entry graded, source unchanged, installed-melt render VAVG 124->138); GUI Effect Stack visual recognition remains |
| Dark skin: original KDE scheme, clip colors, monitor surround | Delivered in v1.15, live-verified | Windows live launch on Kdenlive 26.08.3, measured panel/header tokens; custom-painted timeline/monitor surfaces are outside config reach |
| Reference-informed workspace geometry | Delivered in v1.15; 1:1 acceptance open | Layouts checked against public Adobe captures from different versions; paired captures against one pinned version are still needed |
| Installed Kdenlive validation | Partially delivered (Windows) | Done: live launch, skin + plain workspace tabs, clean-exit settings persistence. Remaining installed acceptance: populated-timeline clip-color capture, 1366x768/4K-DPI layouts, Linux live run, and companion dispatch (Video Edit Clip, SVG reload, .rawr background, rough-cut project loading) |
| Durable job/output return | Partially delivered | Offset/report files exist (multicam CSV/JSON, rough-cut job.json, melt render logs, media-review JSON report); Hub melt renders, media review, ducking, media index, media tools, transcribe and multicam sync now persist in the Job manager (status/progress/cancel/log; leftovers marked interrupted on restart); Job manager reveals the recorded output in the file manager and copies its path, and `(Path, report)` panel results now record their output; explicit import still manual |
| Unified color controls | Native engineering needed | Presets now write native filters into a project copy; a live dock still needs parameter/keyframe API access |
| Sequence-wide transcript editing | Native engineering needed | Word/source/sequence timing, ripple edits, linked audio and undo; source-transcript editing already exists |
| Reusable parameterized graphics | Planned | Original native title/graphics templates; no promise of .mogrt compatibility |
| Panel context menus and wider shortcut coverage | Pending native evidence | Add only real actions verified against installed config; retain custom choices |

## Existing workflow backlog (after the UI priority above)

These items retain their recorded implementation and acceptance status. They
do not supersede the 1:1 interface delivery order.

1. **Live Kdenlive handoff acceptance** — verify video Edit Clip opening the Hub and finished outputs returning to the Project Bin; check Kdenlive custom media jobs as an entry point. The installed app decides this, not the docs.
2. **Durable job manager** — persistent FFmpeg/melt status, progress, cancellation and logs, with explicit open-output / import-result actions. (All Hub tools routed in v1.20.0: melt renders, media review, ducking, media index, media tools, transcribe, multicam sync.)
3. **Project-wide media search** — extend single-source review to multiple clips, transcripts, metadata and scene ranges (SQLite index; visual AI search stays optional). (Folder JSON + SQLite indexes shipped in v1.20.0; visual AI search still planned.)
4. **Editable transcript cleanup** — filler/pause review with preview, exported as a separate editable rough-cut project; native Speech Editor already builds sequences from selected source text. (Filler/pause analysis + rendered cleaned copy + JSON cut report + editable OTIO export shipped in v1.20.0; live Kdenlive OTIO import acceptance still pending.)
5. **Music duration matching** — optional beat detection (e.g. `aubiotrack`) with previewable cut/crossfade arrangements; needs real-music listening tests before it ships. (Trim/loop fit with fades + beat snap shipped in v1.21.0; loop crossfade joins shipped in v1.24.0; listening acceptance still pending.)

## Correcting the old closed list

Color and motion-design needs can be partially covered by native effects, LUTCalc,
Glaxnimate, Inkscape and original SVG titles. They are no longer treated as
unapproachable "not applicable" rows. Kdenlive already supplies source-transcript editing,
subtitles and OpenTimelineIO interchange. Clip/Project Monitor are already two
separate native viewers; another external player does not improve synchronization.

Full Lumetri/Essential Graphics behavior, sequence-wide word editing and engine
control still need supported native extension points or Kdenlive changes. Keep
those open as engineering work, without treating filename-based tool launch as
an implementation of shared live state.

See the [reviewed gap map](WORKFLOW_GAPS.md), [companion setup](COMPANIONS.md),
[historical FilmCraft mapping](PARITY.md) and [version history](HISTORY.md).
