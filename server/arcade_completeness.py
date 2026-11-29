#!/usr/bin/env python3
"""Measure active arcade collection against an explicit emulator DAT."""
import argparse
import csv
import json
import os
from collections import Counter
from pathlib import Path
from arcade_rebuild import read_dat, requirements, inventory, select_sources, sha256

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--dat",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--source",type=Path,action="append",default=[])
    a=p.parse_args()
    sets=read_dat(a.dat)
    pool,archives,errors=inventory(a.root,a.source)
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
        for n,(_,size,crc,h) in req.items():
            v=actual.get(n)
            if not v or v[:2]!=(size,crc) or (h and v[2]!=h):wrong.append(n)
        # Strict active non-merged check; split sets may be rebuildable.
        exact=present and not wrong and set(actual)==set(req) and archives[name][0].name==name+".zip"
        active[name]=exact and not excluded
        selected,missing=select_sources(name,sets,pool)
        rows.append(dict(romset=name,title=game["title"],parent=game["parent"],category="DEPENDENCY" if supporting else "EXCLUDED" if excluded else "GAME",status="VERIFIED" if exact and not excluded else "EXCLUDED" if excluded else "REBUILDABLE" if not missing else "FIX_REQUIRED" if present or name in errors_by_name else "MISSING",active_zip="YES" if present else "NO",detail="Reference contains undumped/bad/unsupported media or no ROM requirements" if excluded else "; ".join(missing) if missing else "Canonical archive requires rebuild" if not exact else "All listed ROM members verified",dependencies="; ".join(sorted({game["parent"],game["romof"]}-{name,""}))))
    by_name={r["romset"]:r for r in rows}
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
    summary=dict(reference=a.dat.name,reference_sha256=sha256(a.dat),target=len(games),verified=counts["VERIFIED"],rebuildable=counts["REBUILDABLE"],fix_required=counts["FIX_REQUIRED"],missing=counts["MISSING"],excluded=sum(r["category"]=="EXCLUDED" for r in rows),dependencies=sum(r["category"]=="DEPENDENCY" for r in rows),source_errors=len(errors))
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
