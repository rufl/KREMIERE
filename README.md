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

## Usage

```bat
kremiere.exe detect     REM locate Kdenlive config (or: python patcher.py detect)
kremiere.exe backup     REM manual snapshot to sibling .kremiere_backups\
kremiere.exe apply      REM patch (backs up automatically first)
kremiere.exe verify     REM check menubar/layouts/theme/shortcuts
kremiere.exe rollback   REM restore latest backup, remove created files
kremiere.exe backups [--keep N]  REM list backups; prune all but newest N
kremiere.exe uninstall  REM alias for rollback
```

Options (before the subcommand): `--config-dir PATH`, `--kxmlgui-dir PATH`
override auto-detection (also `KREMIERE_KDENLIVE_CFG` / `KREMIERE_KXMLGUI_DIR`).
`apply --dry-run` prints intent without writing; `apply --force` re-merges.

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

## License

MIT — see `LICENSE` if present in repo root.