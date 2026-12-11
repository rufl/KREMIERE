# KREMIERE

Restructure and skin Kdenlive to match Adobe Premiere Pro — menus, workspace
layouts, keyboard shortcuts, and theme — at the config layer only. No binary
or resource edits; pure KXMLGUI/XML/JSON overrides in your user config.
Python 3.13 standard library only; zero dependencies at runtime.

## What it does

`apply` (auto-backs-up first):

- **Menubar** — merges Premiere Pro menus (`Clip`, `Sequence`, `Markers`,
  `Graphics`) into your existing `kdenliveui.rc` in Premiere order, or creates
  `menubar.xml` if none exists. Existing/custom menus and actions preserved.
- **Shortcuts** — remaps actions *already present* in `kdenliverc [Shortcuts]`
  (and `shortcuts.xml` if present) to Premiere keys: `I`/`O` in/out, `,`/`.`
  insert/overwrite, `V`/`C`/`H`/`Z` tools, space transport. Unknown/custom
  keys untouched. Full table written to `premiere_shortcuts.json`.
- **Workspaces** — `layouts/premiere_editing.json`, `premiere_effects.json`,
  `premiere_color_audio.json` (project | monitors / timeline / effects panels).
- **Theme** — `themes/premiere.kxmltheme`, dark Premiere palette (`#232323`,
  `#0078d7` highlight).

Idempotent: re-running `apply` changes nothing and takes no extra backup.
`rollback` restores the pre-patch backup and deletes files KREMIERE created.

## Roadmap & completion

Actionable completion: **12 of 15 items done (80%)** — green shipped,
amber pending next, grey closed by design (native/n-a). Full detail:
[`docs/ROADMAP.md`](docs/ROADMAP.md).

```mermaid
flowchart TB
    subgraph D["DONE — shipped (v1.1.0–v1.10.0)"]
        direction LR
        F1["Foundation: detection, atomic writes, backups, rollback"]
        F2["Menus: 9 Premiere-order KXMLGUI menus"]
        F3["Keyboard: 77 gated Premiere remaps"]
        F4["Workspaces: 6 documented + splitters"]
        F5["Themes: dark / light / black"]
        F6["Display options: monitors, timeline, timecode, export"]
        F7["Real dock layouts: 6x _kddock.json generated"]
        F8["Agent surface: --json, parity command"]
        F9["Standalone exe, 20 tests, docs"]
        F1 --> F2 --> F3 --> F4 --> F5 --> F6 --> F7 --> F8 --> F9
    end
    subgraph P["PENDING — next"]
        direction LR
        P1["Verify _kddock.json in live Kdenlive"]
        P2["Re-ground menus/shortcuts vs real kdenliverc"]
        P3["Author per-panel ContextMenu nodes"]
        P1 --> P2 --> P3
    end
    subgraph N["CLOSED — native / n-a by design"]
        direction LR
        N1["Lumetri / Essential Graphics / text-editing: n/a"]
        N2["Codecs, GPU, interchange, .prproj: Kdenlive native"]
        N3["Plugins, AI, MCP/engine control: native / n/a"]
    end
    F9 --> P1
    classDef done fill:#1f6f43,color:#fff,stroke:none
    classDef pend fill:#b07d10,color:#fff,stroke:none
    classDef na fill:#555,color:#fff,stroke:none
    class F1,F2,F3,F4,F5,F6,F7,F8,F9 done
    class P1,P2,P3 pend
    class N1,N2,N3 na
```

| Phase | Status |
|---|---|
| R1 Foundation (detection, backups, atomic writes) | done — ██████████ 100% |
| R2 Menus & keyboard (9 menus, 77 gated remaps) | done — ██████████ 100% |
| R3 Workspaces & themes (6 layouts, 3 palettes) | done — ██████████ 100% |
| R4 Display options (monitor/timeline/timecode/export) | done — ██████████ 100% |
| R5 Measurement & agents (`parity`, `--json`) | done — ██████████ 100% |
| R6 Real dock layouts (`*_kddock.json`) | generated — █████░░░░░ 50% (in-app verify pending) |
| R7 Packaging & docs (exe, tests, HISTORY/PARITY) | done — ██████████ 100% |
| P3 ContextMenu authoring | pending — ░░░░░░░░░░ 0% |

