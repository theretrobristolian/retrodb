#!/usr/bin/env python3
"""Promote completed arcade rebuilds; preserve every superseded archive."""
import argparse
import hashlib
import json
import os
import re
import uuid
import zipfile
from pathlib import Path
from arcade_rebuild import read_dat, requirements, sha256

def validate(root, dat):
    build=root/"z-recalbox"
    manifest=build/".retrodb-verified.json"
    if build.is_symlink() or manifest.is_symlink():
        raise ValueError("Unsafe build path")
    data=json.loads(manifest.read_text())
    if data["dat_sha256"]!=sha256(dat):
        raise ValueError("Reference DAT changed since rebuild")
    sets=read_dat(dat)
    hashes=data["sets"]
    if not hashes or not isinstance(hashes,dict):
        raise ValueError("Empty manifest")
    expected={name+".zip" for name in hashes}
    if {p.name for p in build.iterdir()}!=expected|{manifest.name}:
        raise ValueError("Unexpected or missing staged files")
    for name,h in sorted(hashes.items()):
        if not re.fullmatch(r"[a-zA-Z0-9_+-]+",name) or name not in sets:
            raise ValueError("Unsafe or unknown target")
        game=sets[name]
        if game["unverified"] or not requirements(name,sets):
            raise ValueError("Unverifiable target: "+name)
        if ({game["parent"],game["romof"]}-{name,""})-hashes.keys():
            raise ValueError("Missing staged dependency: "+name)
        path=build/(name+".zip")
        if path.is_symlink() or not path.is_file() or sha256(path)!=h:
            raise ValueError("Staged archive changed: "+name)
        req=requirements(name,sets)
        with zipfile.ZipFile(path) as z:
            if sorted(z.namelist())!=sorted(req):
                raise ValueError("ROM list mismatch: "+name)
            for n,(_,size,crc,sha) in req.items():
                m=z.getinfo(n)
                if m.file_size!=size or f"{m.CRC:08x}"!=crc:
                    raise ValueError("ROM size/CRC mismatch: "+n)
                with z.open(m) as f:
                    actual=hashlib.file_digest(f,"sha1").hexdigest()
                if sha and actual!=sha:
                    raise ValueError("ROM SHA-1 mismatch: "+n)
        print("[VERIFIED]",path.name,flush=True)
    return build,hashes

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--dat",type=Path,required=True)
    p.add_argument("--apply",action="store_true")
    p.add_argument("--archive-legacy",action="store_true")
    a=p.parse_args()
    if not a.root.is_dir() or a.root.is_symlink():
        p.error("Unsafe root")
    build,hashes=validate(a.root,a.dat)
    existing={p.name.casefold():p for p in a.root.iterdir()}
    plan=[]
    for name,h in sorted(hashes.items()):
        filename=name+".zip"
        old=existing.get(filename.casefold())
        if old is not None and (old.name!=filename or old.is_symlink() or not old.is_file()):
            raise ValueError("Unsafe or case-conflicting destination: "+filename)
        previous=sha256(old) if old else None
        action="IDENTICAL" if previous==h else "REPLACE" if old else "ADD"
        plan.append((filename,action,previous,h))
        print("[PLAN]",action,filename,flush=True)
    legacy=[]
    if a.archive_legacy:
        target_names={n.casefold()+".zip" for n in hashes}
        for old in sorted(a.root.iterdir()):
            if old.suffix.lower()!=".zip" or old.name.casefold() in target_names: continue
            if old.is_symlink() or not old.is_file(): raise ValueError("Unsafe legacy archive: "+old.name)
            legacy.append((old.name,sha256(old)))
            print("[PLAN] LEGACY",old.name,flush=True)
    print("[SUMMARY]",len(plan),"verified targets;",len(legacy),"legacy ZIPs to retain separately")
    if not a.apply:return
    # Copy via exclusive creation, keep staging intact for recovery/retry.
    # Archive originals before publication; restore on ordinary failure.
    archive=a.root/"z-originals"
    if archive.is_symlink():raise ValueError("Unsafe originals directory")
    archive.mkdir(exist_ok=True)
    batch=archive/("promotion-"+uuid.uuid4().hex)
    batch.mkdir()
    journal=batch/"journal.jsonl"
    def log(**entry):
        with journal.open("a",encoding="utf-8") as f:
            f.write(json.dumps(entry)+"\n");f.flush();os.fsync(f.fileno())
    import shutil
    log(state="planned",targets=plan,legacy=legacy)
    for filename,action,previous,h in plan:
        if action=="IDENTICAL":continue
        dst=a.root/filename
        src=build/filename
        backup=batch/filename
        tmp=a.root/(".arcade-promotion-"+uuid.uuid4().hex)
        with src.open("rb") as f,tmp.open("xb") as w:
            shutil.copyfileobj(f,w,1024*1024);w.flush();os.fsync(w.fileno())
        if sha256(tmp)!=h:
            raise ValueError("Staged copy mismatch: "+filename)
        moved=False
        try:
            if action=="REPLACE":
                if dst.is_symlink() or sha256(dst)!=previous:
                    raise ValueError("Original changed: "+filename)
                # Private fresh backup directory, no existing destination.
                dst.rename(backup);moved=True
                log(state="archived",filename=filename,sha256=previous)
                if sha256(backup)!=previous:
                    raise ValueError("Backup checksum mismatch")
            # Exclusive creation prevents overwriting concurrent files.
            with tmp.open("rb") as f,dst.open("xb") as w:
                try:
                    shutil.copyfileobj(f,w,1024*1024);w.flush();os.fsync(w.fileno())
                except BaseException:
                    dst.unlink();raise
            if sha256(dst)!=h:
                dst.unlink();raise ValueError("Published checksum mismatch")
            log(state="published",filename=filename,sha256=h)
            tmp.unlink()
        except BaseException:
            if moved and not dst.exists():backup.rename(dst)
            raise
        print("[DONE]",action,filename,flush=True)
    # Only archive non-targets after every verified target is published.
    if legacy:
        legacy_root=a.root/"z-legacy"
        if legacy_root.is_symlink(): raise ValueError("Unsafe legacy directory")
        legacy_root.mkdir(exist_ok=True)
        legacy_batch=legacy_root/batch.name
        legacy_batch.mkdir()
        for filename,h in legacy:
            old=a.root/filename
            if old.is_symlink() or not old.is_file() or sha256(old)!=h:
                raise ValueError("Legacy source changed: "+filename)
            dest=legacy_batch/filename
            log(state="legacy_planned",filename=filename,sha256=h,destination=str(dest.relative_to(a.root)))
            old.rename(dest)
            if sha256(dest)!=h: raise ValueError("Legacy archive checksum mismatch: "+filename)
            log(state="legacy_archived",filename=filename,sha256=h)
            print("[LEGACY]",filename,flush=True)
    log(state="complete")
    print("[READY]",batch,"| verified staging and all unresolved originals retained")

if __name__=="__main__":main()
