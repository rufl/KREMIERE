# History, versions, inspirations, and credits

Canonical record of what KREMIERE is, how it evolved version by version,
which public projects inspired which parts, and who to credit. Companion
docs: `../README.md` (usage + graphical roadmap), `ROADMAP.md`
(completion by phase, pending items), `PARITY.md` (FilmCraft aims →
KREMIERE status), `../NOTICE.md` (legal basis). If this file and the
code disagree, the code wins — please open an issue.

## What KREMIERE is

A zero-dependency Python (stdlib only) **configuration patcher** that
restructures Kdenlive's user-level config so its menus, keyboard shortcuts,
workspace layouts, and theme follow Adobe Premiere Pro conventions:
menu order, panel positions, and single-key tools an editor's hands
already know. It writes only user config (KXMLGUI `menubar.xml`,
`kdenliverc` `[Shortcuts]`, `shortcuts.xml`, layout JSON, `.kxmltheme`
palettes) — no binaries, no resource edits, no Kdenlive code changes.
Idempotent, atomic writes, timestamped backups before every change,
one-command rollback/uninstall. Shipped as `patcher.py` plus a standalone
Windows exe built with PyInstaller (`build_exe.bat`) for users without
Python.

KREMIERE is **not** a video editor and contains no engine: Kdenlive (via
MLT) does all editing/rendering. KREMIERE is unaffiliated with Adobe,
KDE, or FilmCraft — see `../NOTICE.md`.

## Origin

