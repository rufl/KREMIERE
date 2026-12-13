# Companion workflows and remaining gaps

v1.14+ uses supported Kdenlive extension points, not fictional KXMLGUI commands.
The launcher writes `[env] defaultimageapp`, `defaultaudioapp`, `defaultvideoapp`
and `glaxnimatePath` only for available tools. This matches the
[Default Apps manual](https://docs.kdenlive.org/en/getting_started/configure_kdenlive/configuration_environment.html)
and [Kdenlive 26.08.3 source](https://github.com/KDE/kdenlive/blob/v26.08.3/src/core.cpp).
Qt receives an executable path and separate media arguments; no shell is used.
All native connection changes live in the backed-up settings file.

## Connect

Open **Companion tools** in the launcher. Available programs are detected through
PATH/common Windows folders; browse for portable/custom installs. Existing editor
choices are kept unless **Replace my existing external-editor choices** is checked.
Save preferences, then **Back up & patch**. A previously managed Kremiere hub path
is updated on reapply when a new release is extracted elsewhere; a later manual
user override is preserved.

In a packaged launcher, native video **Edit Clip** can invoke the launcher itself.
Kdenlive supplies a source-media filename, which opens the Workflow Hub instead
of the setup window. From the launcher, **Workflow Hub** opens the same tools
without a media file. Source-mode Python has no single executable entry point for
this native bridge, so the video connection is enabled only in packaged builds.

## Task recipes and original titles (v1.14.1)

The Hub has eight task recipes with specific handoff steps and limits. Under
**Titles / motion graphics**, choose **Create lower third** to export an original
transparent SVG with editable name/detail text and accent color. The saved SVG
becomes the selected Hub file. Open Inkscape to refine it, import it above footage
in Kdenlive, and use native Transform/keyframes for simple motion. System fonts
can render differently; this is a starting asset rather than an Adobe template.

For the full reviewed capability map, see [WORKFLOW_GAPS.md](WORKFLOW_GAPS.md).

## Graphics and motion

- [Glaxnimate](https://glaxnimate.org/) supplies editable vector animation through
  Kdenlive's existing **Create animation / Edit Clip** `.rawr` integration. Follow
  the [official round-trip guide](https://docs.kdenlive.org/en/titles_and_graphics/graphics_and_animations/glaxnimate.html).
  Timeline background preview depends on opening the animation from the timeline.
- [Inkscape](https://inkscape.org/) edits SVG/vector graphics through native image
  **Edit Clip**. It is not a replacement for every raster-image editor; keep your
  existing image editor if you prefer. Native Kdenlive titles remain available.
- These mitigate lower thirds, vector graphics and motion-design needs. They do
  not supply Premiere `.mogrt` templates, Essential Graphics parameters or Dynamic
  Link. Imported media/native `.rawr` are the interchange, not Adobe formats.

## Color

Kdenlive already has effects, scopes and a native
[Apply LUT effect](https://docs.kdenlive.org/en/effects_and_filters/video_effects/color_image_correction/applylut.html).
The small bundled Creative Look builder writes 17-point `.cube` files from four
controls. It is original MIT code, has no additional runtime dependency, and never
rewrites the selected source clip. Choose **Apply LUT → Custom** in Kdenlive and
select the exported file. Check scopes and exposure before applying looks.

This is a normalized, display-referred RGB creative transform with clipping.
It is not a physically based white-balance control, display calibration,
HDR/log conversion or a Lumetri-equivalent color-management implementation.

[Natron](https://natrongithub.github.io/) is an optional heavier companion for
node compositing/color work. Its launch button opens existing `.ntp` projects;
video files are not passed as if they were Natron projects. Add a Read node for
source media, render a new file, then import that output into Kdenlive. Neither
Natron nor a simple LUT replaces an integrated live grading panel.

## Audio and stabilization

[Audacity](https://www.audacityteam.org/) connects through native audio **Edit Clip**.
[Gyroflow](https://gyroflow.xyz/) opens compatible source video from the Hub for
gyro-based stabilization. Work on duplicates or new output files; editing source
media in an external editor can affect every project referencing that source.
The Hub does not automatically render, replace timeline items or infer edit ranges.

## Built-in FFmpeg media tools (no extra apps)

The Hub's **Open media tools** window uses the ffmpeg Kdenlive already ships
(next to `kdenlive.exe`) or one on PATH — nothing is downloaded or bundled:

- **Measure loudness** — integrated LUFS, true peak and loudness range.
- **Normalize loudness** — Streaming −14, Podcast −16 or EBU R128 −23 LUFS
  presets rendered to a new `<name>_loudnorm.wav` (the Essential Sound
  loudness analogue). Import it beside the source clip.
- **Remove silences** — renders a trimmed copy (`<name>_trimmed.wav/.mkv`):
  the no-install rough-cut option. It is one rendered file, not an editable
  project; Auto-Editor below remains the editable-project route.
- **Scene chapters** — writes `<name>_chapters.srt` and `<name>_cuts.csv`
  beside the source for review and marker planning.
- **Denoise / dehum** — `afftdn` noise-floor presets (Light/Standard/Strong)
  plus optional 50 Hz or 60 Hz hum-notch harmonics, to a new `<name>_denoised.wav`.
- **Static reframe** — center crop or cropdetect crop (letterbox removal) to
  9:16, 1:1, 4:5 or 21:9, rendered to a new MKV. Motion-tracked reframing is
  not included.
- **Scene markers into project** — writes detected scene cuts as timeline
  guide markers into a new `<name>_marked.kdenlive` copy beside the project
  (Kdenlive Gen ≥1.1 sequence guides; legacy main_bin guides also supported).
  The source project is never modified.

Sources are never overwritten. These are whole-file round trips: no current
timeline selection, range or track routing is visible to them.

## Text and captions: correcting an older limitation

Kdenlive does have partial text-based editing. Its
[Speech Editor](https://docs.kdenlive.org/en/effects_and_filters/speech_to_text.html)
can recognize speech and insert selected source-transcript ranges into a timeline.
The Kremiere Captions and Graphics workspace now makes Speech Editor the initial tab, with Subtitles
beside it. Configure Whisper/Vosk and models through Kdenlive; they are not silently
installed by this patch. This is a source/pre-edit workflow, not transcript-driven
deletion across an already assembled sequence.

[Subtitle Edit](https://github.com/SubtitleEdit/subtitleedit) is an optional
installed companion for correcting/timing SRT/ASS/VTT files. The Hub opens supported
subtitle files; import corrected subtitles into Kdenlive. Its platform/package
requirements are those of Subtitle Edit, not requirements imposed on all Kremiere
users. Since v1.17.0 the Hub **Transcribe / captions panel** drives a
user-installed whisper.cpp `whisper-cli` plus a user-chosen model file: it
exports SRT captions, lists clickable segments/words with ffplay preview,
renders selected ranges, and writes transcript markers onto the bin clip in
a project copy. Nothing is downloaded or bundled; Kdenlive's own Speech
Editor remains the native source-transcript workflow.

Since v1.25.0 the Hub **Text to speech (Piper)** panel follows the
same user-supplied-binary pattern: choose a Piper executable and a voice
model (`.onnx`; its `.onnx.json` config is auto-detected or chosen
explicitly), type the text, and get a spoken WAV plus a JSON report,
tracked in the Job manager. No voice model is bundled or downloaded.

## Editable automatic rough cuts (v1.14.1)

Configure the separately installed **Auto-Editor CLI**. Choose a video/audio source
in the Hub, click **Create rough cut**, inspect the loudness threshold and speech
margin, then choose a destination folder. A unique job folder holds a new
`rough-cut.kdenlive`, `auto-editor.log` and `job.json`. The CLI is called with
`--export kdenlive`, separate arguments and `--no-open`. No existing project is
overwritten. Open the exported project separately and check the cuts, media paths,
frame rate and sync. This processes the whole source by loudness, not by meaning
or by the current timeline range. Older CLI builds can fail; inspect the log.

Closing the job window lets the external process continue. If the Hub exits too,
the recorded status may remain `running`; inspect the log/output manually. Export
success means a zero exit and an MLT XML root, not verified live Kdenlive loading.

## Multicam audio sync (v1.17.0)

The Hub **Multicam audio sync** window picks a reference clip and other
camera/audio files. Each file's first three minutes are decoded to 8 kHz mono
audio and cross-correlated (pure-standard-library FFT over a 10 ms RMS
envelope, then waveform refinement), reporting each clip's delay relative to
the reference plus a correlation coefficient. **Save offsets** writes
`<reference>_sync_offsets.csv/.json` beside the reference. **Apply slips to
project copy** (v1.18.0) instead writes a `*_synced.kdenlive` with each
clip's timeline entries slipped in source time by its delay (refusing slips
before source start or past source end); verify sync in Kdenlive before use.

## Media review (v1.19.0)

The Hub **Media review** window picks one source file and, optionally, an SRT
whose timings describe that same source. **Analyze** runs FFmpeg
`blackdetect` / `freezedetect` / `silencedetect` scans plus loudness
measurement and ffprobe stream metadata, without modifying the source or the
open project. QC events and SRT segments form one searchable review list
(all times are source-media times) with preview. **Save JSON report** writes
a new `<source>_review.json` beside the source (unique name; never
overwrites). This is a single-source review, not a project-wide index and
not timeline inspection.

## Dialogue ducking (v1.19.0)

The Hub **Dialogue ducking** window takes a music file and a dialogue file
aligned from the same start time (time zero). FFmpeg `sidechaincompress`
renders a new `<music>_ducked.wav` (defaults: −30 dBFS threshold, 8:1
ratio, 25 ms attack, 400 ms release; all four are adjustable in the window).
The dialogue is the compressor sidechain only — it is not mixed into the
output — and the render length is the music file's duration. Import the
result into Kdenlive explicitly; it creates no live track-volume keyframes
and does not follow later timeline edits or track routing.

## Music duration fit (v1.21.0)

The Hub **Fit music to duration** window takes a music file and a target
length in seconds: FFmpeg renders a new `<stem>_fit.wav` trimmed or
looped (`-stream_loop`) to the target with fade in/out (clamped to half
the cut), plus a `<stem>_fit.json` report. When `aubiotrack` is on PATH
(or beside ffmpeg), beat times snap the cut to the last beat at or
before the target (never below 80% of it); without it the fit is a plain
trim/loop. Loop points are source boundaries, not musical phrases —
real-music listening acceptance is pending. Render records a Job
manager job.

## RNNoise denoise (v1.21.0)

The Hub **RNNoise denoise** panel renders a denoised speech WAV via FFmpeg's
`arnndn` filter. The user supplies a `.rnnn` model file (the whisper model's
pattern; no model is bundled or downloaded), and the FFmpeg build must
include librnnoise — builds without the filter get a clear error. Mix is
adjustable (-1...1, default 1). Output is a new `<stem>_denoised.wav` plus a
`<stem>_denoise.json` report, recorded as a Job manager job; import it
explicitly. Verified end-to-end in a Linux container with a downloaded
`std.rnnn` model (noise-only segment RMS 2319 -> 34 on generated media);
the generated-media test runs when the filter and
`KREMIERE_RNNOISE_MODEL` are present.


## Media kernel CLI (v1.22.0)

`media_kernel.py` is the headless kernel the Hub drives as a background
process (the BeeModel-style split: kernel CLI + GUI front-end):
`python -m media_kernel slowmo SOURCE --factor 2` in source mode, or
`launcher --kernel slowmo ...` in the packaged launcher (intercepted
before GUI startup). Commands: `slowmo` (FFmpeg `minterpolate`
optical-flow retime, pitch-preserved `atempo`, per-build `vsb`/`vsbmc`
option probe; encoding modes are ffprobe source-bitrate preservation,
explicit `--video-bitrate` bits/s, or `--crf` quality, mutually
exclusive), `stabilize` (two-pass `vidstabdetect`/`vidstabtransform`,
smoothing 0..300), `trackreframe` (pure-Python template tracking of the
first frame's center subject at a 256px work width, smoothed and clamped
centers, full-res crop render at the target `--ratio` W:H), `clog3`
(Canon C-Log 3 (C-Gamut) to Rec.709 via the user's Canon `.cube` LUT and
FFmpeg `lut3d`; LUTs are user-supplied, never bundled), `grade`
(DaVinci-style parametric primaries — lift/gamma/gain curve, exposure/
contrast/saturation, temperature — warm/cool/vivid/muted presets; no
LUT), and `lowerthird` (animated GC: name/title lines on a bar with an
accent strip — fade, slide-left, slide-up, pop or static presets,
burned in via drawbox/drawtext on a transparent overlay), and
`proxy` (Optimised-Media scaled copy by `--scale` or `--width`;
encoder auto = first hardware H.264 encoder present else libx264,
hardware modes use a derived bitrate, libx264 uses CRF). A diagnostic
`doctor` command reports the FFmpeg version and
ffprobe sibling, per-command filter readiness, the `vsb`/`vsbmc`
spelling, `libx264` and the hardware encoders present in the build
(NVENC/QSV/AMF/VideoToolbox/VA-API), and the RNNoise model env; it
exits nonzero when FFmpeg itself is missing. `transition A B` joins
two clips with a named transition — dissolve, wipe-left/right/up/down,
slide-left/right/up/down, glitch (pixelize xfade plus `rgbashift`+noise
enabled only inside the transition window) or hardcut — acrossfading
audio when both clips carry it; the second clip is normalized to the
first clip's size/fps and the offset defaults to the end of the first
clip minus the duration. `lowerthird SOURCE --name NAME` burns an
animated lower third (preset, position, `--start`/`--duration` window
validated to fit the source; `--font`/`--accent` optional). Each render
(slow-mo, stabilization, tracked reframe, `clog3`, grade, transition,
lower third, proxy) writes a new `<stem>_slowmo.mkv` /
`<stem>_stabilized.mkv` / `<stem>_reframed.mkv` / `<stem>_709.mkv` /
`<stem>_graded.mkv` / `<stem>_transition.mkv` / `<stem>_lowerthird.mkv` /
`<stem>_proxy.mkv` beside the source plus a JSON
report, prints the report as one JSON line on stdout, and exits
nonzero with a clear error when the FFmpeg build lacks the filter.
Every render report records an immutable `source_revision` (size,
modification time and duration of the exact source rendered) and a
post-render `verification` (output probed: video stream present and
duration within tolerance of the expectation; a mismatch fails the
job instead of reporting success). Reports are written atomically
(temp sibling + replace), so a crash never leaves truncated JSON.
video**, **Tracked reframe**, **Canon C-Log 3 to Rec.709**,
**Parametric grade**, **Transitions**, **Lower third**,
**Optimised Media proxy**) spawn the kernel under Job manager records
(`media-kernel-slowmo`, `media-kernel-stabilize`,
`media-kernel-trackreframe`, `media-kernel-clog3`, `media-kernel-grade`,
`media-kernel-transition`, `media-kernel-lowerthird`,
`media-kernel-proxy`)
and stream output to the job log; the
transforms file is deleted after stabilization. Sources and the timeline
are never modified; import results explicitly. Generated-media tests pass
on Windows and in a Linux container (real-footage quality acceptance
pending). The same Windows filter-quoting fix (forward slashes, escaped
colons) was applied to the RNNoise `arnndn` model option.

### MCP server
`mcp_server.py` (stdlib only, NDJSON over stdio) wraps the same kernel
for MCP hosts: `initialize`/`tools/list`/`ping`/`tools/call`, one typed
tool per command (`media_kernel_doctor`, `media_kernel_slowmo`,
`media_kernel_stabilize`, `media_kernel_trackreframe`,
`media_kernel_canon_log3`, `media_kernel_grade`,
`media_kernel_transition`, `media_kernel_lowerthird`,
`media_kernel_proxy`, `media_kernel_job_status`). Each call spawns the kernel and returns its JSON
report as content plus `structuredContent`; argument/validation
failures come back as `isError` tool results and unknown tools/methods
as JSON-RPC errors. Point an MCP host at the packaged launcher
(`--mcp`) or, from a source checkout, at `python mcp_server.py` with
the repo as working directory:

```json
{"mcpServers":{"kremiere-media-kernel":{"command":"<kremiere-launcher>","args":["--mcp"]}}}
```

Renders are synchronous by default. With ``background=true`` (any render
tool) the call returns a ``job_id`` immediately and the render
continues in a worker thread; poll ``media_kernel_job_status`` until
``succeeded`` (kernel report merged into the payload) or ``failed``
(error message, ``isError``). Since v1.26.0 the job records persist
to a JSON job store (``KREMIERE_MCP_JOBS`` or a tempdir default), so
status survives a server restart; a job still ``running`` when the
server died reports as ``interrupted``.

## Transcript cleanup (v1.20.0)

The Hub **Transcript cleanup** panel takes a media file plus an SRT
(same-stem `.srt` beside the media by default). It proposes cuts for
filler-only segments — word-level when segments carry word timings — and
pauses at or over the threshold (default 0.8 s), previews each cut, and
renders a new `<stem>_cleaned` copy plus a `<stem>_cleanup.json` cut
report, reusing the silence-trim renderer, or exports the same keep
ranges as an editable `<stem>_cleaned.otio` timeline (OTIO Timeline.1,
V1/A1 tracks as probed, frame-accurate external-reference clips; live
Kdenlive OTIO import acceptance pending). "Like" is never treated as a
filler. The render path is a rendered copy, not a timeline edit; import
results explicitly. Analyze, render and OTIO export record Job manager
jobs.


## Durable job records (v1.20.0)

The Hub **Job manager** lists durable records (`<id>.json` + `<id>.log`) kept
in the Hub state directory's `jobs/` folder: kind, command, source, output,
status, timestamps, return code, progress detail and log path. Records
survive a Hub restart; anything left `queued`/`running` by a closed Hub is
marked `interrupted` on next open (inspect the log/output, then re-run).
Cancel works only for jobs running in the current Hub session. **Open
output folder** only opens the folder — import results into Kdenlive
explicitly. Melt renders started from the Hub render queue are recorded this
way (their `.log` stays beside the output). Media review analyses,
dialogue-ducking renders and media-index builds record manual multi-step
jobs (per-file lines in the index log; the media-review record gains its
output path when the JSON report is saved). Other Hub tools keep their
existing per-tool records for now (rough-cut `job.json`); multicam sync
also records a job (its CSV/JSON outputs stay per-tool files).
Media-tools actions and transcribe/range-render/project-marker jobs
record through their panels' shared thread helpers the same way.

## Project media search (v1.20.0)

The Hub **Project media search** window indexes every media file directly in
one chosen folder (non-recursive): each file gets the Media review QC
(black/frozen/silence, loudness) plus transcript ranges from an SRT with the
same stem beside it, matched automatically. A file that fails analysis is
recorded in the index's error list and does not stop the others. Search
covers all files at once (every term must match) with preview per hit; all
times are source-media times. **Save index JSON** writes a unique
`media_index.json` in the folder; **Load index JSON** reopens a snapshot.
**Save index SQLite** writes a unique `media_index.db` (meta/sources/
ranges/errors tables) holding the same snapshot, **Load index SQLite**
reopens it, and `search_index_sqlite` queries a saved database directly
(all terms, case-insensitive, LIKE-escaped). Rebuild after media/SRT
changes — the index does not watch folders, inspect the open timeline,
or use visual AI.

## Boundaries

- Calls are source-file round trips, not access to Kdenlive's selected timeline
  range, current effects, proxy state or unsaved sequence. The exception is
  marker writing, which edits a copy of the project XML — never the original
  project or media.
- Missing programs are shown with website links; there is no silent installer.
- Unsupported media types open a tool without pretending it can load that file.
- Flatpak Kdenlive uses sandbox-specific/hardcoded external-app behavior. The native
  bridge is intended for native packages/AppImages; Flatpak is not certified here.
- The configuration wiring and argument handling are tested with fake installations.
  Real companion-tool rendering and live Kdenlive dispatch still require acceptance
  tests on installed software.

No companion code or binaries are redistributed. Glaxnimate, Inkscape, Audacity,
Gyroflow, Natron, Subtitle Edit and Auto-Editor retain their own licenses.
LUTCalc is a linked color-tool reference; its code is not redistributed. Follow each upstream
project's license when obtaining or redistributing it independently.

Frozen launches restore host library search paths before starting Kdenlive or a
companion (and then restore the launcher's own Windows DLL context). This follows
[PyInstaller's external-program guidance](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#launching-external-programs-from-the-frozen-application)
to avoid leaking bundled Tk/Python libraries into unrelated Qt/media programs.
