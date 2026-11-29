"""Publish Atomiswave ZIP audit metadata without changing ROMs."""
import argparse
import csv
import os
from datetime import date,datetime,timezone
from pathlib import Path
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from retrodb.cli import load_environment_file
from retrodb.database import get_engine
from retrodb.models import CollectionSource,LibraryItem,Platform

def sync(report,mount,system="atomiswave"):
    platform_name,maker,year={"atomiswave":("Sammy Atomiswave","Sammy",2003),"model2":("Sega Model 2","Sega",1993),"model3":("Sega Model 3","Sega",1996)}[system]
    root=mount/"roms/sega"/system
    if not os.path.ismount(mount) or not root.is_dir(): raise ValueError("RetroNAS not mounted")
    with report.open(newline="",encoding="utf-8") as f:
        rows=list(csv.DictReader(f))
    rows=[r for r in rows if r["romset"]!="awbios" and r["status"]!="BIOS_VERIFIED"]
    if not rows: raise ValueError("Empty game inventory; refusing sync")
    paths={}
    for r in rows:
        name=r["filename"]
        p=root/name
        if Path(name).name!=name or p.suffix.lower()!=".zip" or p.is_symlink() or not p.is_file() or p.stat().st_size!=int(r["size_bytes"]):
            raise ValueError("Missing or changed archive: "+name)
        paths[name]=p.stat()
    if len(paths)!=len(rows): raise ValueError("Duplicate inventory paths")
    now=datetime.now(timezone.utc)
    with Session(get_engine()) as db:
        source=db.scalar(select(CollectionSource).where(CollectionSource.slug=="retronas"))
        if source is None:
            source=CollectionSource(slug="retronas",name="RetroNAS",root_path=str(mount),read_only=True)
            db.add(source);db.flush()
        platform=db.scalar(select(Platform).where(Platform.slug==system))
        if platform is None:
            platform=Platform(id=(db.scalar(select(func.max(Platform.id))) or 0)+1,slug=system,name=platform_name,manufacturer=maker,generation=None,release_date=date(year,1,1))
            db.add(platform);db.flush()
        seen=set()
        for r in rows:
            path="roms/sega/"+system+"/"+r["filename"]
            seen.add(path)
            item=db.scalar(select(LibraryItem).where(LibraryItem.source_id==source.id,LibraryItem.relative_path==path))
            if item is None:
                item=LibraryItem(source_id=source.id,platform_id=platform.id,relative_path=path,filename=r["filename"],extension="zip",size_bytes=int(r["size_bytes"]))
                db.add(item)
            item.platform_id=platform.id
            item.filename=r["filename"];item.extension="zip";item.size_bytes=int(r["size_bytes"])
            item.modified_at=datetime.fromtimestamp(paths[r["filename"]].st_mtime,timezone.utc)
            item.last_seen_at=now;item.is_missing=False
            item.ra_game_id=None;item.ra_hash=None;item.ra_hashed_at=None
            item.ra_game_title=r["title"][:500];item.ra_match_status="unmatched"
            item.ra_hash_error=("ROM audit: "+r["status"]+"; "+r["detail"]+"; SHA-256: "+r["sha256"])[:500]
        for item in db.scalars(select(LibraryItem).where(LibraryItem.source_id==source.id,LibraryItem.platform_id==platform.id)):
            if item.relative_path not in seen: item.is_missing=True
        db.commit()
    print(f"[OK] {system} portal: {len(rows)} game ZIPs indexed; BIOS excluded; no RA matching")
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--system",choices=("atomiswave","model2","model3"),default="atomiswave")
    p.add_argument("--audit",type=Path,required=True)
    p.add_argument("--mount-root",type=Path,required=True)
    a=p.parse_args()
    load_environment_file(Path("/etc/retrodb/retrodb.env"))
    sync(a.audit,a.mount_root,a.system)
if __name__=="__main__": main()
