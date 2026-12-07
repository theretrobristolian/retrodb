"""Prune obsolete inventory rows, never files. Only completed platform scans qualify."""
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from sqlalchemy import select
from retrodb.models import CollectionSource, LibraryItem, Platform

ROOTS = {
    "playstation": "roms/sony/playstation1",
    "playstation-2": "roms/sony/playstation2",
    "playstation-3": "roms/sony/playstation3",
    "playstation-portable": "roms/sony/playstationportable",
    "playstation-vita": "roms/sony/playstationvita",
    "master-system": "roms/sega/mastersystem",
    "gamegear": "roms/sega/gamegear",
    "sg1000": "roms/sega/sg1000",
    "sega-32x": "roms/sega/32x",
    "megacd": "roms/sega/megacd",
    "saturn": "roms/sega/saturn",
    "dreamcast": "roms/sega/dreamcast",
    "model2": "roms/sega/model2",
    "model3": "roms/sega/model3",
    "atomiswave": "roms/sega/atomiswave",
    "gameboy": "roms/nintendo/gameboy",
    "gameboycolor": "roms/nintendo/gameboycolor",
    "gameboyadvance": "roms/nintendo/gameboyadvance",
    "gamecube": "roms/nintendo/gamecube",
    "wii": "roms/nintendo/wii",
    "xbox": "roms/microsoft/xbox",
}


def absent(path):
    # Permission and I/O failures must propagate, not masquerade as absence.
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    return False


def prune(session, mount, completed, journal, apply=False):
    mount = mount.resolve()
    if not os.path.ismount(mount):
        raise RuntimeError("RetroNAS mount unavailable; refusing housekeeping")
    source = session.scalar(select(CollectionSource).where(CollectionSource.slug == "retronas"))
    if source is None or Path(source.root_path).resolve() != mount:
        raise RuntimeError("Collection source does not match mounted RetroNAS")
    rows = session.execute(select(LibraryItem, Platform.slug).join(
        Platform, Platform.id == LibraryItem.platform_id).where(
        LibraryItem.source_id == source.id).with_for_update(of=LibraryItem)).all()
    active = Counter(slug for item, slug in rows if not item.is_missing)
    candidates = []
    retained = Counter()
    for item, slug in rows:
        if not item.is_missing:
            continue
        root = ROOTS.get(slug)
        relative = Path(item.relative_path)
        if (slug not in completed or not root or not active[slug]
                or relative.is_absolute() or ".." in relative.parts
                or not relative.is_relative_to(Path(root))
                or not (mount / root).is_dir()):
            retained[slug] += 1
            continue
        path = mount / relative
        if not path.parent.resolve().is_relative_to(mount) or not absent(path):
            retained[slug] += 1
            continue
        candidates.append((item, slug))
    counts = Counter(slug for _, slug in candidates)
    print("[HOUSEKEEPING] " + ("Pruning" if apply else "Preview") + f": {len(candidates)} confirmed absent records; {sum(retained.values())} retained for safety")
    for slug, count in sorted(counts.items()):
        print(f"  {slug}: {count}")
    if not apply or not candidates:
        return len(candidates)
    if not os.path.ismount(mount):
        raise RuntimeError("RetroNAS mount disappeared")
    # Durable recovery record before any database deletion. Existing journal
    # cannot be overwritten. A failed DB transaction leaves the journal intact.
    journal.parent.mkdir(parents=True, exist_ok=True)
    payload = {"created_at": datetime.now(timezone.utc).isoformat(), "source": source.slug,
               "rows": [{col.name: getattr(item, col.name) for col in LibraryItem.__table__.columns}
                        for item, _ in candidates]}
    fd = os.open(journal, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, default=str, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    for item, _ in candidates:
        if not os.path.ismount(mount) or not absent(mount / item.relative_path):
            raise RuntimeError("Collection changed during housekeeping; transaction aborted")
        session.delete(item)
    session.commit()
    print(f"[HOUSEKEEPING] Removed {len(candidates)} obsolete database rows; recovery journal: {journal}")
    return len(candidates)
