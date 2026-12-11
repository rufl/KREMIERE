> v1.14 release pass: workspace chooser, preview, supported companion hooks,
> Workflow Hub, creative LUT exporter and Linux desktop/build support implemented.
> [Companion boundaries](COMPANIONS.md) and [creative-pack lessons](CREATIVE_PACK_REVIEW.md).
> Real installed-Kdenlive/companion integration validation remains open.

> v1.13: native launcher, full/settings backups, transactional unpatch and
> official update notices implemented; licensed launcher font bundled. See
> [launcher](LAUNCHER.md) and [appearance assessment](APPEARANCE.md). Live Kdenlive
> installation/upgrade testing and an optional licensed icon theme remain open.

> v1.12 image review: Editing tab grouping and classic Color full-height rail
> implemented; explicit reference screen sizing and split tiling checks added.
> [Image evidence and acceptance limits](VISUAL_REVIEW.md). Live Kdenlive validation
> remains pending; these changes do not increase a measured fidelity percentage.

> v1.11 review (2026-12-11): counts below are historical config milestones,
> not measured Premiere fidelity. Display specs and theme overlays are not
> proof of runtime behavior. See [refinements](REFINEMENTS.md) for current evidence.

# Roadmap & completion

Where KREMIERE stands and what remains. Statuses: **done** = shipped in
the version noted, **partial** = shipped approximation, **pending** =
planned but blocked on a live Kdenlive install or future work,
**native / n/a** = closed — Kdenlive already provides it, or engine work
a config patcher cannot do (not planned, by design).

Actionable completion: **12 of 15 items done (80%)**. The 3 remaining
items are under Pending; the closed native/n-a rows are not counted in
that fraction.

## Graphical roadmap

```mermaid
flowchart TB
    subgraph D["DONE — shipped (v1.1.0–v1.10.0)"]
        direction LR
        F1["Foundation: detection, atomic writes, backups, rollback v1.1-1.3"]
        F2["Menus: 9 Premiere-order KXMLGUI menus v1.1+"]
        F3["Keyboard: 77 gated Premiere remaps v1.1-1.5"]
        F4["Workspaces documented: 6x geometry+splitters v1.4-1.5"]
        F5["Themes: dark/light/black v1.6/v1.9"]
        F6["Display options: monitors, timeline, timecode, export v1.5-1.8"]
        F7["Real dock layouts: 6x _kddock.json generated v1.10"]
        F8["Agent surface: --json, parity cmd v1.6-1.7"]
        F9["Standalone exe + 20 tests + docs v1.1-v1.10"]
        F1 --> F2 --> F3 --> F4 --> F5 --> F6 --> F7 --> F8 --> F9
    end
    subgraph P["PENDING — next"]
        direction LR
        P1["Verify _kddock.json loads in live Kdenlive"]
        P2["Re-ground menus/shortcuts vs real kdenliverc action ids"]
        P3["Author per-panel ContextMenu nodes (today: preserved)"]
        P1 --> P2 --> P3
    end
    subgraph N["CLOSED — native / n-a by design"]
        direction LR
        N1["Lumetri / Essential Graphics / text-editing equivalents: n/a"]
        N2["Codecs, GPU, interchange, .prproj: Kdenlive/MLT native"]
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

Legend: green = shipped, amber = pending (next), grey = closed by
design. Same chart rendered on the GitHub homepage (`../README.md`).

## Completion by phase

| Phase | Scope | Version(s) | Status |
|---|---|---|---|
| R1 Foundation | Config detection, timestamped backups, rollback/uninstall, atomic writes, manifest, malformed-config guards | 1.1.0–1.3.0 | done |
| R2 Menus & keyboard | 9 menus in Premiere order merged into KXMLGUI; 77 gated shortcut remaps (existing actions only); Q/W/E/Ctrl+K tools | 1.1.0–1.5.0 | done (partial: gated on real action ids — see P2) |
| R3 Workspaces & theme | 6 documented workspaces (Assembly/Editing/Effects/Color/Audio/Text) with splitter geometry; dark/light/black palette overlays | 1.4.0–1.6.0, 1.9.0 | done |
| R4 Display options | Monitor, timeline, timecode, export, project-panel, effect-controls, transition options recorded per layout | 1.5.0–1.8.0 | done (as documented targets; Kdenlive rendering is native) |
| R5 Measurement & agent surface | `parity [--min N]` scoring, `--json` on detect/verify/backups/parity | 1.6.0–1.7.0 | done (partial: config-layer CLI only) |
| R6 Real dock layouts | `*_kddock.json` for all 6 workspaces in Kdenlive Manage Layouts format (KDDockWidgets v3), structural parity vs upstream | 1.10.0 | done (generation) / pending (in-app load — P1) |
| R7 Packaging & docs | Standalone `kremiere.exe` (PyInstaller), unittest suite, README/PARITY/HISTORY/NOTICE | 1.1.0–1.10.0 | done |

Progress bars (actionable items: 12 done, 3 pending):

- R1 Foundation ██████████ 100%
- R2 Menus & keyboard ██████████ 100% (gated — P2 re-grounds it)
- R3 Workspaces & theme ██████████ 100%
- R4 Display options ██████████ 100%
- R5 Measurement & agents ██████████ 100%
- R6 Real dock layouts █████░░░░░ 50% (generated; in-app verify pending)
- R7 Packaging & docs ██████████ 100%
- P3 ContextMenu authoring ░░░░░░░░░░ 0% (preserved-only today)

## Pending (next)

| # | Item | Blocked on | Done when |
|---|---|---|---|
| P1 | Verify `*_kddock.json` loads in a live Kdenlive (Manage Layouts shows all 6 KREMIERE workspaces, docks land as intended) | A machine with Kdenlive installed | Screenshots/report from a real install; any schema fixups folded into a patcher release |
| P2 | Re-ground menu actions + shortcut map against a real `kdenliverc` (confirm every gated remap hits a real action id; add ids that only exist in the wild) | A real user config | `parity` shortcuts score rises on that config; map gains only verified ids |
| P3 | Author per-panel KXMLGUI `ContextMenu` nodes (today they are preserved through merges, not authored) | P2's real-config data | Menus gain panel context menus without breaking user customizations (tested) |

## Closed — native / n-a by design (not counted above)

| Item | Why closed |
|---|---|
| Lumetri-equivalent color panel, Essential Graphics, text-based editing | No Kdenlive equivalent dock; recorded in per-layout `unmapped_panels` |
| Codecs, GPU compositor, exact-integer time, interchange formats, `.prproj` import | Engine work — Kdenlive/MLT native, version-dependent |
| Plugin hosts (VST3/OpenFX), AI features, localization | Kdenlive native where present; patcher adds none |
| MCP/engine control channel (650+ commands, FilmCraft-style) | Config-layer CLI only by design; no engine commands exist to expose |
| Dual Source/Program monitor split | Kdenlive has separate Clip/Project Monitor widgets (mapped); no Premiere-style toggle split |

See `PARITY.md` for the full FilmCraft-aim mapping and `HISTORY.md`
for version-by-version detail.