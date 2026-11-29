#!/usr/bin/env python3
"""Recursive Saturn inventory and conservative single-BIN conversion."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import uuid
import xml.etree.ElementTree as ET
from report_megacd_audit import HASH, INDEX, FILE
TRACK = re.compile(r'^\s*TRACK\s+(\d+)\s+(MODE1/2352|MODE2/2352|AUDIO|MODE1/2048)\s*$', re.I)

def parse(cue):
    if cue.is_symlink():
        raise ValueError("Symlink CUE")
    lines = cue.read_bytes().decode("utf-8-sig").splitlines()
    blocks = []
    current = None
    track = None
    last_track = 0
    for line in lines:
        keyword = line.strip().split(maxsplit=1)[0].upper() if line.strip() else ""
        if keyword == "FILE":
            m = FILE.fullmatch(line)
            if not m:
                raise ValueError("Unsupported FILE type")
            name = m[1] or m[2]
            if not name or any(c in name for c in '/\\:') or Path(name).suffix.lower() not in {".bin", ".iso"}:
                raise ValueError("Unsafe or non-BIN reference")
            path = cue.parent / name
            if path.is_symlink() or not path.is_file() or name not in {p.name for p in cue.parent.iterdir()}:
                raise ValueError("Missing or unsafe BIN: " + name)
            if any(b["path"] == path for b in blocks):
                raise ValueError("Repeated FILE reference")
            current = {"path": path, "lines": [], "tracks": []}
            blocks.append(current)
            track = None
        elif keyword == "TRACK":
            m = TRACK.fullmatch(line)
            if not current or not m or int(m[1]) != last_track + 1:
                raise ValueError("Invalid or unsupported TRACK")
            last_track += 1
            track = {"mode": m[2].upper(), "indexes": []}
            current["tracks"].append(track)
            current["lines"].append(line)
        elif keyword == "INDEX":
            m = INDEX.fullmatch(line)
            if not track or not m or int(m[3]) >= 60 or int(m[4]) >= 75:
                raise ValueError("Invalid INDEX")
            index_no = int(line.split()[1])
            frame = (int(m[2])*60 + int(m[3]))*75 + int(m[4])
            track["indexes"].append((index_no, frame))
            current["lines"].append(line)
        elif current:
            current["lines"].append(line)
    if not blocks:
        raise ValueError("No FILE references")
    for b in blocks:
        if not b["tracks"]:
            raise ValueError("FILE has no tracks")
        widths = {2048 if t["mode"] == "MODE1/2048" else 2352 for t in b["tracks"]}
        if len(widths) != 1:
            raise ValueError("Mixed sector widths in one BIN")
        b["width"] = widths.pop()
        if b["path"].suffix.lower() == ".iso" and any(t["mode"] != "MODE1/2048" for t in b["tracks"]):
            raise ValueError("ISO requires MODE1/2048 tracks")
        size = b["path"].stat().st_size
        if not size or size % b["width"]:
            raise ValueError("BIN not aligned to sector size")
        b["frames"] = size // b["width"]
        previous = -1
        for t in b["tracks"]:
            if not any(i == 1 for i, _ in t["indexes"]):
                raise ValueError("TRACK missing INDEX 01")
            for _, frame in t["indexes"]:
                if frame < previous or frame >= b["frames"]:
                    raise ValueError("INDEX outside BIN or out of order")
                previous = frame
    return lines, blocks

from megacd_rename import write_verified, digest, record, canonical_name
from xbox_import import move_new

FIELDS = ("title","folder","filename","tracks","files","size_bytes","serial","status",
          "ra_hash","ra_game_id","ra_title","ra_status","reason","collection_status",
          "candidate_ra_id","local_alternative","target","naming_source","header_region",
          "candidate_ra_title","ra_game_url","recommended_action","registered_hashes","release_type","recommended_release","recommended_region","identity_evidence","translation_note","redump_status","redump_release","integrity_note")
def excluded(name):
    return name.startswith((".", "OLD_", "NEW_")) or name.casefold() in {"z-done","z-error","z-originals","zother"}

def discover(root):
    for folder, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not excluded(d) and not (Path(folder)/d).is_symlink())
        for name in sorted(files):
            p = Path(folder)/name
            if not excluded(name) and not p.is_symlink() and p.suffix.lower() in (".cue",".bin",".iso"):
                yield p

def ra_hash(cue, hasher):
    p = subprocess.run([str(hasher), "39", str(cue)], capture_output=True, text=True, timeout=180)
    hits = HASH.findall(p.stdout)
    if p.returncode or not hits:
        raise ValueError("Saturn RAHasher failed")
    return hits[-1].lower()

class RACatalogue(defaultdict):
    def __init__(self):
        super().__init__(dict)
        self.games = {}


def load_ra(path):
    index = RACatalogue()
    if path and path.is_file():
        for game in json.loads(path.read_text()):
            if int(game.get("ConsoleID",39)) != 39:
                continue
            index.games[str(game["ID"])] = game
            for h in game.get("Hashes",[]):
                if isinstance(h,str) and HASH.fullmatch(h):
                    index[h.lower()][str(game["ID"])] = game
    return index

def header(blocks):
    b = blocks[0]
    t = b["tracks"][0]
    if t["mode"] not in ("MODE1/2352", "MODE1/2048"):
        raise ValueError("First track is audio")
    start = next(f for i,f in t["indexes"] if i==1)
    with b["path"].open("rb") as f:
        f.seek(start*b["width"] + (16 if b["width"]==2352 else 0))
        data = f.read(512)
    if not data.startswith(b"SEGA SEGASATURN"):
        raise ValueError("Saturn boot header not found")
    return tuple(data[a:z].decode("ascii",errors="replace").strip() for a,z in ((0x20,0x2a),(0x40,0x4a),(0x60,0xd0)))

def dat_index(path):
    result = defaultdict(set)
    if path:
        for game in ET.parse(path).getroot().iter():
            if game.tag not in ("game","machine"):
                continue
            name=game.get("name","")
            roms=[r for r in game.findall("rom") if r.get("name","").lower().endswith(".bin")]
            if name and roms and all(r.get("sha1") and r.get("size") for r in roms):
                key=tuple((int(r.get("size")),r.get("sha1").lower()) for r in roms)
                result[key].add(name)
    return result

def exact_dat(blocks,index,cache=None):
    if not index:
        return ""
    # For merged BINs reconstruct original track boundaries using INDEX 00
    # when present; only accept an exact full ordered track checksum match.
    parts=[]
    for b in blocks:
        starts=[t["indexes"][0][1]*b["width"] for t in b["tracks"]]
        if starts[0]!=0:
            return ""
        ends=starts[1:]+[b["frames"]*b["width"]]
        path=b["path"]
        stat=path.stat()
        key=json.dumps([str(path),stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns,stat.st_ino,b["width"],starts],separators=(",",":"))
        cached=cache.execute("SELECT parts FROM tracks WHERE key=?",(key,)).fetchone() if cache is not None else None
        if cached:
            parts.extend(tuple(x) for x in json.loads(cached[0]))
            continue
        segment=[]
        with path.open("rb") as f:
            for start,end in zip(starts,ends):
                f.seek(start)
                h=hashlib.sha1()
                left=end-start
                while left:
                    chunk=f.read(min(left,1024*1024))
                    if not chunk:
                        raise ValueError("Truncated BIN")
                    h.update(chunk)
                    left-=len(chunk)
                segment.append((end-start,h.hexdigest()))
        after=path.stat()
        if (after.st_size,after.st_mtime_ns,after.st_ctime_ns,after.st_ino)!=(stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns,stat.st_ino):
            raise ValueError("Disc changed during checksum verification")
        parts.extend(segment)
        if cache is not None:
            cache.execute("INSERT OR REPLACE INTO tracks VALUES (?,?)",(key,json.dumps(segment)))
            cache.commit()
    names=index.get(tuple(parts),set())
    return next(iter(names)) if len(names)==1 else ""

def safe_name(name):
    name=canonical_name(name.strip())
    name=re.sub(r'[:]', ' - ',name)
    name=re.sub(r'[<>"/\\|?*\x00-\x1f]','',name)
    name=re.sub(r'\s+',' ',name).strip(' .')
    if not name or excluded(name) or len(name.encode())>220:
        raise ValueError("Unsafe target name")
    return name

def target_name(cue, exact, game):
    # Translation provenance belongs to the release, not just its CUE name.
    # A folder called Translated is not evidence of a particular language.
    translated = any(p.casefold() == "translated" for p in cue.parent.parts)
    if translated:
        stem = cue.parent.name if cue.parent.name.casefold() != "translated" else cue.stem
        stem = re.sub(r"\s*[-–]?\s*Translated\s*$", "", stem, flags=re.I).strip()
        if not re.search(r"\((?:English|Translation|English Translation)\)", stem, re.I):
            stem += " (Translation)"
        return safe_name(stem), "Translation folder label (unverified patch)"
    if exact:
        return safe_name(exact),"Redump SHA-1"
    # Preserve region/revision/disc qualifiers from original name; RA hashes
    # identify a game but not necessarily a particular pressing.
    stem=cue.stem
    if re.fullmatch(r"(?:disc|disk|cd|track|game|image)[ _-]*\d*",stem,re.I):
        stem=cue.parent.name + " ("+stem+")"
    return safe_name(stem),"Existing release name (unverified)"

def is_test_suite(cue, blocks):
    return (cue.stem.casefold() == "240psuite" and len(blocks) == 1
            and blocks[0]["path"].name.casefold() == "240psuite.iso"
            and len(blocks[0]["tracks"]) == 1
            and blocks[0]["tracks"][0]["mode"] == "MODE1/2048")

def cue_layout(cue,blocks,title):
    lines,_=parse(cue)
    if len({b["width"] for b in blocks})!=1:
        raise ValueError("Mixed sector widths")
    output=[]; offset=0; n=-1
    for line in lines:
        k=line.strip().split(maxsplit=1)[0].upper() if line.strip() else ""
        if k=="FILE":
            if n>=0: offset+=blocks[n]["frames"]
            n+=1
            if n==0: output.append(f'FILE "{title}.bin" BINARY')
            elif blocks[n]["tracks"][0]["indexes"][0][1]!=0:
                raise ValueError("Continuation FILE has unindexed leading sectors")
        elif k=="INDEX":
            m=INDEX.fullmatch(line)
            frame=(int(m[2])*60+int(m[3]))*75+int(m[4])+offset
            minute,rest=divmod(frame,4500); second,sector=divmod(rest,75)
            output.append(f"{m[1]}{minute:02}:{second:02}:{sector:02}")
        elif k in {"CDTEXTFILE","POSTGAP"} or (k=="PREGAP" and len(blocks)>1):
            raise ValueError("Explicit gaps or external metadata require review")
        elif k not in {"","REM","TITLE","PERFORMER","SONGWRITER","CATALOG","TRACK","FLAGS","ISRC","PREGAP"}:
            raise ValueError("Unsupported CUE directive: "+k)
        else: output.append(line)
    return "\n".join(output)+"\n"

ALIASES = {
    "exhumed": "powerslave",
    "dennousenkivirtualoncybertroopers": "virtualoncybertroopers",
    "blazingheroes": "mystariatherealmsoflore",
    "blammachinehead": "machinehead",
    "firestormthunderhawk2": "thunderstrike2",
    "athletekings": "decathlete",
    "aloneinthedarkjackisback": "aloneinthedarkoneeyedjacksrevenge",
    "titanwars": "solareclipse",
    "vampirehunterdarkstalkersrevenge": "nightwarriorsdarkstalkersrevenge",
    "hardcore4x4": "tnnmotorsportshardcore4x4",
    "internationalvictorygoal": "worldwidesoccersegainternationalvictorygoaledition",
    "rockmanx3": "megamanx3",
}

def identity(title):
    # Remove only recognised release metadata; never erase disc/edition identity.
    title = re.sub(r"\s*\((?:USA|Europe|Japan|UK|Brazil|Australia|Asia|World|Korea|France|Germany|Spain|Italy|Canada|En|Fr|De|Es|It|Ja|Sv)(?:,\s*(?:USA|Europe|Japan|UK|Brazil|Australia|Asia|World|Korea|France|Germany|Spain|Italy|Canada|En|Fr|De|Es|It|Ja|Sv))*\)", "", title, flags=re.I)
    title = re.sub(r"\s*\((?:\d+[A-Z](?:,\s*\d+[A-Z])*|R\d*|RE|Rev\s+[^)]+)\)", "", title, flags=re.I)
    title = re.sub(r"\s*\((?:English|Translation|English Translation)\)", "", title, flags=re.I)
    title = re.sub(r"^(.+?), (The|A|An)(?=\s*\(|$)", r"\2 \1", title, flags=re.I)
    disc = re.search(r"\b(?:Disc|Disk|CD)\s+([0-9]+|I{1,3}|IV|V)\b", title, re.I)
    variant = disc[1].upper() if disc else ""
    variant = {"I":"1","II":"2","III":"3","IV":"4","V":"5"}.get(variant,variant)
    if disc:
        title = title[:disc.start()] + title[disc.end():]
    key = re.sub(r"[^a-z0-9]", "", title.casefold())
    return ALIASES.get(key,key), variant


def product_key(value):
    # Ignore spacing/hyphens but reject generic or missing product IDs.
    key = re.sub(r"[^A-Z0-9]", "", str(value).upper())
    return key if re.fullmatch(r"(?:T|GS|MK|H|HDR|610|612)[A-Z0-9]*\d[A-Z0-9]*",key) and len(key)>=5 else ""


def reconcile(entries, lookup):
    games = dict(getattr(lookup,"games",{}))
    by_title = defaultdict(set)
    local = defaultdict(set)
    by_serial = defaultdict(set)
    valid = [r for _,_,_,r in entries if r["status"] in ("VALID","TIDY_CANDIDATE")]
    for group in lookup.values():
        for ident, game in group.items():
            games[ident] = game
    for ident, game in games.items():
        for alias in str(game.get("Title","")).split("|"):
            k, _ = identity(alias)
            if k:
                by_title[k].add(ident)
    for row in valid:
        if row["ra_status"] in ("SUPPORTED","NO_SET"):
            local[identity(row["title"])[0]].add(str(row["ra_game_id"]))
            serial = product_key(row.get("serial",""))
            if serial:
                by_serial[serial].add(str(row["ra_game_id"]))
    for _,_,_,row in entries:
        state = row["ra_status"]
        title = row["title"]
        row["release_type"] = ("Multimedia" if re.search(r"^Playboy\b.*\bKaraoke\b",title,re.I) else "Homebrew" if row.get("naming_source")=="Homebrew ISO/CUE" else
            "Demo" if re.search(r"^Sega Flash\b|\(Demo\)|^Sega Screams\b",title,re.I) else
            "Utility" if re.search(r"^Custom Web Browser\b",title,re.I) else
            "Prototype" if re.search(r"\(Proto(?:type)?[^)]*\)",title,re.I) else
            "Translation" if re.search(r"\((?:English|Translation|English Translation)\)",title,re.I) else
            "Unlicensed" if "(Unl)" in title else "Retail")
        if re.match(r"^Akumajou Dracula X - Gekka no Yasoukyoku\b",title,re.I) and state=="UNMATCHED":
            row["translation_note"]="Owner identifies this copy as a language-patched Japanese release; patch version not verified. Preserve it independently of the RA-compatible retail release."
            row["release_type"]="Translation"
        row["collection_status"] = state
        if row["status"] == "REVIEW":
            row.update(collection_status="REVIEW", recommended_action="Review image or CUE")
            continue
        if row.get("naming_source") == "Homebrew ISO/CUE":
            row.update(collection_status="EXEMPT", recommended_action="Keep homebrew ISO/CUE")
            continue
        if state in ("SUPPORTED","NO_SET"):
            row.update(ra_game_url="https://retroachievements.org/game/"+str(row["ra_game_id"]),
                       recommended_action="Keep verified release; no acquisition needed")
            continue
        if row["release_type"] in ("Demo","Utility","Prototype","Multimedia"):
            row.update(collection_status="EXEMPT",recommended_action="Keep non-retail release; no automatic acquisition")
            continue
        if state != "UNMATCHED":
            row.update(collection_status="REVIEW",recommended_action="Investigate hash or identity")
            continue
        k, variant = identity(row["title"])
        title_ids = by_title.get(k,set()) | local.get(k,set())
        serial = product_key(row.get("serial",""))
        serial_ids = by_serial.get(serial,set()) if serial else set()
        ids = title_ids | serial_ids
        row["identity_evidence"] = ("Title and local product number" if title_ids and serial_ids and title_ids==serial_ids
                                    else "Title/alias" if title_ids and not serial_ids
                                    else "Local product number only" if serial_ids and not title_ids
                                    else "Conflicting or ambiguous identity" if ids else "No local identity evidence")
        # Different regional names may only be joined through a unique RA
        # catalogue alias or an exact matching local title with a verified ID.
        if len(ids)!=1:
            if not ids and row.get("redump_status")=="VERIFIED_TRACKS":
                row.update(collection_status="VERIFIED_RA_UNLISTED",recommended_action="Keep verified dump; RA identity unresolved, recheck catalogue later",reason="Exact Redump track match; no RA identity resolved by title, alias or local product number. Not evidence that no RA listing exists.")
            else:
                row.update(collection_status="REVIEW",recommended_action="Check alternate titles or RA catalogue manually",reason="No unique RA title identity; no automatic replacement recommendation")
            continue
        ident = next(iter(ids))
        game = games[ident]
        supported = int(game.get("NumAchievements") or 0)>0
        row.update(candidate_ra_id=ident,candidate_ra_title=game["Title"],
                   ra_game_url="https://retroachievements.org/game/"+ident,
                   registered_hashes="; ".join(str(h) for h in game.get("Hashes",[]) if isinstance(h,str)))
        # Match individual disc numbers; an unnumbered copy cannot cover a
        # numbered disc, or vice versa. Do not conflate distinct editions.
        alternatives = [v for v in valid if v["ra_status"] in ("SUPPORTED","NO_SET")
                        and str(v["ra_game_id"])==ident
                        and identity(v["title"])[1]==variant
                        and (identity(v["title"])[0]==k or ident in by_title.get(identity(v["title"])[0],set()))]
        if alternatives and title_ids:
            alt=sorted(alternatives,key=lambda v:(v["ra_status"]!="SUPPORTED",v["folder"]))[0]
            row.update(collection_status="SOFT_PASS" if alt["ra_status"]=="SUPPORTED" else "SOFT_PASS_NO_SET",
                       local_alternative=alt["folder"]+"/"+alt["filename"],
                       recommended_action="Keep or archive unmatched release; verified local alternative exists",
                       reason="Unique title identity and matching disc number; local alternative has registered hash; this image remains unmatched")
        elif supported and title_ids and not game.get("Hashes"):
            row.update(collection_status="REVIEW",recommended_action="RA title has achievements but no registered image hashes; check listing",reason="Catalogue identity only; no supported release hash available")
        elif supported and title_ids:
            row.update(collection_status="ALTERNATIVE_REQUIRED",
                       recommended_action="Check RA supported game files for region/revision and acquire a verified compatible image",
                       reason="Unique RA title candidate with achievements; no verified equivalent disc found locally")
        elif not title_ids:
            row.update(collection_status="REVIEW",recommended_action="Check product-number candidate against game/edition; no automatic acquisition",reason="Product number alone is not sufficient for release equivalence")
        else:
            row.update(collection_status="TITLE_NO_SET",recommended_action="No achievement set; no replacement needed for RA",
                       reason="Unique title candidate, but no achievement set")
    return entries


def enrich_actions(rows, hashes_dir):
    for row in rows:
        if row["collection_status"]!="ALTERNATIVE_REQUIRED":
            continue
        ident=str(row["candidate_ra_id"])
        if not ident.isdecimal():
            continue
        try:
            records=json.loads((hashes_dir/f"{ident}.json").read_text())
        except (OSError,ValueError):
            continue
        if not isinstance(records,list):
            continue
        names=set()
        for item in records:
            if not isinstance(item,dict):
                continue
            label=str(item.get("Name") or item.get("Description") or item.get("Title") or "").strip()
            h=str(item.get("MD5") or item.get("Hash") or "").lower()
            if h and h not in row["registered_hashes"].lower().split("; "):
                continue
            if label:
                names.add(label)
        row["recommended_release"]="; ".join(sorted(names))
        row["recommended_region"]=", ".join(sorted({region for n in names for region in re.findall(r"\b(?:USA|Europe|Japan|World|Brazil|Australia|Asia|UK)\b",n,re.I)}))


def write_actions(path,rows):
    fields=("collection_status","candidate_ra_id","candidate_ra_title","title","recommended_release","recommended_region","ra_game_url","recommended_action","registered_hashes","reason","identity_evidence","translation_note","redump_status","redump_release","integrity_note")
    grouped={}
    for row in rows:
        if row["collection_status"] not in ("ALTERNATIVE_REQUIRED","REVIEW"):
            continue
        key=(row["candidate_ra_id"],identity(row["title"])[1]) if row["collection_status"]=="ALTERNATIVE_REQUIRED" else ("review",row["folder"],row["filename"])
        if key in grouped:
            grouped[key]["title"] += "; "+row["title"]
        else:
            grouped[key]=dict(row)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fields,extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(grouped.values(),key=lambda r:(r["collection_status"],r["title"].casefold())))


def cached_ra_hash(cue, blocks, hasher, cache):
    if cache is None:
        return ra_hash(cue,hasher)
    def signature(path):
        st=path.stat()
        return [str(path),st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_ino]
    key=json.dumps([signature(hasher),signature(cue),hashlib.sha256(cue.read_bytes()).hexdigest(),
                    [signature(b["path"]) for b in blocks]],separators=(",",":"))
    hit=cache.execute("SELECT hash FROM ra_hashes WHERE key=?",(key,)).fetchone()
    if hit:
        return hit[0]
    h=ra_hash(cue,hasher)
    cache.execute("INSERT OR REPLACE INTO ra_hashes VALUES (?,?)",(key,h))
    cache.commit()
    return h


def scan(root,hasher,lookup,index,rename_from_dat=True,cache=None,approved=None):
    paths=list(discover(root))
    entries=[]; references=Counter(); claimed=set()
    cues=[p for p in paths if p.suffix.lower()==".cue"]
    print(f"[SCAN] {len(cues)} Saturn CUE files; "+(f"checking {len(approved)} approved candidates only" if approved is not None else f"Redump track verification: {'cache-first' if cache is not None else 'enabled' if index else 'disabled'}"),flush=True)
    for number,cue in enumerate(cues,1):
        selected=approved is None or cue.relative_to(root).as_posix() in approved
        if selected:
            print(f"[{number}/{len(cues)}] {cue.relative_to(root)}",flush=True)
        row=dict.fromkeys(FIELDS,"")
        row.update(title=cue.stem,folder=cue.parent.relative_to(root).as_posix(),filename=cue.name,status="REVIEW",ra_status="NOT_CHECKED",redump_status="NOT_CHECKED",integrity_note="Structural verification pending")
        blocks=[]; text=""
        try:
            _,blocks=parse(cue)
            for b in blocks:
                references[b["path"]]+=1
                claimed.add(b["path"])
            if not selected:
                continue
            if is_test_suite(cue, blocks):
                row.update(title="240p Test Suite", target="240p Test Suite", naming_source="Homebrew ISO/CUE", tracks=1, files=1, size_bytes=blocks[0]["path"].stat().st_size, ra_status="NOT_CHECKED")
                row.update(redump_status="EXEMPT",integrity_note="Homebrew ISO/CUE; no retail Redump comparison")
                text=cue.read_text(encoding="utf-8-sig")
                row["status"]="VALID" if cue.parent==root/"240p Test Suite" else "TIDY_CANDIDATE"
                entries.append((cue,blocks,text,row))
                continue
            serial,region,internal=header(blocks)
            row.update(serial=serial,header_region=region,tracks=sum(len(b["tracks"]) for b in blocks),files=len(blocks),size_bytes=sum(b["path"].stat().st_size for b in blocks))
            h=cached_ra_hash(cue,blocks,hasher,cache)
            games=lookup.get(h,{})
            game=next(iter(games.values())) if len(games)==1 else None
            row.update(ra_hash=h,ra_status="AMBIGUOUS" if len(games)>1 else "UNMATCHED")
            if game:
                row.update(ra_game_id=game["ID"],ra_title=game["Title"],ra_status="SUPPORTED" if int(game.get("NumAchievements") or 0)>0 else "NO_SET")
            exact=exact_dat(blocks,index,cache)
            if index:
                print(f"  [REDUMP] {exact or 'No exact ordered track match'}",flush=True)
            row.update(redump_release=exact,redump_status="VERIFIED_TRACKS" if exact else "NO_EXACT_MATCH" if index else "NO_CATALOGUE",integrity_note="All ordered track sizes and SHA-1 hashes match reference" if exact else "No exact ordered track match; may be patched, alternate revision, track layout difference or damaged; not proof of corruption" if index else "Redump DAT unavailable; full disc integrity not independently verified")
            title,source=target_name(cue,exact if rename_from_dat else "",game)
            row.update(title=title,target=title,naming_source=source)
            text=cue_layout(cue,blocks,title)
            destination=root/title
            same=cue.parent==destination and cue.name==title+".cue" and len(blocks)==1 and blocks[0]["path"].name==title+".bin"
            row["status"]="VALID" if same else "TIDY_CANDIDATE"
        except (OSError,ValueError,UnicodeError,subprocess.SubprocessError) as exc:
            row["reason"]=str(exc)
        if selected:
            entries.append((cue,blocks,text,row))
    targets=Counter(row["target"].casefold() for _,_,_,row in entries if row["target"])
    for cue,blocks,text,row in entries:
        if row["status"]=="TIDY_CANDIDATE":
            dst=root/row["target"]
            if any(references[b["path"]]>1 for b in blocks):
                row.update(status="REVIEW",reason="BIN referenced by multiple CUEs")
            elif targets[row["target"].casefold()]>1:
                row.update(status="REVIEW",reason="Duplicate proposed destination")
            elif dst.exists() and (dst!=cue.parent or set(dst.iterdir())!={cue,*(b["path"] for b in blocks)}):
                row.update(status="REVIEW",reason="Destination exists or contains extra files")
            elif dst.is_symlink():
                row.update(status="REVIEW",reason="Symlink destination")
        row["collection_status"]=row["ra_status"]
    for p in (paths if approved is None else []):
        if p.suffix.lower() in (".bin",".iso") and p not in claimed:
            row=dict.fromkeys(FIELDS,"")
            row.update(title=p.stem,folder=p.parent.relative_to(root).as_posix(),filename=p.name,status="REVIEW",reason="Orphan BIN; no parsed CUE references it")
            entries.append((p,[],"",row))
    return reconcile(entries,lookup)

def rename_verified_single(root,cue,blocks,text,row,hasher,journal,index):
    """Move an already merged verified BIN, retaining the original CUE.
    Stage on the same filesystem; never copy or overwrite a BIN.
    """
    title=row["target"]
    dst=root/title
    source=blocks[0]["path"]
    if dst.exists() or dst.is_symlink() or cue.parent.parent!=root:
        return False
    if set(cue.parent.iterdir())!={cue,source}:
        return False
    # Recheck full track contents on the writable mount before moving.
    if exact_dat(blocks,index)!=row["redump_release"]:
        raise ValueError("Redump identity changed before rename")
    token=uuid.uuid4().hex
    stage=root/(".saturn-stage-"+token)
    backup=root/"z-originals"/token
    newbin=stage/(title+".bin")
    newcue=stage/(title+".cue")
    original_cue=cue.read_bytes()
    record(journal,dict(state="rename_planned",source=[str(cue.relative_to(root)),str(source.relative_to(root))],
                        target=title,stage=stage.name,backup=str(backup.relative_to(root))))
    stage.mkdir()
    try:
        backup.mkdir(parents=True)
        with (backup/cue.name).open("xb") as f:
            f.write(original_cue); f.flush(); os.fsync(f.fileno())
        with newcue.open("xb") as f:
            f.write(text.encode("utf-8")); f.flush(); os.fsync(f.fileno())
        move_new(source,newbin)
        record(journal,dict(state="rename_bin_moved",stage=stage.name,target=title))
        _,out=parse(newcue)
        if out[0]["tracks"]!=blocks[0]["tracks"] or ra_hash(newcue,hasher)!=row["ra_hash"]:
            raise ValueError("Track layout or RA hash changed")
        if exact_dat(out,index)!=row["redump_release"]:
            raise ValueError("Redump verification failed after move")
        move_new(stage,dst)
        record(journal,dict(state="rename_published",target=title,backup=str(backup.relative_to(root))))
        cue.unlink()
        record(journal,dict(state="done",target=title,backup=str(backup.relative_to(root)),operation="rename_only"))
    except BaseException:
        # Never delete a staged BIN. Restore only when the destination
        # has not been published; otherwise preserve both paths for review.
        if stage.exists():
            if newbin.exists() and not source.exists():
                move_new(newbin,source)
            if not newbin.exists():
                newcue.unlink(missing_ok=True)
                stage.rmdir()
        record(journal,dict(state="rename_interrupted",target=title,stage=stage.name,backup=str(backup.relative_to(root))))
        raise
    try: cue.parent.rmdir()
    except OSError: pass
    print("[DONE] Rename only:",title,"| BIN moved; original CUE retained",flush=True)
    return True


def apply(root,cue,blocks,text,row,hasher,journal):
    title=row["target"]; dst=root/title
    token=uuid.uuid4().hex
    stage=root/(".saturn-stage-"+token)
    backup=root/"z-originals"/token
    original=[cue,*(b["path"] for b in blocks)]
    snapshots={p:(p.stat().st_size,p.stat().st_mtime_ns,digest(p)) for p in original}
    if shutil.disk_usage(root).free < int(row["size_bytes"])+1024**3:
        print("[SKIP] NAS space:",cue)
        return False
    record(journal,dict(state="planned",source=[str(p.relative_to(root)) for p in original],target=title,stage=stage.name,backup=str(backup.relative_to(root))))
    stage.mkdir()
    try:
        homebrew=is_test_suite(cue,blocks)
        write_verified(blocks,stage/(blocks[0]["path"].name if homebrew else title+".bin"))
        new=stage/(cue.name if homebrew else title+".cue")
        with new.open("xb") as f:
            f.write(cue.read_bytes() if homebrew else text.encode("utf-8")); f.flush(); os.fsync(f.fileno())
        _,out=parse(new)
        expected=[]; offset=0
        for b in blocks:
            for t in b["tracks"]:
                expected.append((t["mode"],[(i,v+offset) for i,v in t["indexes"]]))
            offset+=b["frames"]
        actual=[(t["mode"],t["indexes"]) for b in out for t in b["tracks"]]
        if actual!=expected or (not homebrew and ra_hash(new,hasher)!=row["ra_hash"]) or (homebrew and digest(new)!=snapshots[cue][2]):
            raise ValueError("Track layout or RA hash mismatch")
        for p,(size,mtime,h) in snapshots.items():
            if (p.stat().st_size,p.stat().st_mtime_ns,digest(p))!=(size,mtime,h):
                raise ValueError("Original changed")
    except BaseException:
        shutil.rmtree(stage)
        raise
    record(journal,dict(state="verified",stage=stage.name,backup=str(backup.relative_to(root)),target=title))
    backup.mkdir(parents=True)
    if dst==cue.parent:
        if set(dst.iterdir())!=set(original):
            raise ValueError("Source folder changed; inspect staging")
        move_new(dst,backup/dst.name)
        record(journal,dict(state="original_retained",target=title,backup=str(backup.relative_to(root))))
        move_new(stage,dst)
    else:
        move_new(stage,dst)
        record(journal,dict(state="published",target=title,backup=str(backup.relative_to(root))))
        for p in original:
            move_new(p,backup/p.name)
    record(journal,dict(state="done",target=title,backup=str(backup.relative_to(root))))
    print("[DONE]",title,"| original files retained in",backup.relative_to(root))
    # Remove only empty source folders, never unrelated files.
    parent=cue.parent
    while parent!=root and parent!=dst:
        try: parent.rmdir()
        except OSError: break
        parent=parent.parent
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("audit","preview","apply"))
    p.add_argument("--root",required=True,type=Path)
    p.add_argument("--hasher",type=Path,default=Path("/opt/retrodb-tools/RAHasher"))
    p.add_argument("--ra-catalogue",type=Path)
    p.add_argument("--redump-dat",type=Path)
    p.add_argument("--checksum-cache",type=Path,default=Path("/var/cache/retrodb/providers/redump/saturn-tracks-v1.sqlite"))
    p.add_argument("--force-checksums",action="store_true")
    p.add_argument("--output",type=Path)
    p.add_argument("--enrich-only",type=Path,help="Reuse completed audit CSV; no ROM reads")
    p.add_argument("--actions",type=Path)
    p.add_argument("--hashes-dir",type=Path,default=Path("/var/cache/retrodb/providers/retroachievements/games"))
    p.add_argument("--journal",type=Path)
    p.add_argument("--plan",type=Path,help="Write preview plan or consume approved plan in apply mode")
    p.add_argument("--refresh-renames",type=Path,help="Merge successful rename results into existing full audit")
    p.add_argument("--rename-results",type=Path,help="Write successfully applied rename records")
    p.add_argument("--confirm")
    a=p.parse_args()
    if a.refresh_renames:
        if not a.output or not a.actions:
            p.error("--refresh-renames requires existing --output and --actions")
        with a.output.open(newline="",encoding="utf-8-sig") as f:
            reader=csv.DictReader(f)
            if not set(FIELDS).issubset(reader.fieldnames or []):
                p.error("Existing audit schema mismatch; run explicit audit")
            rows=list(reader)
        changes=json.loads(a.refresh_renames.read_text())
        by_path={(r["folder"],r["filename"]):r for r in rows}
        if len(by_path)!=len(rows):
            p.error("Duplicate paths in existing audit")
        for change in changes:
            old=tuple(change["old"])
            new=change["row"]
            previous=by_path.get(old)
            if previous is None or previous["ra_hash"]!=new["ra_hash"] or previous["redump_release"]!=new["redump_release"]:
                p.error("Existing audit does not match rename source; run explicit audit")
            dest=(new["folder"],new["filename"])
            if dest!=old and dest in by_path:
                p.error("Destination already recorded in audit")
            by_path.pop(old)
            previous.update(folder=new["folder"],filename=new["filename"],title=new["title"],target=new["target"],
                            tracks=new["tracks"],files=new["files"],size_bytes=new["size_bytes"],status="VALID",
                            naming_source=new["naming_source"],reason="")
            by_path[dest]=previous
        rows=sorted(by_path.values(),key=lambda r:(r["folder"].casefold(),r["filename"].casefold()))
        # Refresh collection-wide identity decisions using metadata only.
        entries=[(a.root/r["folder"]/r["filename"],[],"",r) for r in rows]
        rows=[r for _,_,_,r in reconcile(entries,load_ra(a.ra_catalogue))]
        enrich_actions(rows,a.hashes_dir)
        tmp=a.output.with_name(a.output.name+".rename.tmp")
        with tmp.open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,FIELDS);w.writeheader();w.writerows(rows)
        os.replace(tmp,a.output)
        write_actions(a.actions,rows)
        print(f"[OK] Updated {len(changes)} renamed records in {len(rows)}-record audit; no ROM scan",flush=True)
        return
    if a.enrich_only:
        if a.mode!="audit" or not a.output or not a.actions:
            p.error("--enrich-only requires audit, --output and --actions")
        with a.enrich_only.open(newline="",encoding="utf-8-sig") as f:
            reader=csv.DictReader(f)
            if not set(FIELDS).issubset(reader.fieldnames or []):
                p.error("Audit CSV schema mismatch; run full audit first")
            rows=list(reader)
        enrich_actions(rows,a.hashes_dir)
        tmp=a.output.with_name(a.output.name+".tmp")
        with tmp.open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,FIELDS);w.writeheader();w.writerows(rows)
        os.replace(tmp,a.output)
        write_actions(a.actions,rows)
        print(f"[OK] Enriched {len(rows)} audit records without rereading disc images",flush=True)
        return
    if not a.root.is_dir() or a.root.is_symlink():
        p.error("Saturn root unavailable")
    if a.mode=="apply" and (a.confirm!="RENAME SATURN" or not a.journal or not a.plan):
        p.error("Explicit confirmation, journal and approved preview plan required")
    if a.mode=="apply" and any(a.root.glob(".saturn-stage-*")):
        p.error("Interrupted stage exists; inspect journal before retrying")
    if (a.root/"z-originals").is_symlink():
        p.error("Unsafe backup directory")
    index=dat_index(a.redump_dat)
    if a.redump_dat and not index:
        p.error("Redump DAT contains no usable ordered BIN track hashes")
    approved=None
    if a.mode=="apply":
        approved=json.loads(a.plan.read_text())
        if not isinstance(approved,dict):
            p.error("Invalid preview plan")
    cache=None
    if index and a.mode in ("audit","preview"):
        a.checksum_cache.parent.mkdir(parents=True,exist_ok=True)
        cache=sqlite3.connect(a.checksum_cache,timeout=30)
        cache.execute("CREATE TABLE IF NOT EXISTS tracks (key TEXT PRIMARY KEY, parts TEXT NOT NULL)")
        cache.execute("CREATE TABLE IF NOT EXISTS ra_hashes (key TEXT PRIMARY KEY, hash TEXT NOT NULL)")
        if a.force_checksums:
            cache.execute("DELETE FROM tracks")
            cache.execute("DELETE FROM ra_hashes")
            cache.commit()
    try:
        entries=scan(a.root,a.hasher,load_ra(a.ra_catalogue),index,rename_from_dat=a.mode!="audit",cache=cache,approved=approved)
    finally:
        if cache is not None:
            cache.close()
    if (a.mode=="preview" and a.plan) or approved is not None:
        actual={cue.relative_to(a.root).as_posix(): {"target":row["target"],"ra_hash":row["ra_hash"],"redump_release":row["redump_release"],"cue_sha256":hashlib.sha256(cue.read_bytes()).hexdigest(),"files":[[b["path"].name,b["path"].stat().st_size,b["path"].stat().st_mtime_ns] for b in blocks]} for cue,blocks,text,row in entries if row["status"]=="TIDY_CANDIDATE"}
        if approved is not None and actual!=approved:
            p.error("Approved candidates changed or are no longer safe; rerun preview")
        if a.mode=="preview":
            a.plan.write_text(json.dumps(actual,indent=2))
            print(f"[PLAN] {len(actual)} candidates available for confirmation",flush=True)
    for cue,blocks,text,row in entries:
        if row["status"]!="VALID":
            print(row["status"],cue.relative_to(a.root),"->",row["target"],row["reason"])
    print("[SATURN]",len(entries),"records |",dict(Counter(r["status"] for _,_,_,r in entries)))
    print("[RA]",dict(Counter(r["ra_status"] for _,_,_,r in entries)))
    print("[COLLECTION]",dict(Counter(r["collection_status"] for _,_,_,r in entries)))
    print("[REDUMP]",dict(Counter(r["redump_status"] or "NOT_CHECKED" for _,_,_,r in entries)))
    rows=[r for _,_,_,r in entries]
    enrich_actions(rows,a.hashes_dir)
    if a.actions:
        write_actions(a.actions,rows)
    if a.output:
        with a.output.open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,FIELDS);w.writeheader();w.writerows(r for _,_,_,r in entries)
    if a.mode=="apply":
        with a.journal.open("x"): pass
        done = skipped = 0
        changes=[]
        if a.rename_results:
            a.rename_results.write_text("[]")
        for cue,blocks,text,row in entries:
            if row["status"]=="TIDY_CANDIDATE":
                old=[row["folder"],row["filename"]]
                success=(len(blocks)==1 and blocks[0]["path"].suffix.lower()==".bin"
                    and row["redump_status"]=="VERIFIED_TRACKS"
                    and rename_verified_single(a.root,cue,blocks,text,row,a.hasher,a.journal,index))
                if not success:
                    success=apply(a.root,cue,blocks,text,row,a.hasher,a.journal)
                if success:
                    done += 1
                    target=row["target"]
                    homebrew=row["redump_status"]=="EXEMPT"
                    new=dict(row,folder=target,filename=cue.name if homebrew else target+".cue",files=1,status="VALID",reason="")
                    changes.append({"old":old,"row":new})
                    if a.rename_results:
                        tmp=a.rename_results.with_suffix(".tmp")
                        tmp.write_text(json.dumps(changes))
                        os.replace(tmp,a.rename_results)
                else:
                    skipped += 1
        print(f"[SUMMARY] Converted: {done} | Skipped (NAS space): {skipped}", flush=True)

if __name__=="__main__":
    main()
