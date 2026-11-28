"""Cache-first GameTDB Wii front covers, keyed by exact six-character disc ID."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import tempfile
import time

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from retrodb.cli import load_environment_file
from retrodb.database import get_engine
from retrodb.models import LibraryItem, Platform

CACHE = Path("/var/cache/retrodb/artwork/wii")
BASE = "https://art.gametdb.com/wii/cover"
ID = re.compile(r"[A-Z0-9]{6}")
PNG = b"\x89PNG\r\n\x1a\n"
LIMIT = 4 * 1024**2
REGIONS = {"E": "US", "J": "JA", "P": "EN", "D": "DE", "F": "FR",
           "I": "IT", "S": "ES", "H": "NL", "K": "KO", "U": "AU",
           "R": "RU", "T": "ZH", "C": "ZH", "A": "EN"}

def locales(ident):
    if not ID.fullmatch(ident):
        raise ValueError("Invalid Wii disc ID")
    return list(dict.fromkeys((REGIONS.get(ident[3], "EN"), "EN", "US")))

def valid_cover(path):
    try:
        with path.open("rb") as handle:
            return handle.read(8) == PNG and 24 <= path.stat().st_size <= LIMIT
    except OSError:
        return False

def fetch(client, ident):
    target = CACHE / (ident + ".png")
    if valid_cover(target):
        return "cached"
    missing = CACHE / (ident + ".missing")
    if missing.exists() and time.time() - missing.stat().st_mtime < 7 * 86400:
        return "unavailable"
    for locale in locales(ident):
        with client.stream("GET", f"{BASE}/{locale}/{ident}.png") as response:
            if response.status_code == 404:
                continue
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data) > LIMIT:
                    raise ValueError("Cover exceeds size limit")
        if len(data) < 24 or not data.startswith(PNG):
            continue
        with tempfile.NamedTemporaryFile(dir=CACHE, suffix=".tmp", delete=False) as handle:
            stage = Path(handle.name)
            try:
                handle.write(data)
                handle.flush()
                stage.replace(target)
            finally:
                stage.unlink(missing_ok=True)
        missing.unlink(missing_ok=True)
        return "downloaded"
    missing.touch()
    return "unavailable"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path("/etc/retrodb/retrodb.env"))
    args = parser.parse_args()
    load_environment_file(args.env_file)
    CACHE.mkdir(parents=True, exist_ok=True)
    with Session(get_engine()) as db:
        files = db.scalars(select(LibraryItem.filename).join(Platform, LibraryItem.platform_id == Platform.id).where(
            Platform.slug == "wii", LibraryItem.is_missing.is_(False))).all()
    ids = sorted({Path(name).stem.upper() for name in files if ID.fullmatch(Path(name).stem.upper())})
    counts = dict(cached=0, downloaded=0, unavailable=0, failed=0)
    with httpx.Client(timeout=15, follow_redirects=False, headers={"User-Agent":"RetroDB/0.1 (Wii cover cache)"}) as client:
        for ident in ids:
            try:
                status = fetch(client, ident)
                counts[status] += 1
                if status == "downloaded":
                    time.sleep(0.25)
            except (httpx.HTTPError, OSError, ValueError) as exc:
                counts["failed"] += 1
                print("[WARN] Wii cover", ident, type(exc).__name__)
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (403, 429, 503):
                    break
    print(f"[WII ART] Disc IDs: {len(ids)} | Cached: {counts['cached']} | Downloaded: {counts['downloaded']} | Unavailable: {counts['unavailable']} | Failed: {counts['failed']} | Not attempted: {len(ids)-sum(counts.values())}")

if __name__ == "__main__":
    main()
