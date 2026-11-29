#!/usr/bin/env python3
"""Import root-level Saturn ZIPs, preserving originals and refusing collisions."""
import argparse
import os
import shutil
import stat
import tempfile
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from saturn_organise import (parse, header, exact_dat, dat_index, load_ra, ra_hash,
    safe_name, cue_layout, write_verified, record, move_new)

def extract(archive, root):
    with zipfile.ZipFile(archive) as z:
        members=z.infolist()
        if len(members)>2048 or sum(m.file_size for m in members)>16*1024**3:
            raise ValueError("Archive exceeds import limits")
        if shutil.disk_usage(root).free<sum(m.file_size for m in members)+1024**3:
            raise ValueError("Insufficient extraction workspace")
        seen=set()
        for m in members:
            name=m.filename
            p=PurePosixPath(name)
            if (p.is_absolute() or not p.parts or ".." in p.parts or "\\" in name or ":" in name
                or stat.S_ISLNK(m.external_attr>>16) or p.as_posix().casefold() in seen):
                raise ValueError("Unsafe or duplicate archive entry: "+name)
            seen.add(p.as_posix().casefold())
            dst=root.joinpath(*p.parts)
            if m.is_dir():
                dst.mkdir(parents=True,exist_ok=True)
            else:
                dst.parent.mkdir(parents=True,exist_ok=True)
                with z.open(m) as src,dst.open("xb") as out:
                    shutil.copyfileobj(src,out,1024*1024)

def import_one(root, archive, index, lookup, hasher, journal):
    token=uuid.uuid4().hex
    stages=[]
    try:
        with tempfile.TemporaryDirectory(prefix="retrodb-saturn-") as work:
            work=Path(work)
            extract(archive,work)
            cues=sorted(p for p in work.rglob("*") if p.is_file() and p.suffix.lower()==".cue")
            if not cues:
                raise ValueError("No CUE in ZIP")
            claimed=set()
            targets=set()
            for cue in cues:
                _,blocks=parse(cue)
                for b in blocks:
                    if b["path"] in claimed:
                        raise ValueError("Shared BIN references")
                    claimed.add(b["path"])
                header(blocks)
                exact=exact_dat(blocks,index)
                if not exact:
                    raise ValueError("No exact Redump match; retain ZIP for manual review")
                title=safe_name(exact)
                dst=root/title
                if dst.exists() or dst.is_symlink() or title.casefold() in targets:
                    raise ValueError("Destination already exists: "+title)
                targets.add(title.casefold())
                h=ra_hash(cue,hasher)
                games=lookup.get(h,{})
                if shutil.disk_usage(root).free<sum(b["path"].stat().st_size for b in blocks)+1024**3:
                    raise ValueError("Insufficient NAS space")
                stage=root/(".saturn-import-"+token+"-"+str(len(stages)))
                stage.mkdir()
                stages.append((stage,dst))
                merged=stage/(title+".bin")
                newcue=stage/(title+".cue")
                write_verified(blocks,merged)
                with newcue.open("x",encoding="utf-8",newline="\n") as f:
                    f.write(cue_layout(cue,blocks,title));f.flush();os.fsync(f.fileno())
                _,out=parse(newcue)
                header(out)
                if exact_dat(out,index)!=exact or ra_hash(newcue,hasher)!=h:
                    raise ValueError("Merged disc verification failed")
                print("[VERIFIED]",title,"| RA:", "SUPPORTED" if any(int(g.get("NumAchievements") or 0)>0 for g in games.values()) else "REGISTERED_NO_SET" if games else "UNMATCHED",flush=True)
            if any(p.suffix.lower() in (".bin",".iso") and p not in claimed for p in work.rglob("*") if p.is_file()):
                raise ValueError("Unreferenced BIN/ISO in archive")
            done=root/"z-done"
            if done.is_symlink():
                raise ValueError("Unsafe archive destination")
            done.mkdir(exist_ok=True)
            if (done/archive.name).exists():
                raise ValueError("Original ZIP archive destination exists")
            record(journal,dict(state="verified",archive=archive.name,targets=[d.name for _,d in stages]))
            for stage,dst in stages:
                move_new(stage,dst)
                record(journal,dict(state="published",archive=archive.name,target=dst.name))
            move_new(archive,done/archive.name)
            record(journal,dict(state="done",archive=archive.name))
    finally:
        for stage,_ in stages:
            if stage.exists():
                shutil.rmtree(stage)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--redump-dat",type=Path,required=True)
    p.add_argument("--ra-catalogue",type=Path,required=True)
    p.add_argument("--hasher",type=Path,default=Path("/opt/retrodb-tools/RAHasher"))
    p.add_argument("--journal",type=Path)
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    if not a.root.is_dir() or a.root.is_symlink():
        p.error("Invalid root")
    archives=sorted(p for p in a.root.iterdir() if p.is_file() and not p.is_symlink() and not p.name.startswith(".") and p.suffix.lower()==".zip")
    for archive in archives:
        print("[ZIP]",archive.name,flush=True)
    if not a.apply:
        print(f"[PREVIEW] {len(archives)} root ZIP archives; no files changed")
        return
    if not a.journal:
        p.error("Journal required")
    index=dat_index(a.redump_dat)
    if not index:
        p.error("Redump DAT required")
    lookup=load_ra(a.ra_catalogue)
    with a.journal.open("x"): pass
    done=failed=0
    for archive in archives:
        try:
            import_one(a.root,archive,index,lookup,a.hasher,a.journal)
            done+=1
        except (OSError,ValueError,zipfile.BadZipFile,RuntimeError) as exc:
            failed+=1
            print("[REVIEW]",archive.name,str(exc),"| ZIP retained",flush=True)
            record(a.journal,dict(state="review",archive=archive.name,error=str(exc)))
    print(f"[SUMMARY] Imported archives: {done} | Review: {failed}")
    if failed:
        raise SystemExit(1)

if __name__=="__main__":
    main()
