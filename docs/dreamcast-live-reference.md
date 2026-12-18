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
## Published reference and library matching

The [community register](dreamcast-live-reference.json) contains 28 locally
supplied archives, including 13 GDI releases with both CHD SHA-1 values from
chdman 0.276 and 15 CDI images. The PSO patcher is classified as a boot utility
based on the supplied archive/member names and the Dreamcast Live listing, not
as a patched game. Four listed variants were absent; see the explicit
`missing_listed_archives` array. No archive contents are distributed.

Run `retrodb dreamcast-audit` after deployment to match the active library.
For GDI the matcher first compares ordered geometry and file sizes, then hashes
tracks only for potential reference layouts. CDI requires a full SHA-256 match;
only reference-matched CDIs are indexed by this audit, and RA is not checked for
CDI. CHDs must match both SHA-1 fields and pass `chdman verify`; a header match
alone is insufficient. Other ISO members of GDI archives are tracks, not
standalone reference images. Rename/import workflows remain CHD/GDI-only.

Results (including nonmatches) are cached by path, all member stat signatures
(size, nanosecond mtime/ctime, device and inode) and catalogue SHA-256 in
`/var/cache/retrodb/dreamcast-reference`. A changed file or catalogue causes
re-evaluation. Cache failures fall back to fresh matching; verification
failures are not cached. On filesystems with weak change timestamps, use a
forced reference recheck by passing `--recheck-reference` directly to
`server/report_dreamcast_audit.py` with its usual audit arguments.
This cache is independent of the existing RA hash workflow.

The web interface shows exact reference names, variants and verification method;
green Patch means an exact network-modified reference match. Filename-only
labels are amber. A matched patch does not establish that the private server or
the specific emulator configuration works. Reference region hints do not prove
hardware region restrictions; the PBA custom image removes region protection.
The audit itself does not rename ROMs, apply patches, or modify images.

### Reference-backed renaming

`retrodb dreamcast-rename` uses the same reference matcher before filename
region validation or RA release-description lookup. For example, the TOSEC-style
Aero Dancing FSD GDI with `(JP)` in its name becomes
`gdi/Aero Dancing FSD (Japan) (DREAMPI)/Aero Dancing FSD (Japan) (DREAMPI).gdi`
only if the ordered track hashes match the published reference. English menu
variants retain `(English)` and PBA retains `(DC Now)`. Track filenames and
contents remain unchanged. The existing preview, confirmation, collision
checks and journal still apply; folder-only patch claims without a verified
reference remain for review. TOSEC `(JP)`, `(US)` and `(EU)` are recognised as
region abbreviations, not evidence of patch identity.

Some GDI archives (including Golf Shiyouyo 2) contain a standalone
32 KiB `IP.BIN` boot file in addition to the descriptor and referenced tracks.
An isolated, exact-reference GDI release can be renamed with this file only
when its size and SHA-256 match the corresponding archive member. The file
keeps its original name and bytes and is included in the rename journal.
Only the small boot file is read for this check; cached track matches remain
usable. Unknown extras, different boot files, symlinks and shared release
folders remain for manual review.

## Original title artwork and metadata

A verified game reference can display original-title artwork and original release
facts even if the patched disc has no registered RetroAchievements hash.
The fallback is selected by exact reference title and region, not fuzzy filename
matching. English menu or server patches inherit the original release's cover;
their patch/RA/online status stays independent.

Eight Japanese release covers are mapped to checked paths in the
[Libretro Dreamcast thumbnail collection](https://github.com/libretro-thumbnails/Sega_-_Dreamcast)
(pinned to commit `28b140d16f188301ad697e5935c6dbb412a4ceda`).
Four additional title illustrations are linked from [Dreamcast Live](https://dreamcastlive.net/games/);
these are labelled community artwork, not verified retail packaging. Utility
and boot discs without suitable artwork remain unillustrated. Release facts
cite their respective community or release-information pages; the region-specific
Daytona Japanese date is sourced from Time Extension rather than the US date.

Existing RA box art is preferred where available. When missing or unavailable,
the reference artwork is fetched on demand by a fixed allowlisted title key,
validated as PNG/JPEG, bounded to 4 MB, and cached locally in
`/var/cache/retrodb/artwork/dreamcast-reference`. Failed requests are retried
after one hour; no artwork binaries are committed and no ROM reads occur.
No new API keys, library scans, or database migrations are required.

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