## Usage

```bat
kremiere.exe detect     REM locate Kdenlive config (or: python patcher.py detect)
kremiere.exe backup     REM manual snapshot to sibling .kremiere_backups\
kremiere.exe apply      REM patch (backs up automatically first)
kremiere.exe verify     REM check menubar/layouts/theme/shortcuts
kremiere.exe rollback   REM restore latest backup, remove created files
kremiere.exe backups [--keep N]  REM list backups; prune all but newest N
kremiere.exe uninstall  REM alias for rollback
kremiere.exe parity [--min N]  REM score installed config vs Premiere references
```

Options (before the subcommand): `--config-dir PATH`, `--kxmlgui-dir PATH`
override auto-detection (also `KREMIERE_KDENLIVE_CFG` / `KREMIERE_KXMLGUI_DIR`).
`apply --dry-run` prints intent without writing; `apply --force` re-merges.
`--json` (before the subcommand) emits machine-readable output for
`detect` / `verify` / `backups` / `parity`, for scripts and agents.

Backups live in a `.kremiere_backups` folder next to your Kdenlive config
folder (never inside it), timestamped, with a `manifest.json`.

## Standalone executable (no Python needed)

```bat
build_exe.bat
```

Uses PyInstaller (`pip install pyinstaller` on the build machine only) and
produces `dist\kremiere.exe` (~9 MB, single file).

## Development

```bash
python -m unittest discover -s tests -v
```

Covers the apply → verify → re-apply (idempotent) → rollback cycle on a
throwaway config, including preservation of custom menus/shortcut keys.

## Parity goals, translated from FilmCraft's clean-room aims

FilmCraft pursues functional parity with Premiere Pro: same panels,
workspaces, tools and shortcuts, rebuilt clean-room. KREMIERE applies the
same targets at Kdenlive's config layer (no engine/codec work — Kdenlive
already provides those):

| Aim | KREMIERE translation | Status |
|---|---|---|
| Menus | Premiere menu order merged into KXMLGUI | done |
| Keyboard | Premiere keys remapped where actions exist | done |
| Tools | V/C/H/Z, Q/W ripple, E extend, Ctrl+K add-edit | done (gated) |
| Workspaces | Assembly/Editing/Effects/Color/Audio/Text geometry + splitters; real Kdenlive dock layouts (`*_kddock.json`, Manage Layouts format) | done |
| Monitors | playback/paused resolution, safe margins, guides, loop | done (options) |
| Theme | dark + light + black functional palette overlays | done |
| Atomic saves / recovery | atomic writes + timestamped backups | done |

Hard limits (recorded per-layout in `unmapped_panels`): no Lumetri-equivalent
color panel, no Essential Graphics equivalent, no text-based editing.
Source/Program map to Kdenlive's Clip/Project Monitor widgets.
Layouts document the target geometry regardless, so mapping is explicit.

This project is not affiliated with Adobe, KDE, or FilmCraft — see
`NOTICE.md`. Only functional conventions (names, positions, keys) are
mirrored; no logos, artwork, fonts, or copied assets/text.

Full version-by-version history, inspirations, and credits:
[`docs/HISTORY.md`](docs/HISTORY.md); roadmap & completion:
[`docs/ROADMAP.md`](docs/ROADMAP.md); FilmCraft-aim mapping:
[`docs/PARITY.md`](docs/PARITY.md).

## License

MIT — see [`LICENSE`](LICENSE). (Third-party trademarks and projects
referenced for interoperability belong to their owners — see
`NOTICE.md`.)