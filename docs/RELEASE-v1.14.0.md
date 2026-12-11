# v1.14.0 — Companion Workflows (Preview)

First packaged Kremiere release for Windows and Linux x86_64. This release also
publishes the previously local v1.11–v1.13 refinements and launcher.

## Downloads

- Windows: standalone `Kremiere-Launcher-1.14.0-windows-x86_64.exe`, or the ZIP with
  launcher, CLI, guides and licenses. No Python installation required.
- Linux: extract `Kremiere-1.14.0-linux-x86_64.tar.gz` into a permanent folder, run
  `./kremiere-launcher`. Optional menu entry: `./kremiere-launcher --install-desktop`.
- Verify files against `SHA256SUMS`. Windows executables are unsigned.
- Linux requires a glibc 2.35+ x86_64 desktop with X11/XWayland. ARM, musl/Alpine
  and macOS builds are not included.

## What's included

- Image-grounded Editing and classic Color workspaces, six workspace choices,
  screen-size selection and Preview changes.
- Installed/portable Kdenlive detection, optional installation copy, mandatory
  settings snapshots, exact unpatch, transaction recovery and update notices.
- Native external-editor connections for Glaxnimate, Inkscape and Audacity;
  packaged video Edit Clip can open the Workflow Hub.
- Optional Gyroflow, Natron and Subtitle Edit discovery/launch, with explicit
  source-media round trips and missing-tool links.
- A small original creative `.cube` LUT builder and native Speech Editor workflow.
- Source Sans 3 under OFL, native Breeze option and preserved user editor choices.
- Bundled Python/Tcl/Tk/runtime license notices in the archive and Licenses dialog.
- Native Windows/Linux build automation and frozen GUI/Hub/CLI rollback checks.

## Important limits

Target: stable Kdenlive 26.08+. Run Kdenlive once, close it, then patch. Real native
Kdenlive and companion integration/rendering have not been certified on installed
applications; this is a preview release. Existing menu/theme reference-file limits
remain documented. This is not a Lumetri/Essential Graphics/`.mogrt` replica,
sequence-wide text editing or Dynamic Link. Flatpak bridging is not certified.
No companion applications or speech models are silently downloaded. See the
README, companion guide and NOTICE before choosing an external workflow.

## Credits

rufl and AI-assisted development; KDE/Kdenlive/Qt/KDDockWidgets; Adobe Source Sans
under OFL; PhotoGIMP/Diolinux, Blender Industry Compatible keymap, Bforartists,
FilmCraft and prior references for workflow ideas. Optional companion programs
are separate upstream installations with their own licenses. No proprietary Adobe
resources or other creative-pack code/artwork were imported.
