#!/usr/bin/env python3
"""Move explicitly marked non-playable content to central staging, without deletion."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import uuid

SYSTEMS=("megacd","saturn","model2","model3","atomiswave")
MARKERS={"z-originals":"originals","z-legacy":"legacy","z-incoming":"incoming","z-recalbox":"rebuilt","z-done":"originals","z-error":"legacy","zother":"legacy"}

def snapshot(path):
    if path.is_symlink(): raise ValueError("Symlink: "+str(path))
    if path.is_file():
        before=path.stat()
        with path.open("rb") as f: digest=hashlib.file_digest(f,"sha256").hexdigest()
        after=path.stat()
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
            raise ValueError("Changed during hashing: "+str(path))
        return {"": [after.st_size,digest]}
    if not path.is_dir(): raise ValueError("Unsupported entry: "+str(path))
    result={"": "directory"}
    for child in sorted(path.iterdir()):
        for key,value in snapshot(child).items():
            result[child.name+("/"+key if key else "")]=value
    return result

def safe_dir(path,base):
    for part in reversed([path,*path.parents]):
        if part==base or base in part.parents:
            if part.is_symlink():raise ValueError("Unsafe staging path: "+str(part))
            if part.exists() and not part.is_dir():raise ValueError("Not directory: "+str(part))
    path.mkdir(parents=True,exist_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--roms",type=Path,required=True)
    p.add_argument("--system",choices=SYSTEMS,action="append")
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    if a.roms.is_symlink() or not a.roms.is_dir():p.error("Unsafe ROM root")
    plan=[]
    for system in a.system or SYSTEMS:
        root=a.roms/"sega"/system
        if not root.exists():continue
        if root.is_symlink() or root.parent.is_symlink() or not root.is_dir():raise ValueError("Unsafe system root")
        stage=a.roms/"staging"/"sega"/system
        for src in sorted(root.iterdir()):
            category=MARKERS.get(src.name)
            if src.name.upper().startswith("OLD_"):category="originals"
            if not category:continue
            if src.is_symlink():raise ValueError("Unsafe source: "+str(src))
            # Preserve complete historical archive trees and their journals.
            # Reserve unique names rather than merging trees or overwriting.
            dst=stage/category/src.name
            if src.name=="z-recalbox":
                dst=stage/"rebuilt"/"current"
            if dst.exists() or dst.is_symlink():
                dst=dst.with_name(dst.name+"-"+uuid.uuid4().hex)
            plan.append((src,dst))
            print("[PLAN]",src.relative_to(a.roms),"->",dst.relative_to(a.roms),flush=True)
    print("[SUMMARY]",len(plan),"marked entries; active unmarked ROMs untouched")
    if not a.apply or not plan:return
    journal_root=a.roms/"staging"/"journals"
    safe_dir(journal_root,a.roms)
    journal=journal_root/("migration-"+uuid.uuid4().hex+".jsonl")
    def log(**entry):
        with journal.open("a",encoding="utf-8") as f:
            f.write(json.dumps(entry)+"\n");f.flush();os.fsync(f.fileno())
    for src,dst in plan:
        safe_dir(dst.parent,a.roms)
        if dst.exists() or dst.is_symlink():raise ValueError("Destination occupied: "+str(dst))
        before=snapshot(src)
        log(state="planned",source=str(src.relative_to(a.roms)),destination=str(dst.relative_to(a.roms)),manifest=before)
        # Same-share rename only. No cross-filesystem copy/delete fallback.
        src.rename(dst)
        if snapshot(dst)!=before:raise ValueError("Post-move checksum mismatch: "+str(dst))
        log(state="verified",destination=str(dst.relative_to(a.roms)))
        print("[MOVED]",dst.relative_to(a.roms),flush=True)
    log(state="complete")
    print("[READY]",journal)
if __name__=="__main__":main()
