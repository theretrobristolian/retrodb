# Dreamcast online catalogue

RetroDB separates the original release's networking modes from community service
references and local test results. Nothing in the library view verifies that the
image can connect today. CHD and GDI entries remain independent.

- **DCNet candidates**: title is listed in the Flycast DCNet reference; early-stage
  or third-party server support is labelled. If a source does not specify an
  exact region, the label includes a region check.
- **DreamPi candidates**: the Dreamcast Live guide describes a connection method.
  Some releases require a modified image; others can use the original with setup.
  DreamPi requirements are not copied into DCNet requirements.
- **Labelled patched editions**: filenames containing an explicit marker such as
  `Sega Tetris (Japan) (DCNET).chd`, `(DREAMPI)` or `[Flycast Patch]` are
  displayed with a corresponding suffix. A label is collector-supplied metadata,
  not a hash or binary verification. A generic `(Patched)` does not identify the
  intended service. Do not apply these markers to originals that merely support
  a network service.
- Original and modified images should have distinct names and directories, with
  their region preserved. Keep the existing supported CHD/GDI layout. A GDI
  descriptor needs its track files alongside it. A new audit is needed to index
  newly added images, but not to refresh the web display of existing records.
- The rename resolver preserves explicitly labelled network patches; RA matches
  do not establish an unmodified dump or a working online connection.

Historic region matching and service hints are curated in
`backend/retrodb/dreamcast_online.py`. Links and reference status are not live
server health checks. Do not infer exact image compatibility from a shared title
or region alone.

References: [historical game list](https://dreamcastlive.net/games/),
[DreamPi connection guide](https://dreamcastlive.net/connection-guide/),
[DCNet maintainer-edited wiki](https://github.com/TheArcadeStriker/flycast-wiki/wiki/DCNet)
(March 2025 snapshot, not a complete current service inventory),
[Flycast release notes](https://github.com/flyinghead/flycast/releases).
