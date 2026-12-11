# Parity map: FilmCraft aims → KREMIERE translation

FilmCraft (storytold/filmcraft) is a clean-room Premiere Pro reimplementation
in pure Rust. Its published parity docs (ui-parity.md, keyboard.md,
monitors.md, target-app-parity.md) measure menus ~92%, keyboard ~90%,
UI/UX ~60% ready. KREMIERE cannot reimplement an engine — Kdenlive *is* the
engine — so each aim is translated to what Kdenlive's config layer allows.
Status: **done** = implemented here, **partial** = documented approximation,
**native** = Kdenlive already does it (not patcher-controlled), **n/a** =
engine/codec/plugin work outside a config patcher.

| FilmCraft aim (per its docs) | KREMIERE translation | Status |
|---|---|---|
| Same panels/workspaces, hands know where things are | 6 workspaces (Assembly/Editing/Effects/Color/Audio/Text) with panel geometry + splitter ratios | done |
| Editing workspace: Project+Effect Controls TL, Source/Program monitors, timeline bottom | `premiere_editing` layout, Kdenlive single-Monitor mapping noted | done (geometry), partial (dual monitors impossible) |
| 17 Premiere workspaces; FilmCraft ships 11 | 6 mapped above; legacy Essentials/Metalogging/Prelude/Starter have no modern/Kdenlive equivalent | partial (documented, unmapped) |
| Menu parity ~92% of 366 items | Premiere menu order merged into KXMLGUI; core actions per menu | partial (Kdenlive action set bounds it) |
| Keyboard preset (143 commands) | 76 gated remaps incl. Q/W/E, J/K/L, nudge/slip, `]`/`[` gain, workspace keys | partial (only existing actions remapped) |
| All trim tools + Trim/Slip monitors | shortcuts + tools reference; Kdenlive trim UI is native | partial/native |
| Monitor view options (resolutions, safe margins, guides, loop, magnification) | `monitor_options` in every layout JSON | done (as documented targets) |
| Timeline display: filmstrip, waveforms, heights, scroll | `timeline_options` incl. `filmstrip_thumbnails`, page-scroll | done (options) / partial (Kdenlive rendering native) |
| Project panel views (list/icon/freeform), hover scrub | `project_options.view` (Assembly = icon), hover scrub flag | partial |
| Effect Controls rows/keyframes/graphs | mapped to Kdenlive Effect Stack dock | partial/native |
| Transform handles on Program monitor (their #639 gap) | Kdenlive Composite/Transform effects via Effect Stack | native/partial |
| Docking rearrangement, floating/multi-monitor (#493/#466) | Qt docking is native; layouts document target geometry | native |
| Context menus per panel | existing KXMLGUI `ContextMenu` nodes preserved through merges (tested) | partial (preserved, not authored) |
| Theme dark/light | `premiere_dark` + `premiere_light` overlays | done |
| Atomic saves, auto-save versions, crash recovery | atomic writes + timestamped backups + rollback | done |
| Agent surface: CLI/control channel/MCP, 650+ commands | CLI with `--json` (detect/verify/backups) for scripts/agents | partial |
| Own codecs, GPU compositor, exact integer time | Kdenlive/MLT provides engine | n/a |
| Interchange (FCP7 XML, FCPXML, AAF/OMF, EDL, OTIO), `.prproj` import | not config-layer; depends on Kdenlive version's native import/export | n/a (verify in your Kdenlive) |
| Plugins (VST3/OpenFX/UXP), AI features, localization | Kdenlive native plugin hosts where present; patcher adds none | n/a |
| Accessibility (automation ids) | Qt widget names native; patcher adds no widgets | native |

## Legal basis

Same as `../NOTICE.md`: functional conventions only (generic names,
positions, key bindings, dark/light functional palettes), observed from
public documentation. No Adobe/FilmCraft/KDE logos, artwork, fonts,
screenshots, source code, or copied text. Trademarks belong to their
owners; KREMIERE is unaffiliated with Adobe, KDE, and FilmCraft/ArtCraft.
