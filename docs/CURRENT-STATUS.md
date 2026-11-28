# RetroDB — current project status

Updated: 28 November 2026. **This page takes precedence over dated development notes elsewhere in the repository.** Deployment-specific configuration on the actual Debian VM must still be checked before changing a running service.

## November 2026 library and installer updates

- **Sega 32X:** normal audit and preview-first ZIP naming; concise title/region names, preserved prototype/hack/revision qualifiers and exact-hash region checks where available. Renaming does not alter the inner ROM.
- **Nintendo Wii:** GameTDB exact disc-ID title cache; loose ISO/WBFS import into disc-ID folders, collision checks and no image rewriting. Existing folder names can be corrected while retaining disc IDs. RetroAchievements title candidates are not proof of an exact disc hash.
- **Sega Mega CD:** preview-first BIN/CUE tidy and compatible track merging; verifies track bytes, layout and RA hash before publishing; retains original directories under OLD_ names. Unsupported layouts remain for review.
- **Microsoft Xbox (experimental):** incoming ZIP/7z files live directly in `roms/microsoft/xbox`. Rename games → Microsoft Xbox previews archive imports; apply currently processes one archive, builds an unsplit XISO and checks a round-trip file manifest plus NAS copy SHA-256. Successful archives move to `z-done`; independently detected archive errors move to `z-error`. Both are outside root-only archive discovery. No permanent extracted copy is intended. Filename-based naming only for now; title/region metadata, updater removal, XBE patching, extracted-folder imports, Xbox web catalogue and GOD generation remain outstanding. End-to-end testing on the VM is pending.

### Xbox tool provisioning and future Ansible migration

Both `server/build.sh` and `server/deploy.sh` invoke `server/install-xbox-tools.sh`. It checks for 7z/7zz and extract-xiso, installs missing archive support through APT (7zip preferred, p7zip-full fallback), and builds missing extract-xiso from pinned XboxDev revision `3f5b62cfe68f000b0e3c8a30104973f3a297948e` into `/usr/local/bin`. Existing executables are reused; this is not an automatic upgrade mechanism. The build check mode reports missing tools without changing the host. Internet access is required on first installation.

**Ansible migration TODO:** move base APT packages, pinned tool builds/checksums and version tracking, service account/directories, PostgreSQL setup, configuration permissions, systemd units, migrations and health checks into idempotent roles. Preserve the existing read-only NAS audit and explicitly confirmed temporary writable mount boundaries. Keep credentials outside the repository. Add clean-install and repeat-run tests before replacing shell installers.

## Recent PS1/PS2 management improvements (26 October 2026)

- Interactive `retrodb` menu supports one-at-a-time RetroAchievements patch selection. PS1 verified CUE/BIN results can be deployed to RetroNAS after explicit confirmation, using a temporary RW mount, `OLD_` checksum-verified backups and a deployment journal; ordinary auditing retains its read-only mount. PS2's earlier network deployment code has not yet been integrated into the current one-game menu path.
- PS1 CUE/BIN paired rename previews use internal disc serials, GameDB titles, collision checks and recovery journals. The explicitly reviewed Metal Gear Solid Disc 1 filename serial correction is supported; ambiguous disc identities remain blocked.
- Friendly PS1 web labels preserve known `(Disc N)` suffixes; reviewed disc mappings include four Geppy-X discs. Revision suffixes are suppressed from display titles. This is not yet a comprehensive multi-disc catalogue.
- These notes describe the October development milestone; use the current main branch for deployment.

## Patch source checksum caching (26 October 2026)

Patch-preparation Stage 7 now persists calculated MD5, CRC32 and RetroAchievements source hashes in `/var/lib/retrodb/patches/source-digest-cache.json` (under the configured patch workspace). Previously digests were cached only within a single run, so each audit could reread multiple gigabytes from RetroNAS. Cache entries are reused only while the path, file size, modification time, change time and file identity agree; RA hashes also include the hasher executable signature, and PS1 CUE hashes include every referenced track's stat. The first audit after this update will still read uncached files; **later audits should be significantly quicker** if files are unchanged. This is a metadata-based cache, not a cryptographic proof that an adversarially replaced file is unchanged. For an independent fresh verification, remove the digest cache file and rerun a read-only audit.

