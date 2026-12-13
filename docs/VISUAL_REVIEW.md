# Image-grounded workspace review — v1.12.0

> Requirement update 2026-12-13: **1:1 Premiere Pro 26 / Darkest / Editing
> GUI/UI/UX** is the user-confirmed target; it has not been accepted. This file
> records historical image research, generated geometry and limited live
> palette/layout evidence. It mixes reference versions and does not provide
> same-state application comparisons or paired editing-task results. Use the
> [acceptance contract](APPEARANCE.md#11-gui-ui-and-ux-requirement) for the next
> implementation and validation pass. No new GUI capture was performed for
> this documentation update.

Reviewed 2026-12-11. Scope: classic Premiere Editing and classic Lumetri Color
workspaces, translated to existing Kdenlive docks. This is a public-image study
and generated-geometry check, not a live application audit or measured 1:1 score.

## Images inspected

| ID | Publisher and image | Visible evidence |
|---|---|---|
| E1 | [University of Wisconsin training manual](https://sts.doit.wisc.edu/manuals/premiere-pro/), [interface image](https://sts.doit.wisc.edu/manuals/premiere-pro/images/interface-map.png) | Two similarly sized monitors above; Project lower-left, timeline lower-center/right, narrow level meter at far right; tools between Project and timeline |
| E2 | [Iowa State teaching chapter](https://iastate.pressbooks.pub/visualgraphiccomm2/chapter/chapter-23-premiere-video-pro-production/), [annotated image](https://iastate.pressbooks.pub/app/uploads/sites/53/2021/07/12-24-1-04-User-interface.jpg) | Source is the active upper-left tab, with Effect Controls in that same group; Program occupies the upper-right half |
| C1 | [Adobe classic color overview](https://helpx.adobe.com/premiere/desktop/correct-color/color-correction-fundamentals/about-color-grading.html), [workspace image](https://helpx-prod.scene7.com/is/image/HelpxProd/image807165?wid=1920&fmt=png-alpha) | Scopes left of Program; bins and timeline below those; color controls span the full height at the right |

All three original images were downloaded to a temporary research folder and
opened for direct inspection. The Vancouver Public Library image was blocked
by a challenge page and was not accepted as evidence. Adobe's page HTML was
blocked to the local downloader; its published screenshot was obtained directly
from the image URL exposed by its help page. Source screenshots are not bundled
or modified in the repository. Links identify the exact visual references.

## Findings and changes

1. **Editing — monitor space restored.** v1.11 put Effect Controls in a separate
   third column, making Source and Program too narrow. The generated top row now
   has two 50% groups. Clip Monitor is the initial tab in the left group; Effect
   Stack, Clip Properties and History remain accessible as adjacent native tabs.
   This follows E1/E2. The reference description now describes that same grouping.
2. **Editing — lower row hierarchy.** Project/media/effects tabs receive 26% of
   width, timeline 66%, native mixer 8%. This approximates the broad bins/timeline
   and narrow meter relationship in E1/E2. Kdenlive's mixer is a full native track
   mixer, not Premiere's dedicated master meter; native minimum widths can expand
   it at runtime. No fictional Tools dock was introduced: Kdenlive's native
   timeline toolbar retains that role.
3. **Color — full-height controls.** v1.11 placed Effect Stack in the top row only.
   The generator now supports an independent right sidebar. Color gives it 28%
   of total width, spanning both rows. In the remaining 72%, scopes and Program
   use 44/56 of the top row; Project, timeline and native mixer use 27/65/8 of the
   bottom row. Top row height is 57%. This approximates C1; Effect Stack supplies
   native effect controls and does not become a Lumetri panel.
4. **Nested geometry corrected.** Child splitter coordinates previously started
   at zero even for second/third panels and the lower row. Leaf x coordinates now
   track their row; the bottom container starts at the top row's height. These
   local coordinates follow Kdenlive's public serializer structure. Validation
   rejects overlapping or incomplete child splits.
5. **Screen framing.** The previous generator assumed a 1920x1200 screen. Default
   geometry now targets 1920x1080. `apply --screen-size 1366x768` generates all six
   workspaces for that logical-pixel screen size, including a bounded main window.
   This is an explicit reference size, not automatic display/DPI detection. The
   existing upstream-derived window/toolbar insets remain approximations.

The percentages are implementation choices from visually inspected references,
not precision pixel measurements of a single authoritative Premiere default.
E1/E2 differ in panel heights, showing why a range is more defensible than a
claimed universal geometry. Existing native tab labels, icons and controls remain.

## Use

Close Kdenlive, then generate layouts for the intended display:

```console
python patcher.py --config-dir PATH --kxmlgui-dir PATH apply --screen-size 1366x768
python patcher.py --config-dir PATH --kxmlgui-dir PATH verify
```

The option belongs after `apply`; global path options precede it. Dimensions are
logical pixels, each at least 1024x720. Without the option, the reference size is
1920x1080. Reapplying with the same size is idempotent; another size rewrites the
generated layout files. This does not resize a running application. Choose/import
the generated layout through the installed Kdenlive's layout mechanism. Backup
and rollback remain available. Config/data locations still require validation
against the particular Kdenlive installation.

## Validation and limits

31 unittest cases passed at the original review (2026-12-11); the later
mode-by-mode geometry audit superseded this count — see Addendum 2 and
REFINEMENTS.md (289 tests, live-launched on Kdenlive 26.08.3). Checks cover the Source/Effect Controls tab group,
balanced monitor widths, the Color rail spanning both rows, disjoint frame
rectangles filling the dock area, parent-relative splitter offsets, all six
workspaces at 1024x720 / 1366x768 / 1920x1080 / 2560x1440 / 3840x2160, CLI size parsing,
invalid-size rejection before writes, dry runs and same-size idempotence. Narrow
regions retain the serialized 80px minimum by borrowing width from a larger pane.

These are serialized layout checks. There was no live Kdenlive render to compare
with E1/E2/C1; native minimum sizes, title bars, DPI and theme behavior can change
actual results. Keyboard access, screen-reader support, contrast and focus state
cannot be established from reference screenshots. Live import, resize, restart
and task testing remain the next acceptance step.

[Adobe's newer Color Mode](https://helpx.adobe.com/premiere/desktop/correct-color/color-mode-fundamentals/color-mode-basics.html)
uses a different interface and its own Color Monitor/Clip Grid. This refinement
explicitly targets the classic Color layout and does not claim to implement that
new mode.

Credits: Adobe for the reference interface and public color documentation;
University of Wisconsin Software Training for Students and Iowa State teaching
materials for the annotated Editing references; KDE/Kdenlive contributors for the
native widgets and [dock serialization](https://github.com/KDE/kdenlive/blob/master/data/layouts/editing.json).
All generated geometry and patcher changes are original Kremiere work.

Standalone executable rebuilt with Python 3.13/PyInstaller. Frozen v1.12 smoke:
1366x768 apply, full-height rail, repeated-apply idempotence, JSON verify 17/17,
and exact-content rollback passed on a disposable config.

## Addendum — 2026-12-11: recent Adobe screenshots supersede the classic target

Adobe's current captures (helpx.adobe.com: Premiere 27 Color Mode, Audio
workspace with Essential Sound, the Edit Workspaces list, and the default
workspace) superseded the classic Lumetri Color target above: Color now
maximizes the Program monitor with a full-height right controls rail (Effect
Stack plus scopes tabs), Audio was restructured to
Project/mixer-column/Program/right-rail, and the Text workspace was renamed
Captions and Graphics. See the verification table in REFINEMENTS.md. The
classic-image findings above remain the historical record for Editing geometry.

Subsequent live launches on Kdenlive 26.08.3 (Windows, real profile) verified
the generated Editing layout loading with the dark skin: plain workspace tabs
(Editing/Assembly/Effects/Color/Audio), measured `#1d1d1d` panel and `#202020`
header surfaces, and clean-exit persistence. Remaining visual acceptance:
populated-timeline clip colors, other screen sizes/DPI, and Linux. Unit test
count at time of writing: 91.

## Addendum 2 — 2026-12-11: mode-by-mode re-measure against Adobe captures

Every workspace geometry was re-measured against Adobe's own captures
(Premiere 27 Color Mode screenshot, the annotated Captions and Graphics
workspace image, and the Essential Sound Audio screenshot) plus FilmCraft's
public Assembly/Effects/Color/Editorial reference images:

- **Color:** the controls rail is *not* full-height in Premiere 27 — Program
  dominates (66%), the rail (34%) sits in the top zone only, and the bottom
  strip (controls + filmstrip) spans full width. Our earlier full-height
  rail was wrong; the timeline is the native analogue of the bottom strip.
- **Captions and Graphics:** Text panel top-left (29%), Program center
  (42%), Properties/Graphics Templates rail full-height right (29%),
  Project bottom-left, timeline bottom-center. Ours previously had the bin
  top-right and no right rail beyond tabs; rebuilt to the capture.
- **Audio:** Essential Sound rail is 29% (ours was 20%); clip-mixer column
  narrowed to 17%. **Assembly:** Project Bin enlarged to 40%.
  **Effects:** top row 30/40/30. **Editing:** bottom bin narrowed to 20%.

Live verification on Kdenlive 26.08.3 (Windows): generated Editing and
Effects layouts rendered with the dark skin after re-applying the patch;
skin rc keys (`ColorScheme=KremiereDark`, `#1d1d1d` monitor surrounds,
timeline clip colors) persisted through a clean exit. The remaining four
modes are geometry-validated only (all six layouts partition correctly at
five screen sizes in unit tests): Kdenlive's workspace tabs are
custom-drawn (no UIA names) and the Alt+Shift workspace shortcuts are not
bound to layout switching, so automated per-mode capture was not reliable
this session. Unit tests: 92.

## Addendum 3 — 2026-12-13: Editing mixer closed, monitor guide colors skinned

Premiere's Editing workspace has no mixer panel (audio meters are a narrow
strip inside the timeline panel), so the generated Editing layout no longer
gives Kdenlive's native mixer its own bottom-right leaf: the timeline now
spans the full bottom-right (80%), and the mixer remains available as a
closed dock via the Window menu, matching the Color layout precedent. The
skin also now covers the two monitor paint colors Kdenlive actually reads
from config — `safeColor` (QML safe-zone borders, verified in
`Safe169.qml`/`Safe916.qml`) and `overlayColor` (monitor effect overlays) —
using Premiere's white safe guides and accent-blue handles instead of
Kdenlive's amber/cyan defaults. Both are user-customizable with the same
never-overwrite-user-custom rule as clip colors. GUI is busy this session
(foreground application active), so no new live capture was taken; the
layout change is covered by geometry tests and the color keys by
apply/deselect unit tests.
