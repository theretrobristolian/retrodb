# Dreamcast online catalogue

RetroDB separates the original release's networking modes from community service
references and local test results. Nothing in the library view verifies that the
image can connect today. CHD and GDI entries remain independent.

## Online indicators

The library shows BBA, Modem, Patch, DreamPi and DCNet (Flycast) in that order.
A green tick means documented support, or a hash-matched network-modified image; a red
cross means unsupported, an offline service, or no patch listed where an
original-image setup is documented. Amber means further checks or a patch are
needed. Grey means not applicable / no documented original online mode. Hover
for the exact reason, or open the game page for the same details in text.
The Dreamcast Live status and patch reference is a curated snapshot checked
2026-12-17, not a live probe. A service listed as online is not equivalent to
successful local gameplay.

DreamPi readiness uses the connection guide, service snapshot and exact local reference evidence. If the guide requires a patch, an unmatched image remains amber even if its filename contains a DreamPi label. An exact reference match with a documented online route is a candidate, not a local connection test. The downloads page lists patched GDI/CDI editions, not actual
ISO files in every case. The VMU save, PSO boot disc, translation-only and
Quake gameplay mods are not counted as server-redirection patches. PBA Tour
Bowling is listed separately as an optional custom image.

The filters include DreamPi ready to try, DreamPi patched image available,
DreamPi patch required, DreamPi labelled or verified, exact Dreamcast Live reference and verified network patches. No download, patching or
hashing is performed by browsing.

- **DCNet candidates**: title is listed in the Flycast DCNet reference; early-stage
  or third-party server support is labelled. If a source does not specify an
  exact region, the label includes a region check.
- **DreamPi candidates**: the Dreamcast Live guide describes a connection method.
  Some releases require a modified image; others can use the original with setup.
  DreamPi requirements are not copied into DCNet requirements.
- **Labelled patched editions**: filenames containing an explicit marker such as
  `Sega Tetris (Japan) (DCNET).chd`, `(DREAMPI)` or `[Flycast Patch]` are
  displayed with the brand-cased suffix `(DCNet)`, `(DreamPi)` or `(Flycast)` if not reference-matched. A label is collector-supplied metadata,
  not a hash or binary verification. A generic `(Patched)` does not identify the
  intended service. Do not apply these markers to originals that merely support
  a network service.
- Original and modified images should have distinct names and directories, with
  their region preserved. Keep the existing supported CHD/GDI layout. A GDI
  descriptor needs its track files alongside it. A new audit is needed to index newly added images and compute exact reference evidence. Browsing does not hash files.
- The rename resolver preserves explicitly labelled network patches; RA matches
  do not establish an unmodified dump or a working online connection.

Display names are presentation only: verified patches use `(DreamPi)`, and
Shenmue’s fourth disc is shown as `Shenmue Passport (Disc 4 of 4)` when the
filename includes that disc count. Original filenames and checksum evidence stay
unchanged, and existing uppercase patch tags remain recognised.

Historic region matching and service hints are curated in
`backend/retrodb/dreamcast_online.py`. Links and reference status are not live
server health checks. Do not infer exact image compatibility from a shared title
or region alone.

References: [historical game list](https://dreamcastlive.net/games/),
[DreamPi connection guide](https://dreamcastlive.net/connection-guide/),
[Dreamcast Live patch reference](https://dreamcastlive.net/downloads/),
[DCNet maintainer-edited wiki](https://github.com/TheArcadeStriker/flycast-wiki/wiki/DCNet)
(March 2025 snapshot, not a complete current service inventory),
[Flycast release notes](https://github.com/flyinghead/flycast/releases).

See [the Dreamcast Live reference register and matching guide](dreamcast-live-reference.md) for verification methods, cache behavior and coverage.
