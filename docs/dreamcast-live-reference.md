# Dreamcast Live reference checksums

Generate a metadata-only, community-shareable JSON register from trusted local archives.
The importer never downloads images, renames ROMs, or writes to the NAS. This is
separate from normal Dreamcast/RetroAchievements audits.

## Prerequisites

On Debian 13 (Trixie), install the MAME command-line media tools:

```sh
sudo apt update
sudo apt install -y mame-tools
command -v chdman
```

The expected executable is `/usr/bin/chdman`. This package is required for
generating CHD reference hashes, but not for ZIP, CDI or GDI checksums.
No RetroDB redeployment is required after installing it. If an earlier
reference scan reported `chdman_unavailable`, rerun the reference command
once after installing the package. CHD reference generation is a one-off
operation, not part of the ordinary library audit.

## Generate the register

On a deployed RetroDB server, place the original ZIP archives directly in
`roms/downloads/dcpatched` on RetroNAS and run:

```sh
retrodb dreamcast-patch-reference
```

The command reads `/mnt/retrodb-retronas/roms/downloads/dcpatched` and writes
`~/retrodb-exports/dreamcast-live-reference.json`. The command is also available
under More options. Progress and errors appear in the terminal. Failed archives
produce a separate partial register without overwriting the last successful one.
Missing listed archives and unknown filenames are reported, not invented.

Each archive is copied once from the NAS to a temporary directory in
`/var/tmp`, extracted safely, and removed afterwards. Allow several GB of free
local disk space for the largest archive, its extracted contents and optional CHD
conversion. The command records MD5 and SHA-256 of each ZIP and member;
GDI records include ordered track geometry and hashes and a filename-independent
layout SHA-256. Where `chdman` is installed, it creates a temporary reference
CHD and records its SHA-1 and data SHA-1 (use both for compatible CHD comparisons).
If unavailable or conversion fails, the exact GDI reference remains usable but
CHD comparison is not established. Run with `--no-chd` to skip conversion.

A matching ZIP name is **not proof of publisher provenance**; there are no
publisher-authenticated checksums supplied here. The generated register records
the bytes actually present in the locally supplied copies and their claimed
variant. CDI and GDI are distinct layouts. None of these hashes establishes
live server connectivity, RetroAchievements eligibility, or a successful patch
test. Unknown archives are fingerprinted but not attributed to Dreamcast Live.
The importer does not yet apply these hashes to library rows.

## Sharing the register

To retrieve the JSON from another computer with SSH access, run on that computer:

```sh
scp david@retrodb.it.gattaca.house:~/retrodb-exports/dreamcast-live-reference.json ~/Downloads/
```

Substitute your own SSH username and hostname if different. Only the JSON
metadata is transferred; no ROM images or ZIP archives are copied.

Review the JSON first, including unknown archives, member names, missing entries,
errors and CHD conversion warnings. Confirm the archives were obtained from the
claimed source, then copy only the JSON to the repository as
`docs/dreamcast-live-reference.json` and commit it. Do not commit any ZIPs,
images, tracks, temporary files or NAS paths. Subsequent library matching can
use this reference without obtaining the original reference images again.
