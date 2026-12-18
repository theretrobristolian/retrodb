# RetroDB

## November 2026 library and installer updates

- **Sega 32X:** normal audit and preview-first ZIP naming; concise title/region names, preserved prototype/hack/revision qualifiers and exact-hash region checks where available. Renaming does not alter the inner ROM.
- **Nintendo Wii:** GameTDB exact disc-ID title cache; loose ISO/WBFS import into disc-ID folders, collision checks and no image rewriting. Existing folder names can be corrected while retaining disc IDs. RetroAchievements title candidates are not proof of an exact disc hash.
- **Sega Mega CD:** preview-first BIN/CUE tidy and compatible track merging; verifies track bytes, layout and RA hash before publishing; retains original directories under OLD_ names. Unsupported layouts remain for review.
- **Microsoft Xbox (experimental):** incoming ZIP/7z files live directly in `roms/microsoft/xbox`. Rename games → Microsoft Xbox previews archive imports; apply currently processes one archive, builds an unsplit XISO and checks a round-trip file manifest plus NAS copy SHA-256. Successful archives move to `z-done`; independently detected archive errors move to `z-error`. Both are outside root-only archive discovery. No permanent extracted copy is intended. Filename-based naming only for now; title/region metadata, updater removal, XBE patching, extracted-folder imports, Xbox web catalogue and GOD generation remain outstanding. End-to-end testing on the VM is pending.

### Xbox tool provisioning and future Ansible migration

Both `server/build.sh` and `server/deploy.sh` invoke `server/install-xbox-tools.sh`. It checks for 7z/7zz and extract-xiso, installs missing archive support through APT (7zip preferred, p7zip-full fallback), and builds missing extract-xiso from pinned XboxDev revision `3f5b62cfe68f000b0e3c8a30104973f3a297948e` into `/usr/local/bin`. Existing executables are reused; this is not an automatic upgrade mechanism. The build check mode reports missing tools without changing the host. Internet access is required on first installation.

**Ansible migration TODO:** move base APT packages, pinned tool builds/checksums and version tracking, service account/directories, PostgreSQL setup, configuration permissions, systemd units, migrations and health checks into idempotent roles. Preserve the existing read-only NAS audit and explicitly confirmed temporary writable mount boundaries. Keep credentials outside the repository. Add clean-install and repeat-run tests before replacing shell installers.


**Very much a work in progress.** RetroDB is a personal, open-source companion application for managing and exploring a retro-game collection. It currently runs **standalone on a Debian 13 VM**, with the longer-term ambition of becoming an optional application that can run **alongside or on top of RetroNAS**.

The starting focus is **original PlayStation (PS1), PlayStation 2 (PS2), and PlayStation 3 (PS3) collection management**. The goal is not to replace RetroNAS or a console's loader; it's to make a collection easier to **audit, identify, organise, repair where supported, and browse**.

## What it's for

