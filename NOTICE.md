# NOTICE — affiliation, trademarks, clean-room basis

KREMIERE is an independent, unofficial configuration patcher for Kdenlive
(the KDE/GPL video editor). It is **not affiliated with, sponsored by, or
endorsed by** Adobe Inc., the KDE Project, or the FilmCraft/ArtCraft project.
All trademarks (including Adobe, Premiere Pro, Kdenlive, KDE, FilmCraft)
belong to their respective owners and are used here only nominatively, to
describe compatibility of *functional* layout, menu order, and keyboard
conventions.

## What is (and is not) copied

- References: functional workflow conventions observed from public
  documentation and ordinary use — generic panel/menu names (File, Edit,
  Timeline), panel *positions* in a workspace, single-key shortcut
  conventions (I/O, ,/. , V/C/H), and a dark-gray functional color palette.
- NOT copied: no Adobe logos, proprietary icons, artwork, proprietary fonts, screenshots, source
  code or help text; no proprietary assets of any project.
  All code, layout JSON, XML, and theme values in this repo are original.
- FilmCraft (storytold/filmcraft) was used as a *reference for goals*, and
  (v1.15) for publicly reported measured color values of Premiere's darkest
  UI. Those numeric measurements are facts about a UI's appearance; the KDE
  scheme, Qt palettes and launcher styles implementing them are original
  Kremiere code. No FilmCraft code, assets, text or screenshots were copied.

Layout similarity is pursued for interoperability/workflow familiarity
(the same basis on which clean-room functional clones are built), not to
pass KREMIERE off as any vendor's product. If you are a rights holder with
a concern, open an issue and it will be addressed promptly.

## Limits of this policy

Independent implementation and attribution are risk-reduction practices, not a
legal clearance or a guarantee against claims. UI similarity can raise copyright,
trademark or trade-dress questions depending on the facts and jurisdiction.
Do not describe this project as legally approved, Adobe endorsed, or a perfect
clone. Adobe's published trademark guidance also addresses confusingly similar
product names; the existing KREMIERE name has not received legal clearance.
Public distribution intended to closely reproduce an overall visual identity
should receive qualified legal review.

Policy reference: https://www.adobe.com/legal/permissions/trademarks.html
Reviewed 2026-12-11. No third-party implementation or assets were imported in v1.11.

## Redistributed open-source font (v1.13)

Source Sans 3 Regular is distributed unchanged under the SIL Open Font License
1.1, with its copyright/reserved-name notice and complete license in
`assets/fonts/LICENSE.md`. Source/provenance hashes accompany it. The launcher
makes that license readable through its Font license dialog. The font remains
OFL-licensed and is not covered by the patcher's MIT license. It is an explicitly
licensed open-source Adobe font, not an extracted proprietary application font.

The optional Breeze preference selects resources already supplied by Kdenlive.
No Spectrum, Lucide, Material or proprietary Adobe icon files are bundled in
v1.13. Their possible use is assessed in docs/APPEARANCE.md, not legally approved.

## v1.14 workflow references

PhotoGIMP/Diolinux, Blender's Industry Compatible keymap and Bforartists informed
configuration-pack usability and discoverability. Their code, splash artwork,
icons and branding were not imported. Companion paths invoke separately installed
Glaxnimate, Inkscape, Audacity, Gyroflow, Natron or Subtitle Edit through documented
native integration or explicit user launch. Those projects retain their own
licenses; no companion executable/code is redistributed. Creative LUT generation,
workflow UI and desktop-entry code are original MIT-licensed Kremiere code.


## v1.14.1 companion research and original graphics

LUTCalc by Ben Turley (cameramanben) is a linked GPLv2 color-tool reference.
Auto-Editor by WyattBlue and contributors is an optional separately installed CLI;
its repository is Unlicensed/public domain, while distributed app/binary licensing
must be checked upstream. whisper.cpp (ggml-org and contributors) is recorded as a
future offline-transcription candidate, not bundled or installed. No code, models,
project artwork or binaries from these projects are included. The lower-third SVG
generator and workflow/job code are original MIT-licensed Kremiere code and use
system sans-serif fonts without embedding proprietary font resources.
