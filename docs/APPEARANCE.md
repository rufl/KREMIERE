# Fonts and icons — license-aware options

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

## What we can do next without extracting Premiere resources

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