**Sega 32X auditing and naming:** The normal **Audit games** workflow now includes 32X ZIPs, checks ROM-content hashes against RetroAchievements and refreshes the 32X web library. A standalone 32X audit remains under **More options → 11**. **Rename games → Sega 32X** previews concise, No-Intro-inspired ZIP names like `Knuckles' Chaotix (Japan, USA).zip`, then requires explicit confirmation before renaming outer ZIP files only. Ambiguous revisions, hacks, and collisions remain untouched. See [server documentation](server/README.md#sega-32x-concise-zip-rename).

**Nintendo Wii library:** RetroDB can now scan `roms/nintendo/wii/Game Title [DISC_ID]/DISC_ID.wbfs` using the existing read-only RetroNAS mount. The audit caches the official Wii RetroAchievements system-19 catalogue, indexes titles into `/consoles/wii` and `/library/wii`, and refreshes a cached GameTDB English title list keyed by exact Wii disc ID. The Rename games menu offers safe, preview-first Wii folder title corrections while preserving `[DISC_ID]` and WBFS filenames. RA title candidates are explicitly unverified until specialised Wii disc hashing is added. See [Wii integration](docs/wii-integration.md).

- **Audit ROM/disc-image libraries:** index files, identify serials and releases, check filenames and flag questionable or unmatched copies.
- **Match RetroAchievements:** identify supported games and known-good hashes, and help spot versions that may need attention.
- **Help repair and organise games:** support individually confirmed PS1 BIN/CUE and PS2 patching workflows, reversible `OLD_` backups, OPL-compatible naming, PS3 ISO/extracted-folder rename previews, and rename reports—without silently modifying a library.
- **Provide a web-based catalogue:** browse the games actually in your collection on a desktop, tablet or phone, with artwork, platform/region information, search and available game metadata.
- **Bring metadata together:** enrich the collection using sources such as RetroAchievements and GameDB/IGDB while caching results responsibly.
- **Connect related services:** optionally link RetroAchievements profiles and xeRAbora for supported real-hardware PS2 setups.

Eventually RetroDB could offer better release/disc auditing, collection curation, compatibility data, manuals, game features and age-appropriate lists, and be packaged as an optional RetroNAS integration. Those are **goals, not promises of completed features**.

## Current state

The application has a functioning FastAPI/PostgreSQL backend, a responsive read-only game-library web interface, PS1/PS2 indexing, PS3 collection naming audits, RetroAchievements auditing and metadata/artwork enrichment. It also has optional helpers for PS1/PS2 patch verification and PS1 NAS deployment, OPL filenames, online-service catalogues and xeRAbora integration.

**Expect rough edges.** This is an actively evolving personal project, not a supported production release. Some imports require manual review, regional identification is sometimes inferred from disc prefixes, and metadata such as exact player counts or peripherals is incomplete. No game ROMs or commercial artwork are included in this repository.

## Running it

Development currently targets Debian with PostgreSQL, Python/FastAPI and systemd. Installation and configuration are documented in [server/README.md](server/README.md); the maintained branch is `main`.

For an *existing* deployment:

```bash
cd ~/retrodb
git pull --ff-only
sudo bash server/deploy.sh
```

This deploys RetroDB; it **does not automatically update** the separate xeRAbora Linux service or replace the OPL-RA ELF on a physical PS2.

## Auditing, patching and multi-disc names

Run `retrodb` for the interactive terminal manager. **1) Audit games** scans the read-only RetroNAS collection and creates compatibility and naming reports. **2) Patch PS1 / PS2** selects one RetroAchievements game ID; compatible sources are verified before local patching. For PS1, the manager can then offer a separately confirmed writable NAS deployment that preserves the original CUE/BIN files under `OLD_` names and verifies the patched pair. PS2's older network deployment mechanism is not yet integrated into this new menu flow. **3) Rename games** has separate PS1, PS2 and PS3 workflows. PS1 refreshes its GameDB cache and audits BIN/CUE pairs; PS2 refreshes its GameDB cache and rebuilds OPL ISO rename proposals from the current mounted collection; PS3 refreshes its own GameDB cache, previews ISO/sidecar and extracted-folder names, and offers a separate read-only extracted-versus-ISO SHA-256 comparison. See the [RetroNAS procedures](docs/retronas-scanning.md) for the exact safety rules and limitations.

For PS3, the deduplication audit exports `~/retrodb-exports/RetroDB-PS3-Dedup.csv` and `RetroDB-PS3-Dedup-Files.csv`. The comparison reports byte-identical files, mismatches and unsupported/no-exact-ISO cases; it does not claim boot compatibility. A separately confirmed cleanup is currently limited to **Red Dead Redemption (BLES00680)** and **Undead Nightmare (BLES01179)** when all extracted game files match the corresponding ISO by SHA-256 and the sole ISO-only file is `PS3_UPDATE/PS3UPDAT.PUP`. Deletion requires `DELETE VERIFIED` and a fresh content recheck; all other extracted games are preserved.

PS1 multi-disc titles display `(Disc N)` when supported by an explicitly reviewed disc serial or an existing filename label. RetroDB never determines disc order from alphabetical sorting; unrecognised, unlabelled discs still require review. Revision text is omitted from friendly display names; this does not alter the game's underlying data.

## Further reading

- [Server installation and administration](server/README.md)
- [Current project status and known limitations](docs/CURRENT-STATUS.md)
- [Architecture](docs/architecture.md) · [Data model](docs/data-model.md)
- [RetroNAS scanning](docs/retronas-scanning.md) · [RetroAchievements setup](docs/retroachievements-setup.md)
- [Recalbox metadata synchronisation (Dreamcast / PS2)](docs/recalbox-sync.md)
- [xeRAbora integration](integrations/xerabora/README.md) — standalone installer plus optional MemCard PRO2 FTP updater and offline PS2 `.mc2` image builder (including normal/debug OPL-RA ELFs)
- [Development notes and historical decisions](docs/development-notes/ROOT-README-HISTORY.md)
- [Historical server development notes](docs/development-notes/SERVER-README-HISTORY.md)

## Project approach

Keep local collections and credentials private; prefer reversible, reviewed changes; cache external lookups rather than repeatedly querying community services. RetroDB is intended as a **companion to your own legitimately obtained game collection**, not a source of games.
