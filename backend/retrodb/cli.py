"""Administrative command-line tasks for RetroDB."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from sqlalchemy.orm import Session

from retrodb.database import get_engine
from retrodb.library import LibraryScanError, scan_retronas
from retrodb.retroachievements_match import MatchError, match_collection
from retrodb.retroachievements_patches import (
    PatchError,
    apply_verified_patches,
    create_patch_plan,
    download_patch_archives,
    prepare_patch_sources,
)
from retrodb.providers.retroachievements import (
    RetroAchievementsClient,
    RetroAchievementsError,
    find_system,
)


TARGET_SYSTEMS = (
    ("playstation", ("PlayStation", "Sony PlayStation")),
    ("playstation-2", ("PlayStation 2", "Sony PlayStation 2")),
)


def load_environment_file(path: Path) -> None:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise RetroAchievementsError(f"Cannot read configuration file: {path}") from exc
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def make_client(cache_dir: Path) -> RetroAchievementsClient:
    return RetroAchievementsClient(
        os.getenv("RETRODB_RA_USERNAME", ""),
        os.getenv("RETRODB_RA_API_KEY", ""),
        cache_dir,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="RetroDB administration")
    parser.add_argument(
        "--env-file", type=Path, default=Path("/etc/retrodb/retrodb.env")
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("/var/cache/retrodb/providers/retroachievements"),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("ra-test", help="test RetroAchievements credentials")
    sync_parser = subparsers.add_parser(
        "ra-sync", help="cache RetroAchievements game catalogues and hashes"
    )
    sync_parser.add_argument("--force", action="store_true", help="ignore fresh cache")
    sync32_parser = subparsers.add_parser("ra-sync-32x", help="cache official Sega 32X hashes")
    sync32_parser.add_argument("--force", action="store_true", help="ignore fresh cache")
    gb = subparsers.add_parser("ra-sync-gameboy", help="cache official Game Boy hashes")
    gb.add_argument("--force", action="store_true")
    gb.add_argument("--audit", type=Path, help="fetch exact matched release filenames")
    for handheld in ("gameboycolor", "gameboyadvance"):
        handheld_parser = subparsers.add_parser("ra-sync-" + handheld, help="cache official handheld hashes")
        handheld_parser.add_argument("--force", action="store_true")
        handheld_parser.add_argument("--audit", type=Path, help="fetch exact matched release filenames")
    sms = subparsers.add_parser("ra-sync-mastersystem", help="cache official Master System hashes")
    sms.add_argument("--force", action="store_true")
    sms.add_argument("--audit", type=Path, help="fetch exact matched release filenames")
    gg = subparsers.add_parser("ra-sync-gamegear", help="cache official Game Gear hashes")
    gg.add_argument("--force", action="store_true")
    gg.add_argument("--audit", type=Path, help="fetch exact matched release filenames")
    sync_sg_parser = subparsers.add_parser("ra-sync-sg1000", help="cache official SG-1000 hashes")
    sync_sg_parser.add_argument("--force", action="store_true")
    sync_wii_parser = subparsers.add_parser("ra-sync-wii", help="cache official Nintendo Wii RA catalogue")
    sync_wii_parser.add_argument("--force", action="store_true", help="ignore fresh cache")
    sync_cd_parser = subparsers.add_parser("ra-sync-megacd", help="cache official Sega CD hashes")
    sync_cd_parser.add_argument("--force", action="store_true", help="ignore fresh cache")
    sync_saturn_parser = subparsers.add_parser("ra-sync-saturn", help="cache official Sega Saturn hashes")
    sync_saturn_parser.add_argument("--force", action="store_true", help="ignore fresh cache")
    sync_saturn_parser.add_argument("--audit", type=Path, help="fetch release descriptions for acquisition candidates")
    sync_dc_parser = subparsers.add_parser("ra-sync-dreamcast", help="cache official Dreamcast hashes")
    sync_dc_parser.add_argument("--force", action="store_true", help="ignore fresh cache")
    sync_dc_parser.add_argument("--audit", type=Path, help="cache release descriptions for exact local matches")
    sync_gc_parser = subparsers.add_parser("ra-sync-gamecube", help="cache official GameCube hashes")
    sync_gc_parser.add_argument("--force", action="store_true", help="ignore fresh cache")
    scan_parser = subparsers.add_parser("library-scan", help="inventory a read-only collection mount")
    scan_parser.add_argument("--root", type=Path, required=True)
    match_parser = subparsers.add_parser("ra-match", help="hash and match local disc images")
    match_parser.add_argument("--root", type=Path, required=True)
    match_parser.add_argument("--hasher", type=Path, default=Path("/opt/retrodb-tools/RAHasher"))
    match_parser.add_argument("--report", type=Path, default=Path("/var/lib/retrodb/reports/retroachievements-compatibility.csv"))
    for command, help_text in (
        ("patch-plan", "create patch manifests and per-game guidance"),
        ("patch-download", "download and safely extract official patch archives"),
        ("patch-prepare", "inspect incoming patch source images"),
        ("patch-apply", "patch verified clean images and validate the results"),
    ):
        patch_parser = subparsers.add_parser(command, help=help_text)
        patch_parser.add_argument("--root", type=Path, required=True)
        if command == "patch-apply":
            patch_parser.add_argument("--game-id", default="", help="Apply only this RA game ID")
        patch_parser.add_argument("--hasher", type=Path, default=Path("/opt/retrodb-tools/RAHasher"))
        patch_parser.add_argument("--report", type=Path, default=Path("/var/lib/retrodb/reports/retroachievements-compatibility.csv"))
        patch_parser.add_argument("--workspace", type=Path, default=Path("/var/lib/retrodb/patches"))
    args = parser.parse_args()

    try:
        load_environment_file(args.env_file)
        if args.command == "patch-plan":
            summary = create_patch_plan(args.report, args.cache_dir, args.workspace)
            print(f"[OK] Planned {summary.patches} RA-supported patches.")
            print(f"[+] Official patch links found: {summary.official_links}/{summary.patches}.")
            print(f"[+] Patch workspace: {summary.workspace}")
            print("[+] RetroNAS remained read-only; no ROMs or patches were modified.")
            return 0

        if args.command == "patch-download":
            summary = download_patch_archives(args.workspace)
            print(f"[OK] Processed {summary.patches} official patch packages.")
            print(f"[+] Downloaded: {summary.downloaded}; reused: {summary.reused}; failed: {summary.failed}.")
            print(f"[+] Details: {args.workspace / 'patch-download.json'}")
            print("[+] RetroNAS remained read-only; no ROMs were copied or modified.")
            return 1 if summary.failed else 0

        if args.command == "patch-prepare":
            summary = prepare_patch_sources(
                args.report, args.cache_dir, args.workspace, args.root, args.hasher
            )
            print(f"[OK] Checked sources for {summary.patches} RA-supported patches.")
            print(f"[+] Already patched and verified: {summary.already_verified}.")
            print(f"[+] Clean base images verified and ready to patch: {summary.candidates}.")
            print(f"[+] Sources found with the wrong checksum: {summary.mismatched}.")
            print(f"[+] Missing sources: {summary.missing}.")
            print(f"[+] Details: {args.workspace / 'patch-prepare.json'}")
            return 0
        if args.command == "patch-apply":
            summary = apply_verified_patches(args.workspace, args.hasher, args.game_id)
            print(f"[OK] Processed {summary.ready} verified clean base images.")
            print(f"[+] Patched and RA-verified: {summary.verified}; failed: {summary.failed}.")
            print(f"[+] Verified output: {args.workspace / 'verified'}")
            print(f"[+] Details: {args.workspace / 'patch-apply.json'}")
            print("[+] RetroNAS remained read-only; originals were not modified.")
            return 1 if summary.failed else 0
        if args.command == "library-scan":
            print(f"[+] RetroNAS mount: {args.root.resolve()}")
            print("[+] Scanning configured collection paths read-only...")
            with Session(get_engine()) as session:
                result = scan_retronas(session, args.root)
            for platform in result.platforms:
                print()
                print(f"[{platform.label}]")
                print(f"  Path     : {platform.path}")
                if not platform.exists:
                    print("  Status   : path not found; not scanned")
                    continue
                gib = platform.bytes_total / (1024 ** 3)
                print(f"  Files    : {platform.files} ({gib:.2f} GiB)")
                if platform.folders:
                    print("  Folders  :")
                    for folder, count in sorted(platform.folders.items()):
                        folder_gib = platform.folder_bytes[folder] / (1024 ** 3)
                        print(f"    {folder}: {count} files ({folder_gib:.2f} GiB)")
                formats = ", ".join(
                    f"{name.upper()}={count}"
                    for name, count in sorted(platform.extensions.items())
                )
                print(f"  Formats  : {formats or 'none'}")
                skipped = ", ".join(
                    f"{name or '(none)'}={count}"
                    for name, count in sorted(platform.skipped_extensions.items())
                )
                skipped_count = sum(platform.skipped_extensions.values()) + platform.skipped_other
                print(f"  Skipped  : {skipped_count}" + (f" ({skipped})" if skipped else ""))
                print(
                    f"  Database : {platform.added} new, {platform.updated} changed, "
                    f"{platform.missing} newly missing"
                )
            total_gib = result.bytes_total / (1024 ** 3)
            print()
            print(f"[Total] {result.files} files ({total_gib:.2f} GiB)")
            print(
                f"[+] Database changes: {result.added} new, {result.updated} changed, "
                f"{result.missing} newly missing."
            )
            print("[+] Counts are files, not games; BIN/CUE pairs are reported separately.")
            return 0

        if args.command == "ra-match":
            print(f"[+] Collection mount: {args.root.resolve()}")
            print(f"[+] Hash engine: {args.hasher}")
            print("[+] Matching local disc images against cached RetroAchievements hashes...")
            with Session(get_engine()) as session:
                summaries = match_collection(
                    session, args.root.resolve(), args.hasher,
                    args.cache_dir, args.report, make_client(args.cache_dir),
                )
            total_candidates = total_matched = total_unmatched = total_failed = 0
            for summary in summaries:
                percentage = (summary.matched / summary.candidates * 100) if summary.candidates else 0
                print()
                print(f"[{summary.platform}]")
                print(f"  Disc images : {summary.candidates}")
                print(f"  Compatible  : {summary.matched} ({percentage:.1f}%)")
                print(f"  Unmatched   : {summary.unmatched}")
                print(f"  Failed      : {summary.failed}")
                print(f"  Cached      : {summary.cached}")
                print(f"  Suggestions : {summary.recommended}")
                total_candidates += summary.candidates
                total_matched += summary.matched
                total_unmatched += summary.unmatched
                total_failed += summary.failed
            percentage = (total_matched / total_candidates * 100) if total_candidates else 0
            print()
            print(f"[Total] {total_matched}/{total_candidates} compatible ({percentage:.1f}%)")
            print(f"[+] Unmatched: {total_unmatched}; hash failures: {total_failed}.")
            print(f"[+] Detailed CSV report: {args.report}")
            return 0

        client = make_client(args.cache_dir)
        if args.command == "ra-test":
            systems = client.test_connection()
            print(f"[OK] RetroAchievements connection successful ({systems} systems).")
            return 0

        # These are stable official RetroAchievements console IDs; there is
        # no need to call API_GetConsoleIDs before reading a valid cache.
        print("[+] Synchronising RetroAchievements catalogues (cache-first)...")
        for slug, system_id, system_name in (
            (("sega-32x", 10, "Sega 32X"),) if args.command == "ra-sync-32x"
            else (("gameboycolor", 6, "Game Boy Color"),) if args.command == "ra-sync-gameboycolor"
            else (("gameboyadvance", 5, "Game Boy Advance"),) if args.command == "ra-sync-gameboyadvance"
            else (("gameboy", 4, "Game Boy"),) if args.command == "ra-sync-gameboy"
            else (("master-system", 11, "Master System"),) if args.command == "ra-sync-mastersystem"
            else (("gamegear", 15, "Game Gear"),) if args.command == "ra-sync-gamegear"
            else (("sg1000", 33, "SG-1000"),) if args.command == "ra-sync-sg1000"
            else (("wii", 19, "Nintendo Wii"),) if args.command == "ra-sync-wii"
            else (("megacd", 9, "Sega CD"),) if args.command == "ra-sync-megacd"
            else (("saturn", 39, "Sega Saturn"),) if args.command == "ra-sync-saturn"
            else (("dreamcast", 40, "Dreamcast"),) if args.command == "ra-sync-dreamcast"
            else (("gamecube", 16, "GameCube"),) if args.command == "ra-sync-gamecube"
            else (
                ("playstation", 12, "PlayStation"),
                ("playstation-2", 21, "PlayStation 2"),
                ("playstation-portable", 41, "PlayStation Portable"),
            )
        ):
            result = client.sync_system(
                system_id, system_name, slug, force=args.force
            )
            if result.stale_fallback:
                print(
                    f"[WARNING] {system_name}: RetroAchievements is temporarily unavailable; "
                    "using previously cached catalogue (may be outdated)."
                )
            source = "stale-cache fallback" if result.stale_fallback else (
                "cache" if result.from_cache else "downloaded"
            )
            print(
                f"[OK] {system_name}: {result.games} games, "
                f"{result.hashes} hashes ({source})."
            )
        if args.command in ("ra-sync-gamegear", "ra-sync-mastersystem", "ra-sync-gameboy", "ra-sync-gameboycolor", "ra-sync-gameboyadvance") and args.audit:
            import csv
            with args.audit.open(newline="", encoding="utf-8-sig") as handle:
                ids = sorted({int(row["ra_game_id"]) for row in csv.DictReader(handle)
                              if row.get("ra_game_id", "").isdigit() and row.get("dat_status") != "EXACT"})
            failures = 0
            print(f"[PHASE] Checking release descriptions for {len(ids)} matched games", flush=True)
            for index, game_id in enumerate(ids, 1):
                try:
                    client.get_game_hashes(game_id, force=args.force)
                except RetroAchievementsError:
                    failures += 1
                if index == 1 or index % max(10, (len(ids) + 9) // 10) == 0 or index == len(ids):
                    print(f"[{index}/{len(ids)}] Release descriptions checked | {failures} unavailable", flush=True)
            print(f"[INFO] Registered release descriptions: {len(ids)-failures}/{len(ids)} available.", flush=True)
        if args.command == "ra-sync-saturn" and args.audit:
            import csv
            with args.audit.open(newline="", encoding="utf-8-sig") as handle:
                ids = sorted({int(row["candidate_ra_id"]) for row in csv.DictReader(handle)
                              if row.get("collection_status") == "ALTERNATIVE_REQUIRED"
                              and row.get("candidate_ra_id", "").isdigit()})
            for game_id in ids:
                try:
                    records = client.get_game_hashes(game_id, force=args.force)
                    print(f"[OK] Saturn RA game {game_id}: {len(records)} registered release descriptions (cached).")
                except RetroAchievementsError as exc:
                    print(f"[WARNING] Optional Saturn release descriptions for RA {game_id} unavailable: {exc}")
        if args.command == "ra-sync-dreamcast" and args.audit:
            import csv
            with args.audit.open(newline="", encoding="utf-8-sig") as handle:
                ids = sorted({int(row["ra_game_id"]) for row in csv.DictReader(handle)
                              if row.get("ra_status") in ("SUPPORTED", "NO_SET")
                              and row.get("ra_game_id", "").isdigit()})
            for game_id in ids:
                try:
                    records = client.get_game_hashes(game_id, force=args.force)
                    print(f"[OK] Dreamcast RA game {game_id}: {len(records)} registered release descriptions (cached).")
                except RetroAchievementsError as exc:
                    print(f"[WARNING] Optional Dreamcast release descriptions for RA {game_id} unavailable: {exc}")
        if args.command == "ra-sync-32x":
            # Only a few reviewed mismatch candidates need release metadata.
            # Failure to retrieve optional descriptions must never block
            # the read-only audit or invalidate the official game hash list.
            for game_id in (11823, 18179, 12777, 15989, 16800):
                try:
                    records = client.get_game_hashes(game_id, force=args.force)
                    print(f"[OK] 32X RA game {game_id}: {len(records)} registered release descriptions (cached).")
                except RetroAchievementsError as exc:
                    print(f"[WARNING] Optional 32X hash descriptions for RA {game_id} unavailable: {exc}")
        print("[+] RetroAchievements catalogue sync complete.")
        return 0
    except (RetroAchievementsError, LibraryScanError, MatchError, PatchError) as exc:
        print(f"[ERROR] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
