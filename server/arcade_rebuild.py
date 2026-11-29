#!/usr/bin/env python3
"""Rebuild arcade ZIPs from locally owned ROM members against an explicit emulator DAT.
Never fetch ROMs, never edit sources; produce an isolated verified collection.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def read_dat(path):
    root=ET.parse(path).getroot()
    sets={}
    for node in root.iter():
        if node.tag not in ("game","machine"): continue
        name=node.get("name","")
        if not re.fullmatch(r"[a-zA-Z0-9_+-]+",name) or name in sets:
            raise ValueError("Unsafe or duplicate DAT set: "+name)
        roms=[]
        for r in node.findall("rom"):
            n=r.get("name","")
            if not n or "/" in n or "\\" in n or n in (".","..") or ":" in n:
                raise ValueError("Unsafe DAT ROM name: "+n)
            if r.get("status")=="nodump" or not r.get("crc"):
                continue
            roms.append((n,int(r.get("size","0")),r.get("crc").lower(),r.get("sha1","").lower()))
        sets[name]={"title":node.findtext("description",name),"parent":node.get("cloneof",""),"romof":node.get("romof",""),"roms":roms,
                    "bios":node.get("isbios")=="yes","device":node.get("isdevice")=="yes",
                    "unverified":any(r.get("status") in ("nodump","baddump") or not r.get("crc") for r in node.findall("rom")) or bool(node.findall("disk"))}
    if not sets: raise ValueError("No sets found in DAT")
    return sets

def inventory(root, extra=()):
    pool=defaultdict(list); archives={}; errors=[]
    paths = [(p, True) for p in sorted(root.iterdir())]
    for directory in extra:
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Unsafe additional source: "+str(directory))
        paths.extend((p,False) for p in sorted(directory.iterdir()))
    for path, primary in paths:
        if path.is_symlink() or not path.is_file() or path.suffix.lower()!=".zip" or path.name.startswith((".","OLD_","NEW_")): continue
        try:
            st=path.stat()
            entries=[]
            with zipfile.ZipFile(path) as z:
                members=[m for m in z.infolist() if not m.is_dir()]
                if len(members)>4096 or sum(m.file_size for m in members)>4*1024**3: raise ValueError("ZIP inspection limits exceeded")
                if len({m.filename for m in members})!=len(members): raise ValueError("Duplicate ZIP member")
                for m in members:
                    h=hashlib.sha1()
                    with z.open(m) as f:
                        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
                    entries.append((m.file_size,f"{m.CRC:08x}",h.hexdigest(),m.filename))
            after=path.stat()
            if (st.st_size,st.st_mtime_ns,st.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino): raise ValueError("ZIP changed during scan")
            if primary: archives[path.stem]=(path,entries)
            for size,crc,h,n in entries: pool[size,crc].append((path,n,h))
            print("[SOURCE]",path.name,len(entries),"verified readable members",flush=True)
        except (OSError,ValueError,zipfile.BadZipFile,RuntimeError,NotImplementedError) as exc:
            errors.append((path.name,str(exc)))
            print("[ERROR]",path.name,exc,flush=True)
    return pool,archives,errors

def requirements(name,sets):
    # Logiqx/MAME DATs describe each set's ROMs, including explicit merge
    # entries. Do not blindly union parent ROMs: different chip names may
    # represent replaced rather than additional ROMs.
    result={}
    for rom in sets[name]["roms"]:
        if rom[0] in result and result[rom[0]]!=rom:
            raise ValueError("Conflicting DAT member name: "+rom[0])
        result[rom[0]]=rom
    return result

def select_sources(name,sets,pool):
    req=requirements(name,sets)
    selected={}; missing=[]
    if not req: return {},["No ROM requirements"]
    if sets[name]["unverified"]: return {},["DAT contains undumped/bad/unsupported media"]
    for n,(_,size,crc,h) in req.items():
        candidates=[(p,m,sha) for p,m,sha in pool.get((size,crc),[]) if not h or sha==h]
        if not candidates:
            missing.append(f"{n} ({size} bytes, CRC {crc})");continue
        # CRC-only catalogues cannot disambiguate collisions; insist on a single SHA-1.
        if len({x[2] for x in candidates})!=1:
            missing.append(n+" (ambiguous CRC)");continue
        selected[n]=min(candidates,key=lambda x:(x[0].stem!=name,x[1]!=n,str(x[0]),x[1]))
    return selected,missing

def verify_zip(path,selected):
    with zipfile.ZipFile(path) as z:
        if sorted(z.namelist())!=sorted(selected): raise ValueError("Output member list differs")
        for n,(_,_,expected) in selected.items():
            with z.open(n) as f:
                if hashlib.file_digest(f,"sha1").hexdigest()!=expected: raise ValueError("Output SHA-1 mismatch: "+n)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--dat",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--output",type=Path)
    p.add_argument("--source",type=Path,action="append",default=[])
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    if not a.root.is_dir() or a.root.is_symlink(): p.error("Invalid source directory")
    if a.apply and (not a.output or a.output.exists() or a.output.is_symlink()): p.error("Apply requires a new output directory")
    sets=read_dat(a.dat)
    ref=sha256(a.dat)
    print("[DAT]",a.dat,ref,len(sets),"sets")
    pool,archives,errors=inventory(a.root,a.source)
    rows=[]; plans={}
    # Evaluate every target set, not only old filenames. Recover renamed legacy
    # sets using content; do not infer equivalence from titles.
    for name,game in sorted(sets.items()):
        try: selected,missing=select_sources(name,sets,pool)
        except ValueError as exc: selected,missing={},[str(exc)]
        state="REBUILDABLE" if not missing else "MISSING"
        if not missing:
            plans[name]=selected
        rows.append(dict(romset=name,title=game["title"],parent=game["parent"],status=state,
                         existing="YES" if name in archives else "NO",
                         source_archives="; ".join(sorted({str(x[0]) for x in selected.values()})),
                         missing="; ".join(missing),reference_sha256=ref))
    # Require explicitly named parent/device archives to be rebuildable too.
    # Conservative: even non-merged sets keep named dependencies available.
    changed=True
    while changed:
        changed=False
        for name in list(plans):
            deps={sets[name]["parent"],sets[name]["romof"]}-{name,""}
            absent=sorted(deps-set(plans))
            if absent:
                del plans[name];changed=True
                row=next(r for r in rows if r["romset"]==name)
                row.update(status="MISSING",missing="Unavailable dependency: "+", ".join(absent))
    for name,(path,_) in archives.items():
        if name not in sets:
            rows.append(dict(romset=name,title=name,parent="",status="LEGACY_SOURCE",existing="YES",source_archives=path.name,missing="Not a target DAT name; original retained",reference_sha256=ref))
    for filename,err in errors:
        rows.append(dict(romset=filename,title=filename,parent="",status="ERROR",existing="YES",source_archives=filename,missing=err,reference_sha256=ref))
    fields=("romset","title","parent","status","existing","source_archives","missing","reference_sha256")
    with a.report.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fields);w.writeheader();w.writerows(rows)
    print(f"[PLAN] {len(plans)} rebuildable target sets; {sum(r['status']=='MISSING' for r in rows)} incomplete; {len(errors)} unreadable archives")
    # Report each genuinely absent checksum once, independently of parent blocks.
    gaps={}
    for name,game in sorted(sets.items()):
        for n,size,crc,h in game["roms"]:
            candidates=[x for x in pool.get((size,crc),[]) if not h or x[2]==h]
            if len({x[2] for x in candidates})==1:
                continue
            key=(size,crc,h)
            entry=gaps.setdefault(key,{"names":set(),"sets":set(),"existing_sets":set(),"reason":"AMBIGUOUS_CRC" if candidates else "MISSING"})
            entry["names"].add(n)
            entry["sets"].add(name)
            if name in archives: entry["existing_sets"].add(name)
    missing_path=a.report.with_name(a.report.stem+"-Missing-ROMs.csv")
    with missing_path.open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f)
        w.writerow(("rom_names","size_bytes","crc32","sha1","reason","affected_count","existing_count","affected_sets","existing_sets"))
        for (size,crc,h),v in sorted(gaps.items(),key=lambda x:(-len(x[1]["existing_sets"]),-len(x[1]["sets"]),x[0])):
            w.writerow(("; ".join(sorted(v["names"])),size,crc,h,v["reason"],len(v["sets"]),len(v["existing_sets"]),"; ".join(sorted(v["sets"])),"; ".join(sorted(v["existing_sets"]))))
    used=set()
    for name,sel in plans.items():
        req=requirements(name,sets)
        for n,(_,_,h) in sel.items():
            used.add((req[n][1],req[n][2],h))
    coverage=a.report.with_name(a.report.stem+"-Preservation.csv")
    with coverage.open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f)
        w.writerow(("source_archive","member","size_bytes","crc32","sha1","included_in_rebuild","disposition"))
        for (size,crc),members in sorted(pool.items()):
            for p,m,h in members:
                w.writerow((str(p),m,size,crc,h,"YES" if (size,crc,h) in used else "NO","SOURCE_RETAINED"))
    print("[READY]",missing_path,"|",len(gaps),"unique missing or ambiguous checksums")
    print("[READY]",coverage,"| all sources retained")
    if not a.apply: return
    if not plans: p.error("No verified rebuild targets")
    if errors: p.error("Source read errors; refusing publication")
    # Output directory is deliberately separate; existing library stays intact.
    parent=a.output.parent
    if parent.is_symlink() or not parent.is_dir(): p.error("Unsafe output parent")
    if shutil.disk_usage(parent).free<2*sum(sum(requirements(n,sets)[m][1] for m in sel) for n,sel in plans.items())+1024**3:
        p.error("Insufficient space for conservative uncompressed size estimate")
    stage=Path(tempfile.mkdtemp(prefix=".arcade-rebuild-",dir=parent))
    try:
        for name,selected in plans.items():
            dst=stage/(name+".zip")
            with zipfile.ZipFile(dst,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as out:
                for n,(src,member,expected) in selected.items():
                    with zipfile.ZipFile(src) as z,z.open(member) as f,out.open(n,"w") as w:
                        h=hashlib.sha1()
                        for chunk in iter(lambda:f.read(1024*1024),b""):
                            h.update(chunk);w.write(chunk)
                        if h.hexdigest()!=expected: raise ValueError("Source changed: "+str(src))
            verify_zip(dst,selected)
            print("[VERIFIED]",dst.name,flush=True)
        # No overwrite: reserve final directory first, move only into it.
        a.output.mkdir()
        for path in stage.iterdir():
            target=a.output/path.name
            with path.open("rb") as src,target.open("xb") as dst:
                shutil.copyfileobj(src,dst,1024*1024)
                dst.flush();os.fsync(dst.fileno())
            verify_zip(target,plans[path.stem])
        (a.output/".retrodb-verified.json").write_text(json.dumps({"dat_sha256":ref,"sets":{n:sha256(a.output/(n+".zip")) for n in plans}},indent=2))
        print("[READY]",a.output,"| source ZIPs untouched; launch tests still required")
    finally:
        shutil.rmtree(stage)
if __name__=="__main__": main()
