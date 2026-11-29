#!/usr/bin/env python3
"""Measure active arcade collection against an explicit emulator DAT."""
import argparse
import csv
import json
import hashlib
import zipfile
import os
from collections import Counter
from pathlib import Path
from arcade_rebuild import read_dat, requirements, inventory, select_sources, sha256, MemberCache

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--dat",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--source",type=Path,action="append",default=[])
    p.add_argument("--awbios",type=Path)
    p.add_argument("--cache",type=Path,default=Path("/var/cache/retrodb/providers/arcade/members.sqlite"))
    p.add_argument("--force-checksums",action="store_true")
    a=p.parse_args()
    sets=read_dat(a.dat)
    cache=MemberCache(a.cache,a.force_checksums)
    pool,archives,errors=inventory(a.root,cache=cache)
    external_bios={}
    bios_error=""
    if a.awbios:
        try:
            if "awbios" not in sets or sets["awbios"]["unverified"]:
                raise ValueError("BIOS reference unavailable or unverifiable")
            if a.awbios.is_symlink() or not a.awbios.is_file():
                raise ValueError("BIOS archive unavailable")
            with zipfile.ZipFile(a.awbios) as z:
                members=[m for m in z.infolist() if not m.is_dir()]
                if len(members)>256 or sum(m.file_size for m in members)>64*1024**2:
                    raise ValueError("BIOS archive inspection limits exceeded")
                if len({m.filename for m in members})!=len(members):
                    raise ValueError("Duplicate BIOS member names")
                actual={}
                for m in members:
                    with z.open(m) as f:
                        actual[m.filename]=(m.file_size,f"{m.CRC:08x}",hashlib.file_digest(f,"sha1").hexdigest())
            req=requirements("awbios",sets)
            if not req or any(n not in actual or actual[n][:2]!=(size,crc) or (h and actual[n][2]!=h) for n,(_,size,crc,h) in req.items()):
                raise ValueError("External BIOS does not match target DAT")
            external_bios={n:actual[n] for n in req}
            for n,(size,crc,h) in external_bios.items():
                pool[size,crc].append((a.awbios,n,h))
            print("[VERIFIED] External Atomiswave BIOS:",a.awbios,flush=True)
        except (OSError,ValueError,RuntimeError,zipfile.BadZipFile,NotImplementedError) as exc:
            bios_error=str(exc)
            print("[REVIEW] External Atomiswave BIOS:",bios_error,flush=True)
    # Search recovery sources only for checksums not already available locally.
    # A complete active collection never opens unrelated archives.
    needed=set()
    for name,game in sets.items():
        if game["unverified"]:continue
        for n,size,crc,h in requirements(name,sets).values():
            candidates=[x for x in pool.get((size,crc),[]) if not h or x[2]==h]
            if not candidates:needed.add((size,crc))
    if needed and a.source:
        print(f"[RECOVERY] Searching additional sources for {len(needed)} missing size/CRC pairs",flush=True)
        extra,_,extra_errors=inventory(None,a.source,cache,needed)
        for key,entries in extra.items():pool[key].extend(entries)
        errors.extend(extra_errors)
    else:
        print("[RECOVERY] No additional ROM data needed; skipping archived and unrelated collections",flush=True)
    print(f"[CACHE] {cache.hits} reused; {cache.reads} fully hashed",flush=True)
    errors_by_name={Path(n).stem:e for n,e in errors}
    rows=[]
    active={}
    for name,game in sorted(sets.items()):
        req=requirements(name,sets)
        supporting=game["bios"] or game["device"] or name=="awbios"
        # Only explicit reference limitations are excluded. No-ROM entries
        # need review rather than being silently counted as complete.
        excluded=game["unverified"] or not req
        present=name in archives
        actual={n:(size,crc,h) for size,crc,h,n in archives[name][1]} if present else {}
        wrong=[]
        uses_external=bool(external_bios) and name!="awbios" and game["romof"]=="awbios"
        for n,(_,size,crc,h) in req.items():
            v=actual.get(n)
            if v is None and uses_external:
                v=external_bios.get(n)
            if not v or v[:2]!=(size,crc) or (h and v[2]!=h):wrong.append(n)
        # Strict active non-merged check; split sets may be rebuildable.
        exact=present and not wrong and set(actual).issubset(req) and archives[name][0].name==name+".zip"
        if name=="awbios" and external_bios:
            exact=True
        active[name]=exact and not excluded
        selected,missing=select_sources(name,sets,pool)
        rows.append(dict(romset=name,title=game["title"],parent=game["parent"],category="DEPENDENCY" if supporting else "EXCLUDED" if excluded else "GAME",status="VERIFIED" if exact and not excluded else "EXCLUDED" if excluded else "REBUILDABLE" if not missing else "FIX_REQUIRED" if present or name in errors_by_name else "MISSING",active_zip="YES" if present else "NO",detail="Reference contains undumped/bad/unsupported media or no ROM requirements" if excluded else "; ".join(missing) if missing else "Canonical archive requires rebuild" if not exact else "All listed ROM members verified",dependencies="; ".join(sorted({game["parent"],game["romof"]}-{name,""}))))
    by_name={r["romset"]:r for r in rows}
    if "awbios" in by_name and a.awbios:
        if external_bios:
            by_name["awbios"].update(detail="Verified external Recalbox BIOS: "+str(a.awbios))
        elif bios_error:
            by_name["awbios"]["detail"] += "; External BIOS: "+bios_error
    changed=True
    while changed:
        changed=False
        for name,row in by_name.items():
            if row["status"] not in ("VERIFIED","REBUILDABLE"):continue
            deps={sets[name]["parent"],sets[name]["romof"]}-{name,""}
            blocked=[d for d in deps if d not in by_name or by_name[d]["status"] not in ("VERIFIED","REBUILDABLE")]
            pending=[d for d in deps if d in by_name and by_name[d]["status"]=="REBUILDABLE"]
            if blocked:
                row.update(status="FIX_REQUIRED" if row["active_zip"]=="YES" else "MISSING",detail="Dependency unavailable: "+", ".join(sorted(blocked)));changed=True
            elif pending and row["status"]=="VERIFIED":
                row.update(status="REBUILDABLE",detail="Dependency needs rebuilding: "+", ".join(sorted(pending)));changed=True
    for name,(path,_) in archives.items():
        if name not in sets:
            rows.append(dict(romset=name,title=name,parent="",category="LEGACY",status="LEGACY",active_zip="YES",detail="Not in target DAT",dependencies=""))
    for filename,err in errors:
        if Path(filename).stem not in sets:
            rows.append(dict(romset=filename,title=filename,parent="",category="LEGACY",status="ERROR",active_zip="YES",detail=err,dependencies=""))
    games=[r for r in rows if r["category"]=="GAME"]
    counts=Counter(r["status"] for r in games)
    summary=dict(reference=a.dat.name,reference_sha256=sha256(a.dat),target=len(games),verified=counts["VERIFIED"],rebuildable=counts["REBUILDABLE"],fix_required=counts["FIX_REQUIRED"],missing=counts["MISSING"],excluded=sum(r["category"]=="EXCLUDED" for r in rows),dependencies=sum(r["category"]=="DEPENDENCY" for r in rows),source_errors=len(errors),cache_hits=cache.hits,archives_hashed=cache.reads)
    fields=("romset","title","parent","category","status","active_zip","detail","dependencies")
    for path,items in [(a.output,rows),(a.output.with_name(a.output.stem+"-Outstanding.csv"),[r for r in rows if r["category"]=="GAME" and r["status"]!="VERIFIED" or r["category"]=="DEPENDENCY" and r["status"]!="VERIFIED"])]:
        tmp=path.with_suffix(".tmp")
        with tmp.open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fields);w.writeheader();w.writerows(items)
        os.replace(tmp,path)
    out=a.output.with_suffix(".json")
    tmp=out.with_suffix(".tmp")
    tmp.write_text(json.dumps(summary,indent=2))
    os.replace(tmp,out)
    print("[SUMMARY]",json.dumps(summary))
    print(f"[COMPLETENESS] {summary['verified']}/{summary['target']} active verified game sets")
if __name__=="__main__":main()
