# Creative-pack lessons applied to Kremiere

Reviewed 2026-12-11. The aim is a clear, reversible editing environment, not a
claim that one patch is objectively the most elegant or has reached 1:1 parity.

| Reference | Useful lesson | Kremiere refinement |
|---|---|---|
| [PhotoGIMP](https://github.com/Diolinux/PhotoGIMP) | Familiar tool positions/shortcuts, more canvas, dedicated identity, run once before patching, backup instructions | Image-grounded workspace geometry; clear first-run flow; mandatory baseline backup; native desktop entry; packaged downloads |
| [Blender Industry Compatible keymap](https://docs.blender.org/manual/en/latest/interface/keymap/industry_compatible.html) | Preserve familiar habits without implying identical tools/behavior | Only remap real existing actions; document the capability boundary |
| [Bforartists](https://www.bforartists.co/features) | Discoverable actions, consistent UI, accessible entry points and documented differences | Shared launcher/Hub styling; Preview changes; workspace chooser; companion status with explicit missing-tool links |
| [FilmCraft UI checklist](https://github.com/storytold/filmcraft/blob/main/docs/ui-parity.md) | Separate feature presence from usable behavior | No fidelity percentage inferred from file counts; explicit native-integration acceptance work |
| [Kdenlive native integrations](https://docs.kdenlive.org/en/getting_started/configure_kdenlive/configuration_environment.html) | Use the application's own supported hooks | Native Edit Clip/default-app connections and Glaxnimate animation flow rather than invented commands |

PhotoGIMP is a configuration pack; Bforartists is a maintained application fork.
The latter can change internals a config-only patcher cannot. We borrow workflow
ideas and credit them, without copying GPL code, splash artwork or branding.
Kremiere also avoids bulk-dropping configuration over an existing user's profile:
it keeps custom actions/editor choices, previews its scope and retains a baseline.

## Shipped in v1.14

- Workspace selection and a read-only change preview before mutation.
- Optional companion path setup and a shared-style Workflow Hub, reachable from
  supported native video Edit Clip in packaged builds.
- A small original creative LUT exporter using native Apply LUT as interchange.
- Speech Editor first in Captions and Graphics, correcting the older blanket claim of no text-based
  editing. The source-transcript/timeline distinction remains explicit.
- Native/AppImage Linux detection, settings-only Linux default and a user-local
  desktop entry, alongside Windows portable executables.
- Reproducible native build recipes, frozen GUI/Hub/CLI/rollback smoke checks,
  platform-labeled archives, source provenance and SHA-256 checksums.
- Original dark skin (KDE scheme "Kremiere Dark", per-type clip colors, monitor
  surround) and workspace layouts re-verified against recent Adobe screenshots
  (see the verification table in REFINEMENTS.md).

## Still open

Real Kdenlive/companion dispatch and rendering tests; broader DPI/accessibility
checks; an optional public-license icon theme with per-action coverage; and
deeper timeline behavior work upstream.
A dedicated proprietary-style splash or copied product tile does not resolve
these gaps and is not included.
