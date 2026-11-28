"""Read-only original Xbox XISO catalogue. No RetroAchievements dependency."""
from __future__ import annotations
import argparse
import hashlib
import httpx
from retrodb.providers.xbox import lookup, release_index
from datetime import date, datetime, timezone
import os
from pathlib import Path
import re
import struct
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from retrodb.cli import load_environment_file
from retrodb.database import get_engine
from retrodb.models import CollectionSource, LibraryItem, Platform

ROOT = Path("roms/microsoft/xbox")
MAGIC = b"MICROSOFT*XBOX*MEDIA"

def identity(path):
    with path.open("rb") as f:
        length = path.stat().st_size
        def read(offset, size):
            if offset < 0 or size < 0 or offset + size > length:
                raise ValueError("Image extent outside file")
            f.seek(offset)
            data = f.read(size)
            if len(data) != size:
                raise ValueError("Truncated image")
            return data
        header = read(0x10000, 2048)
        if header[:20] != MAGIC or header[-20:] != MAGIC:
            raise ValueError("Not an unsplit XISO")
        sector, size = struct.unpack_from("<II", header, 20)
        if not 14 <= size <= 16 * 1024**2:
            raise ValueError("Invalid root directory size")
        directory = read(sector * 2048, size)
        pending, visited = [0], set()
        while pending:
            offset = pending.pop()
            if offset in visited or offset + 14 > len(directory):
                raise ValueError("Invalid directory tree")
            visited.add(offset)
            left, right, sector, size, attr, n = struct.unpack_from("<HHIIBB", directory, offset)
            if offset + 14 + n > len(directory):
                raise ValueError("Invalid directory entry")
            name = directory[offset+14:offset+14+n].lower()
            pending.extend(v * 4 for v in (left, right) if v)
            if name != b"default.xbe" or attr & 0x10:
                continue
            if size < 0x11c:
                raise ValueError("Truncated XBE")
            start = sector * 2048
            head = read(start, 0x11c)
            if head[:4] != b"XBEH":
                raise ValueError("Invalid XBE magic")
            base = struct.unpack_from("<I", head, 0x104)[0]
            cert = struct.unpack_from("<I", head, 0x118)[0] - base
            if cert < 0 or cert + 0xa4 > size:
                raise ValueError("Invalid XBE certificate")
            data = read(start + cert, 0xa4)
            ident = struct.unpack_from("<I", data, 8)[0]
            title = data[12:92].decode("utf-16-le", errors="replace").split("\0", 1)[0].strip()
            region = struct.unpack_from("<I", data, 0xa0)[0]
            if size > 128 * 1024**2:
                raise ValueError('Unexpected XBE size')
            digest = hashlib.md5(read(start, size)).hexdigest().upper()
            return title, f"{ident:08X}", region, digest
        raise ValueError("No root default.xbe")

def display_title(path):
    return re.sub(r"\s*\((?:USA|Europe|Japan|World|Asia|Australia)(?:,\s*[^()]*)?\)\s*$", "", path.stem, flags=re.I).strip()

def sync(mount):
    root = mount / ROOT
    if not os.path.ismount(mount) or not root.is_dir() or root.is_symlink():
        raise RuntimeError("RetroNAS Xbox mount unavailable")
    rows = []
    covers = exact = titles = 0
    releases = release_index()
    for path in sorted(root.iterdir()):
        if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".iso" or path.name.startswith((".", "OLD_", "NEW_")):
            continue
        try:
            title, ident, mask, digest = identity(path)
        except (OSError, ValueError) as exc:
            print("[REVIEW]", path.name, exc)
            continue
        try:
            meta = lookup(ident, digest)
        except (httpx.HTTPError, OSError, ValueError) as exc:
            print("[WARN] Xbox metadata", ident, type(exc).__name__)
            meta = {}
        release = releases.get(digest) or {}
        if release.get("id") != ident:
            release = {}
        covers += bool(meta.get("artwork"))
        exact += bool(release.get("region"))
        titles += bool(meta.get("title"))
        rows.append((path, meta.get("title") or title or display_title(path), ident, mask, title, path.stat(), digest, release))
    now = datetime.now(timezone.utc)
    with Session(get_engine()) as db:
        source = db.scalar(select(CollectionSource).where(CollectionSource.slug == "retronas"))
        if source is None:
            source = CollectionSource(slug="retronas", name="RetroNAS", root_path=str(mount), read_only=True)
            db.add(source)
            db.flush()
        platform = db.scalar(select(Platform).where(Platform.slug == "xbox"))
        if platform is None:
            platform = Platform(id=(db.scalar(select(func.max(Platform.id))) or 0)+1, slug="xbox", name="Microsoft Xbox", manufacturer="Microsoft", generation=6, release_date=date(2001,11,15))
            db.add(platform)
            db.flush()
        seen = set()
        for path, title, ident, mask, internal, st, digest, release in rows:
            relative = (ROOT / path.name).as_posix()
            seen.add(relative)
            item = db.scalar(select(LibraryItem).where(LibraryItem.source_id == source.id, LibraryItem.relative_path == relative))
            if item is None:
                item = LibraryItem(source_id=source.id, relative_path=relative)
                db.add(item)
            item.platform_id = platform.id
            item.filename = path.name
            item.extension = "xiso"
            item.size_bytes = st.st_size
            item.modified_at = datetime.fromtimestamp(st.st_mtime, timezone.utc)
            item.last_seen_at = now
            item.is_missing = False
            item.ra_game_id = None
            item.ra_hash = None
            item.ra_match_status = None
            item.ra_game_title = title[:500]
            item.ra_hash_error = (f"Xbox ID: {ident}; XBE region mask: {mask:X}; XBE MD5: {digest}; Retail region: {release.get('region', '')}; Publisher: {release.get('publisher', '')}; Internal title: {internal}")[:500]
            item.ra_hashed_at = None
        for item in db.scalars(select(LibraryItem).where(LibraryItem.source_id == source.id, LibraryItem.platform_id == platform.id)):
            if item.relative_path not in seen:
                item.is_missing = True
        db.commit()
    print(f"[OK] Xbox catalogue: {len(rows)} XISOs indexed")
    print(f"[XBOX METADATA] Titles: {titles} | Covers: {covers} | Exact retail regions: {exact} | Region unverified: {len(rows)-exact}")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mount-root", type=Path, required=True)
    p.add_argument("--env-file", type=Path, default=Path("/etc/retrodb/retrodb.env"))
    args = p.parse_args()
    load_environment_file(args.env_file)
    sync(args.mount_root)

if __name__ == "__main__":
    main()
