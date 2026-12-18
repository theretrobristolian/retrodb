# Recalbox metadata synchronisation (Dreamcast and PS2)

RetroDB's first Recalbox integration uses the existing indexed collection and
local title caches. It does not launch a new audit, hash ROM contents, download
artwork or change ROMs, OPL layouts, media files, saves, or user data. The
gamelist is the only NAS file replaced by the confirmed apply operation.

| System | RetroNAS relative directory | Recalbox directory |
| --- | --- | --- |
| Dreamcast | roms/sega/dreamcast | dreamcast |
| PlayStation 2 | roms/sony/playstation2 | ps2 |

The database reader runs under the existing `retrodb` Linux service account
(using `runuser` when the manager is elevated). This matches PostgreSQL peer
authentication used by the deployment; no PostgreSQL password or authentication
configuration change is needed. The parent operation retains its existing NAS
access and local export ownership workflow.

If the index is stale, refresh the file inventory without hashing ROMs:

```sh
cd ~/retrodb
sudo bash server/retronas.sh scan
```

This updates the shared library inventory (including PS1/PS2), not file
contents. New or changed files may need a later RA audit. Then preview:

```sh
retrodb recalbox-sync dreamcast
retrodb recalbox-sync ps2
```

Also available from More options > Recalbox metadata. Each preview saves
`proposed.xml` and `plan.json` under
`~/retrodb-exports/recalbox-sync/<system>-<timestamp>-<pid>/`. Review the counts
and the full review array (the terminal shows the first 20 entries).

The exporter uses verified RA identities, Dreamcast Live reference matches,
PS2 cached serial titles, and cleaned filenames as appropriate. It retains
separate releases and explicit disc labels. Existing playable paths not present
in the database are retained with a filename-based title and flagged; missing
paths are retained for review rather than silently deleting their metadata.
Unsafe paths and exact duplicated entries block the operation. Case-only
aliases are corrected to the unique indexed filename only when both paths
resolve to the same live file (filesystem identity, no content hashing).
If both entries exist, keep the canonical XML entry, copying missing user
preferences and matching-title media links from the alias; conflicting user
values are reported and canonical values retained. Distinct or unverified
case variants are retained for review. Separate userdata INI files are not
migrated; the original XML remains backed up. Dreamcast BIN/ISO/RAW
entries are excluded from the generated list; configure Recalbox's Dreamcast
scanner accordingly to avoid reintroducing these tracks.

An existing scraped name must agree with the catalogue or filename (after
case, punctuation, region, explicit dump revision tags such as `(Rev A)`
and common qualifier normalization) to carry over
its scraped metadata. Otherwise the association is unconfirmed and its
scraped fields are cleared in the proposal, including artwork links. This
conservative rule can also flag legitimate alternate/localized names. Existing
media files are never deleted; the original XML is backed up. Matching names
are not proof that their artwork is correct. GDI descriptor MD5/CRC fields
are removed because they can match multiple unrelated discs. PS2 folder nodes
and separate user preferences are retained. Artwork acquisition and independent
artwork verification are not part of this first release.

## Apply

Stop EmulationStation on Recalbox first (also stop any scrape or other writer).
For example, on installations using the S31 service:

```sh
/etc/init.d/S31emulationstation stop
```

On RetroDB:

```sh
retrodb recalbox-sync dreamcast --apply
retrodb recalbox-sync ps2 --apply
```

Each command makes a fresh preview and requests explicit confirmation. The
existing temporary writable CIFS mount is used only after confirmation. The
script checks the original XML checksum and recomputes the plan against the
current catalogue on the writable mount before atomic replacement. The
original XML and applied checksum are recorded locally. A change between
preview and apply aborts rather than overwriting the new content. Stop all
writers: there is no distributed lock shared with Recalbox.

Start EmulationStation after both operations have completed. Disable automatic
scraping in Patron Options and exclude managed systems from bulk scrapes.
The current Recalbox firmware may still rewrite XML on shutdown; the next
preview checks the bytes against the most recent successful export and
reconciles title discrepancies. Formatting changes may also trigger this
notice. The exporter is manual, not a daemon, and cannot prevent Recalbox
from overwriting metadata if scraping is enabled. Firmware updates may reset
the Dreamcast extension filter. Do not make gamelist.xml read-only or enable a
global games-list-only scan policy just for these two platforms.

## Recovery

Keep `original.xml` in each applied export folder. If a repair is not suitable,
stop EmulationStation and compare that backup with the current live XML.
Restore the backup to the same system's `gamelist.xml` using your normal
authorised NAS access, after making a fresh copy of the current file.
Do not restore over a newer game list without reviewing changes. If the
original file did not exist (see plan.json), original.xml is empty; do not
publish the empty bytes as XML. Recalbox's `gamelist-userdata.ini`, its backup,
VMU/memory-card files and media directory are untouched.

The XML format and field handling were checked against Recalbox 11 Patron
samples. The uploaded XML samples are private test inputs and not committed
to this repository. Automatic download of missing media, scheduled sync and
other frontend platforms are later work.
