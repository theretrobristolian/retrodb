#!/usr/bin/env python3
"""Targeted, read-only integrity checks for non-Redump Saturn images."""
import argparse
import csv
import hashlib
import struct
from pathlib import Path
from saturn_organise import parse, header, ra_hash, load_ra

def inspect_filesystem(blocks):
    b=blocks[0]
    t=b["tracks"][0]
    start=next(v for i,v in t["indexes"] if i==1)
    end=t_end(b)
    width=b["width"]
    offset=16 if width==2352 else 0
    with b["path"].open("rb") as f:
        def sector(n):
            if n<0 or start+n>=end:
                raise ValueError("ISO9660 extent outside data track")
            f.seek((start+n)*width+offset)
            data=f.read(2048)
            if len(data)!=2048:
                raise ValueError("Truncated data sector")
            return data
        pvd=sector(16)
        if pvd[:7]!=b"\x01CD001\x01":
            raise ValueError("ISO9660 primary descriptor not found at sector 16")
        volume=int.from_bytes(pvd[80:84],"little")
        if volume!=int.from_bytes(pvd[84:88],"big") or not 16<volume<=end-start:
            raise ValueError("Invalid ISO9660 volume extent")
        if pvd[128:132]!=b"\x00\x08\x08\x00":
            raise ValueError("Unexpected logical block size")
        seen=set()
        pending=[pvd[156:190]]
        count=0
        while pending:
            rec=pending.pop()
            extent=int.from_bytes(rec[2:6],"little")
            size=int.from_bytes(rec[10:14],"little")
            if extent!=int.from_bytes(rec[6:10],"big") or size!=int.from_bytes(rec[14:18],"big"):
                raise ValueError("ISO9660 inconsistent directory extent")
            if extent+(size+2047)//2048>volume:
                raise ValueError("ISO9660 file outside declared volume")
            if not rec[25]&2 or (extent,size) in seen:
                continue
            seen.add((extent,size))
            if len(seen)>10000 or size>64*1024**2:
                raise ValueError("ISO9660 directory inspection limit")
            for i in range((size+2047)//2048):
                data=sector(extent+i)[:min(2048,size-i*2048)]
                pos=0
                while pos<len(data) and data[pos]:
                    n=data[pos]
                    if n<34 or pos+n>len(data):
                        raise ValueError("Malformed ISO9660 directory record")
                    entry=data[pos:pos+n]
                    if 33+entry[32]>n:
                        raise ValueError("Malformed ISO9660 filename")
                    if entry[33:33+entry[32]] not in (b"\x00",b"\x01"):
                        pending.append(entry)
                        count+=1
                        if count>100000:
                            raise ValueError("ISO9660 entry inspection limit")
                    pos+=n
        return f"PASS ({count} directory entries; extents checked)"

def t_end(b):
    return b["tracks"][1]["indexes"][0][1] if len(b["tracks"])>1 else b["frames"]

def audio_hashes(blocks):
    results=[]
    for b in blocks:
        tracks=b["tracks"]
        with b["path"].open("rb") as f:
            for i,t in enumerate(tracks):
                if t["mode"]!="AUDIO":
                    continue
                start=t["indexes"][0][1]
                end=tracks[i+1]["indexes"][0][1] if i+1<len(tracks) else b["frames"]
                f.seek(start*b["width"])
                left=(end-start)*b["width"]
                h=hashlib.sha1()
                while left:
                    chunk=f.read(min(left,1024*1024))
                    if not chunk:
                        raise ValueError("Truncated audio track")
                    h.update(chunk);left-=len(chunk)
                results.append((end-start,h.hexdigest()))
    return results

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--audit",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--hasher",type=Path,default=Path("/opt/retrodb-tools/RAHasher"))
    p.add_argument("--ra-catalogue",type=Path,required=True)
    a=p.parse_args()
    with a.audit.open(newline="",encoding="utf-8-sig") as f:
        rows=list(csv.DictReader(f))
    lookup=load_ra(a.ra_catalogue)
    targets=[r for r in rows if r["redump_status"]=="NO_EXACT_MATCH"]
    def resolve(row):
        path=a.root/row["folder"]/row["filename"]
        if path.is_symlink() or path.parent.is_symlink() or not path.resolve().is_relative_to(a.root.resolve()):
            raise ValueError("Unsafe audit path")
        return path
    output=[]
    for row in targets:
        result=dict(title=row["title"],folder=row["folder"],filename=row["filename"],structure="NOT_CHECKED",filesystem="NOT_CHECKED",audio="NOT_CHECKED",ra="NOT_CHECKED",serial="",region="",internal_title="",patch_provenance="UNVERIFIED",detail="")
        try:
            cue=resolve(row)
            _,blocks=parse(cue)
            serial,region,title=header(blocks)
            result.update(structure="PASS",serial=serial,region=region,internal_title=title)
            h=ra_hash(cue,a.hasher)
            result["ra"]="REGISTERED" if lookup.get(h) else "UNMATCHED"
            if h!=row["ra_hash"]:
                result["detail"]="RA hash differs from last audit; investigate. "
            try:
                result["filesystem"]=inspect_filesystem(blocks)
            except (ValueError,OSError,IndexError) as exc:
                result["filesystem"]="REVIEW: "+str(exc)
            audio=audio_hashes(blocks)
            if not audio:
                result["audio"]="N/A (no audio tracks)"
            else:
                originals=[r for r in rows if r["redump_status"]=="VERIFIED_TRACKS" and r["serial"]==serial and serial]
                matches=[]
                for original in originals:
                    _,source=parse(resolve(original))
                    if audio_hashes(source)==audio:
                        matches.append(original["title"])
                result["audio"]="MATCH: "+"; ".join(matches) if matches else "NO LOCAL MATCH (not proof of corruption)"
        except (ValueError,OSError,RuntimeError) as exc:
            result["detail"]+=str(exc)
            if result["structure"]=="NOT_CHECKED":
                result["structure"]="REVIEW"
        output.append(result)
        print("[TRANSLATION]",result["title"],"|",result["structure"],"|",result["filesystem"],"|",result["audio"],flush=True)
    fields=("title","folder","filename","structure","filesystem","audio","ra","serial","region","internal_title","patch_provenance","detail")
    with a.output.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fields);w.writeheader();w.writerows(output)
    print(f"[OK] {len(output)} non-Redump discs checked; original images unchanged. Patch output not authenticated.")

if __name__=="__main__":
    main()
