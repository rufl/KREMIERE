# Premiere workflow refinements — v1.11.0

Reviewed 2026-12-11. Research is from public project documentation; project claims
are not independent testing. No Premiere installation or side-by-side screenshots
were available. No legal clearance is claimed.

## Findings and translation

| Reference | What matters for Kremiere | Decision |
|---|---|---|
| [FilmCraft UI checklist](https://github.com/storytold/filmcraft/blob/main/docs/ui-parity.md) | Docking, keyboard behavior, monitor controls, timeline display, context menus and accessibility each need separate evidence | Improve positions and native settings; distinguish reference specifications from implemented behavior |
| [FilmCraft overall assessment](https://github.com/storytold/filmcraft/blob/main/docs/target-app-parity.md) | Presence counts can overstate readiness; effects, formats, performance and stability need behavior tests | Label Kremiere parity as config coverage; do not claim a clone percentage |
| [Wabcut roadmap](https://github.com/sorsama/wabcut/blob/main/docs/roadmap.md) | Reset/lock workspaces, keyboard panel navigation, disabled-action explanations and scalable UI are useful usability targets | Preserve native docking and menus; defer lock/reset/focus changes until actual IDs and behavior are verified |
| [Wabcut keymap](https://github.com/sorsama/wabcut/blob/main/docs/keymap.md) | Separate platform and panel contexts; shortcut import needs real exported-file evidence | Recognize Kdenlive ActionProperties XML; do not add unverified Premiere .kys support or assume macOS is Ctrl-to-Cmd replacement |
| [Velo](https://github.com/notune/velo) | A two-monitor editing layout, visible effect controls, waveforms and direct manipulation reinforce familiarity | Retain dual monitors, move bins beside the timeline, enable native waveforms. Earlier dismissal of Velo as non-Premiere was inaccurate |
| [CakeDev4k theme](https://github.com/CakeDev4k/premiere-pro-theme) | Different UI surfaces can require different theme mechanisms | Keep palettes original; do not copy DLL hooks or promise an inert XML overlay skins Kdenlive |
| [Olive](https://github.com/olive-editor/olive) | An independently developed editor, currently documented as alpha | No code transfer; no claim that its README establishes Premiere UI parity |
| [Kadro](https://github.com/kadro-studio/kadro) | Simple mode/onboarding, snapping and accessible controls are useful general ideas; it targets several editors | No Premiere layout authority; tutorials or simplified workspaces are future options |
| [zahntron preset](https://github.com/zahntron/Davinci-Resolve-Shortcuts-for-Kdenlive) | Native shortcut scheme delivery offers a useful migration path | Credit the precedent; use upstream Kdenlive for verified identifiers rather than importing another editor's mappings |

## Implemented

- Editing: Effect Controls/History upper-left, Clip Monitor and Project Monitor
  alongside; Project bin/media/effects tabs lower-left, timeline lower-center,
  native mixer lower-right. The mixer is Kdenlive's mixer, not a separate replica
  of Premiere's output meter. Color and Audio retain a bin next to the timeline.
- Five actual global preferences in kdenliverc: `[bin] hoverPreview=true`;
  `[timeline] videothumbnails=true`, `audiothumbnails=true`, `autoscroll=true`;
  `[unmanaged] snaptopoints=true`. They are applied even if no Shortcuts group
  exists, only when a parseable kdenliverc exists. Close Kdenlive first. Backup
  and rollback cover these settings; unrelated values are preserved.
- Fifteen native action aliases: selection, razor, transport/shuttle, frame steps,
  in/out and range navigation, insert/overwrite, add edit. Only actions already
  present are changed. This does not populate absent default-action entries.
- Support `<ActionProperties><Action name="..." shortcut="..."/></ActionProperties>`
  in shortcuts.xml as well as the earlier `<shortcut>` format. Native scheme
  import/discovery outside that file remains future work.
- Dock validation checks frame/tree bijection, nonempty tab groups, active tab,
  widget uniqueness, closed/visible coverage and positive frame size. `verify`
  and workspace coverage reject a corrupt real dock tree. Width rounding keeps
  generated rows contiguous at the current 1914-pixel reference width.
- Reference layout options explicitly identify themselves as reference-only;
  coverage output explains its limits. Theme activation is still unverified.

Identifiers and preference facts were checked against
[Kdenlive settings](https://github.com/KDE/kdenlive/blob/master/src/kdenlivesettings.kcfg),
[its native Premiere scheme](https://github.com/KDE/kdenlive/blob/master/data/shortcuts/Premiere)
and [its dock serialization](https://github.com/KDE/kdenlive/blob/master/data/layouts/editing.json).
Native IDs were checked using the scheme; the scheme file was not redistributed.
Its upstream attribution names Bruno Santos (see Kdenlive REUSE.toml). The new
alias code uses Kremiere's independently maintained functional key conventions.

## What still prevents almost 1:1 behavior

| Priority | Work | Acceptance evidence |
|---|---|---|
| P1 | Test all six generated layouts in a real supported Kdenlive release | Import/select, resize, restart, reset; no hidden essential panels or dock loss |
| P1 | Replace fixed reference screen geometry with tested screen-aware sizing | 1366x768, 1920x1080 and 4K/150% DPI; panel minimum sizes and window remain usable |
| P1 | Verify native config/data locations per OS and Kdenlive generation | Match actual files written by that installation; do not assume kxmlgui5 and config/layouts are universally consumed |
| P1 | Use a supported KDE color scheme mechanism and select it explicitly | Real application screenshots across native menus, docks, monitor surrounds and timeline |
| P2 | Audit keyboard conflicts and actual panel focus actions | V/C, I/O, J/K/L, insert/overwrite, add edit work in intended context; custom bindings and text input remain usable |
| P2 | Audit menu placement and actual KXMLGUI consumption | Existing core/plugin actions remain reachable; no empty or inert cloned menu rows |
| P2 | Measure relative positions from public workspace documentation | Compare normalized panel bounds and task completion; no redistribution of proprietary screenshots |
| P3 | Author context menus only after identifying native extension points | Existing dynamic actions preserved; no fictional commands |

[Adobe's public workspace documentation](https://helpx.adobe.com/premiere/desktop/get-started/tour-the-workspace/what-are-workspaces.html)
is the primary workflow reference. Premiere has multiple versions, workspaces and
user layouts; a single exact geometry cannot represent every configuration.
The current placement is an original workflow approximation, not measured 1:1.
A config patcher cannot implement missing trim semantics, keyframe graphs,
monitor handles, text editing, export engines or proprietary panels by setting
JSON booleans. Such work needs Kdenlive upstream changes or a separately scoped
frontend. Existing native features are not proof of Premiere-equivalent behavior.

## Legal and credit policy

Keep Kremiere's own identity and native Kdenlive assets. Reuse no Adobe icons,
logos, fonts, artwork, binaries, screenshots or proprietary source. No FilmCraft,
Wabcut, Velo, Kadro, Olive or theme-mod implementation/assets were imported.
Credit ideas separately from dependencies; the MIT patcher license does not
relicense Kdenlive or other referenced projects.

[Adobe's trademark guidance](https://www.adobe.com/legal/permissions/trademarks.html)
restricts logos, implied endorsement and confusingly similar names. Attribution
and independent implementation do not eliminate legal risk, including possible
overall visual-identity concerns. The existing KREMIERE name is not legally
cleared. Qualified legal review is needed before claiming that a very close
visual reproduction is safe to distribute. See [NOTICE](../NOTICE.md).

Credits: rufl and AI-assisted development for this implementation; KDE/Kdenlive
contributors for native configuration facts and docking format; FilmCraft/ArtCraft,
sorsama/Wabcut, notune/Velo, CakeDev4k, Olive contributors, Kadro contributors and
zahntron for the distinct public references above. Adobe is a reference product,
not an affiliate or sponsor.

## Validation and delivery

25 unittest cases pass, including native action remapping, both XML forms,
preference restoration, repeated-apply idempotence, widget duplication, corrupt
frame references and contiguous rows. This proves generated-file behavior only;
no live Kdenlive or Premiere parity test was performed. The standalone executable
was rebuilt with Python 3.13/PyInstaller and passed a throwaway-config apply,
17/17 verify, JSON verify and exact-content rollback smoke test.
