> v1.19 adds Hub source-media QC and transcript range search (media review
> panel, JSON report) and source-stem dialogue ducking (FFmpeg sidechain
> render to a new WAV). v1.18 adds multicam XML slips, lift/gamma/gain color presets into a project
> copy, a melt render queue and B-roll suggestions. v1.17 adds Hub FFmpeg media tools (loudness, silence trim, denoise/dehum,
> static reframe, scene markers into a project copy), a whisper.cpp transcribe
> v1.15 added the original "Kremiere Dark" KDE color scheme, per-type timeline
> clip colors and screenshot-verified workspace layouts. v1.14 added workspace
> selection, Preview changes, companion setup and the packaged Workflow Hub.
> Linux defaults to mandatory settings-only backup and supports a user-local
> desktop entry. See the current README and COMPANIONS.md; the v1.13 details
> below remain the baseline behavior unless superseded.

# Kremiere Launcher — v1.13.0

The Windows desktop launcher detects Kdenlive, backs up the files it will change,
applies the Kremiere configuration and restores the original settings on demand.
It can also retain a full copy of a recognized installation folder. It never
patches executable/DLL files, overwrites an installer or downgrades Kdenlive.

## Run

Build with `build_exe.bat`, then open `dist/kremiere-launcher.exe`. No Python is
needed for the packaged app. From source, use `py -3.13 launcher.py`; that Python
installation needs Tcl/Tk. The CLI remains available as `dist/kremiere.exe`.

1. Install and run Kdenlive once, then close it. The launcher targets stable
   Kdenlive 26.08 or later because the generated workspaces use KDDockWidgets.
2. Open the launcher. Detection checks the saved choice, `KDENLIVE_EXE`, PATH,
   Windows uninstall registry entries and standard installation directories.
   Use Browse for a portable installation or a custom location.
3. Check reference screen size and backup options. Settings use logical pixels.
   Expand the path section if your installation uses a nonstandard profile.
4. Click **Back up & patch**. Full installation copy is selected by default;
   settings backups are always created. Full copy requires a recognized folder
   named for Kdenlive with a `share/` directory, and sufficient free space. For
   other packages, deselect full copy to retain the mandatory settings backup.
5. Click **Open Kdenlive**. The launcher writes the source-verified startup
   layout setting to request the selected workspace and puts its workspaces
   first in the native layout order. Layout loading and the dark skin were
   live-verified on Windows Kdenlive 26.08.3.
   Launch through the Kremiere launcher for full QML parity: the
   launcher sets `QT_PLUGIN_PATH` and `QML_DISABLE_DISK_CACHE=1`.
   Starting `kdenlive.exe` directly (Start menu/shortcut) loads
   Kdenlive's embedded compiled QML units instead of the patched
   sources, so embedded-QML colors (monitor in/out labels, playhead,
   track tint) stay stock while profile settings (menus, layouts,
   clip colors, widget style) still apply. Verified A/B on
   26.08.3: direct launch shows the stock green "In Point" label;
   launcher launch shows the patched accent.
6. Close Kdenlive and click **Unpatch / restore settings** to restore the baseline.

An existing CLI patch is not silently adopted: use that patcher's `rollback`
first. Launcher backups and CLI backups have different manifests and should be
restored with the tool that created them.

## What the backup covers

The launcher snapshots the real settings file, optional shortcut XML, both user
KXMLGUI override filenames and every layout/theme/reference file it can modify.
It records which files did not exist so unpatching can remove only generated
files. Existing settings are copied byte-for-byte, with SHA-256 integrity values.
Large proxy/model/cache directories are not copied as part of this settings
snapshot. The optional installation copy covers the recognized installation
folder, preserving symlinks instead of following them outside that folder.

By default, state and backups live under `%LOCALAPPDATA%\Kremiere`. The backup
folder is editable. Installation copies are retained; they are not automatically
written over Program Files. Unpatch restores settings only, because binaries
were never modified. The installation copy can be kept for manual version
recovery. Reusing an identical installation avoids copying it on every reapply.

Each apply also captures a current-state snapshot. Reapplying keeps the original
baseline; a failed patch restores the immediately preceding state. A recovery
record is persisted before mutation, so **Unpatch** also handles an interrupted
patch. Backup hash/target checks precede restoration. An OS lock prevents two
launcher patch/restore operations from writing concurrently.

Unpatching saves a separate **before-unpatch** safety snapshot before restoring
the baseline. This preserves settings changed after patching for later manual
recovery, although those changes are not merged into the restored baseline.
Backups are not automatically pruned. Keep the backup folder and `state.json`
together. Corrupt state is reported rather than silently treated as a fresh setup.

## Native paths and startup layout

The main settings file and data folder are separate:

