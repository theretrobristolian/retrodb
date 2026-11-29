"""Read-only Atomiswave ZIP inventory using a local MAME XML reference."""
import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

FIELDS=("filename","romset","title","year","manufacturer","parent","size_bytes","sha256","status","detail")
def catalogue(path,system='atomiswave'):
    drivers={'atomiswave':'dc_atomiswave.cpp','model2':'model2.cpp','model3':'model3.cpp'}
    sets={}
    for _,node in ET.iterparse(path,events=("end",)):
        if node.tag not in ("machine","game"):
            continue
        name=node.get("name","")
        if node.get("sourcefile","").endswith(drivers[system]) or (system=="atomiswave" and (node.get("romof")=="awbios" or name=="awbios")):
            sets[name]={"title":node.findtext("description",name),"year":node.findtext("year",""),"manufacturer":node.findtext("manufacturer",""),"parent":node.get("cloneof",""),"roms":[dict(r.attrib) for r in node.findall("rom")],"bios":node.get("isbios")=="yes"}
        node.clear()
    return sets

def inspect(path,sets,cache,reference):
    st=path.stat()
    key=json.dumps([str(path),st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_ino,reference])
    cached=cache.execute("SELECT row FROM results WHERE key=?",(key,)).fetchone()
    if cached:
        return json.loads(cached[0]),True
    name=path.stem
    game=sets.get(name)
    row=dict(filename=path.name,romset=name,title=game["title"] if game else name,year=game["year"] if game else "",manufacturer=game["manufacturer"] if game else "",parent=game["parent"] if game else "",size_bytes=st.st_size,sha256="",status="REVIEW",detail="")
    try:
        with path.open("rb") as f:
            row["sha256"]=hashlib.file_digest(f,"sha256").hexdigest()
        with zipfile.ZipFile(path) as z:
            members=[m for m in z.infolist() if not m.is_dir()]
            if len(members)>2048 or sum(m.file_size for m in members)>2*1024**3:
                raise ValueError("Archive exceeds inspection limits")
            actual={}
            for m in members:
                if m.filename in actual:
                    raise ValueError("Duplicate ZIP member")
                h=hashlib.sha1()
                with z.open(m) as f:
                    for chunk in iter(lambda:f.read(1024*1024),b""):
                        h.update(chunk)
                actual[m.filename]=(m.file_size,h.hexdigest(),f"{m.CRC:08x}")
            if not game:
                row.update(status="UNKNOWN_SET",detail="ZIP CRC readable; short name not present in reference")
            else:
                missing=[]; wrong=[]; unverified=[]
                bios_names={r["name"] for r in sets.get("awbios",{}).get("roms",[]) if "name" in r}
                for rom in game["roms"]:
                    n=rom.get("name","")
                    if name!="awbios" and (rom.get("bios") or (n in bios_names and rom.get("merge") in bios_names)):
                        continue
                    if rom.get("status")=="nodump" or not rom.get("sha1"):
                        unverified.append(n);continue
                    expected=(int(rom["size"]),rom["sha1"].lower(),rom.get("crc","").lower())
                    # Name match preferred; exact contents can also be located under another name.
                    if n in actual:
                        if actual[n]!=expected: wrong.append(n)
                    elif expected not in actual.values():
                        missing.append(n)
                if wrong or missing or unverified:
                    row.update(status="REVIEW",detail="; ".join(x for x in ("Wrong: "+", ".join(wrong) if wrong else "", "Missing (may require parent/BIOS): "+", ".join(missing) if missing else "", "No reference hash: "+", ".join(unverified) if unverified else "") if x))
                elif not game["roms"]:
                    row.update(status="REVIEW",detail="Reference has no ROM entries")
                else:
                    row.update(status="BIOS_VERIFIED" if game["bios"] else "VERIFIED",detail="All required reference ROMs matched; ZIP CRC readable; emulator launch not tested")
    except (OSError,ValueError,zipfile.BadZipFile,RuntimeError,NotImplementedError) as exc:
        row.update(status="ERROR",detail=str(exc))
    after=path.stat()
    if (after.st_size,after.st_mtime_ns,after.st_ctime_ns,after.st_ino)!=(st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_ino):
        raise ValueError("Archive changed during inspection: "+path.name)
    if row["status"]!="ERROR":
        cache.execute("INSERT OR REPLACE INTO results VALUES (?,?)",(key,json.dumps(row)))
        cache.commit()
    return row,False

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--system",choices=("atomiswave","model2","model3"),default="atomiswave")
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--xml",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--cache",type=Path,default=Path("/var/cache/retrodb/providers/atomiswave/audit-v1.sqlite"))
    p.add_argument("--force",action="store_true")
    a=p.parse_args()
    if not a.root.is_dir() or a.root.is_symlink(): p.error("Invalid collection root")
    sets=catalogue(a.xml,a.system)
    if not sets or (a.system=="atomiswave" and "awbios" not in sets): p.error("MAME XML lacks requested system catalogue")
    with a.xml.open("rb") as f: reference=a.system+":v2:"+hashlib.file_digest(f,"sha256").hexdigest()
    a.cache.parent.mkdir(parents=True,exist_ok=True)
    rows=[]; hits=0
    with sqlite3.connect(a.cache) as c:
        c.execute("CREATE TABLE IF NOT EXISTS results(key TEXT PRIMARY KEY,row TEXT NOT NULL)")
        if a.force: c.execute("DELETE FROM results")
        for path in sorted(a.root.iterdir()):
            if path.is_symlink() or not path.is_file() or path.suffix.lower()!=".zip" or path.name.startswith((".","OLD_","NEW_")): continue
            row,hit=inspect(path,sets,c,reference)
            rows.append(row);hits+=hit
            print("[CACHE]" if hit else "[CHECK]",row["filename"],row["title"],row["status"],flush=True)
    tmp=a.output.with_suffix(".tmp")
    with tmp.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,FIELDS);w.writeheader();w.writerows(rows)
    os.replace(tmp,a.output)
    print(f"[OK] {a.system}: {len(rows)} ZIPs; {hits} cached, {len(rows)-hits} inspected; ROMs unchanged")
if __name__=="__main__": main()