Stage 7's terminal output reports **digest cache hits and new reads**, and distinguishes patch sources lacking an expected checksum from actual checksum mismatches. Lack of checksum does not make a patch safe to apply; the normal reviewed/verified patching constraints remain in place. This change does not modify the collection, patches, or ROM images. Runtime timing and cache hits have not yet been verified on the deployed VM.

## Supported and working

- Debian 13 VM, PostgreSQL, systemd RetroDB API and responsive web interface.
- PS1/PS2 collection indexing and serial-based GameDB title lookup.
- RetroAchievements matching, artwork caching, trophy status and profile-linked UI.
- LizardByte GameDB/IGDB enrichment for **game modes, ratings, genres and release years**, with conservative matching and manual-review markers.
- Main library columns: **Game, Disc ID, Region, RetroAchievements**. Region flags are *hints* based on recognised PS1/PS2 serial prefixes, not verified worldwide distribution.
- xeRAbora server-side v1.0.0 web UI and linked-player switching verified on the owner's Debian VM.

## Not yet fully validated / deliberately not implemented

- **xeRAbora v1.0.0 on the physical PS2** (console-side network handshake, game detection and achievement unlocks): pending a fresh console test. The server has an official v1.0.0 `OPL-RA.ELF` verified by SHA-256, but that does not establish what is installed on the console.
- Exact local player counts, mouse, GunCon, keyboard, multitap and other back-of-box capabilities **are not supplied reliably** by the current metadata integrations. An IGDB "multiplayer" category is not proof of online play on a specific disc.
- Ambiguous GameDB matches are held for review; do not auto-assign game identity based on names alone.
- A clean installation of all components on a brand-new VM has not been confirmed end-to-end.
- The latest code may be newer than the installed VM until the owner pulls and deploys it.

## Main development and deploy workflow

The maintained deployment branch is **main**. Older feature branches and xeRAbora development are separate. For an ordinary RetroDB web/backend update:

```bash
cd ~/retrodb
git pull --ff-only
sudo bash server/deploy.sh
curl -fsS http://127.0.0.1:8000/health
```

The xeRAbora service and PS2 loader are **separate components**. Updating the RetroDB application does not implicitly replace the manual v1.0.0 Linux xeRAbora executable or the physical PS2's ELF. Verify versions and preserve working binaries/profiles before making xeRAbora changes. See [xeRAbora setup](../integrations/xerabora/README.md).

## Version tags

As of this review, no release tags were confirmed. When creating the **first project tag**, use a provisional project-specific tag such as `retrodb-v0.1.0` on the current tested `main` commit. **Do not confuse this with upstream xeRAbora v1.0.0.** A tag should mean a known milestone and record which tests passed, not imply RetroDB is production-stable.

To create a signed-off annotated tag **after validating your VM**:

```bash
cd ~/retrodb
git pull --ff-only
git status --short
git tag -a retrodb-v0.1.0 -m "RetroDB v0.1.0: PS1/PS2 catalogue and web UI milestone"
git push origin retrodb-v0.1.0
```

The push requires GitHub authentication (SSH or a token); account passwords do not work over HTTPS. Prefer a GitHub release entry describing any known limitations. **Do not retag or move published releases**, and do not create a tag until choosing the desired tested commit.

## Documentation hygiene

The lengthy historical logs at the top of root and server READMEs were accumulated during iterative development and can mention superseded defaults, old upgrade paths or exploratory designs. Treat them as historical records, **not** authoritative installation instructions. New canonical instructions should be maintained in this file and in the dedicated installation guides. Existing configurations are not automatically rewritten by README edits.
