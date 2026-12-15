# Kremiere

A reversible workspace and workflow pack for **Kdenlive**, built for editors
arriving from Adobe Premiere Pro. **The requirement is 1:1 Premiere Pro GUI,
UI and UX:** appearance, layout, controls and editing interactions. The
user-confirmed reference is **Premiere Pro 26, Darkest, Editing workspace**.

The current v1.55.0 patcher implements part of that requirement;
The current v1.56.0 patcher implements part of that requirement;
full 1:1 parity is **not achieved**. Native Kdenlive UI changes are in scope
where configuration cannot produce the required result. See the
[visual and interaction acceptance contract](docs/APPEARANCE.md#11-gui-ui-and-ux-requirement).
Independent project; no Adobe branding or proprietary application resources
are included.

**[Download Windows and Linux releases](https://github.com/rufl/KREMIERE/releases)** ·
[Launcher guide](docs/LAUNCHER.md) · [Companion workflows](docs/COMPANIONS.md) ·
[Remaining gaps and mitigations](docs/WORKFLOW_GAPS.md) · [History and credits](docs/HISTORY.md)

## Start editing

1. Install stable **Kdenlive 26.08 or newer**, run it once, then close it.
2. Download the package for your operating system from Releases.
3. Open **Kremiere Launcher**. Detect or browse to Kdenlive, pick your workspace
   and reference screen size, then inspect **Preview changes**.
4. Choose **Back up & patch**. Open Kdenlive when it completes.
5. Close Kdenlive and choose **Unpatch / restore settings** whenever needed.

### Windows x86_64

Open the standalone `Kremiere-Launcher-…-windows-x86_64.exe`, or extract the ZIP
and run `kremiere-launcher.exe`. No Python installation or administrator access
is required. Full installation copy is selected by default; settings backup is
always performed. Unrecognized installation folders can use settings-only backup.
The executable is unsigned; release checksums are provided separately.

### Linux x86_64

Extract the `.tar.gz` into a permanent folder and run `./kremiere-launcher`.
The binary targets glibc-based desktop distributions equivalent to Ubuntu 22.04+
(glibc 2.35+), with X11 or XWayland available. Python is bundled. Native Kdenlive
packages and browsed AppImages are supported targets; AppImages must already be
executable. Flatpak host/sandbox bridging is not certified in this release.

Settings-only backup is the Linux default: the launcher does not copy `/usr`.
For an application-menu entry, run `./kremiere-launcher --install-desktop` after
choosing a permanent extraction directory. This writes only a user-local desktop
entry. Re-run it if the folder moves. Musl/Alpine, ARM and macOS binaries are not
provided in this release.

## Included

- **Six workspaces:** Editing, Assembly, Effects, Color, Audio and Captions
  and Graphics. Editing groups Source/Effect Controls/Scopes together, keeps
  Program beside them and puts bins/timeline/mixer below. Color maximizes the
  Program monitor (66%) with a controls rail in the top zone and a
  full-width bottom strip.
- **Real settings handling:** settings file and layout/data paths are separate.
  The selected workspace is requested through Kdenlive's native startup setting.
- **Reversible patching:** exact settings snapshots, optional installation copy,
  integrity checks, transaction recovery, and a safety snapshot before unpatch.
- **Familiar shortcuts:** verified native action IDs are remapped only when
  present. Existing custom commands and menus are preserved.
- **Companion workflows:** optional Glaxnimate, Inkscape and Audacity connections
  use Kdenlive's native commands. Video **Edit Clip** can open the bundled
  Workflow Hub, with optional Gyroflow, Natron and Subtitle Edit launch buttons.
  The Hub includes task recipes, an editable SVG lower-third generator and an
  optional Auto-Editor CLI action that exports a separate editable rough-cut project.
  Existing external-editor choices are preserved unless replacement is selected.
- **FFmpeg media tools (no extra installs):** the Hub reuses the ffmpeg Kdenlive
  ships to measure/normalize loudness (LUFS presets), render a silence-trimmed
  copy, denoise/dehum audio, statically reframe to 9:16/1:1/4:5, write
  scene-chapter files, and put scene cuts as timeline markers into a copy of
  your project. New files only; import results into the bin.
- **Transcribe panel + multicam sync:** drive your own whisper.cpp binary/model
  for clickable transcripts, SRT captions, range renders and clip markers; sync
  multicam clips by audio cross-correlation, save offset reports, or apply the
  delays as source slips directly in a project copy (`*_synced.kdenlive`).
- **Color presets, render queue, B-roll:** original lift/gamma/gain presets
  written as Kdenlive's native effect into a project copy (`*_graded.kdenlive`,
  with ffmpeg signalstats frame readback); a background melt render queue for
  projects/media (Hub-started renders recorded in the durable Job manager:
  status, log, cancel, Reveal output and Copy output path); and B-roll suggestions from scene cuts + transcript keywords.
- **Media review:** source-based QC for black/frozen frames, silence and
  loudness, with searchable ranges from a matching SRT, previews, and a
  timecoded JSON report. It reads source media without changing the open
  Kdenlive timeline.
- **Project media search:** index a whole folder of sources (QC +
  same-stem SRTs auto-matched) and search ranges across files with preview;
  saved as a JSON snapshot or SQLite index to rebuild after media changes.
- **Dialogue ducking:** select music and dialogue stems aligned from time
  zero; FFmpeg renders a new music-only WAV with sidechain compression.
  Import the result explicitly. The Hub does not read timeline tracks.
- **Music duration fit:** trim or loop a music file to a target length with
  fade in/out, optionally snapping the cut to the last aubiotrack beat at
  or before the target (plain trim/loop without it); renders a new
  `<stem>_fit.wav` plus a JSON fit report. Loop points are not musical
  phrases; real-music listening acceptance is pending.
- **RNNoise denoise:** speech cleanup via FFmpeg's `arnndn` filter with a
  user-supplied `.rnnn` model (not bundled); builds without librnnoise
  report the missing filter instead of failing silently.
- **Text to speech (Piper):** speak typed text to a WAV with your own
  `piper` binary + voice `.onnx` model (config auto-detected or explicit);
  length scale 0.1-10, JSON report, Job manager registration. Nothing
  bundled or downloaded; real-voice listening acceptance pending.
- **Media kernel CLI:** headless background tool (`media_kernel.py`, also
  `launcher --kernel ...` packaged) with optical-flow slow-mo
  (`minterpolate`, per-build `vsb`/`vsbmc` probe; source-bitrate
  preservation, explicit bitrate target, or CRF quality mode), two-pass
  vidstab stabilization, tracked reframe (template-tracked crop following a
  center-starting subject), parametric DaVinci-style grade without LUT
  dependence, Canon C-Log 3 to Rec.709 conversion via the user's
  `.cube` LUT, named transitions between two clips (dissolve,
  wipes/slides, glitch, hardcut), animated lower thirds with
  ready-made presets (fade/slide/pop), and Optimised-Media proxy
  copies (scaled; hardware encoder when doctor approves). An stdlib MCP
  server (`mcp_server.py`, launcher `--mcp`) exposes the same commands
  as typed tools to MCP hosts. Hub panels
  spawn it as durable Job manager jobs, outputs are new files plus
  JSON reports. A `doctor`
  command probes the build per command (filters, vsb spelling,
  encoders including hardware), and every render report carries a
  post-render verification plus an immutable source revision.
  Real-footage quality acceptance pending.
- **Transcript cleanup:** from a matching SRT, propose filler-only segments
  (word-level when timings exist) and long pauses, preview each cut, and
render a cleaned copy plus a `<stem>_cleanup.json` cut report, or export
the same keep ranges as an editable `<stem>_cleaned.otio` timeline
(OTIO interchange; live Kdenlive import acceptance pending). A rendered
copy only on the render path - not a timeline edit.
- **Small creative LUT builder:** export an original `.cube` look from exposure,
  contrast, saturation and warm-tint controls; apply it with native Apply LUT.
  It is a display-referred creative transform, not log/HDR color management.
- **Native transcript workflow:** Captions and Graphics opens Speech Editor
  first. Kdenlive can build source ranges from a transcript after configuring
  Whisper/Vosk models.
- **Update notices:** official KDE/GitHub checks on startup, manually and every
  24 hours while open; changed Kdenlive executables are detected too.
- **Licensed appearance:** Source Sans 3 in the Windows launcher; optional
  native Breeze icons and an original dark skin ("Kremiere Dark" KDE color
  scheme, timeline clip colors, monitor surround) in Kdenlive. No proprietary
  Adobe Clean or extracted icons.

No companion applications or speech models are silently installed. External
workflows open source media, not timeline state. Save a new output and import it
back when a tool has no native round-trip format.

## What is actually covered

| Area | Available | Boundary |
|---|---|---|
| Workspace positions | Generated KDDockWidgets layouts and startup setting, live-launched on Kdenlive 26.08.3 (Windows) | Native minimum sizes/DPI and multi-size behavior can still change the result |
| Color | Native effects/scopes, Apply LUT, bundled LUT builder, original lift/gamma/gain presets and project-copy LUT injection (native Apply LUT effect, user .cube) into a project copy, optional Natron | No live Lumetri-style panel replica, masks, or automatic HDR/log pipeline |
| Titles/motion | Native titles, editable SVG generator/Inkscape, Glaxnimate `.rawr` integration | No `.mogrt`, Essential Graphics or Dynamic Link compatibility |
| Text editing | Native Speech Editor inserts selected source-transcript ranges; Hub transcribe panel (user whisper.cpp binary/model) exports SRT, previews transcript ranges and writes clip markers | Models must be configured/supplied; not sequence-wide text deletion |
| Rough cuts | Optional Auto-Editor CLI exports a new `.kdenlive` project; built-in silence-trim render needs no extra install | Whole-source loudness/silence cuts; installed CLI/project acceptance still pending |
| Audio tools | Loudness measure/normalize (LUFS presets), afftdn denoise with 50/60 Hz hum notches, user-model RNNoise, Piper TTS voiceover WAV, and dialogue-triggered ducking of a separate music stem | Rendered WAV copies, no timeline-track automation; TTS/RNNoise need user binaries/models |
| Markers and sync | Scene cuts as timeline guides in a project copy; multicam delays applied as source slips in a project copy (CSV/JSON reports retained) | Copy-project only; verify sync in Kdenlive before use |
| Source media QC / search | Hub media review: black/frozen/silence scans, loudness, searchable SRT ranges with preview, JSON report; folder-wide media index with cross-file search | Source-media times; folder index is a snapshot (rebuild after changes); no timeline inspection |
| Source / Program | Kdenlive Clip / Project Monitor | Independent native widgets and behavior |
| Menu/theme overlays | Original configuration/reference files; KDE color scheme verified live in Kdenlive 26.08.3 | Custom-painted surfaces (timeline ruler/playhead, monitor overlays) are not recolorable via config |
Release validation | 289 unit tests; native CI release builds on both OSes (v1.27.0) | Not a side-by-side Premiere test or a certification of native Kdenlive integration

See the [capability map and prioritized integration work](docs/WORKFLOW_GAPS.md) for
color, graphics, transcript editing, audio, stabilization and interchange.

## Roadmap

```mermaid
flowchart LR
    A[Reversible launcher] --> B[Image-grounded workspaces]
    B --> C[Native companion connections]
    C --> D[Windows and Linux packages]
    D --> G[FFmpeg media tools, transcribe panel, project markers, multicam sync, color presets, render queue, media review, dialogue ducking, text to speech]
    G --> E[Real-media/live acceptance]
    G --> F[1:1 native UI and interaction work]
    F --> H[Paired visual and task acceptance]
    classDef done fill:#1f6f43,color:#fff,stroke:none
    classDef next fill:#9c6c11,color:#fff,stroke:none
    class A,B,C,D,G done
    class E,F,H next
```

The current priority is the 1:1 Editing interface workstream; the diagram also
records previously shipped workflow tools. Config coverage and successful media
renders do not establish visual or interaction parity. See
[roadmap](docs/ROADMAP.md), [image evidence](docs/VISUAL_REVIEW.md),
[creative-pack review](docs/CREATIVE_PACK_REVIEW.md) and
[font/icon assessment](docs/APPEARANCE.md).

## Source and builds

Python 3.13 with Tcl/Tk is used for release builds. Runtime code uses the standard
library. From source: `python launcher.py`; diagnostics include `--status`,
`--verify-ui`, `--verify-workflows` and `--check-updates` with optional
`--output report.json`.

```console
python -m pip install PyInstaller==6.22.3
python -m unittest discover -s tests -v
python tools/build_release.py
```

On headless Linux, install Tcl/Tk/Xvfb and prefix tests/builds with `xvfb-run -a`.
`build_exe.bat` remains a Windows convenience script. The GitHub Actions workflow
builds and smoke-tests each OS natively; PyInstaller is not used as a cross-compiler.

The lower-level CLI `patcher.py`/`kremiere` remains available for explicitly chosen
config profiles. Use the launcher for real native settings/data path handling;
restore launcher backups with the launcher and CLI backups with the CLI.

## License and credits

Kremiere code and original assets: MIT. Bundled Source Sans 3: SIL OFL 1.1 with
its original notices and license, accessible in the launcher. Bundled runtime
notices are included under `licenses/` in packages and in the Licenses dialog. Companion tools
retain their own licenses and are installed separately. Inspirations include
Premiere's functional conventions, FilmCraft, PhotoGIMP, Blender's Industry
Compatible keymap and Bforartists; no implementation/assets from those packs
were copied. See [NOTICE](NOTICE.md) and [full credits/history](docs/HISTORY.md).
