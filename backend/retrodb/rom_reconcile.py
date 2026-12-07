"""Conservative reconciliation for cartridge audits with raw ROM MD5 evidence."""
from collections import defaultdict
import re
import json
import os
from pathlib import Path

from sqlalchemy import select
from retrodb.models import LibraryItem


def journal_moves(journal, root_relative, incoming, stat_map, by_path, mount_root):
    """Validate completed operations against a fresh audit and existing rows.

    Case-only renames use exact directory entries, not case-insensitive exists().
    Never displace an already indexed destination or delete an old identity.
    """
    if journal is None:
        return [], []
    with Path(journal).open("rb") as stream:
        raw = stream.read(16 * 1024 * 1024 + 1)
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError("Rename journal exceeds size limit")
    operations = json.loads(raw)
    if not isinstance(operations, list):
        raise ValueError("Expected cartridge rename journal list")
    accepted, conflicts = [], []
    sources, targets = set(), set()
    for op in operations:
        if not isinstance(op, dict) or op.get("state") != "done":
            conflicts.append("Incomplete or invalid journal operation")
            continue
        src, dst, md5 = (op.get(k) for k in ("source", "target", "md5"))
        if not all(isinstance(v, str) for v in (src, dst, md5)):
            conflicts.append("Invalid journal fields")
            continue
        a, b = Path(src), Path(dst)
        if (a.is_absolute() or b.is_absolute() or ".." in a.parts or ".." in b.parts
                or a.parent != b.parent or a.suffix.lower() != b.suffix.lower()
                or src == dst or not re.fullmatch(r"[0-9a-f]{32}", md5)):
            conflicts.append("Unsafe journal path or digest")
            continue
        source, target = ((root_relative / p).as_posix() for p in (a, b))
        if source in sources or target.casefold() in targets:
            conflicts.append("Duplicate journal operation: " + src)
            continue
        sources.add(source)
        targets.add(target.casefold())
        row = incoming.get(target)
        old = by_path.get(source)
        current = by_path.get(target)
        if row is None or (row.get("ra_md5") or "").lower() != md5:
            conflicts.append("Destination absent or audit hash differs: " + dst)
            continue
        if old is None and current is not None and (current.ra_hash or "").lower() == md5:
            continue  # Idempotent replay.
        if old is None or (old.ra_hash or "").lower() != md5 or old.size_bytes != stat_map[dst].st_size:
            conflicts.append("Source identity absent or differs: " + src)
            continue
        if current is not None:
            conflicts.append("Destination already indexed; preserve both IDs: " + dst)
            continue
        if source in incoming:
            conflicts.append("Source still in audit: " + src)
            continue
        parent = mount_root / root_relative / a.parent
        # Directory enumeration distinguishes exact names even on CIFS.
        if not parent.resolve().is_relative_to((mount_root / root_relative).resolve()):
            conflicts.append("Unsafe source parent: " + src)
            continue
        names = set(os.listdir(parent))
        if a.name in names or b.name not in names:
            conflicts.append("Directory entries do not confirm rename: " + src)
            continue
        accepted.append((source, target))
    return accepted, conflicts


def reconcile(session, source_id, platform_id, mount_root, root_relative, records, paths, stat_map, journal=None):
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
    moves, conflicts = journal_moves(journal, root_relative,
        {(root_relative / p).as_posix(): row for row, p in zip(records, paths)},
        stat_map, by_path, mount_root)
    for source, target in moves:
        item = by_path.pop(source)
        item.relative_path = target
        by_path[target] = item
    if moves:
        session.flush()
    if journal is not None:
        print(f"[RECONCILE] Journal: {len(moves)} IDs preserved; {len(conflicts)} conflicts")
        for conflict in conflicts[:20]:
            print("[RECONCILE] REVIEW: " + conflict)
        if conflicts:
            raise ValueError("Rename journal conflicts; transaction rolled back; review before normal audit")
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
    reused = len(moves)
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
