"""Read-only installed PS Vita application inventory."""
from __future__ import annotations
import argparse
import csv
import json
import os
import re
import stat
import struct
from datetime import date, datetime, timezone
from pathlib import Path
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from retrodb.cli import load_environment_file
from retrodb.database import get_engine
from retrodb.models import CollectionSource, LibraryItem, Platform

ROOT = Path("roms/sony/playstationvita")
TITLE_ID = re.compile(r"[A-Z]{4}\d{5}")
CACHE = Path("/var/lib/retrodb/reports/vita.json")

def safe_file(path, root):
    return (path.is_file() and not path.is_symlink() and
            path.resolve().is_relative_to(root.resolve()) and
            not any((root/p).is_symlink() for p in path.relative_to(root).parents if p != Path(".")))

def read_sfo(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024*1024:
        raise ValueError("Missing or oversized PARAM.SFO")
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"\x00PSF":
        raise ValueError("Invalid SFO magic")
    _, keys, values, count = struct.unpack_from("<4I", data, 4)
    if count > 4096 or not 20+16*count <= keys <= values <= len(data):
        raise ValueError("Invalid SFO tables")
    result = {}
    for i in range(count):
        keyoff, fmt, length, maximum, valueoff = struct.unpack_from("<HHIII", data, 20+16*i)
        start = keys+keyoff
        end = data.find(b"\0", start, values)
        if not keys <= start < values or end < 0 or length > maximum or values+valueoff+length > len(data):
            raise ValueError("Invalid SFO entry")
        key = data[start:end].decode("ascii")
        raw = data[values+valueoff:values+valueoff+length]
        if fmt == 0x0204:
            result[key] = raw.split(b"\0",1)[0].decode("utf-8", errors="replace")
        elif fmt == 0x0404 and length == 4:
            result[key] = struct.unpack("<I",raw)[0]
    return result

def region(ident):
    prefix = ident[:4]
    return {"PCSA":"North America","PCSE":"North America","PCSB":"Europe","PCSF":"Europe",
            "PCSC":"Japan","PCSG":"Japan","PCSD":"Asia","PCSH":"Asia"}.get(prefix,"Unknown")

def firmware_version(value):
    if isinstance(value, int):
        h = f"{value:08x}"
        return f"{int(h[:2]):d}.{h[2:4]}" if h[:4].isdigit() else h
    return str(value or "")

def directory_size(path):
    total = 0
    def fail(exc):
        raise exc
    for folder, dirs, files in os.walk(path, followlinks=False, onerror=fail):
        dirs[:] = [d for d in dirs if not (Path(folder)/d).is_symlink()]
        for name in files:
            st = (Path(folder)/name).lstat()
            if stat.S_ISREG(st.st_mode):
                total += st.st_size
    return total

def metadata(path):
    sfo = path/"sce_sys"/"param.sfo"
    if (path/"sce_sys").is_symlink():
        raise ValueError("Unsafe sce_sys")
    return read_sfo(sfo)

def scan(root):
    app = root/"app"
    if not app.is_dir() or app.is_symlink():
        raise RuntimeError("Expected playstationvita/app directory unavailable")
    rows = []
    for path in sorted(app.iterdir()):
        if path.is_symlink() or not path.is_dir() or path.name.startswith("."):
            continue
        ident = path.name.upper()
        row = dict(folder=path.name, title_id=ident, title=ident, region=region(ident), version="", update_version="",
                   category="", firmware="", dlc_count=0, size_bytes=0, icon=False,
                   pstv="Not verified", vita3k="Not verified", status="REVIEW", issues="")
        issues = []
        try:
            row["size_bytes"] = directory_size(path)
            data = metadata(path)
            embedded = str(data.get("TITLE_ID", "")).upper()
            row.update(title=str(data.get("TITLE") or data.get("STITLE") or ident).strip(),
                       version=str(data.get("APP_VER","")), category=str(data.get("CATEGORY","")),
                       firmware=firmware_version(data.get("PSP2_SYSTEM_VER")))
            if embedded != ident or not TITLE_ID.fullmatch(ident):
                issues.append("Title ID mismatch or nonstandard ID")
            if not (path/"eboot.bin").is_file() or (path/"eboot.bin").is_symlink():
                issues.append("Missing eboot.bin")
            icon = path/"sce_sys"/"icon0.png"
            row["icon"] = icon.is_file() and not icon.is_symlink()
            if not row["icon"]:
                issues.append("Missing icon")
            patch = root/"patch"/path.name
            if patch.is_dir() and not patch.is_symlink() and not patch.parent.is_symlink():
                try:
                    update = metadata(patch)
                    if str(update.get("TITLE_ID","")).upper() != ident:
                        issues.append("Update title ID mismatch")
                    else:
                        row["update_version"] = str(update.get("APP_VER",""))
                except (OSError, ValueError) as exc:
                    issues.append("Update metadata: "+str(exc))
            dlc = root/"addcont"/path.name
            if dlc.is_dir() and not dlc.is_symlink() and not dlc.parent.is_symlink():
                row["dlc_count"] = sum(p.is_dir() and not p.is_symlink() for p in dlc.iterdir())
        except (OSError, ValueError, UnicodeError) as exc:
            issues.append(str(exc))
        row["issues"] = "; ".join(issues)
        row["status"] = "REVIEW" if issues else "VALID"
        rows.append(row)
        print("["+row["status"]+"]", ident, row["title"], row["issues"], flush=True)
    present = {r["title_id"] for r in rows}
    for kind in ("patch","addcont"):
        folder = root/kind
        if folder.is_dir() and not folder.is_symlink():
            for p in folder.iterdir():
                if p.is_dir() and not p.is_symlink() and p.name.upper() not in present:
                    print("[ORPHAN]", kind, p.name, flush=True)
    return rows

def sync(mount, report):
    root = mount/ROOT
    if not os.path.ismount(mount) or not root.is_dir() or root.is_symlink():
        raise RuntimeError("RetroNAS Vita mount unavailable")
    rows = scan(root)
    now = datetime.now(timezone.utc)
    with Session(get_engine()) as db:
        source = db.scalar(select(CollectionSource).where(CollectionSource.slug=="retronas"))
        if source is None:
            source = CollectionSource(slug="retronas",name="RetroNAS",root_path=str(mount),read_only=True)
            db.add(source)
            db.flush()
        platform = db.scalar(select(Platform).where(Platform.slug=="playstation-vita"))
        if platform is None:
            platform = Platform(id=(db.scalar(select(func.max(Platform.id))) or 0)+1,slug="playstation-vita",
                                name="Sony PlayStation Vita",manufacturer="Sony",generation=8,release_date=date(2011,12,17))
            db.add(platform)
            db.flush()
        seen = set()
        by_id = {}
        for row in rows:
            path = root/"app"/row["folder"]
            if not path.is_dir() or path.is_symlink():
                continue
            relative = (ROOT/"app"/path.name).as_posix()
            seen.add(relative)
            item = db.scalar(select(LibraryItem).where(LibraryItem.source_id==source.id,LibraryItem.relative_path==relative))
            if item is None:
                item = LibraryItem(source_id=source.id,relative_path=relative)
                db.add(item)
            item.platform_id=platform.id
            item.filename=path.name
            item.extension="app"
            item.size_bytes=row["size_bytes"]
            item.modified_at=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc)
            item.last_seen_at=now
            item.is_missing=False
            item.ra_hash=item.ra_game_id=item.ra_match_status=item.ra_hashed_at=None
            item.ra_game_title=row["title"][:500]
            item.ra_hash_error=None
            db.flush()
            by_id[str(item.id)]=row
        for item in db.scalars(select(LibraryItem).where(LibraryItem.source_id==source.id,LibraryItem.platform_id==platform.id)):
            if item.relative_path not in seen:
                item.is_missing=True
        db.commit()
    CACHE.parent.mkdir(parents=True,exist_ok=True)
    temp=CACHE.with_suffix(".tmp")
    temp.write_text(json.dumps(by_id,ensure_ascii=False),encoding="utf-8")
    temp.replace(CACHE)
    with report.open("w",newline="",encoding="utf-8-sig") as handle:
        fields=list(rows[0]) if rows else ["title_id","title","status"]
        writer=csv.DictWriter(handle,fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"[OK] Vita: {len(rows)} applications; {sum(r['status']=='VALID' for r in rows)} valid metadata/layout; read-only")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mount-root",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--env-file",type=Path,default=Path("/etc/retrodb/retrodb.env"))
    a=p.parse_args()
    load_environment_file(a.env_file)
    sync(a.mount_root,a.output)

if __name__=="__main__":
    main()
