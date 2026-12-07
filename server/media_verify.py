#!/usr/bin/env python3
"""Independent full-byte Redump comparison; never use RA hashes as disc hashes."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import os
import re
from pathlib import Path
import stat
import struct
import fcntl
import tempfile
import time
from datetime import datetime, timezone
import xml.etree.ElementTree as ET

from nointro_cache import DISC_SYSTEMS, ensure, CACHE
from media_structure import check
ROOTS = {
    "playstation": "roms/sony/playstation1",
    "playstation-2": "roms/sony/playstation2",
    "playstation-3": "roms/sony/playstation3/iso",
    "playstation-portable": "roms/sony/playstationportable",
    "megacd": "roms/sega/megacd",
    "saturn": "roms/sega/saturn",
    "dreamcast": "roms/sega/dreamcast",
    "gamecube": "roms/nintendo/gamecube",
    "wii": "roms/nintendo/wii",
    "xbox": "roms/microsoft/xbox",
}
CONVERTED = {".chd", ".cso", ".zso", ".pbp", ".wbfs", ".rvz", ".gcz", ".nkit", ".xiso", ".gdi", ".cue"}
FIELDS = ("platform", "relative_path", "size", "md5", "sha1", "status", "reference", "reason")
def atomic_json(path, data):
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".media-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def index(path):
    entries = defaultdict(set)
    sizes = set()
    for rom in ET.parse(path).getroot().iter("rom"):
        try:
            size = int(rom.get("size", "0"))
            md5, sha1 = rom.get("md5", "").lower(), rom.get("sha1", "").lower()
            if size > 0 and re.fullmatch(r"[0-9a-f]{32}", md5) and re.fullmatch(r"[0-9a-f]{40}", sha1):
                entries[(size, md5, sha1)].add(rom.get("name", ""))
                sizes.add(size)
        except ValueError:
            continue
    if not entries:
        raise ValueError("No usable full-byte reference hashes")
    return entries, sizes

def fingerprint(st):
    return [st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino, st.st_dev]

def digest(path, before):
    md5, sha1 = hashlib.md5(), hashlib.sha1()
    started = time.monotonic()
    last = started
    done = 0
    with path.open("rb") as f:
        if fingerprint(os.fstat(f.fileno())) != fingerprint(before):
            raise ValueError("File changed before hashing")
        while chunk := f.read(4 * 1024 * 1024):
            md5.update(chunk)
            sha1.update(chunk)
            done += len(chunk)
            now = time.monotonic()
            if now - last >= 10:
                rate = done / max(now - started, 0.001)
                eta = (before.st_size - done) / max(rate, 1)
                print(f"[MEDIA] {done / max(before.st_size, 1):.1%} | {rate / 1048576:.1f} MiB/s | {eta:.0f}s remaining (file)", flush=True)
                last = now
        if fingerprint(os.fstat(f.fileno())) != fingerprint(before):
            raise ValueError("File changed during hashing")
    if fingerprint(path.stat()) != fingerprint(before):
        raise ValueError("File changed during hashing")
    return md5.hexdigest(), sha1.hexdigest()

def verify(mount, platform, output, cache_path, calculate=False, budget=None):
    if not os.path.ismount(mount):
        raise ValueError("RetroNAS is not mounted")
    root = mount / ROOTS[platform]
    if not root.is_dir():
        print(f"[MEDIA] {platform}: collection missing; skipped")
        return
    if not ensure(platform):
        print(f"[MEDIA] {platform}: reference unavailable; skipped")
        raise ValueError("No valid reference DAT available")
    entries, sizes = index(CACHE.parent / "redump" / (platform + ".dat"))
    try:
        cache = json.loads(cache_path.read_text())
    except (OSError, ValueError):
        cache = {}
    if not isinstance(cache, dict):
        cache = {}
    suffix = DISC_SYSTEMS[platform][1]
    suffixes = (suffix,) if isinstance(suffix, str) else suffix
    counts = Counter()
    budget = budget if budget is not None else {"remaining": None}
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=output.parent, prefix=".media-", suffix=".csv")
    try:
        with os.fdopen(fd, "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            def fail(exc):
                raise exc
            for directory, dirs, files in os.walk(root, followlinks=False, onerror=fail):
                dirs[:] = sorted(d for d in dirs if not d.startswith((".", "OLD_", "NEW_", "z-")) and not (Path(directory)/d).is_symlink())
                for name in sorted(files):
                    p = Path(directory) / name
                    ext = p.suffix.lower()
                    if name.startswith((".", "OLD_", "NEW_")) or p.is_symlink() or ext not in set(suffixes) | CONVERTED:
                        continue
                    rel = p.relative_to(mount).as_posix()
                    row = dict(platform=platform, relative_path=rel, size="", md5="", sha1="", status="", reference="", reason="")
                    try:
                        st = p.stat()
                        if not stat.S_ISREG(st.st_mode):
                            continue
                        row["size"] = st.st_size
                        structural = check(p, platform)
                        if structural is not None:
                            row.update(status=structural[0], reason=structural[1])
                        elif ext in CONVERTED:
                            row.update(status="FORMAT_NOT_CHECKED", reason="Container or descriptor; original media reconstruction not implemented")
                        elif st.st_size not in sizes:
                            row.update(status="SIZE_NOT_IN_DAT", reason="May be converted, trimmed, modified or absent from reference")
                        else:
                            old = cache.get(rel, {})
                            if (isinstance(old, dict) and old.get("fingerprint") == fingerprint(st)
                                and re.fullmatch(r"[0-9a-f]{32}", str(old.get("md5", "")))
                                and re.fullmatch(r"[0-9a-f]{40}", str(old.get("sha1", "")))):
                                md5, sha1 = old["md5"], old["sha1"]
                            elif not calculate or budget["remaining"] == 0:
                                row.update(status="NOT_HASHED", reason="Hash limit reached; resume next run" if calculate else "Run media verification with --hash to read original bytes")
                                md5 = sha1 = ""
                            else:
                                print(f"[MEDIA] Hashing {rel}", flush=True)
                                if budget["remaining"] is not None:
                                    budget["remaining"] -= 1
                                md5, sha1 = digest(p, st)
                                cache[rel] = dict(fingerprint=fingerprint(st), md5=md5, sha1=sha1)
                                atomic_json(cache_path, cache)
                            if md5 and sha1:
                                names = entries.get((st.st_size, md5, sha1), set())
                                row.update(md5=md5, sha1=sha1, status="EXACT" if names else "NO_REFERENCE_MATCH",
                                           reference=" | ".join(sorted(names)), reason="Exact file/track only; not proof of a complete multi-track disc" if names else "No exact reference; not evidence of corruption")
                    except (OSError, ValueError, struct.error) as exc:
                        row.update(status="STRUCTURE_REVIEW" if isinstance(exc, (ValueError, struct.error)) else "ERROR", reason=str(exc)[:300])
                    counts[row["status"]] += 1
                    writer.writerow(row)
            if not os.path.ismount(mount):
                raise ValueError("RetroNAS mount lost during verification")
        os.replace(temp, output)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    print(f"[MEDIA] {platform}: " + " | ".join(f"{k}={v}" for k,v in sorted(counts.items())))
    print(f"[READY] {output}")
    return dict(counts)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mount", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--platform", choices=["all", *ROOTS], default="all")
    p.add_argument("--hash", action="store_true", help="Read uncached full file bytes; can take considerable time")
    p.add_argument("--limit", type=int, help="Maximum number of uncached files to hash across this run")
    a = p.parse_args()
    if a.limit is not None and (not a.hash or a.limit < 1):
        p.error("--limit requires --hash and a positive integer")
    budget = {"remaining": a.limit}
    a.output.mkdir(parents=True, exist_ok=True)
    cache_path = a.output / "media-checksums.json"
    failures = 0
    with (a.output / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("[MEDIA] Another verification is already running")
            return 1
        summary = {}
        for platform in ROOTS if a.platform == "all" else [a.platform]:
            try:
                counts = verify(a.mount, platform, a.output / (platform + ".csv"), cache_path, a.hash, budget)
                summary[platform] = {"counts": counts or {}, "state": "completed" if counts is not None else "skipped", "checked_at": datetime.now(timezone.utc).isoformat()}
            except (OSError, ValueError, ET.ParseError) as exc:
                print(f"[MEDIA] {platform}: {exc}; continuing")
                summary[platform] = {"state": "failed", "reason": str(exc), "checked_at": datetime.now(timezone.utc).isoformat()}
                failures += 1
        atomic_json(a.output / "latest-run.json", {"mode": "full" if a.hash else "lightweight", "platforms": summary, "checked_at": datetime.now(timezone.utc).isoformat()})
        # Keep successful platform snapshots when a later run selects only one platform.
        snapshot_path = a.output / "platform-summary.json"
        try:
            snapshots = json.loads(snapshot_path.read_text())
            if not isinstance(snapshots, dict):
                snapshots = {}
        except (OSError, ValueError):
            snapshots = {}
        snapshots.update(summary)
        atomic_json(snapshot_path, snapshots)
        totals = Counter()
        for entry in summary.values():
            totals.update(entry.get("counts", {}))
        print("[MEDIA] Run totals (files, not games): " + " | ".join(f"{k}={v}" for k,v in sorted(totals.items())))
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
