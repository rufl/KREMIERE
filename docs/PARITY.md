> Current v1.27.0 capability review: [WORKFLOW_GAPS.md](WORKFLOW_GAPS.md).
> Requirement set 2026-12-13: **1:1 Premiere Pro 26 / Darkest / Editing GUI/UI/UX**,
> including native Kdenlive UI changes where needed. See the
> [acceptance contract](APPEARANCE.md#11-gui-ui-and-ux-requirement).
> No done row below certifies that requirement; it records an artifact or
> narrower milestone. Full visual and behavioral parity is open.
> The FilmCraft table below records historical targets, not measured runtime parity.
> Native Speech Editor, Glaxnimate and OTIO cover substantial parts of older gaps.

> v1.11 review (2026-12-11): counts below are historical config milestones,
> not measured Premiere fidelity. Display specs and theme overlays are not
> proof of runtime behavior. See [refinements](REFINEMENTS.md) for current evidence.

# Parity map: FilmCraft aims → KREMIERE translation

FilmCraft (storytold/filmcraft) is a clean-room Premiere Pro reimplementation
in pure Rust. Its published parity docs (ui-parity.md, keyboard.md,
monitors.md, target-app-parity.md) measure menus ~92%, keyboard ~90%,
UI/UX ~60% ready. Kdenlive supplies KREMIERE's editing/render engine. This
historical table translates aims to the current config layer; the 1:1 UI
workstream also includes native Kdenlive UI changes beyond that layer.
Status: **done** = implemented here, **partial** = documented approximation,
**native** = Kdenlive already does it (not patcher-controlled), **n/a** =
engine/codec/plugin work outside a config patcher.

| FilmCraft aim (per its docs) | KREMIERE translation | Status |
|---|---|---|
| Same panels/workspaces, hands know where things are | 6 workspaces (Assembly/Editing/Effects/Color/Audio/Captions and Graphics) with panel geometry + splitter ratios | done |
| Editing workspace: Project+Effect Controls TL, Source/Program monitors, timeline bottom | `premiere_editing` documented layout + real `premiere_editing_kddock.json` (Kdenlive Manage Layouts format, serialization v3) | done (geometry; live-launched on Windows 26.08.3) |
| Current Premiere workspace list (16 defaults incl. Essentials, Vertical, Learning, Captions and Graphics) | 6 mapped above; Essentials single-screen default approximated by Editing; Starter/Vertical/Learning have no Kdenlive dock equivalent | partial (documented, unmapped) |
| Menu parity ~92% of 366 items | Premiere menu order merged into KXMLGUI; core actions per menu | partial (Kdenlive action set bounds it) |
| Keyboard preset (143 commands) | 104-entry reference keymap; 27 gated native remaps incl. Q/W/E, J/K/L, nudge/slip, `]`/`[` gain, workspace keys (conflicts with stored bindings skipped) | partial (only existing actions remapped) |
| All trim tools + Trim/Slip monitors | shortcuts + tools reference; Kdenlive trim UI is native | partial/native |
| Monitor view options (resolutions, safe margins, guides, loop, magnification) | `monitor_options` in every layout JSON | done (as documented targets) |
| Exact time formats (timecode / frames / audio samples) | `timecode_options` in every layout JSON | done (options) |
| Export preview navigation (#1388), Export mode (M6.5) | `export_options`: reduced-res preview, frame stepping, range nav, match-source targets; Kdenlive Render UI is native | partial |
| Timeline display: filmstrip, waveforms, heights, scroll | `timeline_options` incl. `filmstrip_thumbnails`, page-scroll | done (options) / partial (Kdenlive rendering native) |
| Project panel views (list/icon/freeform), hover scrub | `project_options.view` (Assembly = icon) + `views_available` incl. freeform | partial |
| Effect Controls rows/keyframes/graphs, draggable divider (#640-643) | `effect_controls_options` (divider, row lines, keyframe indicators); dock = Effect Stack | partial/native |
| Transition editing controls (#577) | `transition_options` (drag slide/resize, drag cut, A/B sliders) as documented targets | partial |
| Transform handles on Program monitor (their #639 gap) | Kdenlive Composite/Transform effects via Effect Stack | native/partial |
| Program monitor Button Editor (#431), middle-mouse pan (#579) | `monitor_options.button_editor`, `timeline_options.middle_mouse_pan` flags | done (options) |
| Docking rearrangement, floating/multi-monitor (#493/#466) | Qt docking is native; layouts document target geometry | native |
| Real saved dock layouts (Kdenlive 26.08 Manage Layouts export/import) | `*_kddock.json` for all 6 workspaces: KDDockWidgets v3 tree, frames↔guestId bijection, tabs+closed = all 24 widget uniqueNames; row heights from splitter ratios | done (structural parity vs upstream `editing.json`; live-launched on Windows 26.08.3, other sizes/OS pending) |
| Context menus per panel | existing KXMLGUI `ContextMenu` nodes preserved through merges (tested) | partial (preserved, not authored) |
| Theme dark/light/black | Original KDE scheme "Kremiere Dark" (live-verified) + `premiere_light`/`premiere_black` Qt palette overlays, one shared token set | done (dark live; light/black palette files) |
| Atomic saves, auto-save versions, crash recovery | atomic writes + timestamped backups + rollback | done |
| Measured parity tool in CI (their G7) + agent surface | `kremiere parity [--min N] [--json]` scores menus/shortcuts/workspaces/themes on the installed config; CLI `--json` for scripts/agents | partial |
| Agent surface: CLI/control channel/MCP, 650+ commands | config-layer CLI only (no engine commands to expose) | partial |
| Essential Sound loudness / Enhance Speech / auto-ducking | Hub FFmpeg tools: loudnorm measure/normalize to LUFS presets, afftdn denoise with hum notches, source-stem dialogue ducking via `sidechaincompress` | partial (rendered WAV copies; no timeline-track automation/keyframes; RNNoise model deferred) |
| Text-based editing | Native Speech Editor (source ranges) + Hub transcribe panel (SRT, clickable preview, range renders, clip markers) | partial/native (no sequence-wide ripple text editing) |
| Scene detection / markers | FFmpeg `scdet` chapters plus timeline guide markers written into a project copy | partial (copy-project only) |
| Multicam sync | Audio cross-correlation offsets (CSV/JSON) from the Hub | partial (manual nudge in Kdenlive; no automatic clip placement) |
| Source media QC / search | Hub media review: black/frozen/silence scans, loudness, SRT range search, JSON report | partial (single source, source-media times; no project-wide index) |
| Own codecs, GPU compositor, exact integer time | Kdenlive/MLT provides engine | n/a |
| Interchange (FCP7 XML, FCPXML, AAF/OMF, EDL, OTIO), `.prproj` import | not config-layer; depends on Kdenlive version's native import/export | n/a (verify in your Kdenlive) |
| Plugins (VST3/OpenFX/UXP), AI features, localization | Kdenlive native plugin hosts where present; patcher adds none | n/a |
| Accessibility (automation ids) | Qt widget names native; patcher adds no widgets | native |

## Ecosystem survey (round 9)

Other projects chasing the same Premiere interface, and what was taken from each:

- **Wabcut** (sorsama/wabcut, Qt6 NLE with Premiere shortcuts; `docs/premiere-parity.md`
  scores 109 feature areas Equal/Better/Partial/Missing): confirms the same menu order
  (File/Edit/Clip/Sequence/Markers/Graphics/View/Window/Help) and workspace keys. Its
  *Square timeline corners* appearance option → `timeline_options.clip_corners: square`;
  workspace Reset/Save/Lock rows → `workspace_options` (reset `Alt+Shift+0`, lockable).
  Its other rows (auditions, track groups, clip lock, background rendering) are engine
  features — n/a here.
- **FilmCraft forks/mirrors** (filmcraft-desktop, artcraft-android): same upstream docs
  already mined in rounds 4–8; no new config-layer surface.
- **CakeDev4k/premiere-pro-theme** (Windhawk mod recoloring Premiere itself, choice of
  very dark palettes): multiple-dark-palettes idea → new `premiere_black` overlay.
  (Recoloring Adobe's binary is their approach; KREMIERE only writes Kdenlive config.)
- **Kdenlive 26.08 manual** (Customizing the Interface): saved layouts live in the
  project file and export/import via Manage Layouts (first 8 in View menu, 4 in the
  menu-bar layout switcher); Clip Monitor and Project Monitor are separate widgets —
  `BASE_MAPPING` corrected to those names. Qt docking/undocking/auto-hide is native.
- **Community Kdenlive shortcut presets** (e.g. zahntron's DaVinci-Resolve-for-Kdenlive):
  precedent for gated remaps of existing actions only — the same rule KREMIERE uses.
- **Velo / Kadro** (modern friendly NLEs): different (non-Premiere) UX direction;
  nothing transferable to a Premiere-parity patcher.

## Legal basis

Same as `../NOTICE.md`: functional conventions only (generic names,
positions, key bindings, dark/light functional palettes), observed from
public documentation. No Adobe/FilmCraft/KDE logos, artwork, fonts,
screenshots, source code, or copied text. Trademarks belong to their
owners; KREMIERE is unaffiliated with Adobe, KDE, and FilmCraft/ArtCraft.