| Platform | Settings | Layout/data root |
|---|---|---|
| Windows | `%LOCALAPPDATA%\kdenliverc` | `%LOCALAPPDATA%\kdenlive` |
| Linux source use | `$XDG_CONFIG_HOME/kdenliverc`, usually `~/.config/kdenliverc` | `$XDG_DATA_HOME/kdenlive`, usually `~/.local/share/kdenlive` |
| macOS source use | `~/Library/Preferences/kdenliverc` | `~/Library/Application Support/kdenlive` |

Windows is the packaged/tested build target. AppImage/Flatpak sandbox paths and
portable Qt configurations may require explicit paths and are not certified by
this launcher. It does not recursively copy `/usr`, home folders or arbitrary
parent directories. Full installation copy intentionally refuses unrecognized
layouts. Symbolic-link configuration profiles are refused to keep targets bounded.

Paths follow the [Kdenlive manual](https://docs.kdenlive.org/en/getting_started/configure_kdenlive/configuration_info.html).
Native startup layout activation uses `[unmanaged] kdockLayout` and `layoutsOrder`,
verified against [26.08.3 settings](https://github.com/KDE/kdenlive/blob/v26.08.3/src/kdenlivesettings.kcfg)
and the [startup reader](https://github.com/KDE/kdenlive/blob/v26.08.3/src/core.cpp).
A later live check confirmed the KDE color scheme is consumed (see
[APPEARANCE.md](APPEARANCE.md)); menu XML uses Kdenlive's native `<MenuBar>` form.

## Update notices

Checks run in a background thread at launcher startup when enabled, when
**Check updates** is clicked and every 24 hours while the launcher stays open.
There is no background service or scheduled task after it closes.

- Kdenlive: reads the stable release heading on the official
  [download page](https://kdenlive.org/download/). Daily builds are not used.
- Kremiere: reads GitHub's latest stable release metadata. If no release has been
  published (404), it reads only the `PATCHER_VERSION` literal from the public
  `main` branch. Source-channel notices are labeled; fetched source is never run.
- Version comparisons are numeric, including multi-digit patch numbers.
- Network failures, changed page formats and rate limits are shown as unavailable
  checks, not as evidence that the installation is up to date. Last successful
  results remain cached with their date.
- The installed executable's hash is compared with the last patched identity.
  A changed installation produces a warning and blocks launcher-driven opening
  until the user unpatches or reapplies. When the bundled patcher is newer than
  the active patch, opening the launcher detects Kdenlive and applies the latest
  patch automatically (once per session, original baseline preserved); when the
  installation changed since patching it still warns instead of auto-applying.
  Headless equivalent: `kremiere-launcher --apply-latest`.

Notices do not automatically download/install Kdenlive or replace the launcher.
Use the official links. Publish a GitHub release or update the public source
version to make new Kremiere patches discoverable; local unpushed work is not an
update available to other users. Checks send normal HTTPS requests to KDE/GitHub;
project contents and settings backups are not uploaded.

## Appearance

The launcher bundles unchanged Source Sans 3 Regular under OFL 1.1 and displays
its license through **Font license**. Windows loads it privately for this process;
it is not installed system-wide or injected into Kdenlive. Fallbacks use existing
system fonts. Its transport file decodes to the exact upstream TTF bytes; hashes
and source URLs are recorded in `assets/fonts/PROVENANCE.json`.

The Breeze option sets Kdenlive's supported `[startup] force_breeze` and
`use_dark_breeze` preferences. It uses icons already supplied with Kdenlive;
no Adobe application icons or proprietary resources are extracted. See the
[font/icon assessment](APPEARANCE.md) for closer licensed alternatives and limits.

## Diagnostics and validation

```console
py -3.13 launcher.py --status
py -3.13 launcher.py --check-updates
kremiere-launcher.exe --status --output launcher-status.json
kremiere-launcher.exe --verify-ui --output launcher-ui.json
```

The GUI diagnostic initializes a withdrawn window and reports font/license
availability without detecting, patching or launching Kdenlive. Supply `--output`
for the windowed executable, which has no console.

289 tests pass, including fake-installation backup, exact unpatch, reapply,
write-failure recovery, running-process refusal, installation changes, backup
corruption, profile isolation, metadata preservation, official-feed parsing,
404 source fallback, network errors, font integrity and GUI initialization.
The real feeds were checked: Kdenlive 26.08.3 and published Kremiere source 1.10.0
on 2026-12-11. These are dated observations, not hardcoded release numbers.

A real Kdenlive 26.08.3 installation is present on the Windows development
machine: live launches verified layout loading, the KDE color scheme and
plain workspace tabs, with clean-exit settings persistence. Still open:
populated-timeline clip-color capture, other screen sizes/DPI, Linux live
acceptance, and end-to-end native rendering/companion dispatch. Live
screenshots are kept outside the repository.

Packaged validation (v1.13): standalone GUI diagnostic initialized Source Sans 3
and found its license; frozen status/update checks passed against live official
feeds; frozen CLI apply/verify/rollback passed on a disposable config. The GUI
patch/unpatch callback cycle also passed against a fake installation in tests.
