"""Conservative reconciliation for cartridge audits with raw ROM MD5 evidence."""
from collections import defaultdict
import re
from pathlib import Path

from sqlalchemy import select
from retrodb.models import LibraryItem


def reconcile(session, source_id, platform_id, mount_root, root_relative, records, paths, stat_map):
    """Reuse existing IDs only for unique hash/size pairs and absent old paths.

    Existing live paths always win. Historical missing rows are retained rather
    than deleted, because their IDs may be referenced elsewhere.
    """
    prefix = root_relative.as_posix() + "/"
    incoming = {(root_relative / p).as_posix() for p in paths}
    if not incoming:
        raise ValueError("Empty cartridge audit; refusing to mark collection missing")
    existing = session.scalars(select(LibraryItem).where(
        LibraryItem.source_id == source_id,
        LibraryItem.platform_id == platform_id).with_for_update()).all()
    by_path = {item.relative_path: item for item in existing}
    old = defaultdict(list)
    new = defaultdict(list)
    for item in existing:
        digest = (item.ra_hash or "").lower()
        if (re.fullmatch(r"[0-9a-f]{32}", digest)
                and item.relative_path.startswith(prefix)
                and item.relative_path not in incoming
                and not (mount_root / item.relative_path).exists()):
            old[(digest, item.size_bytes, item.extension)].append(item)
    for row, relative in zip(records, paths):
        digest = (row.get("ra_md5") or "").lower()
        if re.fullmatch(r"[0-9a-f]{32}", digest):
            key = (digest, stat_map[relative].st_size, Path(relative).suffix[1:].lower())
            new[key].append((root_relative / relative).as_posix())
    reused = 0
    historical = 0
    ambiguous = 0
    for key, targets in new.items():
        candidates = old.get(key, [])
        if len(targets) != 1 or len(candidates) != 1:
            if candidates:
                ambiguous += len(candidates)
            continue
        target = targets[0]
        if target in by_path:
            current = by_path[target]
            prior = candidates[0]
            if prior.is_missing and not current.is_missing and (current.ra_hash or '').lower() == key[0] and current.size_bytes == key[1]:
                historical += 1
            continue
        item = candidates[0]
        del by_path[item.relative_path]
        item.relative_path = target
        by_path[target] = item
        reused += 1
    if reused:
        session.flush()
    print(f"[RECONCILE] {reused} existing ROM records followed renamed or moved files")
    if historical:
        print(f"[RECONCILE] {historical} historical renamed-path records retained as missing; live records already exist")
    if ambiguous:
        print(f"[RECONCILE] {ambiguous} ambiguous old records left unchanged")
    return by_path
