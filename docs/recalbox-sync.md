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

## 1. Install or update RetroDB

On the RetroDB server, as the normal management user:

```sh
cd ~/retrodb
git pull --ff-only
sudo bash server/deploy.sh
```

Confirm the deployment is healthy. The ordinary RetroNAS mount stays read-only.
Both Recalbox and RetroDB must access the same backing collection directories;
the exporter does not connect to Recalbox or assume a particular hostname.

## 2. Preview (read-only)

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
Use the exact folder printed after `[READY]`:

```sh
python3 -m json.tool /path/to/export/plan.json
```

The counts are sparse: a missing counter means that no events of that kind
were recorded. Compare the playable entries against the actual inventory,
allowing for any separately retained or unresolved paths.

| Preview field | Meaning |
| --- | --- |
| `games` | Game entries in proposed XML, not a count of unique game titles |
| `case_duplicates_removed` | Verified duplicate XML entries removed, not ROM files |
| `case_paths_corrected` | Case-only aliases rewritten to the indexed path |
| `renamed` | Display names updated in XML, not filesystem renames |
| `unindexed` | Existing reachable playable paths not in the active catalogue |
| `metadata_reset` | Unconfirmed scraped associations cleared |
| `descriptor_hashes_removed` | GDI descriptor hash fields removed, not ROM checksums |
| `excluded_tracks` | Dreamcast BIN/ISO/RAW entries excluded |
| `without_art` | Game entries without a media reference in the proposal (not proof media files exist) |

A read-only inventory refresh is sufficient for detecting file paths. Do not
rerun a full ROM audit just to repair a game list.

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
migrated; the original XML remains backed up. For example, following a
case-only OPL filename rename, Recalbox may keep both `cd/EXAMPLE.iso`
and `cd/Example.iso`. CIFS may resolve both to the same file even though
the server directory contains only the latter. The exporter checks
filesystem identity and keeps the actual indexed path rather than treating
the second XML entry as an additional game. If identity cannot be confirmed,
it retains the entry for review. Dreamcast BIN/ISO/RAW
entries are excluded from the generated list; configure Recalbox's Dreamcast
scanner accordingly to avoid reintroducing these tracks.

An existing scraped name must agree with the catalogue or filename (after
case, punctuation, region, explicit dump revision tags such as `(Rev A)`
and common qualifier normalization) to carry over
its scraped metadata. Otherwise the association is unconfirmed and its
scraped fields are cleared in the proposal, including artwork links. This
conservative rule can also flag legitimate alternate/localized names. Existing
media files are never deleted; the original XML is backed up. Matching names
are not proof that their artwork is correct. GDI descriptor hash and MD5 fields
are removed because they can match multiple unrelated discs. PS2 folder nodes
and separate user preferences are retained. Artwork acquisition and independent
artwork verification are not part of this first release.

## 3. Apply

Stop EmulationStation on Recalbox first (also stop any scrape or other writer).
Use SSH with the actual Recalbox hostname or address, then stop the frontend.
For example, on installations using the S31 service:

```sh
ssh root@recalbox.local
```

On Recalbox (not the RetroDB server):

```sh
/etc/init.d/S31emulationstation stop
```

On RetroDB:

```sh
retrodb recalbox-sync dreamcast --apply
retrodb recalbox-sync ps2 --apply
```

Each command makes a fresh preview and requests explicit confirmation.
Review the fresh counts and enter `SYNC dreamcast` or `SYNC ps2` respectively
only if satisfied. Any other answer cancels. A successful replacement prints
`[OK] Gamelist updated; original backup:`; an unchanged list prints
`[OK] No changes required`. A failed apply must be investigated before retrying.
The existing temporary writable CIFS mount is used only after confirmation. The
script checks the original XML checksum and recomputes the plan against the
current catalogue on the writable mount before atomic replacement. The
original XML and applied checksum are recorded locally. A change between
preview and apply aborts rather than overwriting the new content. Stop all
writers: there is no distributed lock shared with Recalbox.

## 4. Restart and validate

After both operations have completed successfully, on Recalbox:

```sh
/etc/init.d/S31emulationstation start
```

Check the visible entries, titles, artwork associations and a few playable
games in each system. On RetroDB, run the read-only previews again if you
want to verify that no further changes are proposed. In particular, verified
duplicate case aliases should no longer be present and the counts should
agree with the collection inventory. A different XML checksum can also
reflect unrelated frontend changes or formatting.

Disable automatic scraping in Patron Options and exclude managed systems from bulk scrapes.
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

## Validation and scope

The XML format and field handling were checked against Recalbox 11 Patron
samples. A live read-only CIFS preview confirmed 115 verified case-duplicate
PS2 entries, reducing 1,127 XML entries to 1,012 actual indexed ISO paths
with no remaining unindexed entries. A Dreamcast preview also confirmed the
revision-label normalization and removal of misleading GDI descriptor hash
fields. These are preview results, not evidence that live apply or frontend
launch checks have completed. Private XML samples are not committed to
the repository.

Automatic artwork acquisition/caching, description and release metadata
enrichment, scheduled/incremental synchronisation, and support for other
frontend platforms remain future work. The manual exporter can report
changes since the last successful apply but does not run continuously or
prevent Recalbox from rewriting its files.