Work began 2026-12-10 as a scratch prototype (detect/backup/apply/
verify/rollback over Kdenlive config folders). Because the primary
checkout had permission problems, development happened in an `ovnfs`
staging checkout and was published to
[github.com/rufl/KREMIERE](https://github.com/rufl/KREMIERE) on
2026-12-11 with the full commit history intact.

## Version history

Versions are the `PATCHER_VERSION` string in `patcher.py`. One round of
work per minor version; dates are commit dates.

| Version | Commit | Date | What landed |
|---|---|---|---|
| (pre-1.0) | `3c5dde6` | 2026-12-10 | Empty initial commit: "KREMIERE Premiere Pro Kdenlive Skin and Patcher" |
| (pre-1.0) | `40a7370` | 2026-12-11 | First working prototype: syntax fixes, cross-platform config detection (`%LOCALAPPDATA%\kdenlive`, `kxmlgui5`), basic KXMLGUI + theme patching |
| 1.1.0 | `13d803a` | 2026-12-11 | Real KXMLGUI merge (parse + insert + reorder, preserve foreign nodes), Premiere shortcut/layout/theme definitions, `--config-dir`/`--kxmlgui-dir` overrides, unittest suite, PyInstaller exe build |
| 1.2.0 | `ff99f24` | 2026-12-11 | Malformed-config guards, fresh-install menubar authoring, orphan-backup handling in rollback, `backups` listing + prune, `uninstall` command |
| 1.3.0 | `61e08cf` | 2026-12-11 | Atomic writes (temp file + replace), `shortcuts.xml` key creation, backup manifest gate, legacy layout detection/warnings |
| 1.4.0 | `43572aa` | 2026-12-11 | FilmCraft-parity round 1: 5 Premiere workspaces (Assembly/Editing/Effects/Color/Audio) with panel geometry + Kdenlive dock mapping, tool keys Q/W ripple, E extend, Ctrl+K add-edit, `NOTICE.md` legal basis |
| 1.5.0 | `a0f3974` | 2026-12-11 | FilmCraft keyboard/monitor parity: shortcut map grown to the 77-entry gated set (J/K/L, nudge/slip, `]`/`[` gain, trim keys), monitor display options, splitter ratios, 6th workspace (Text) |
| 1.6.0 | `d9e2a51` | 2026-12-11 | Light theme variant (`premiere_light`), project panel view options (list/icon/freeform, hover scrub), `--json` machine-readable output for `detect`/`verify`/`backups`, `docs/PARITY.md` created |
| 1.7.0 | `b3c2afc` | 2026-12-11 | `kremiere parity [--min N]` measurement command (FilmCraft G7 translated), effect-controls + transition options, monitor Button Editor flag, middle-mouse pan flag, project-view options per workspace |
| 1.8.0 | `6ba4959` | 2026-12-11 | Timecode/time-unit display options (timecode/frames/audio samples, drop-frame auto) and export preview/mode options (reduced-res preview, frame stepping, range navigation, match-source) in every layout, from FilmCraft's roadmap items |
| 1.9.0 | `6d2fd1b` | 2026-12-11 | Ecosystem round: third `premiere_black` palette, square timeline clip corners, workspace reset/lock options, Source/Program → Clip/Project Monitor mapping correction (per Kdenlive 26.08 manual), ecosystem survey in `PARITY.md` |
| 1.10.0 | `4c6715d` | 2026-12-11 | **Real Kdenlive dock layouts**: generated `*_kddock.json` for all 6 workspaces in Kdenlive's actual Manage Layouts format (KDDockWidgets serialization v3, widget uniqueNames and schema per upstream KDE/kdenlive `data/layouts/editing.json`); scopes widgets (waveform/vectorscope/RGB parade/histogram) now placed in Color; `verify` +6 checks, `parity` workspaces scored over 12 files. Published to GitHub the same day |

Earlier rounds (1.4–1.8) systematically mined FilmCraft's published
docs — `ui-parity.md`, `keyboard.md`, `monitors.md`,
`target-app-parity.md`, `gaps.md` (G1–G20), and `roadmap.md` — and
translated every config-layer-translatable item; engine items
(codecs, GPU compositor, interchange formats) were recorded as n/a in
`PARITY.md` rather than faked. Round 9 surveyed other Premiere-like
projects (below). Round 10 fixed the biggest structural gap: the
documented layout JSONs alone don't move Kdenlive docks — the
`*_kddock.json` files do (load in a live Kdenlive still to be verified
by a user with an install; structurally diffed against upstream).

## Inspirations and sources consulted

Only public documentation and functional conventions were consulted;
no code, assets, text, logos, or screenshots were copied from any
project (see `../NOTICE.md`). Ideas taken, with provenance:

- **Adobe Premiere Pro** (target conventions): menu order
  (File/Edit/Clip/Sequence/Markers/Graphics/View/Window/Help),
  workspace names and panel positions, keyboard conventions
  (I/O in/out, `,`/`.` frame step, J/K/L shuttle, V/C/H/Z tools),
  monitor/timeline display options, brightness-range theming.
  Adobe, Premiere Pro, and related marks belong to Adobe Inc.;
  KREMIERE uses the names nominatively only.
- **FilmCraft** ([storytold/filmcraft](https://github.com/storytold/filmcraft),
  and its forks filmcraft-desktop / artcraft-android): a clean-room
  Premiere Pro reimplementation whose published parity docs (menus
  ~92%, keyboard ~90%, UI/UX ~60% ready; gap list G1–G20; roadmap
  M0–M16) supplied the *checklist of aims* KREMIERE translates to the
  config layer — workspaces, keyboard preset, monitor options, exact
  time formats, export preview navigation, measured-parity tooling.
  Goals only; no FilmCraft code or text in this repo.
- **Wabcut** ([sorsama/wabcut](https://github.com/sorsama/wabcut)):
  Qt6 NLE built on Premiere shortcuts; its `docs/premiere-parity.md`
  (109 feature areas) independently confirms the same menu order and
  workspace keys KREMIERE uses. Adopted from it: the *square timeline
  clip corners* appearance option and workspace Reset/Save/Lock
  concepts (→ `workspace_options`). Its engine features (auditions,
  track groups, background render) are n/a at the config layer.
- **CakeDev4k/premiere-pro-theme**: a Windhawk mod that recolors
  Premiere itself with a choice of very dark palettes. The
  multiple-dark-palettes idea → KREMIERE's third `premiere_black`
  overlay. (KREMIERE writes Kdenlive config; it does not modify any
  Adobe binary.)
- **Community Kdenlive shortcut presets** (e.g. zahntron's
  DaVinci-Resolve-for-Kdenlive,
  [github.com/zahntron/Davinci-Resolve-Shortcuts-for-Kdenlive](https://github.com/zahntron/Davinci-Resolve-Shortcuts-for-Kdenlive)):
  precedent for the gated-remap rule KREMIERE follows — only remap
  actions that already exist in the user's config, never invent ids.
- **KDE Kdenlive upstream** ([github.com/KDE/kdenlive](https://github.com/KDE/kdenlive)
  and the 26.08 manual's "Customizing the Interface" chapter): the
  ground truth for config formats — `kdenliverc` `[Shortcuts]`,
  KXMLGUI menubar structure, Manage Layouts export format
  (`layoutcollection.cpp`), KDDockWidgets serialization v3, and the
  24 dock widget uniqueNames used in `*_kddock.json`. Format facts
  and functional names only; Kdenlive itself is GPL-licensed and is
  a runtime dependency of users, not part of this repo.
- **Surveyed and rejected**: Olive (olive-editor) — different UI
  direction, nothing transferable to a config patcher; Velo / Kadro —
  modern non-Premiere UX, nothing transferable; FilmCraft forks —
  same upstream docs already mined, no new surface.

## Credits

- **KREMIERE** — written by the repository owner
  ([rufl](https://github.com/rufl)) with AI-assisted development,
  2026-12-10/11. All code, layout data, and theme values in this repo
  are original work under the repo's license terms.
- **Kdenlive / KDE Project / MLT / Qt / KDDockWidgets** — the editor,
  engine, GUI toolkit, and docking library KREMIERE configures.
  Kdenlive is free software (GPL); thank you to its contributors.
- **Adobe Inc.** — Premiere Pro's functional conventions (menu names,
  panel layout ideas, key bindings) are the interoperability target.
  Trademarks belong to Adobe; no affiliation or endorsement implied.
- **FilmCraft / ArtCraft** (storytold et al.) — published clean-room
  parity documentation that supplied the aims checklist translated
  here. No code or text copied.
- **Wabcut** (sorsama) — independent Premiere-parity effort whose
  public parity doc corroborated menu/workspace conventions and
  contributed the square-corners and workspace-lock ideas above.
- **CakeDev4k** — premiere-pro-theme palettes idea (third dark theme).
- **zahntron** — DaVinci-Resolve-for-Kdenlive shortcut preset;
  precedent for gated remapping of existing actions.
- **Python Software Foundation** — Python standard library only; no
  third-party runtime dependencies.
- **PyInstaller** — build-time only, used by `build_exe.bat` to
  produce the standalone Windows exe; not bundled source.

## Current state (v1.10.0)

- `patcher.py` (~970 lines, stdlib only): commands `detect`, `backup`,
  `apply`, `verify`, `rollback`/`uninstall`, `backups`, `parity`;
  all with `--json` where scripting-relevant, `--dry-run`,
  `--force`, `--config-dir`, `--kxmlgui-dir`
- 77 gated Premiere shortcut remaps, 9 Premiere-order menus merged
  into KXMLGUI (existing `ContextMenu` nodes preserved)
- 6 documented workspaces + 6 real `*_kddock.json` dock layouts
  (Assembly/Editing/Effects/Color/Audio/Text)
- 3 theme overlays: `premiere_dark`, `premiere_light`, `premiere_black`
- 20 unittests (`tests/test_patcher.py`); full apply→verify→rollback
  cycle covered on temp configs
- Known unverified item: loading `*_kddock.json` in a live Kdenlive
  install (structurally validated against upstream, not yet run
  in-app); documented hard limits (no Lumetri/Essential-Graphics/
  text-based editing equivalents) are recorded per-layout in
  `unmapped_panels` and in `PARITY.md`

## v1.11.0 — 2026-12-11 (working changes)

Revisited FilmCraft, Wabcut, CakeDev4k's theme project, Olive and Adobe's public
workspace docs. Editing gains bottom-left Project bin, center timeline and right
mixer; Color/Audio retain bins. Five source-grounded native display preferences
replace part of the previously descriptive options. Dock verification now checks
widget uniqueness/coverage and frame/tree references; coverage output identifies
its measurement limits. No external code/assets copied. See REFINEMENTS.md for
sources, credits, remaining work and legal limitations. Live Kdenlive validation
and theme activation remain open.

Review correction: Velo currently documents a Premiere-style layout; the earlier
blanket rejection as non-Premiere is superseded by docs/REFINEMENTS.md.

Validation: 25/25 tests; rebuilt dist/kremiere.exe; frozen apply/verify (17/17)/
JSON verify/rollback smoke passed. Changes are local and not published yet.

## v1.12.0 — 2026-12-11 (working changes)

Inspected public Premiere interface images from Adobe, University of Wisconsin
and Iowa State. Editing now has two broad upper monitor groups with Effect Stack
tabbed alongside Source. Classic Color gains a full-height right controls rail.
Corrected parent-relative splitter offsets; validation rejects split overlaps and
incomplete extents. Added `apply --screen-size WIDTHxHEIGHT` for all six layouts;
default reference is 1920x1080 rather than 1920x1200. Source images are linked,
not redistributed. See VISUAL_REVIEW.md for image-specific findings and limits.
31 tests pass, including five screen sizes. Live Kdenlive validation remains open.

Rebuilt dist/kremiere.exe for v1.12. Frozen 1366x768 apply/reapply, JSON verify
17/17 and exact rollback smoke passed. Changes remain local and unpushed.

## v1.13.0 — 2026-12-11 (working changes)

Added the native launcher (`launcher.py`, `launcher_core.py`) with installed/
portable detection, real settings/data path separation, optional full installation
copy enabled by default, hashed per-file snapshots, persistent original baseline,
transaction recovery and unpatch with a pre-restore safety snapshot. A native
startup-layout key, verified against Kdenlive 26.08.3, requests Kremiere Editing.
Kdenlive-running checks, an OS operation lock and executable-identity checks
protect the patch/restore flow. Startup/manual/24-hour-while-open update checks
use official KDE/GitHub sources; a missing GitHub release falls back to parsing
only the public source version. No update binaries are automatically installed.

Bundled unchanged Source Sans 3 under OFL with provenance and a readable UI
license. Added native Breeze selection and a source-backed assessment of public
Spectrum workflow icons (Apache 2.0), Lucide and Material alternatives; no icon
pack is redistributed. Build script now produces CLI and windowed launcher.
57 tests pass including rollback, simulated write failures, update-feed failures,
font integrity and GUI initialization. See LAUNCHER.md and APPEARANCE.md. Real
installed-Kdenlive integration remains unverified. Local work is not published.

Packaged validation (v1.13): standalone GUI diagnostic initialized Source Sans 3
and found its license; frozen status/update checks passed against live official
feeds; frozen CLI apply/verify/rollback passed on a disposable config. The GUI
patch/unpatch callback cycle also passed against a fake installation in tests.

## v1.14.0 — 2026-12-11 — Companion Workflows preview

Studied PhotoGIMP, Blender Industry Compatible defaults and Bforartists. Added
workspace selection, change preview, shared styling, supported native companion
connections and a Workflow Hub. Glaxnimate/Inkscape/Audacity settings use real [env]
keys; native video Edit Clip can call the packaged launcher with source media.
Added optional Gyroflow/Natron/Subtitle Edit discovery, an original creative LUT
exporter, and Speech Editor-first Text workspace. Existing custom editor choices
are kept; owned hub paths can follow later launcher updates. Companion changes
are included in the exact settings baseline/rollback.

Added Linux native/AppImage detection, settings-only Linux defaults, user desktop
entry, pinned native Windows/Linux build jobs, platform-specific archives and
frozen GUI/Hub/CLI checks. First public packaged release includes the previously
local v1.11–v1.13 work. PhotoGIMP/Diolinux, Blender and Bforartists receive idea
credits; no code/assets were copied. See CREATIVE_PACK_REVIEW.md, COMPANIONS.md
and RELEASE-v1.14.0.md for implementation, distribution and remaining limits.


## v1.14.1 — 2026-12-11 — Practical gap mitigation

Added eight task recipes, an original editable SVG lower-third generator and
an optional Auto-Editor CLI rough-cut export with isolated output, recorded
parameters and logs. Existing native companion settings remain backed up and
reversible; no engine commands or live timeline integration are invented.

Reviewed LUTCalc (Ben Turley, GPLv2 source), Auto-Editor (WyattBlue/contributors,
Unlicense repository; distributed binary/app licensing varies) and whisper.cpp
(ggml-org/contributors, optional future runner). These are linked or separately
launched tools; no code/assets are copied. Source filenames and explicit CLI
arguments are the handoff contract. Full native app acceptance remains pending.

Replaced the obsolete roadmap that marked all text-based editing as unavailable.
Native Speech Editor already provides source-transcript assembly, and native OTIO
provides editorial interchange. Earlier v1.10 snapshot wording about ?no equivalents?

is historical, superseded by WORKFLOW_GAPS.md and the current roadmap.
## v1.15.0 — 2026-12-11 — Premiere workflow refinements and dark skin

Native menu XML now uses Kdenlive's real `<MenuBar>` form (the older synthetic
form was not consumed), placeholder "decoy" menu entries were removed, the
Effects workspace regained Project Bin access, and keyboard remaps that would
collide with stored bindings are skipped with the reason shown in Preview.
Update detection now reads the GitHub releases list (published releases are
previews, which `/releases/latest` never returns), falls back to the source
version on API errors such as rate limiting, picks the highest stable
Kdenlive heading version, and reports installed → latest versions in the
launcher status line.

Added a dark skin built only from mechanisms Kdenlive/KDE actually
consume: an original KDE color scheme named "Kremiere Dark" selected
via `[UiSettings] ColorScheme`, concordant Qt `.kxmltheme` palettes (now
updated in place when the skin palette changes), native `[sdl]`
monitor-surround and `[unmanaged]` timeline clip colors, and the launcher's
own Tk theme — all sharing one palette measured from Premiere 26's darkest UI
(FilmCraft public tokens, credited). User-set clip/monitor colors are never
overwritten; deselecting the skin (or unpatching) restores baseline values.
Icons remain native Breeze and no Adobe assets are used.

See REFINEMENTS.md for the clone-project review and remaining P1 checks.

Subsequent live launches on the real Windows profile verified the skin and
generated layouts in Kdenlive 26.08.3: plain workspace tabs (user-visible
labels carry no product name), measured `#202020` header surfaces, and
clean-exit rc persistence. Workspace geometry was then re-verified against
recent Adobe screenshots (Premiere 27 Color Mode, Audio workspace, current
workspace list): Color redesigned around a dominant Program monitor with a
full-height controls rail, Audio restructured to
Project/mixer/Program/right-rail, Effects and Assembly corrected, and the
Text workspace renamed Captions and Graphics (layout ID unchanged). See
REFINEMENTS.md for the verification table. Remaining visual acceptance:
populated-timeline clip colors, other screen sizes/DPI, Linux.

## Unreleased — 2026-12-11 — Mode-by-mode geometry audit

All six workspace geometries were re-measured mode-by-mode against recent
Adobe captures (Premiere 27 Color Mode, annotated Captions and Graphics,
Essential Sound Audio) and FilmCraft's public reference images. Corrections:
Color's controls rail is no longer full-height (Program 66%, rail 34% in the
top zone, full-width bottom strip with the timeline as native analogue);
Captions and Graphics rebuilt to Adobe's capture (Text 29% top-left, Project
bottom-left, full-height Clip Properties/Effect Stack rail 29%); Audio rail
widened 20%→29% with a narrower mixer column; Assembly Project Bin enlarged
to 40%; Effects top row rebalanced 30/40/30; Editing bottom bin narrowed to
20%. Live re-apply on Kdenlive 26.08.3 rendered Editing and Effects with the
dark skin and clean-exit persistence; the other four modes are
geometry-validated at five screen sizes (92 tests), not individually
live-captured (custom-drawn workspace tabs expose no UIA names and the
Alt+Shift workspace shortcuts are unbound). See VISUAL_REVIEW.md Addendum 2.

## v1.16.0 — 2026-12-11 — Built-in FFmpeg media tools

Hub Media tools (`ffmpeg_tools.py`) bridge missing Premiere features with the
ffmpeg Kdenlive already ships (PATH, then the Kdenlive install directory;
verified filters/encoders in bundled ffmpeg 8.1 and system ffmpeg 9.1 — no
downloads, nothing bundled): loudness measurement and two-pass loudnorm
normalization to LUFS presets (new WAV beside the source, sources never
overwritten), silence-detect trimmed renders (WAV/MKV; the no-install
rough-cut option next to Auto-Editor's editable project), and scene-cut
chapter SRT/CSV files. Implementation notes: ffmpeg 9 dropped
`-filter_complex_script`, so graphs are inline argv; generated-media tests
caught a concat pad-ordering bug in the video trim path before release.
Candidate small CLIs for the remaining gaps (whisper.cpp captions, Piper
TTS, RNNoise denoise, optical-flow slow motion, ducking/remix, Auto Reframe,
AI upscale) are assessed in WORKFLOW_GAPS.md with deferral reasons. 102 tests.

## v1.17.0 — 2026-12-11 — Gap-plan CLI bridges (denoise, transcribe, markers, reframe, multicam sync)

Build-out of the CLI/XML gap plan, stdlib only, no new full apps: Media tools
gained afftdn denoise with 50/60 Hz hum notches and static reframe renders
(center or cropdetect crop, 9:16/1:1/4:5/21:9). `transcribe.py` drives a
user-installed whisper.cpp binary + model (clickable transcript, ffplay
preview, SRT export, range renders, bin-clip markers). `project_markers.py`
writes scene cuts as timeline guides into a marked project copy (schema from
Kdenlive's test project + OTIO adapter; marked copy rendered by melt).
`multicam.py` syncs clips by pure-Python FFT cross-correlation and reports
offset CSV/JSON. Deferred items (RNNoise model, TTS, optical-flow, ducking,
tracked reframe, AI upscale) remain assessed in WORKFLOW_GAPS.md. 119 tests.

## v1.18.0 — 2026-12-11 — Gap plan round 2 (XML slips, color presets, melt queue, B-roll)

Multicam delays can now be applied as source slips in a project copy
(`project_markers.slip_clips`, bounds-checked). `color_presets.py` writes
original lift/gamma/gain presets as Kdenlive's native `lift_gamma_gain`
filter into a graded project copy (service/params verified from Kdenlive's
effect XML; graded sample rendered by melt) with signalstats readback.
`render_queue.py` adds a sequential background melt queue (new output + log
per job); `broll.py` lists scene-cut/keyword B-roll suggestions for preview
and range render, without automatic timeline placement. 130 tests.

## v1.19.0 — 2026-12-11 — Media review QC and dialogue ducking (first GitHub release since v1.14.1)

Includes v1.15.0–v1.18.0, previously on `main` but never released on GitHub
(dark skin and workspace geometry, FFmpeg media tools, transcribe panel,
project markers, multicam sync/slips, color presets, melt render queue,
B-roll suggestions), plus the media review and ducking work below.

`media_review.py` adds a read-only Hub **Media review** panel: FFmpeg
`blackdetect` (0.25 s / `pix_th=0.10`), `freezedetect` (−50 dB / 1.5 s) and
`silencedetect` (−50 dB / 0.5 s) scans plus integrated loudness and ffprobe
stream metadata for one source file. QC events merge with segments from an
optional matching SRT into one searchable, previewable, timecoded review
list (all source-media times); **Save JSON report** writes a new
`<source>_review.json` beside the source. Source media and the open project
are never modified.

`audio_duck.py` adds Hub **Dialogue ducking**: separate music and dialogue
stems aligned from time zero are rendered through FFmpeg
`sidechaincompress` (defaults −30 dBFS threshold, 8:1 ratio, 25 ms attack,
400 ms release; GUI ranges −60…−6 dBFS, 1…20, 0.01…2000 ms, 0.01…9000 ms)
to a new `<music>_ducked.wav`. The dialogue is the sidechain only and is not
mixed into the output; inputs are never overwritten and an existing output
path is refused. The result is imported into Kdenlive explicitly — no live
volume keyframes and no following of timeline edits. Generated-audio/video
tests and Hub construction checks pass (137 tests); live
Kdenlive return and real-media acceptance remain pending.

## v1.20.0 — 2026-12-12 — Durable job manager

`job_manager.py` adds durable Hub job records: one atomic JSON record plus a
streamed log per job in the Hub state directory's `jobs/` folder (kind,
command, source, output, status, timestamps, return code, progress detail).
Records survive a Hub restart; anything left `queued`/`running` by a closed
Hub is marked `interrupted` on next open. Cancellation reaches jobs running
in the current session; **Open output folder** never imports into Kdenlive.
Melt renders started from the Hub render queue are recorded this way (their
`.log` stays beside the output); other Hub tools keep their existing records
for now. 147 tests.

## v1.20.0 — 2026-12-12 — Project-wide media search

`media_index.py` extends media review across a folder: every media file in
one folder (non-recursive) is QC-indexed with its same-stem SRT matched
automatically, per-file failures recorded instead of aborting the build.
The Hub **Project media search** panel searches QC events and transcript
ranges across all indexed files with preview, and saves/loads the snapshot
as `media_index.json`. Rebuild after media changes; no timeline inspection,
no SQLite/visual-AI index yet. 152 tests.

## v1.20.0 — 2026-12-12 — Remaining Hub tools routed through Job manager

`job_manager.JobStore` gains manual lifecycle helpers (`begin`/`finish`/
`append_log`) for multi-step panel work with no single command. Media
review analyses (record output filled in on JSON save), dialogue-ducking
renders (output = ducked WAV) and media-index builds (per-file ok/FAIL log
lines via a build progress callback) now record durable jobs alongside
melt renders; media-tools/transcribe actions still pending. 155 tests.

## v1.20.0 — 2026-12-12 — Media tools and transcribe routed through Job manager

`job_manager.manual_job(store, kind, label, source, work)` runs a panel's
`work(record_id)` callable as one durable job (None store = plain call;
Path results become the record output) and replaces the hand-written
lifecycle blocks in media review, ducking and media index. Media-tools
actions record through `busy()`, transcribe/range-render/project-marker
jobs through `run_in_thread()`; the synchronous SRT export stays
unrecorded. Multicam sync is the last Hub tool not yet routed. 158 tests.

## v1.20.0 — 2026-12-12 — Transcript cleanup (filler/pause cuts)

`transcript_cleanup.py` adds SRT-level cleanup: filler-only segments
(word-level cuts when word timings exist; "like" deliberately excluded),
pauses at or over a threshold (default 0.8 s), per-cut ffplay preview in
the Hub panel, and a rendered `<stem>_cleaned` copy plus
`<stem>_cleanup.json` cut report reusing the silence-trim renderer.
Rendered copy only — no editable rough-cut project export yet. Analyze
and render record Job manager jobs. 166 tests.

## v1.20.0 — 2026-12-12 — SQLite media index + multicam sync job records

`media_index` gains SQLite persistence: `save_index_sqlite` (meta/
sources/ranges/errors tables, unique `media_index.db` from the panel),
`load_index_sqlite` (same dict shape as JSON load), and
`search_index_sqlite` (all-terms, case-insensitive, LIKE-escaped;
invalid files raise ValueError). Panel gains Save/Load index SQLite
buttons. Multicam sync now records a Job manager job (per-clip delay
lines in its log; CSV/JSON outputs unchanged) — the last Hub tool routed.
169 tests.

## v1.20.0 — 2026-12-12 — Editable OTIO export for cleanup cuts

`transcript_cleanup` gains `export_cleanup_otio`: the same keep ranges
behind a rendered cleanup now also export as `<stem>_cleaned.otio`
(Timeline.1, V1/A1 tracks as probed, ExternalReference clips with
frame-accurate source ranges at the probed fps, 25 fallback), plus the
same `<stem>_cleanup.json` report; panel button records a Job manager
job. `render_cleanup` refactored onto the shared `_cleanup_plan`.
Live Kdenlive OTIO import acceptance pending. 174 tests.

## v1.20.0 — 2026-12-12 — Linux CI fix: case-insensitive SRT matching

`media_index.matching_srt` now falls back to a case-folded directory scan
when the exact `.srt`/`.SRT` probe misses, so `clip.MP4` pairs with
`Clip.SRT` on case-sensitive filesystems. This was the sole Linux CI
failure since the media-index landing (bisected via Actions API:
green at the job-manager landing, red from the media-index landing);
the test had passed on Windows' case-insensitive filesystem only.
174 tests pass on Windows and under Linux/Xvfb (2 skipped).

## v1.21.0 — 2026-12-12 — Music duration fit

`music_fit.py` adds Hub **Fit music to duration**: trim or loop to a
target length with fades, optional aubiotrack beat snap (last beat
≤ target, ≥80% rule), `<stem>_fit.wav` + `<stem>_fit.json` report,
Job manager record. Aubiotrack output format verified in a Linux
container (one float beat-time per line); generated-media tests assert
loop/trim output durations. Real-music listening acceptance pending.
183 tests.

## v1.21.0 - 2026-12-12 - RNNoise denoise

`denoise.py` adds Hub **RNNoise denoise**: a speech WAV denoised through
FFmpeg's `arnndn` filter with a user-supplied `.rnnn` model (none bundled),
mix -1...1, `<stem>_denoised.wav` + `<stem>_denoise.json` report, Job
manager record. Builds without librnnoise report the missing filter.
End-to-end verified in a Linux container with a downloaded `std.rnnn`
model (generated noise-only segment RMS 2319 -> 34; tone preserved);
integration test runs when filter + `KREMIERE_RNNOISE_MODEL` are present.
188 tests.

## v1.22.0 - 2026-12-12 - Media kernel CLI

`media_kernel.py` adds the headless kernel CLI: `slowmo` (minterpolate
retime with per-build `vsb`/`vsbmc` probing — FFmpeg 9 renamed the option)
and `stabilize` (two-pass vidstab), JSON reports beside the source and on
stdout, nonzero exit with a clear message when a filter is missing.
Packaged launcher gains `--kernel` passthrough (intercepted before GUI
startup); Hub panels spawn the kernel as background Job manager jobs.
Windows filtergraph quoting fixed in the kernel and in denoise's
`_model_option` (forward slashes + escaped colons/quotes; bare drive
colons broke option parsing). Generated-media tests pass on Windows and
under Linux/Xvfb in a container (minterpolate + vidstab exercised for
real); real-footage quality acceptance pending. 203 tests.

## v1.22.0 - 2026-12-12 - Kernel tracked reframe

`media_kernel.py` gains `trackreframe SOURCE --ratio W:H`: a pure-Python
template tracker (256px work width, coarse-to-fine subsampled-SAD search,
5-frame smoothing, centers clamped to the crop window) runs as a tracking
decode pass, then a full-res render pass crops the frames following the
smoothed path into `<stem>_reframed.mkv` (audio copied) plus a report
(ratio, crop size, frames). The template is the first frame's center
patch, so the subject must start near center; tracking is batch, not
live. Hub **Tracked reframe** panel spawns it as a
`media-kernel-trackreframe` Job manager job. Generated moving-square
tests (API + CLI) pass on Windows and in a Linux container: the tracked
crop keeps the square near output center where a static crop leaves it
at the edge. Real-footage acceptance pending. 208 tests.

## v1.22.0 - 2026-12-12 - Kernel Canon C-Log 3 conversion

`media_kernel.py` gains `clog3 SOURCE --lut canon.cube`: renders Canon
C-Log 3 (C-Gamut) footage to Rec.709 through the user's own Canon `.cube`
LUT via FFmpeg `lut3d` (the Lumetri input-LUT step; Canon LUTs are
user-supplied, never bundled — same discipline as the RNNoise model).
Output `<stem>_709.mkv` + report (LUT path, input/output profiles).
LUT validation (existing `.cube` file) precedes any FFmpeg run; builds
without `lut3d` report the missing filter. Hub **Canon C-Log 3 to
Rec.709** panel spawns it as a `media-kernel-clog3` Job manager job.
Generated-media tests (identity `.cube`, API + CLI) pass on Windows and
in a Linux container; real C-Log3 footage acceptance pending. 211 tests.

## v1.22.0 - 2026-12-12 - Kernel parametric grade + slow-mo encoding modes

`media_kernel.py` gains `grade SOURCE [--preset warm|cool|vivid|muted]
[--exposure/--contrast/--saturation/--temperature/--lift/--gamma/--gain]
[--crf N]`: DaVinci-style parametric primaries with no LUT —
lift/gamma/gain as a computed master curve, exposure/contrast/
saturation via `eq`, temperature via `colorbalance` — rendered to
`<stem>_graded.mkv` + report (preset, merged params, CRF). Params are
range-validated before any FFmpeg run; explicit overrides beat
presets. Hub **Parametric grade** panel accepts a preset name or a
key=value list and spawns a `media-kernel-grade` job. `slowmo` now
separates quality from bitrate: CRF mode (`--crf`, default 18) controls
quality only, `--preserve-source-bitrate` targets the ffprobe-reported
source video bitrate, and `--video-bitrate BPS` targets an explicit
rate; the modes are mutually exclusive and the JSON report records the
encoding, CRF, target bitrate and probed source bitrate. The Hub slow-mo
panel defaults to `2.0,source-bitrate`. Generated-media directional
tests (warm shifts the R-B channel balance, lift raises blacks) and
bitrate-mode renders pass on Windows and in a Linux container. 222 tests.

## v1.22.0 - 2026-12-12 - Kernel doctor + render verification

`media_kernel.py` gains `doctor`: a JSON report of the FFmpeg version
and ffprobe sibling, per-command filter readiness (`minterpolate`,
vidstabdetect/transform, `lut3d`, `curves`/`eq`/`colorbalance`,
`arnndn`), the `minterpolate` vsb spelling, `libx264` and the hardware
encoders present in the build (NVENC/QSV/AMF/VideoToolbox/VA-API), and
the `KREMIERE_RNNOISE_MODEL` env; it exits nonzero when FFmpeg is
missing. All render commands now verify outputs before reporting
success (video stream present; duration within max(0.75 s, 10%) of the
expectation — slowmo expects source × factor) and record
`verification` plus an immutable `source_revision` (size / mtime_ns /
duration) in every JSON report. Reports, including `--report` copies,
are written atomically via a temp sibling + replace. Generated-media
tests pass on Windows and in a Linux container. 228 tests.

## v1.22.0 - 2026-12-12 - Kernel transitions (xfade/glitch/hardcut)

`media_kernel.py` gains `transition A B [--transition NAME] [--duration S]
[--offset S] [--crf N]`: joins two clips with a named transition —
`dissolve`, directional `wipe-*`/`slide-*` passes, `glitch` (pixelize
xfade with `rgbashift`+noise enabled only inside the transition
window) or `hardcut` concat. The second clip is normalized to the
first clip's fps/size; audio is acrossfaded when both clips carry it
and dropped otherwise. Offset defaults to the end of the first clip
minus the duration and is validated to fit. Reports record both
source revisions, the resolved offset and the post-render
verification. `doctor` gains an xfade-based `transition` readiness
entry. Hub **Transitions** panel spawns a `media-kernel-transition`
job. Generated-media tests (durations per mode; glitch frame differs
from dissolve only inside the window) pass on Windows and in a Linux
container. 237 tests.

## v1.22.0 - 2026-12-12 - Kernel lower thirds (animated presets)

`media_kernel.py` gains `lowerthird SOURCE --name NAME [--title TEXT]
[--preset fade|slide-left|slide-up|pop|static]
[--position bottom-left|...] [--start S] [--duration S] [--accent C]
[--font FILE] [--crf N]`: burns a ready-made animated lower third —
name and role lines on a translucent bar with an accent strip, composed
with drawbox/drawtext on a transparent overlay stream (no image tool,
no After Effects work). Fade/pop animate overlay alpha; slide presets
animate the overlay position; the visible window is enabled only
between start and start+duration and must fit inside the source.
Text is single-quote/colon escaped and expansion is disabled, so
names like "Jane O'Brien" or roles like "Editor: Cut" render literally;
`--font` overrides the build's default drawtext font. Reports record
the text, preset, window and post-render verification. `doctor` gains
a drawtext/drawbox/overlay/fade-based `lowerthird` readiness entry.
Hub **Lower third** panel spawns a `media-kernel-lowerthird` job.
Generated-media tests (bar visible only inside the window; window-fit
rejection) pass on Windows and in a Linux container. 242 tests.

## v1.22.0 - 2026-12-12 - Kernel proxies (Optimised Media)

`media_kernel.py` gains `proxy SOURCE [--scale F | --width PX]
[--encoder auto|libx264|h264_nvenc|h264_qsv|h264_amf|h264_videotoolbox]
[--crf N]`: renders a scaled-down proxy copy (`<stem>_proxy.mkv`) for
smoother editing, Premiere Optimised Media style. Size is a scale
factor (0.05..1, default 0.5) or a target width below the source width;
height follows with even rounding and audio is copied when present.
`--encoder auto` (the default) picks the first hardware H.264 encoder
the build lists (NVENC/QSV/AMF/VideoToolbox, as reported by `doctor`)
at a bitrate derived from the source bitrate and scale factor, and
falls back to libx264 CRF when the hardware encode fails; an explicit
encoder must be present in the build. Reports record requested/chosen
encoder, fallback, CRF-vs-bitrate mode, source/proxy dimensions, the
source revision and post-render verification. `doctor` gains a
`proxy` readiness entry (libx264 or any listed hardware H.264
encoder). Hub **Optimised Media proxy** panel spawns a
`media-kernel-proxy` job. Generated-media tests (half-size dimensions,
width validation, missing-encoder rejection) pass on Windows and in a
Linux container. 247 tests.

## v1.22.0 - 2026-12-12 - Kernel MCP server

`mcp_server.py` wraps the media kernel for MCP hosts (stdlib only,
NDJSON over stdio): `initialize` with protocol-version negotiation,
`ping`, `tools/list` and `tools/call` with one typed tool per kernel
command (`media_kernel_doctor`, `media_kernel_slowmo`,
`media_kernel_stabilize`, `media_kernel_trackreframe`,
`media_kernel_canon_log3`, `media_kernel_grade`,
`media_kernel_transition`, `media_kernel_lowerthird`,
`media_kernel_proxy`). Each call spawns the kernel subprocess and
returns its JSON report as text content plus `structuredContent`;
argument/validation failures are `isError` tool results, unknown
tools/methods are JSON-RPC errors, and stdout stays reserved for
protocol messages. The packaged launcher gains a `--mcp` route next
to `--kernel`. Protocol, builder and stdio-session tests pass on
Windows (doctor-tool integration spawns the real kernel). 257 tests.

## v1.23.0 - 2026-12-12 - Kernel golden-frame regression tests + fixes

`tests/test_kernel_golden.py` renders a deterministic synthetic scene
(moving square, jittered square, solid colors, flat gray) through
every kernel command and asserts frame-level behaviour with tolerant
statistics (bright-pixel centroids, channel means, durations) instead
of encoder-sensitive hashes. The suite caught three kernel bugs,
fixed here: slow-mo retiming now stamps frames by number at the
source rate (`setpts=N/(fps*TB)` after an `fps` CFR pass) because
dividing PTS let video play at source speed while the stretched
audio hid it in format duration; grade temperature now drives
colorbalance shadows, midtones and highlights together because some
FFmpeg builds leave shadows-only weights inert; `render_proxy` no
longer defaults `scale` (which made width-only calls fail as
mutually exclusive). 265 tests.

## v1.24.0 - 2026-12-12 - Music-fit loop crossfade + MCP background jobs + project LUT

`music_fit.py` gains an optional ``loop_crossfade``: when the source
must loop to reach the target, repeats are joined with FFmpeg
``acrossfade`` (triangular curves) instead of a hard restart. The
planner computes the repeat count from source duration, cut length
and overlap; the Hub panel exposes it as a seconds entry (0 = hard
loop, the previous behaviour). The JSON report records the effective
overlap and repeat count. A generated-media test proves the seam
blend spectrally (440 Hz head + 880 Hz tail both present in the
overlap window). 268 tests.

### MCP background jobs

Render tools on the MCP server accept ``background=true``: the call
returns a session ``job_id`` immediately, the kernel runs on a worker
thread, and ``media_kernel_job_status`` polls
running/succeeded/failed (success merges the kernel JSON report into
the payload; failure returns the error as an ``isError`` result).
Argument/flag validation still happens before spawning, doctor stays
synchronous, and jobs are session-scoped (they vanish with the server
process). 272 tests.

### Project-copy LUT injection

``color_presets.apply_lut`` writes an MLT ``lut3d`` filter referencing a
user-supplied ``.cube`` (absolute path, validated) into a ``*_lut.kdenlive``
project copy for one clip or every timeline clip - the non-baked
alternative to the kernel ``clog3`` render. The source project is untouched
and the grade stays editable in Kdenlive; the .cube is not copied and must
travel with the copy. Installed-app Effect Stack recognition of the
inserted effect remains pending live acceptance. 274 tests.

## v1.25.0 - 2026-12-12 - Piper text to speech

``tts.py`` adds a Hub **Text to speech (Piper)** panel in the whisper.cpp
pattern: user-installed ``piper`` binary (PATH or chosen) plus a
user-chosen voice ``.onnx`` (optional explicit ``.onnx.json`` config,
length scale 0.1-10). ``synthesize`` sends the text on stdin, renders a
spoken WAV, verifies non-empty output, and writes a JSON report beside
it; the job is registered in the Job manager. No model bundled or
downloaded; real-voice listening acceptance pending. 280 tests.

## v1.26.0 - 2026-12-12 - Job manager reveal/copy + durable MCP jobs

``manual_job`` now records the output of ``(Path, report)`` panel results
(music fit, TTS, ducking), not just bare Path returns.
``job_manager.reveal_output`` selects the recorded output in the OS file
manager (Windows ``explorer /select``, macOS ``open -R``, folder fallback
elsewhere or when the output is missing), and the Job manager panel gains
**Reveal output** and **Copy output path** actions. Importing into
Kdenlive remains an explicit user action.

``mcp_server.py`` background jobs are now durable: records persist to a
JSON job store (``KREMIERE_MCP_JOBS`` env override, default
``kremiere-mcp-jobs.json`` in the system temp folder) with atomic
replacement and brief retry against Windows sharing contention.
``media_kernel_job_status`` after a server restart replays finished
jobs and reports ``interrupted`` for jobs that were running when the
server died. 289 tests (Windows full suite + Linux container MCP).

## Unreleased (after v1.26.1) - 2026-12-13 - GUI acceptance attempt (docs only)

Installed Kdenlive 26.08.3 GUI load of the LUT project copy was
attempted: the argv path is accepted and the loader reaches
validation, but the synthetic unit-test fixture lacks gen-5 bin
linkage ("Clip chain0 not found in project bin", clip removed) and
a hand-built gen-5 scaffold was rejected ("Could not recover
corrupted file"). Fixture limitation only — ``apply_lut`` appends
filter elements to existing timeline entries in real projects
(unit-tested; installed-melt render verified). Effect Stack visual
recognition on a real project remains pending; GUI mouse automation
was stopped while the machine session was in active use.

Verified the same day on a genuine gen-5 project (KDE
``kdenlive-test-suite`` ``avfilter-eq.kdenlive``, resource repointed
at a generated clip in TEMP): ``apply_lut`` graded exactly 1
``playlist0`` entry, source file hash unchanged, and the installed
melt rendered the timeline (1.0 s) with the LUT applied alongside
the project's existing avfilter.eq effect (VAVG 124.2 -> 138.1,
UAVG 125.4 -> 123.6). GUI Effect Stack visual recognition remains
pending a free machine session.

Docs refresh 2026-12-13: WORKFLOW_GAPS gained the v1.26.1 section;
COMPANIONS MCP section corrected to the durable job store; stale
test counts (286/188) aligned to the 289-test suite.

## v1.26.1 - 2026-12-13 - LUT service fix + live acceptance evidence

Live acceptance on installed Kdenlive 26.08.3 found project-copy LUT
injection wrote MLT service ``lut3d``/``file``, which the bundled melt
7.43.0 does not provide (filter fails to load, grade silently absent
on render). ``apply_lut`` now writes Kdenlive's native Apply LUT
effect (``avfilter.lut3d`` with ``av.file``/``av.interp=tetrahedral``);
rendering the ``*_lut`` copy with the installed melt shifts
signalstats (UAVG 147->134, VAVG 106->112 on the test frame). Piper
TTS verified end-to-end with a real downloaded voice in TEMP
(en_GB-alan-low: 4.15 s, 16 kHz mono, mean -14.6 dB WAV); products
still bundle/download nothing. 289 tests.

## Unreleased (after v1.26.1) - 2026-12-13 - 1:1 interface requirement

The user requires the Kdenlive skin/theme to match Premiere Pro GUI, UI and UX
1:1 and confirmed Premiere Pro 26, Darkest, Editing workspace as the reference.
README, APPEARANCE, WORKFLOW_GAPS and ROADMAP now make that the primary interface
workstream, including native Kdenlive UI changes where configuration cannot
achieve it. APPEARANCE defines reference pinning, surface/state coverage, paired
tasks, screenshot comparisons and display acceptance. Mixed-version research
in VISUAL_REVIEW and historical done rows in PARITY retain their narrower scope;
full parity is not achieved. Batch outputs and Hub windows do not close live
interface gaps. Documentation only: no theme values, native Kdenlive code or
runtime behavior changed; no new GUI acceptance or fidelity score is claimed.

## v1.58.0 - 2026-12-15 - Horizontal timeline toolbar removed

The v1.57.0 per-button hide via widgetForAction did not work:
Kdenlive adds its timeline tool buttons as widgets, outside
the toolbar action map, so widgetForAction returned null.
Per user direction the whole horizontal timelineToolBar
above the tracks is now hidden (its timecode/mode controls
go with it); only the vertical Tool Bar left of the tracks
remains. Re-hidden on native tool-action changes.

## v1.57.0 - 2026-12-15 - Horizontal timeline tools actually hidden; light icons there too

The v1.56.0 sweep searched for timelineToolBar from the
polished widget, which is often not an ancestor of the
toolbar, so the duplicate horizontal tool buttons survived.
The strip entry now processes the toolbar from the main
window via widgetForAction and re-hides on native
tool-action changes. Remaining timelineToolBar buttons (timecode
and mode sections) get the same light-monochrome icon pass
for legibility on the dark panel.

## v1.56.0 - 2026-12-15 - Vertical Tool Bar only; light tool icons

The native horizontal timelineToolBar above the tracks
duplicated the vertical Tool Bar tools, so its tool buttons
(select/track/ripple/blade/slip/spacer/hand/zoom) are now
hidden on every sweep; the toolbar's timecode and mode
controls remain. Vertical strip icons are recolored to a
light monochrome (#d9d9d9) preserving the glyph alpha, because
the native dark glyphs were illegible on the dark panel.

## v1.55.0 - 2026-12-15 - Tool Bar is a narrow vertical icon column

The v1.54.0 QToolBar strip, laid out as a normal widget inside
the timeline holder, expanded its buttons to fill the holder
height: the visible tool icons appeared scattered across a
wide column instead of a vertical rail. The strip is now a
plain fixed-width (40px) QWidget column with a vertical layout:
32x32 icon-only QToolButtons stacked top-aligned left of the
timeline tracks, in Premiere 26 Tool Bar order, with the
trailing stretch absorbing the remaining height. Fallback
theme icons (go-next, transform-move-horizontal) cover the two
tools whose native actions may carry no icon.

## v1.54.0 - 2026-12-15 - Tool Bar strip is icon-only, labels removed

Per user direction to follow the Premiere 26 design, the
vertical Tool Bar strip renders icons only (no text labels
under the tools, superseding the v1.53.0 label rendering).
Proxies keep copying the native action icons and re-sync on
the native changed signal (the 26.08.3 rc carries no icon
elements for the tool actions; Kdenlive assigns their icons
in code at runtime). Tooltips remain on hover.

## v1.53.0 - 2026-12-14 - Rail back on top; Tool Bar anchored to the timeline

User correction: the Home/Import/Edit/Export rail belongs on the
top row (only the Home word becomes the house icon), and the
vertical tools menu belongs immediately left of the timeline
tracks, never at the window's absolute left. The rail docks to
TopToolBarArea again (with a sweep guard that re-docks it if
saved window state parked it left). The Tool Bar strip wrap is
fixed: the holder is inserted at the track surface's former
layout index (the old replace-after-reparent order swallowed
the surface out of the window layout), a failed wrap repairs
itself, and an unanchored strip stays hidden instead of docking
left. Strip buttons now render labels under their icons so
tools stay visible even when a native action has no icon.

## v1.52.0 - 2026-12-14 - Home rail entry uses the house icon

The mode rail's Home entry now shows the theme home glyph
(`go-home`, falling back to `home`/`user-home`) in place of the
word "Home"; the Assembly workspace tooltip stays, and the text
label remains when no home icon exists in the active theme.
No other rail entries change.

## v1.51.0 - 2026-12-14 - PDF-guided Tool Bar, dock titles, tool shortcuts

Guided by the Premiere Pro CC 2026 Help Guide (helpbook): the
vertical Tool Bar strip now mirrors the native 26.08.3 tool actions
in Premiere order (Selection, Track Select, Ripple Edit, Blade,
Slip, Spacer; Hand/Zoom have no native actions on this build) and
anchors into the timeline widget left of the track surface,
between the Project dock and the timeline, with a LeftToolBarArea
fallback. The strip is always shown with the style plugin; the
mode rail stays opt-in. Premiere tool keys B/Y/A are added for
`ripple_tool`/`slip_tool`/`select_track` where those ids exist.
Dock title patches gain Effect Controls, History, Captions and
Track Mixer, with per-entry incremental apply/manifest so restore
reverts renames from any release. Bin metadata columns remain
blocked (native Rating/Description/Date keys are not Premiere's
Frame Rate/Media Start/Duration). See `docs/APPEARANCE.md`.

## v1.46.0 - 2026-12-14 - FilmCraft track-head and dock-title pass

The embedded `TrackHead.qml` patch now exposes the native video target tag in
the active target column, preserving audio target-name lookup and all native
track controls. A new reversible executable string patch renames the three
anchored dock action labels to `Source`, `Program` and `Project`; it is
length-neutral, NUL-padded, manifest-backed and refuses mixed or changed
binary states. Launcher apply/latest/unpatch transaction records now include
the dock-title patch. The pass intentionally leaves monitor timecode on its
native white-on-pill surface, keeps the workspace tabs as the functional
Import/Edit/Export equivalent, and documents the still-unavailable Project
panel metadata columns.

The same pass fixes dark-mode glyph contrast in the managed Kremiere icon
theme: bundled SVGs use the explicit `#d8d8d8` dark-chrome neutral because
Kdenlive 26.08.3's Windows icon engine can render `currentColor` black on
timeline rows. Six small authored fallback glyphs cover the missing track
controls (`go-down`, `go-next`, `unlock`, `tools-wizard`, and video show/hide).
The icon theme remains per-user and snapshot-backed; Kdenlive button behavior
is unchanged.

## v1.50.0 - 2026-12-14 - Left rail, tool strip, and patch-first track header

The optional Home / Import / Edit / Export bar moves from the top
toolbar to a vertical left rail in the rebuilt native style plugin.
Home (Assembly) and Edit (Editing) are an exclusive, native-synced
workspace pair; Import and Export stay commands that open their
dialogs. The same opt-in now adds Premiere's left Tool Bar as
icon-only proxies for the native Selection, Blade, Hand and Zoom
tool actions when the running build exposes them.

The embedded `TrackHead.qml` patch reorders the timeline header to
Premiere's patch / target / name / controls order using same-length
x-binding geometry (no handler, state or color changes from
v1.45-v1.49), with inert comment x-fill keeping the recompressed
frame inside its 4506-byte zstd slot. Project Bin metadata columns
were re-investigated and stay blocked: the bin is a native C++ widget
with no QML/config column surface. Not a claim of 1:1 parity; see
`APPEARANCE.md` for the remaining gaps.

## v1.47.5–v1.49.0 - 2026-12-14 - Timeline and workspace polish

The optional Home / Import / Edit / Export mode bar now creates proxies for
existing Kdenlive actions and orders Home first. The native Kremiere style
plugin was rebuilt, and launcher executable fingerprinting now accounts for
the native patches. The timeline header exposes distinct source/active-track
and target badges alongside the existing track name and controls; v1.48.0
widens the safe header area, and v1.49.0 gives the target badge a brighter blue
(`#5794ec`) than the active-track badge (`#2f6fbd`). Existing QML handlers for
targeting, rename, mute, lock, expand/collapse, resize, and effects remain in
place. The target-first visual order is retained because reparenting caused the
target cell to disappear in live verification.

This release also includes the v1.46.0 dock-label and dark-icon work below.
Project metadata columns remain open. The mode bar maps to existing Kdenlive
workspaces/actions rather than adding Premiere's separate Home or Import pages.
These changes are not a claim of 1:1 visual or behavioral parity.
## v1.37.0 - 2026-12-13 - Menu submenus; style-plugin dialog round 2

Menubar spec gains nested submenus using native Kdenlive capsule names
verified in the 26.08.3 rc: Sequence > Tracks (timeline_tracks),
Sequence > Timeline Preview (timeline_preview) and View > Monitor
Overlay (monitor_config_overlay), replacing the flat entries added in
v1.36.0. Tuple spec items emit nested Menu elements in both the create
and merge builders. Style plugin round 2: menu-bar selection joins
menus on raised grey, PE_FrameMenu draws the dark panel frame with a
#303030 border, indicator arrows (combo/submenu) are drawn as Premiere
text-coloured triangles, selected QTabBar tabs gain a 2px accent
underline, header sections gain a bottom border, and a wrong green
Link palette colour is corrected to #4096f3. Splash untouched.
Runtime: disposable patched profile launched on real 26.08.3 with the
rebuilt plugin; process alive 35s, no KXmlGui errors in log, generated
menubar.xml carries the three nested submenus.

## v1.36.0 - 2026-12-13 - Premiere menu contents; dialog/menu polish in style plugin

Menubar spec expanded to Premiere contents using only action ids verified
in the 26.08.3 `kdenliveui.rc`: File gains Open Recent, Save Copy and
Revert; Edit gains Delete/Duplicate; Sequence gains Insert/Delete Track
and Sequence Settings; Markers gains sequence-marker management split
from clip markers by a separator; View gains Full Screen and monitor
overlays; Window gains the dynamic panel-toggle list (`dock_actions`).
Separators and `list:` ActionList placeholders are now first-class spec
tokens shared by the create and merge builders. The `kremiere` Qt style
plugin (rebuilt MinGW, same ABI gates) now draws Premiere-style dialog
surfaces: raised-grey menu selection instead of accent, accent focus
frames, accent progress bars, and thin-groove/accent-fill sliders.
304 tests pass (3 skipped). Runtime: disposable patched profile launched
on the real 26.08.3 binary with the rebuilt plugin on QT_PLUGIN_PATH;
welcome dialog renders with the custom accent controls visible. Editor
menubar visual capture remains pending (welcome-screen automation limit);
menu contents are unit-verified against the generated menubar.xml.

## v1.35.0 - 2026-12-13 - Editor defaults and workspace activation

Patcher-side editor UI batch (source-audited against KDE/kdenlive
`kdenlivesettings.kcfg`, `mainwindow.cpp`, `layouts/layoutmanagement.cpp`):
dock tabs move to the top (`[misc] tabposition=0`; Kdenlive default is
bottom, Premiere tabs sit on top); autosave 15 min; default transition
and fade duration 1s; bin description column off. `[unmanaged]
layoutsOrder` now leads with the six Premiere workspaces - the toolbar
switcher shows only the first five entries, so the Premiere layouts
previously never surfaced there. `Alt+Shift+1..6` are bound to the real
dynamic `load_layout1..6` actions (inserted only when the key is free;
the old `workspace_*` ids name no Kdenlive action). All keys revert via
the existing whole-config rollback snapshot. 303 tests pass (3
skipped). Runtime: disposable profile patched and launched on the real
26.08.3 binary; the process stayed up and the written keys survived the
launch cycle untouched. Not a 1:1 acceptance: switcher/keybinding
visual confirmation and C++-painted surfaces remain open.

## v1.34.0 - 2026-12-13 - Embedded QML frames made FCS-safe; disk-cache bypass

Live runtime testing of the v1.33.0 binary patch found a latent defect:
the zstd fit search could fall through to frames without a content-size
field (contentSizeFlag=0) for 6 files. Qt's resource loader cannot size
its output buffer for FCS-less frames and rejects them at runtime.
With the QML disk cache disabled, the splash QML failed to load (empty
root object, launch crash); with it enabled, a stale compiled-QML cache
(keyed on resource timestamp/size, unchanged by same-length edits)
masked the defect and the patched resources silently never loaded.
Fixes in `native_qml_patch.py`: `_fit_frame` rejects FCS-less frames; a
deep parameter sweep (hashLog/chainLog/targetLength/windowLog) plus
FCS-field widening (+2/+6-byte exact fits, `_fcs_grown_variants`) fits
every file with an FCS-valid frame; `SubTitle.qml` gains four inert
comment flips so its patched frame fits the 3907-byte slot. The
launcher sets `QML_DISABLE_DISK_CACHE=1` while the embedded patch is
active. Verified on the real 26.08.3 executable: offline fit check
25 of 25 segments FCS-valid and decompressing byte-identical to the
patched loose content (a 2-byte-FCS stores-size-minus-256 bug in the
widening helper was caught by a new unit test and fixed); a patched
disposable copy launches through splash to the main window with a
test-suite project, zero QML errors, restore byte-identical. 302 tests
pass (3 skipped). Not a 1:1 acceptance: per-scene GUI captures and
C++-painted timeline/monitor surfaces remain open, and the window
title still comes from C++ ("Kdenlive").

## v1.33.0 - 2026-12-13 - Embedded QML patch completed via size tuning

`native_qml_patch` spec extended from 23 to 25 files and all 25 now
patch on the real 26.08.3 executable (zero skipped entries).
`AudioZoomBar.qml` (playhead to white), `MonitorRuler.qml`
(monitor playhead to focus blue `#5794ec`) and `Composition.qml`
(transition body mediumpurple to dark accent) previously had no
exact-fit frame: measured overshoot was only +1 to +12 compressed
bytes. New same-length size-tuning swaps fix the fit with inert
QML-comment edits (zero runtime effect): one flipped comment
character in AudioZoomBar, one neutralized comment line each in
MonitorRuler and Composition, recompressing under the slot for a
flush/skippable fit. The tuning swaps are ordinary gated spec
entries (sha256 + exact counts), so identity/restore semantics are
unchanged. Verified on disposable copies only: unit tests,
per-segment decompression checks on a copy of the real executable
(25 of 25 entries, restore hash-identical), and a patched copy
launching to the main window with a test-suite project. 301 tests
pass (3 skipped). Not a 1:1 acceptance: per-scene GUI captures and
C++-painted timeline/monitor surfaces remain open.

## v1.32.0 - 2026-12-13 - Embedded QML patch extended to straggler literals

`native_qml_patch` spec extended from 22 to 23 files (22 patched on
the real 26.08.3 executable; AudioZoomBar still has no exact-fit
frame for an acceptable playhead color). Straggler-literal audit
(every remaining hex/named/Qt.rgba literal in the loose QML,
context-classified) added gated swaps: automask mask-point colors
(negative `#FF990000` to dark accent, positive `#FF006600` to focus
blue) and darkred hint chips to accent; geometry-scene stroke-only
frames to white; clip composition-add handles mediumpurple to
accent and fade handles (green/darkred/red) to white; ruler
preview-chunk blocks (dirty darkred to grey, rendered darkgreen
and working orange to accent) and effect-zone orchid handle to
accent; clip-monitor usage bar goldenrod to accent and render-job
popup to dark panel; splash/Simplesplash alert tints to dark
accent/grey/white; track effect-zone line blueviolet to white
(only fitting target). Kept deliberately: opacity-0 drag handles,
commented-out code, uiDebugMode-only labels, recording fill,
audio-meter scale. Full embedded-frame inventory of
`kdenlive.exe` found no other color surfaces (non-QML frames are
kpartgui menu XML and an effects list). Composition.qml body and
MonitorRuler monitor playhead have no exact-fit frame for accent
targets and stay unpatched. Verified on disposable copies only:
unit tests, per-segment decompression checks on a copy of the real
executable (22 of 23 entries, restore hash-identical), and a patched
copy launching to the main window with a test-suite project. 301
tests pass (3 skipped). Not a 1:1 acceptance: per-scene GUI captures
and C++-painted timeline/monitor surfaces remain open.

## v1.31.0 - 2026-12-13 - Embedded QML patch extended to canvas-drawn and playhead accents

`native_qml_patch` spec extended from 17 to 22 files (21 patched on
the real 26.08.3 executable; AudioZoomBar still has no exact-fit
frame). Non-hex audit (canvas `Qt.rgba` literals, named colors)
added gated swaps: monitor geometry/automask/corner/roto canvas
outlines red to white, record-arm track tint to accent, keyframe
wash to black and curve to accent blue, split-preview line/label
to white, timeline playhead (palette `windowText` assignment) to
focus blue `#5794ec`, monitor safe-margin labels `darkgreen` to
`steelblue`, audio-view stream indicator to white. Where no
same-length `Qt.rgba` spelling exists, replacements are hex
literals padded with trailing spaces to the exact original byte
length. `MonitorRuler.qml` monitor playhead skipped (only
off-token white fits exactly). Verified on disposable copies only:
unit tests, per-segment decompression checks on a copy of the real
executable (21 of 22 entries, restore hash-identical), and a patched
copy launching to the main window with a test-suite project. 301
tests pass (3 skipped). Not a 1:1 acceptance: per-scene GUI captures
and C++-painted timeline/monitor surfaces remain open.

## v1.30.0 - 2026-12-13 - Embedded QML patch extended to monitor/timeline chrome

`native_qml_patch` spec extended from 8 to 17 files (16 patched on the
real 26.08.3 executable; AudioZoomBar still has no exact-fit frame).
New gated swaps: clip active-feature badges (effects-stack/proxy
amber and remap crimson to accent, effect-name chip to panel grey),
monitor trim In/Out labels to accent, timecode/fps overlay chromes to
accent/dark tints, in/out-point labels to accent/focus blue, clip-name
hover navy to neutral dark, auto-keyframe indicator dot to darker
accent, subtitle edit field (locked pink / disabled lavender / editing
white to accent/panel greys with white text), splash border to
accent, audio-view stream label to panel grey, ruler master-effect
zones blueviolet to mediumblue. Verified on disposable copies only:
unit tests, per-segment decompression checks on a copy of the real
executable (16 of 17 entries, restore hash-identical), and a patched
copy launching to the main window with a test-suite project. 301 tests
pass (3 skipped). Not a
1:1 acceptance: per-scene GUI captures and timeline/monitor custom
painting (C++) remain open.

## v1.29.0 - 2026-12-13 - Embedded QML accent patch inside kdenlive.exe

New `native_qml_patch.py` reaches the hardcoded accent colors that
config, the KDE scheme and the Qt style plugin cannot: they live in
QML resources compiled into `kdenlive.exe`, loaded by direct `qrc:`
URLs (loose-file edits and QML import-path shadowing both verified
dead ends on the installed 26.08.3 build). Same-length literal swaps
only, gated on the loose QML sha256 recorded for the known build plus
exact token counts: selected clip label to Premiere accent, on-monitor
handle borders and fade handles to white, active split-track to
accent. Zstd entries are recompressed to the exact original slot
length (exact frame, in-frame empty-block flush padding, or trailing
skippable frame); zero padding crashes Qt's resource reader on project
load (verified live) and is never emitted. AudioZoomBar.qml has no
exact-fit frame and is skipped as too-large; the missing-media red
stays (status indicator). Original segments are backed up beside the
launcher backups and restore is refused on any hash mismatch.
Launcher `patch` records `native_qml_patch` status, refreshes the
installation identity after patching, and `unpatch` restores segments
before the rc baseline. Verified on disposable copies only: unit
tests, segment decompression checks against a copy of the real
executable (7 of 8 entries, restore hash-identical), and a patched
copy launching with a test-suite project. 300 tests pass (3 skipped).
Not a 1:1 acceptance: monitor geometry/automask/corner scenes have no
per-scene GUI capture, and timeline/monitor custom painting remains
upstream Kdenlive work.

## v1.28.0 - 2026-12-13 - Native skin layer: Spectrum icons, Qt style plugin, UI font

Patching the binary-adjacent layers configuration cannot reach, all gated
and snapshot-covered like the palette: (1) Adobe Spectrum icons
(Apache-2.0) bundled as the `kremiere` user icon theme (47 mapped action
icons, `fill` rewritten to `currentColor`, unmapped names inherit
Breeze-dark); (2) an original MinGW Qt 6.12 widget-style plugin
(`native/kremiere_style.cpp`, built by `native/build_plugin.bat`) giving
Premiere Darkest widget palette, Source Sans 3 9pt UI font, 20px icons,
12px rounded scrollbars and accent check/radio/focus rendering — verified
loading and creating under Kdenlive's real Qt runtime in a headless host,
and installed only when the target `Qt6Core.dll` reports 6.12.0 with
Itanium exports; (3) the bundled Source Sans 3 installed per-user.
Selection goes through the shared `kdeglobals` (`[Icons] Theme`,
`[KDE] widgetStyle`), now a managed snapshot file: a user's pre-existing
theme/style is the baseline and is restored on deselect; snapshots taken
before kdeglobals was managed still extend. 293 tests pass (3 skipped).
Not a 1:1 acceptance: no live GUI capture this session, `force_breeze`
interaction unverified, and timeline/monitor custom painting remains
upstream Kdenlive work. Also assessed this session: Gosslens
(myzonerocks/gosslens, Zig perception engine) — its autocut beat/shot
planner and tracking overlap music_fit/roughcut/reframe, but the Windows
C library ships no prebuilt release asset, so adoption needs a source
build spike; see WORKFLOW_GAPS v1.28.0.

## v1.27.0 - 2026-12-13 - Monitor guide colors in skin; Editing mixer closed

Skin (`patcher.SKIN_DISPLAY_SETTINGS`) now also sets the two monitor paint
colors Kdenlive reads from config: ``safeColor=#ffffff`` (white safe-zone
borders, as in Premiere, replacing the amber kcfg default ``#ffcc00``,
verified against installed `kdenlivesettings.kcfg` and Kdenlive QML
`Safe169.qml`) and ``overlayColor=#2f6bdf`` (Premiere accent blue for
on-monitor effect handles, replacing cyan ``#00ffff``). Same
gating as clip colors: a pre-patch non-default value is a user choice and
is never overwritten; deselect restores baseline or removes the key.

Generated Editing workspace: the native mixer no longer gets its own
bottom-right leaf (Premiere Editing has meters inside the timeline panel,
not a mixer panel); timeline spans 80% of the bottom row full-bleed to the
right edge and the mixer stays a closed dock. Geometry tests updated;
289 tests pass. Font audit (no UI-font entry in the installed kcfg, no
`KGlobalSettings` application in Kdenlive `main.cpp`) recorded in
APPEARANCE.md — no speculative font key is written. Not a 1:1 acceptance:
no new GUI capture (machine session in active use) and native timeline /
monitor painting remains upstream Kdenlive work.
