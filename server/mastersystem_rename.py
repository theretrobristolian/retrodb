#!/usr/bin/env python3
"""Only rename Master System ROMs with exact DAT or registered RA hash names."""
import argparse
from collections import Counter, defaultdict
import ctypes
import errno
import json
import os
from pathlib import Path
import re

from report_mastersystem_audit import audit, enrich_names, rom_hash


def plan(root, catalogue, hashes=None, dat=None):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Unsafe Master System root")
    rows = enrich_names(audit(root, catalogue, hashes), dat if dat and dat.is_file() else None, hashes)
    occupied = defaultdict(set)
    for p in root.rglob("*"):
        rel = p.relative_to(root).as_posix()
        occupied[rel.casefold()].add(rel)
    proposals = []
    for row in rows:
        old = row["relative_path"]
        name = row["canonical_name"]
        item = dict(source=old, target="", md5=row["ra_md5"], status="REVIEW", reason="No unique exact hash-backed release filename")
        if name and not re.search(r'[<>:"/\\|?*\x00-\x1f]', name) and name not in (".", "..") and len(name.encode("utf-8")) <= 250:
            name = name if name.lower().endswith(".sms") else name + ".sms"
            target = (Path(old).parent / name).as_posix()
            item.update(target=target, status="VALID" if old == target else "RENAME", reason="")
            if old != target and occupied.get(target.casefold(), set()) - {old}:
                item.update(status="REVIEW", reason="Destination already exists")
        proposals.append(item)
    destinations = Counter(x["target"].casefold() for x in proposals if x["status"] == "RENAME")
    for item in proposals:
        if item["status"] == "RENAME" and destinations[item["target"].casefold()] > 1:
            item.update(status="REVIEW", reason="Multiple ROMs would receive the same filename")
    return proposals


def move_new(src, dst):
    # Linux renameat2 NOREPLACE: fail closed if filesystem lacks support.
    libc = ctypes.CDLL(None, use_errno=True)
    rename = libc.renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(src), -100, os.fsencode(dst), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(dst))


def apply(root, rows, journal):
    import uuid
    candidates = [r for r in rows if r["status"] == "RENAME"]
    if not candidates:
        return 0
    if journal.exists() or journal.is_symlink():
        raise ValueError("Journal already exists")
    for row in candidates:
        src = root / row["source"]
        dst = root / row["target"]
        if src.is_symlink() or not src.is_file() or src.parent != dst.parent or not src.resolve().is_relative_to(root.resolve()):
            raise ValueError("Unsafe source: " + row["source"])
        if rom_hash(src)[2] != row["md5"]:
            raise ValueError("ROM changed: " + row["source"])
        if dst.exists() and src.name.casefold() != dst.name.casefold():
            raise ValueError("Destination exists: " + row["target"])
    operations = [dict(row, state="pending", temporary=(Path(row["source"]).parent / (".mastersystem-" + uuid.uuid4().hex + ".sms")).as_posix()) for row in candidates]
    journal.parent.mkdir(parents=True, exist_ok=True)
    def record():
        tmp = journal.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(operations, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, journal)
    record()
    for row in operations:
        src, dst, tmp = (root / row[key] for key in ("source", "target", "temporary"))
        if rom_hash(src)[2] != row["md5"]:
            raise ValueError("ROM changed: " + row["source"])
        if src.name.casefold() == dst.name.casefold():
            move_new(src, tmp)
            row["state"] = "temporary"
            record()
            try:
                move_new(tmp, dst)
            except OSError:
                move_new(tmp, src)
                row["state"] = "rolled_back"
                record()
                raise
        else:
            move_new(src, dst)
        row["state"] = "done"
        record()
    return len(operations)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("preview", "apply"))
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--ra-catalogue", type=Path, required=True)
    p.add_argument("--ra-hashes-dir", type=Path)
    p.add_argument("--no-intro", type=Path)
    p.add_argument("--journal", type=Path)
    p.add_argument("--confirm")
    a = p.parse_args()
    if a.action == "apply" and (a.confirm != "RENAME MASTER SYSTEM" or not a.journal):
        p.error("Explicit confirmation and journal required")
    rows = plan(a.root, a.ra_catalogue, a.ra_hashes_dir, a.no_intro)
    counts = Counter(x["status"] for x in rows)
    for row in rows:
        if row["status"] == "RENAME":
            print("[PROPOSED]", row["source"], "->", row["target"])
        elif row["status"] == "REVIEW":
            print("[REVIEW]", row["source"], "|", row["reason"])
    print(f"[SUMMARY] {len(rows)} ROMs | {counts['VALID']} unchanged | {counts['RENAME']} proposed | {counts['REVIEW']} review")
    if a.action == "preview" and not counts["RENAME"]:
        raise SystemExit(3)
    if a.action == "apply":
        print(f"[OK] Renamed {apply(a.root, rows, a.journal)} ROMs. Alphabetical folders retained.")


if __name__ == "__main__":
    main()
