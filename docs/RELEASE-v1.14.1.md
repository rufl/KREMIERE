# Kremiere v1.14.1 Preview ? Practical workflow bridges

- Eight task-based workflow recipes identify native features, companion handoffs
  and remaining gaps: color, graphics, transcript, rough cut, audio, stabilization,
  playback/interchange and monitor operation.
- Original editable lower-third SVG generator: text, detail, accent color and a
  transparent 1080p canvas. Import above footage, refine in Inkscape or animate
  with native Transform/keyframes. No proprietary artwork/fonts are included.
- Optional Auto-Editor CLI discovery and a supervised loudness-based rough-cut
  export to a separate `.kdenlive` project. Unique job folder, parameters, log,
  explicit arguments, exit-code/XML validation; no automatic timeline replacement.
- Corrected old roadmap claims: native source-transcript editing and OTIO already
  exist. Added a reviewed capability map and prioritized native integration work.

This remains a preview. Unit/GUI and native frozen smoke checks do not certify
live Kdenlive/companion dispatch or project rendering. In particular, Auto-Editor
requires an installed CLI with `--export kdenlive`; inspect its licensing and the
exported cut points, media paths and audio sync. No tools/models are downloaded.
Color LUTs do not supply a unified live color panel or a validated HDR pipeline.
SVG/.rawr workflows do not implement .mogrt or Dynamic Link. Existing assembled
sequences do not gain word-based ripple editing. Flatpak bridging remains untested.

Windows x86_64: standalone launcher EXE or ZIP; unsigned. Linux x86_64: tar.gz,
glibc 2.35+, X11/XWayland, executable launcher inside. Python is bundled. Use
SHA256SUMS to check downloads. Close Kdenlive before patching or unpatching.

See [the workflow gap review](WORKFLOW_GAPS.md) and [companion setup](COMPANIONS.md).
