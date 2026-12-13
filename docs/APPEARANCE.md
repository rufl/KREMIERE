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
| Timeline clip bodies | `[unmanaged] videoColor` / `audioColor` / `titleColor` / `imageColor` / `slideshowColor` (alpha-0 = Kdenlive palette-derived default) | Video `#3d5a73`, audio `#2e5941`, title `#5b3d73`, image `#37626b`, slideshow `#71593a` (original dark tints approximating Premiere's per-type clip bodies) |
| Monitor safe guides / effect handles | `[unmanaged] safeColor` / `overlayColor` in `kdenliverc` (kcfg defaults `#ffcc00` / `#00ffff`) | Safe-zone borders `#ffffff`, on-monitor effect overlay handles `#2f6bdf` (Premiere accent blue) since v1.27.0 |
| Kremiere launcher/Hub windows | Tk `clam` styles in `theme.py` | Same tokens (panel `#1d1d1d`, field `#0e0e0e`, primary `#2f6bdf`) |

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

Current implementation gaps against the 1:1 requirement: the KDE scheme
recolors widgets, not
Kdenlive's custom-painted timeline tracks/ruler/playhead, monitor overlays,
waveforms (beyond clip bodies) or effect graphs — those need upstream
Kdenlive painting changes. `.kxmltheme` consumption by Kdenlive is still not
verified in a live build, so the KDE scheme is the load-bearing skin.
Icons stay native Breeze (dark) — no Spectrum/Adobe icon files. UI font
stays the Qt platform font: auditing the installed
`kdenlivesettings.kcfg` (356 entries in Kdenlive 26.08.3) found no
application-font entry, and Kdenlive's `main.cpp` does not apply
`KGlobalSettings`, so a `kdeglobals` font key would be speculative and
is not written; the launcher's bundled Source Sans 3 remains
launcher-only.

Extensions/mods research (2026-12-11): community Kdenlive themes (e.g.
"Dark Mood") are plain `.colors` files — the same mechanism used here, with
less complete token coverage. Kvantum could restyle Qt widgets far deeper,
but Kdenlive's Windows install ships only the `breeze6` and
`qmodernwindowsstyle` style plugins; the `[unmanaged] widgetstyle` rc key
exists, yet forcing a style whose plugin is absent is unsafe, and bundling
Kvantum (`kvantum-for-windows`, GPLv3) into the MIT release was rejected.
Windhawk "Premiere Pro Theme" mods recolor Adobe's own binary and cannot
apply to Kdenlive; their palette measurements were already superseded by
FilmCraft's darker measured tokens. Icon themes (e.g. Papirus, GPLv3) would
need a KDE-wide `kdeglobals` change and are not bundled; Kdenlive's
`force_breeze` preference stays on. The shipped scheme now also defines the
`[ColorEffects:Inactive]`, `[Colors:Header][Inactive]` and `[WM]` groups
that Breeze Dark defines, so inactive-window and inactive-header surfaces
use the same Premiere-dark greys.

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
