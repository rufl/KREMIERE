# Appearance and Premiere Pro interface fidelity

## 1:1 GUI, UI and UX requirement

Requirement set 2026-12-13: reproduce the selected Premiere Pro interface
**1:1**, including appearance and interaction. **User-confirmed reference:
Premiere Pro 26, Darkest, Editing workspace.** Full parity is not achieved.
Matching colors, approximate panel positions and shortcut strings alone do not
satisfy this requirement.

The current implementation is a configuration patcher. Reaching the target
also requires a native Kdenlive UI workstream: Qt widgets, docking chrome,
custom-painted/QML surfaces and action behavior as needed. Configuration limits
are engineering gaps to close, not permission to lower the target. Companion
windows and rendered outputs do not substitute for matching live editor UX.

### Reference to pin before measuring

Start with the confirmed Premiere Pro 26 / Darkest / Editing reference. Record
the exact build, contrast mode, locale, reset workspace, operating system,
window dimensions and display scaling with the accepted captures. Adobe documents
[Darkest, Dark and Light plus contrast settings](https://helpx.adobe.com/premiere/desktop/get-started/preferences-and-settings/appearance-preferences.html);
these settings are part of the reference. The exact build and capture set
remain pending.

Existing research mixes classic Editing, Premiere 26 palette measurements and
Premiere 27 Color Mode captures. Preserve it as research; it is not one coherent
1:1 baseline. Editing is the first acceptance slice; other workspaces follow
the same pinned version when expanded. The six shipped layouts do not establish
full interface coverage.

### Required surface and behavior coverage

| Area | Required result | Current implementation / gap |
|---|---|---|
| Window and workspace chrome | Matching menus, tabs, active indicators, toolbars, docking borders, spacing and panel proportions | KXMLGUI and generated layouts are a base; native chrome and runtime geometry need comparison and changes |
| Typography and icons | Matching metrics, weights, baselines, truncation, icon silhouettes, strokes and state colors | Source Sans 3 is launcher-only; Kdenlive uses its system font and Breeze icons; visual equivalence is unverified |
| Common controls | Matching fields, sliders, buttons, popups, scrollbars, focus, hover, pressed, disabled and selection states | KDE palette changes colors; widget style and per-control geometry remain native |
| Project and media panels | Matching tabs, list/icon views, metadata columns, selection, double-click and drag/drop | Project Bin/configuration are partial; Premiere panel behavior is not established |
| Source and Program monitors | Matching timecodes, transport order, button geometry, overlays, zoom, focus and in/out behavior | Native Clip/Project Monitor are the foundation; controls and overlays need native work and task tests |
| Timeline and editing tools | Matching ruler, playhead, track headers, clips, labels, waveforms, keyframes, tool strip, cursors and selection feedback | Clip-body colors and some shortcuts exist; custom drawing and editing behavior remain native Kdenlive |
| Trim and keyboard interaction | Matching action semantics, focus routing, modifiers, snapping, ripple/rolling/slip/slide, linked selection and undo/redo | Equal shortcut strings do not prove equal operations |
| Effects, color, audio, text and graphics | Matching panel structure, parameter controls, keyframes, meters and selection-synchronized state wherever exposed by the reference | Native docks and Hub capabilities do not constitute matching Premiere panels |
| Menus, dialogs and workspaces | Matching context menus, preferences, import/export flows, workspace switching/reset, resizing and restart persistence | Menu overlays and saved layouts exist; full flow/state coverage is pending |

### Acceptance contract

1. Pin the Premiere reference and Kdenlive build/source revision. Use the same
   media, sequence settings, panel state, window size and scaling.
2. Capture both applications in empty, populated and selected states, including
   focused, hovered, pressed, disabled, menu-open and dialog-open controls where
   applicable. Save settings and revisions with each capture pair.
3. Compare aligned screenshots using overlays/diffs. Measure geometry,
   typography, icons and colors. Any exclusion for changing media or platform
   rendering must be explicit and must not hide a mismatched control or layout.
4. Run paired tasks: import, source playback, I/O marking, insert/overwrite,
   select/move/trim, ripple/rolling/slip/slide, snapping, linked audio,
   undo/redo, effect/keyframe editing, workspace reset and export. Verify focus,
   modifiers, visible feedback and resulting timeline state, not just commands.
5. Repeat at 1366x768 and 1920x1080 at 100%, then 4K at 150% and 200% scaling.
   Record logical/physical sizes separately; verify resize, restart and
   multi-monitor docking. Windows is the initial target; Linux needs its own
   validated platform reference before claiming the same fidelity.
6. Mark a slice complete only when its visual and task checks pass and all
   discrepancies are resolved. An explicit user-approved deviation must remain
   documented and prevents calling the affected surface exact 1:1. Config
   coverage scores, layout JSON checks, unit tests and media renders cannot
   certify GUI/UI/UX parity.

**Current status: not accepted as 1:1.** Exact reference captures, native UI
implementation and paired visual/task acceptance remain open. The earlier live
palette/layout evidence below keeps its original, narrower meaning.

## Fonts and icons - license-aware options

Reviewed 2026-12-11. This is an implementation and license review, not legal
clearance. Independent assets and license compliance reduce identifiable risks;
they do not guarantee that nobody can bring a claim about naming or overall UI.

## Practical choices

| Asset | Fit for this project | License / conditions | Current implementation |
|---|---|---|---|
| Source Sans 3 | Humanist UI typeface; practical familiar-looking alternative | [SIL OFL 1.1](https://github.com/adobe-fonts/source-sans/blob/release/LICENSE.md); retain notices/license, do not sell the font alone, respect reserved names for modifications | Original Regular font bundled for the launcher, privately loaded on Windows; full license accessible in UI |
| Installed Segoe UI / other platform font | Native fallback | Use through the OS; do not copy font files into the product without a redistribution grant | Used only if the preferred family cannot be loaded |
| Kdenlive Breeze icons | Consistent native monochrome workflow icons | Existing Kdenlive/KDE distribution supplies them; no icon files redistributed by the patcher | Optional native startup preferences select Breeze/dark Breeze |
| Adobe public Spectrum workflow icons | Closest publicly licensed candidate reviewed for Adobe-family visual language; exact Premiere tool coverage is not established | [Apache 2.0](https://github.com/adobe/spectrum-css-workflow-icons/blob/main/LICENSE); include license, retain notices, mark modifications and preserve NOTICE if supplied; no trademark grant | Candidate for a future per-action theme; not included or enabled in v1.13 |
| Lucide | Independent alternative with broad action coverage | [ISC plus inherited Feather MIT notices](https://github.com/lucide-icons/lucide/blob/main/LICENSE) | Alternative only; not bundled |
| Google Material Symbols | Another independent monochrome set | [Apache 2.0](https://github.com/google/material-design-icons/blob/master/LICENSE); preserve license/notices | Alternative only; not bundled |

Adobe's [Spectrum typography guidance](https://spectrum.adobe.com/page/body/)
lists Source Sans Pro among web fallback families. Source Sans 3 is the maintained
related family, not a byte-identical Adobe Clean replacement. It has different
metrics, so size, weight and truncation must be checked in real UI. No claim is
made that Premiere uses Source Sans 3 internally.

Source Sans is published openly by Adobe; Adobe ownership does not by itself
make that font proprietary. Conversely, an open-source icon/font grant does not
permit using Premiere's product logo or implying Adobe endorsement. The current
[trademark guidance](https://www.adobe.com/legal/permissions/trademarks.html)
separately addresses logos, product icons, names and endorsement.

## Premiere-dark skin (v1.15)

One palette drives every surface Kremiere can actually recolor, using only
native Kdenlive/KDE mechanisms (no binary/resource edits, no Adobe assets):

| Surface | Mechanism | Premiere-dark values |
|---|---|---|
| All Qt widgets (panels, menus, lists, buttons) | Original KDE scheme `KremiereDark.colors` (name “Kremiere Dark”), selected via `[UiSettings] ColorScheme` in `kdenliverc` | Window/View `#1d1d1d`, Header/tab/alternate `#202020`, Button `#2a2a2a`, Selection `#2f6bdf`, text `#d1d1d1`, dim `#b0b0b0`, faint `#6e6e6e`, link `#4096f3`, focus decoration `#5794ec` |
| Qt palette overlays | `premiere(_light/_black).kxmltheme` (updated in place on palette change) | Same tokens mapped to Qt roles; light variant uses FilmCraft's measured light greys |
| Monitor surround | `[sdl] window_background` (kcfg default `#535353`) + `monitor_background` (kcfg default `black`, transparent-clip backdrop) in `kdenliverc` | both `#1d1d1d` |
| Timeline clip bodies | `[unmanaged] videoColor` / `audioColor` / `titleColor` / `imageColor` / `slideshowColor` (alpha-0 = Kdenlive palette-derived default) | Video `#265d68`, audio `#34541d`, title `#721886`, image `#37626b`, slideshow `#71593a` (flat samples from Premiere Pro 2026 timeline bodies, v1.41.0; earlier values were approximations) |
| Monitor safe guides / effect handles | `[unmanaged] safeColor` / `overlayColor` in `kdenliverc` (kcfg defaults `#ffcc00` / `#00ffff`) | Safe-zone borders `#ffffff`, on-monitor effect overlay handles `#2f6bdf` (Premiere accent blue) since v1.27.0 |
| Kremiere launcher/Hub windows | Tk `clam` styles in `theme.py` | Same tokens (panel `#1d1d1d`, field `#0e0e0e`, primary `#2f6bdf`) |
| Icons (since v1.28.0) | User icon theme `kremiere` written to the XDG icons dir (`actions/32`, inheriting `breeze-dark` for unmapped names), selected via `[Icons] Theme` in `kdeglobals` (the shared KDE config next to `kdenliverc`, read by `KIconTheme::initTheme()`) | Adobe Spectrum glyphs (Apache-2.0, fixed to Kremiere dark neutral `#d8d8d8` because Kdenlive 26.08.3's Windows engine can render `currentColor` black) mapped to Kdenlive action names; six authored track-control fallbacks cover missing Breeze names |
| Widget chrome/metrics (since v1.28.0) | Bundled Qt style plugin `kremiere.dll` (MinGW build, see below) copied to the install `styles` dir (falling back to the profile data `styles` dir, then the launcher passes `QT_PLUGIN_PATH`), selected via `[KDE] widgetStyle=kremiere` in `kdeglobals` (read by `KStyleManager::initStyle()`) | Premiere Darkest palette for all widget roles, Source Sans 3 9pt UI font, 20px toolbar/button icons, 12px scrollbars with rounded sliders, accent-filled checkboxes/radios, accent focus frames |
| UI font (since v1.28.0) | Bundled Source Sans 3 installed per-user (Windows Fonts + registration, or `~/.local/share/fonts` on Linux) and set as application font by the style plugin's `polish(QApplication)` | Source Sans 3 (SIL OFL 1.1), same family the launcher uses |
| Embedded QML accents (since v1.29.0, extended v1.33.0) | In-place same-length patch of plain/zstd resource segments inside `kdenlive.exe` (`native_qml_patch.py`, 25 gated files, all patched on 26.08.3), gated on the loose QML file's sha256 and exact token counts; frames always carry a zstd content-size header (FCS-safe since v1.34.0) and the launcher sets `QML_DISABLE_DISK_CACHE=1` while the patch is active so patched resources load instead of stale compiled QML; original segments backed up, restore verifies patched hashes | Selected clip label `#2f6bdf` (main) / `#2456b8` (secondary), on-monitor handle borders and fade handles `#ffffff`, active split-track `#2f6bdf`, clip active-feature badges to accent, monitor timecode/fps/in-out/trim label chromes to accent/dark tints, subtitle edit field to accent/panel greys, ruler effect zones to mediumblue, on-monitor geometry/automask/corner/roto canvas outlines to white, record-arm track tint to accent, keyframe wash to black and curve to accent blue, split-preview line to white, timeline and monitor-ruler playheads to focus blue `#5794ec`, automask mask-point colors to dark/focus accent, geometry-scene stroke-only frames to white, clip fade handles to white and composition handles to accent, composition (transition) body to dark accent, ruler preview-chunk blocks to grey/accent, clip-monitor usage bar to accent and job popup to dark panel, splash alert tints to dark accent/grey, track effect-zone line to white, audio-zoom-bar playhead to white; the missing/deleting-media placeholder border stays red `#ff0000` (status indicator, red in Premiere too) |
| Editor defaults & workspace activation (since v1.35.0) | `[misc]`/`[unmanaged]` keys in `kdenliverc` (`tabposition=0` dock tabs on top, `autosave_time=15`, `transition_duration`/`fade_duration` 1s, bin description column off) plus `[unmanaged] layoutsOrder` leading with the six Premiere workspaces (the toolbar switcher shows only the first five) and `Alt+Shift+1..6` bound to the real dynamic `load_layout1..6` actions (inserted only when the key is free) | Premiere panel tabs on top, 15-minute Auto Save, 1-second default transition/fade; workspaces reachable from the switcher and by keyboard without hunting through menus |
| Menus, submenus & dialogs (since v1.36.0) | User `menubar.xml` contents follow Premiere Pro menu organization (File Open Recent/Save Copy/Revert, Edit Delete/Duplicate, Sequence tracks/settings/render zone, Markers clip+sequence sections, View fullscreen/overlays, Window panel toggles via the `dock_actions` ActionList) using only action ids present in the 26.08.3 `kdenliveui.rc`; dialog widgets (menus, focus, progress, sliders) drawn by the `kremiere` style plugin | Premiere menu grouping with separators; menu hover raised grey `#3d3d3d` (not accent), active focus frames and progress/slider fill in accent `#2f6fbd`, thin slider grooves with light handles |
| Submenus & dialog widgets, round 2 (since v1.37.0) | Nested KXmlGui submenus under Sequence (Tracks, Timeline Preview) and View (Monitor Overlay) reuse native capsule menu names with verified action ids; style plugin draws PE_FrameMenu (panel `#1d1d1d` + `#303030` border), selected-tab 2px accent underline, header-section bottom border, custom indicator arrows, and applies the raised-grey selection palette to QMenuBar as well as QMenu | Premiere submenu grouping; active panel tab underlined in accent; menu-bar hover raised grey, not accent blue |

Greys/blues are Premiere 26 "Darkest" values measured and published by
[FilmCraft](https://github.com/storytold/filmcraft/blob/main/crates/ui-egui/src/theme.rs)
(panel `#1d1d1d`, field `#0e0e0e`, text `#d1d1d1/#b0b0b0`, accent `#2f6bdf`,
focus/playhead `#5794ec`, timecode/link `#4096f3`). Measurements are facts;
the scheme/palette/style implementations are original Kremiere code.

Rules: a user-set (non-default) monitor or clip color in the pre-patch
`kdenliverc` is never overwritten. Deselecting the skin restores baseline
values; unpatching restores the whole baseline snapshot. The previous
pre-release dev scheme name (`Kremiere Neutral`) is still accepted in legacy
backups so those baselines extend instead of failing.

Native layer (since v1.28.0): `KIconTheme::initTheme()` reads the icon
theme from `kdeglobals` and `KStyleManager::initStyle()` reads the widget
style the same way, so the launcher now also manages that one shared KDE
config file (snapshot-covered like every other managed file); a
pre-existing user icon theme or widget style is recorded as the baseline
and restored on deselect, never overwritten blindly). Kdenlive's Windows
Qt 6.12.0 is a MinGW (Itanium-ABI) build: the bundled style plugin is
MinGW-built and the installer refuses installs whose `Qt6Core.dll` is not
6.12.0 with Itanium exports (status `skipped-qt-version` /
`skipped-qt-abi`), leaving the user's style untouched. The UI-font audit
stands (no font entry in `kdenlivesettings.kcfg`, no `KGlobalSettings`
application in `main.cpp`), so the font is delivered per-user to the OS
and applied by the style plugin. Since v1.29.0 the remaining hardcoded
QML accent colors (selected-clip label, on-monitor handles, fade
handles, split-track highlight) are patched in place inside the
executable's Qt resources: Kdenlive loads those QML files via direct
`qrc:` URLs, so neither loose-file edits nor QML import-path shadowing
can reach them (both verified against the installed build). Zstd
entries are recompressed to the exact original slot length (exact
frame, in-frame empty-block flush padding, or a trailing skippable
frame; zero padding crashes Qt's resource reader and is never used).
Remaining gaps against 1:1: Kdenlive's custom-painted timeline
tracks/ruler/playhead, monitor overlays, waveforms (beyond clip
bodies) and effect graphs still need upstream Kdenlive painting
changes; geometry/automask/corner monitor scenes load on tool
activation and were verified by segment decompression plus a patched
copy launching to the main window, not by per-scene GUI captures.
`.kxmltheme` consumption by Kdenlive is still not verified in a live
build, so the KDE scheme remains load-bearing.

Extensions/mods research (2026-12-11): community Kdenlive themes (e.g.
"Dark Mood") are plain `.colors` files — the same mechanism used here, with
less complete token coverage. Kvantum could restyle Qt widgets far deeper,
but Kdenlive's Windows install ships only the `breeze6` and
`qmodernwindowsstyle` style plugins; the `[unmanaged] widgetstyle` rc key
exists, yet forcing a style whose plugin is absent is unsafe, and bundling
Kvantum (`kvantum-for-windows`, GPLv3) into the MIT release was rejected;
since v1.28.0 KREMIERE instead bundles its own MinGW Qt style plugin
(original code, `native/kremiere_style.cpp`).
Windhawk "Premiere Pro Theme" mods recolor Adobe's own binary and cannot
apply to Kdenlive; their palette measurements were already superseded by
Adobe Spectrum icons (Apache-2.0, see `assets/icons/PROVENANCE.json`) are
bundled since v1.28.0 as the `kremiere` user icon theme selected in
`kdeglobals`; a user's own icon theme is preserved as baseline. Whether
Kdenlive's `force_breeze` setting overrides the selected theme at runtime
is not yet verified in a live GUI session.
The shipped scheme also defines the `[ColorEffects:Inactive]`,
`[Colors:Header][Inactive]` and `[WM]` groups that Breeze Dark defines,
so inactive-window and inactive-header surfaces use the same
Premiere-dark greys.

Live verification (2026-12-11, Kdenlive 26.08.3 on Windows, real profile):
patched via launcher baseline, launched, and captured with `PrintWindow`.
Welcome page and the generated Premiere editing workspace (renamed menus,
workspace tabs, Project Bin, monitors, Timeline) rendered in the skin;
sampled panel pixels measured exactly `#1d1d1d`. After a clean exit,
Kdenlive rewrote `ColorScheme` to the scheme-ID form
`KremierePremiereDark` and preserved all skin rc keys — deselect now
recognizes that ID form (regression-tested). Clip-body colors were verified
in rc/code path, not on a populated timeline; one dock tab-overlap defect
was observed in the generated Editing layout.
Subsequently, user-visible labels were cleaned up: the scheme is now
“Kremiere Dark” (`KremiereDark.colors`) and workspace tabs use plain
names (“Editing”, “Assembly”, …) with no product prefix; the previous ID form above stays recognized as
managed for deselect/backup compatibility, and superseded scheme files are
removed on the next apply. A clean re-capture (wizard completed) showed no
tab overlap — the earlier overlap was the modal wizard in the capture.
Re-applied the same day with the completed scheme groups and
`monitor_background`; clean exit persisted all skin keys (Kdenlive rewrites
`ColorScheme` to the `KremiereDark` ID form, still recognized on deselect).
A populated-timeline screenshot verifying clip-body colors on real clips
remains pending: driving the start page/Project Bin add-menu by UIA and
synthetic mouse/keyboard input proved unreliable under DPI scaling this
session, so clip colors are verified in rc/code path and unit tests only.

## Asset implementation work for the 1:1 target

1. Select the needed *publicly licensed* Spectrum workflow SVGs from the actual
   published package, pin a release and record the per-file license/provenance.
   Do not assume a general Spectrum webpage licenses every Adobe asset.
2. Map each icon to a real Kdenlive action/theme name. Keep native icons for
   uncovered editing tools; never label a different operation with a familiar
   icon merely to improve visual similarity.
3. Generate an optional user icon theme, preserving licenses and upstream notices
   and recording any format/color changes. Test how Kdenlive resolves its Breeze
   fallbacks and packaged resources before enabling the theme. A config patcher
   cannot assume every hardcoded/resource icon is theme-overridable.
4. Keep product identity distinct. Do not copy Adobe's Pr tile, logos, application
   screenshots, proprietary Adobe Clean binaries or icons extracted from installed
   Premiere. Public open-source icon packages are a separate, documented source.
5. To use Source Sans inside Kdenlive itself, validate a supported application font
   setting or a source-level integration. No supported per-app global UI-font key
   was established from the settings schema in this pass. The launcher therefore
   does not write speculative font keys or alter system/KDE-wide fonts.

The existing KREMIERE name has not received legal clearance; its similarity to a
reference product name should be reviewed before broader distribution. A very
close overall visual reproduction may raise additional questions even when each
individual asset has a permissive license. Follow [NOTICE](../NOTICE.md).

Credits: Adobe/Source Sans authors for the OFL font; KDE/Breeze contributors for
native icons; Adobe Spectrum contributors, Lucide/Feather contributors and Google
for the distinct icon candidates. Only the Source Sans font is redistributed in
this version. The launcher and patcher remain MIT; the font remains OFL.

### Editor menus and workspace dialogs in v1.38.0

On Windows with Kdenlive 26.08.3, the patcher reads the installed editor's embedded menu definition and writes a user override named `kdenliveui.rc`. The launcher uses its selected installation. Installations with a loose native menu definition can supply it from their share directory. The patch also works on existing native overrides. Toolbars, context menus and custom actions remain available.

Window > Workspaces exposes the six leading layouts, the complete layout list and commands to save or edit workspaces. Sequence > Editing Mode selects the native Normal, Overwrite and Insert tools. File > Export > Media opens the Export Media dialog with an Export Settings tab and an Export button backed by Kdenlive's render command. The Windows style draws the selected workspace tab with an underline and styles buttons in editor dialog button boxes. Export settings and panel contents still follow Kdenlive's workflow.

Captured on Windows with a loaded Kdenlive 26.08.3 project. [Editing workspace](screenshots/v1.38-editor/editor.png), [Workspaces menu](screenshots/v1.38-editor/workspaces.png), [Edit Workspaces dialog](screenshots/v1.38-editor/dialog.png), [Export Media dialog](screenshots/v1.38-editor/export.png).

### Premiere top-level menus in v1.43.0

The editor menu bar is now exactly Premiere's nine menus: File, Edit, View, Clip, Sequence, Markers, Graphics, Window, Help. Media (stock `go`), Tool, Monitor and Settings leave the top level without losing their commands: Media actions move to File and Clip, Monitor becomes View > Monitor, Tool becomes Edit > Tools, and Settings becomes Edit > Preferences (its container name stays `settings` so Kdenlive C++ `container()` lookups and context menus keep working). One Premiere placement per action: later duplicates from stock submenus are dropped, keeping the copy closest to its Premiere menu. File > Export > Media and the workspace dialogs from v1.38.0 are unchanged.

Two binary patches make this stick. KXMLGUI re-merges the KF6 `ui_standards.rc` segment inside `libKF6XmlGui.dll` over the editor definition, so the patcher also removes `go`/`settings` from that segment (same zstd slot and manifest mechanics as the exe menu segment, fully reversible). KDE's ToolBarHandler is a separate XMLGUI client whose generated doc is a bare `<Menu name="settings">` with no text; it builds before the main client and rendered as a literal "No text" menu holding only "Toolbars Shown". A length-neutral rewrite of its embedded string marks that menu `deleted="true"`, so the builder creates no container for it (Premiere has no toolbar-visibility menu; toolbar state remains configurable from Preferences). All three patches (exe menu segment, standards segment, ToolBarHandler string) are recorded in the launcher state, are idempotent, and restore byte-identical originals on unpatch.

Verified on a clean-room copy of Kdenlive 26.08.3: [Editing workspace](screenshots/v1.43-editor/editor.png), [Edit menu](screenshots/v1.43-editor/edit-menu.png). Known remaining gap in this view: Kdenlive's file toolbar row under the menu bar (Premiere shows the Home/Import/Edit/Export layout buttons there instead; the workspace tabs at top right already match).

### Toolbar row and timeline mode combo removed in v1.44.0

Per the Premiere Pro 26 interface layout (Home/Import/Edit/Export mode header, Source/Project/Timeline panels, left Tool Bar; no file toolbar row and no timeline editing-mode combo), the style plugin now sweeps the constructed main window after the XMLGUI builder runs: it hides the `mainToolBar` and `extraToolBar` rows (Premiere's top area holds the Import/Edit/Export layout buttons instead; Kdenlive has no such pages, so the row is removed rather than imitated) and removes the `timeline_mode` action from toolbars (KToolBar re-shows hidden action widgets, so removal is the durable form; Sequence > Editing Mode and the mode shortcuts remain). Verified live on a clean-room Kdenlive 26.08.3 copy: [Editing workspace](screenshots/v1.43-editor/editor-v144.png). Dock tab titles (Clip Monitor, Project Monitor, Project Bin) still show Kdenlive names: KDDockWidgets titles have no meta-accessible accessor and are custom-painted, so they cannot be renamed from the style plugin.

### Track patch badges in Premiere blue in v1.45.0

Per Premiere Pro 26 (and FilmCraft's clean-room recreation of it), the timeline track-head patch/target squares (V1, A1, ...) are accent blue with white text. Kdenlive derives that color in C++ from the KDE PositiveText color scheme, which renders mint green under the patched palette. The QML segment patch now overrides `timeline.targetColor`/`targetTextColor` bindings in `TrackHead.qml` with `#2f6fbd`/`#ffffff` (same-length swaps, incremental re-patch of the v1.44 segment). Monitor overlay timecodes stay white: Kdenlive draws them on a colored pill, unlike Premiere's panel-background transport text.

### Track-head badges, optional mode bar, and dock names in v1.49.0

The FilmCraft reference makes the track head read as three columns. The
incremental `TrackHead.qml` patch exposes target badge, active-track badge,
and the native track-name field. Target uses brighter blue `#5794ec` and
active-track uses `#2f6fbd`, both with white text, making the two existing
native click roles visually distinct. Normal-track target cells stay visible
before a target is selected, while locked/disabled rows retain the native
capability gate.
The Timeline minimum header width is widened so the native name area remains
available beside the controls at the default layout width. The visual
patch-before-target order was closed in v1.50.0 (below) with x-binding
geometry rewrites instead of anchor reparenting.
The target assignment, rename field, expand/resizer, mute, lock, and effect
handlers remain Kdenlive QML handlers. Live v1.48.0 checks covered target-cell
hit testing, mute/unmute, lock/unlock, expand/collapse, row resizing, and
renaming a track to `Video 2`.
The accepted live capture is [editor-v1480-safe.png](screenshots/v1.43-editor/editor-v1480-safe.png).

The optional Premiere-style Home / Import / Edit / Export bar is created by
the native style plugin only when `[unmanaged] premiereModeBar = true` (the
launcher exposes this as a checkbox). It uses proxy actions rather than
replacing Kdenlive actions: Home loads the native Assembly workspace
(`load_layout1`), Import uses `add_clip`, Edit uses `load_layout2`, and Export
uses `project_render`. The bar is populated again during the deferred window
sweeps so dynamic workspace actions are not lost during startup. Turning the
checkbox off hides it without touching XMLGUI menus or shortcuts.

KDDockWidgets does not expose a supported title property to the style plugin.
The launcher therefore applies a separate fail-closed, same-length string
patch to the three anchored native action titles: `Clip Monitor` → `Source`,
`Project Monitor` → `Program`, and `Project Bin` → `Project`. Shorter text is
NUL-padded inside the original slots; the action IDs are required UTF-16
anchors, a manifest records every offset/hash, and restore refuses any changed
bytes. This updates the dock tabs and their Window-menu labels without
changing widget IDs or commands.

The monitor timecode remains white on Kdenlive's colored transport pill: the
Premiere blue text treatment would be low-contrast on that native surface.
Kdenlive still has no native Import/Edit/Export page header, so the six
workspace tabs remain the safe functional equivalent. Premiere-style Project
panel metadata columns (Frame Rate, Media Start, Duration) remain open because
Kdenlive exposes no matching config surface.

The dark-mode track controls are now high-contrast as well. Kremiere's bundled
SVG action icons use the fixed dark-theme neutral `#d8d8d8`; six missing
track-control fallbacks (`go-down`, `go-next`, `unlock`, `tools-wizard`, and
the video show/hide icons) are supplied as small Kremiere-authored glyphs.
This changes only the user icon theme, which is already snapshot-backed and
removed on unpatch; native button hit targets, focus behavior, and handlers are
unchanged.

### Left rail, tool strip, and patch-first track header in v1.50.0

The optional `[unmanaged] premiereModeBar` bar moves from a horizontal
top toolbar to a vertical left rail (`Qt::LeftToolBarArea`, text-only,
accent left border on the active page), matching the left-side
navigation preference. Home (Assembly, `load_layout1`) and Edit
(Editing, `load_layout2`) are now an exclusive `QActionGroup` synced
from the native workspace actions (`triggered`/`changed`), defaulting
to Edit until a native action reports checked; Import (`add_clip`) and
Export (`project_render`) remain uncheckable commands because they open
dialogs, not pages. Under the rail, the same opt-in adds Premiere's
left Tool Bar as icon-only proxies for the native Selection, Blade,
Hand and Zoom tool actions (`select_tool`/`tool_selection`,
`razor_tool`/`tool_razor`, `tool_hand`, `tool_zoom` — whichever ids the
running build exposes), with native icons, tooltips and check state.
The rebuilt `assets/native/kremiere.dll` (MinGW, Qt 6.12 headers) is
the only binary changed by this section; disabling the preference hides
both bars and touches no menus or shortcuts.

The `TrackHead.qml` segment patch now also reorders the header to
Premiere's patch / target / name / controls order. Cross-node anchors
hid the target cell in an earlier attempt, so the rewrites are plain
same-length geometry: column left margin 0, patch badge anchored at
the column left, target positioned by an `x: trackLed.width` binding
after it, expand chevron by `x: trackLed.width+trackTarget.width`
after both, and the collapsed/expanded name fields shifted past all
three badges. No click handler, state, color or visibility swap from
v1.45-v1.49 changes. The rewrites recompress over the 4506-byte zstd
slot, so inert comment text (the commented-out `TextFieldStyle`
block, dead border comments, SPDX author/email lines) is x-filled —
QML comments only, zero runtime effect — and the frame fits the slot
exactly again, keeping apply/restore hash-verified.

Project Bin metadata columns (Frame Rate, Media Start, Duration) were
re-investigated and remain blocked with evidence: the bin view is a
native C++ widget with no QML or config column surface, and the only
`Frame Rate:` string in `kdenlive.exe` is the encoder settings label,
not a bin column. Adding columns needs an upstream C++ change; a
visual mockup column is not shipped.

### PDF-guided Tool Bar, dock titles, and tool shortcuts in v1.51.0

The Premiere Pro CC 2026 Help Guide (helpbook) pins the interface
model used here: eight main areas (layout buttons, Source, Project,
Toolbar, workspace buttons, Program, Timeline, Audio Meters), the
Tool Bar in Selection / Track Select / Ripple Edit / Blade / Slip /
Slide / Pen / Hand / Zoom order, and Effect Controls as the clip
properties panel.

The vertical Tool Bar strip now mirrors the native actions that
exist in the 26.08.3 `kdenliveui.rc` in Premiere order:
`select_tool`, `select_track`, `ripple_tool`, `razor_tool`,
`slip_tool`, `spacer_tool` (Kdenlive's native ripple-move tool),
plus Hand/Zoom candidates. Hand and Zoom have no native tool
actions on this build, so those proxies are simply not shown.
Placement changed: the strip anchors on the native
`timelineToolBar` widget and wraps the track surface in a holder
row, putting the column between the Project dock and the timeline
tracks exactly where Premiere puts its Tool Bar; unrecognised
layout shapes fall back to a window `LeftToolBarArea` dock and
migrate on a later sweep. The strip is core chrome now (always
shown with the style plugin); the Home/Import/Edit/Export rail
stays opt-in.

Premiere tool shortcuts added for verified native ids (`ripple_tool`
B, `slip_tool` Y, `select_track` A), applied only where the action
id already exists in the user's config, like the existing V/C/H/Z.

Dock title string patches gain four anchored renames:
`Effect/Composition Stack` -> `Effect Controls`,
`Undo History` -> `History`, `Subtitles` -> `Captions`, and
`Audio Mixer` -> `Track Mixer`. Patching is now per-entry
incremental: titles already renamed by an earlier release are
recorded in the same manifest, so restore reverts every rename.

Project Bin columns were re-checked against the config keys that
actually exist (`showratingcolumn`, `showdescriptioncolumn`,
`showdatecolumn`): Rating/Description/Date are not Premiere's
Frame Rate/Media Start/Duration, so the columns remain blocked
with no visual mockup. The unpatched QML files (overlays, meters,
monitor tool buttons) are palette-driven, and `AudioLevels.qml`
already renders the green/yellow/red meter gradient, so this
round needed no QML change. Not a claim of 1:1 parity.

### House icon for the rail Home entry in v1.52.0

The Home entry of the left mode rail carries the active icon
theme's home glyph (`go-home`, then `home`, then `user-home`)
instead of the word "Home", matching Premiere's icon-led layout
buttons. The tooltip ("Open the Assembly workspace") and the
exclusive workspace behavior are unchanged; when the theme has
no home glyph the text label stays as fallback. Import, Edit and
Export keep their text labels.

### Rail on top, Tool Bar anchored left of the tracks in v1.53.0

Per user correction, the Home/Import/Edit/Export rail sits on
the top row again; only the Home entry differs, carrying the
house icon in place of the word (v1.52.0 glyph chain). A sweep
guard re-docks the rail to TopToolBarArea if saved window state
parked it on the left. The vertical tools strip belongs to the
timeline panel: it wraps the track surface inside the timeline
widget (strip at the surface's left edge) and never docks at
the window's absolute left; while unanchored it stays hidden
and retries on the next sweep. This round also fixes the wrap
order that could swallow the track surface out of the layout,
and strip buttons show their labels under their icons so a
tool whose native action has no icon remains visible.

### Icon-only Tool Bar strip in v1.54.0

Following the Premiere 26 Tool Bar design (user direction),
the vertical strip left of the timeline tracks shows icons
only, without text labels (this supersedes the v1.53.0
"labels under icons" rendering). Each proxy copies its native
action's icon and re-syncs when that action changes, because
the 26.08.3 rc defines no icon elements for the tool actions
and Kdenlive assigns their icons in code. Hover tooltips carry
the tool names and shortcuts.

### Vertical Tool Bar column layout in v1.55.0

User report: the v1.54.0 strip showed its icons scattered
horizontally/vertically sparse instead of a vertical rail.
Root cause: a QToolBar used as a plain layout widget expands
its buttons to fill the available height. The strip is now a
fixed-width 40px QWidget with a QVBoxLayout; each tool is a
32x32 icon-only QToolButton (default action = the proxy), top
aligned with a trailing stretch, left of the timeline tracks.

### Vertical-only Tool Bar and light icons in v1.56.0

User report: both a horizontal tool row above the timeline
(native timelineToolBar buttons) and the vertical strip were
visible, and the dark native glyphs were illegible on the
dark panel. The sweep now hides the timelineToolBar buttons
whose actions are the eight tools (timecode/mode controls in
that toolbar stay), and every strip proxy icon is recolored
through an alpha-preserving light-monochrome pass (#d9d9d9)
on creation and on native icon changes.

### Timeline toolbar processing from the main window in v1.57.0

User report: duplicate tool icons still visible above the
timeline, and illegible icons in that section. Root cause of
the v1.56.0 miss: the hide ran in the chrome sweep searching
from the polished widget root, frequently not an ancestor of
timelineToolBar. ensurePremiereToolStrip now resolves the
toolbar from the main window, hides each tool action's
button through QToolBar::widgetForAction, re-hides on
native tool-action changes (single-shot deferred), and applies
the light-monochrome pass to the section's remaining buttons.

### Horizontal timelineToolBar removed in v1.58.0

User report after v1.57.0: the horizontal row above the
timeline still showed the duplicate tools (the strip's light
recolor had applied, proving the sweep ran, but
widgetForAction returned null because Kdenlive adds those
buttons as widgets). Per explicit user direction the entire
timelineToolBar is hidden on every sweep and on native
tool-action changes; only the vertical Tool Bar remains.
