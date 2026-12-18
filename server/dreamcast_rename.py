#!/usr/bin/env python3
"""Dreamcast layout organizer. Exact community references take precedence over filename/RA hints."""
import argparse
import collections
import csv
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import tempfile
from dreamcast_release_names import ReleaseNames, SPECIAL
from dreamcast_reference_match import ReferenceMatcher

REGION = re.compile(r"\((?:USA|Europe|Japan|World|Asia|Australia|Brazil|France|Germany|Spain|Italy|Korea|United Kingdom)(?:\s*,\s*(?:USA|Europe|Japan|World|Asia|Australia|Brazil|France|Germany|Spain|Italy|Korea|United Kingdom))*\)", re.I)


def canonical(stem):
    """Conservative Redump-style formatting; never invent a region or edition."""
    stem = stem.strip()
    # Explicit source-region labels take precedence over the unknown fallback.
    aliases = {"NTSC-U": "USA", "NTSC-J": "Japan", "PAL": "Europe", "JP": "Japan", "US": "USA", "EU": "Europe"}
    stem = re.sub(r"\((NTSC-U|NTSC-J|PAL|JP|US|EU)\)", lambda m: "(" + aliases[m[1].upper()] + ")", stem, flags=re.I)
    if REGION.search(stem):
        stem = re.sub(r"\s*\(Region Unknown\)", "", stem, flags=re.I)
    stem = re.sub(r"\s*\[Region-Free Light Gun\]", " (Region-Free Light Gun)", stem, flags=re.I)
    # Peripheral requirements are not release identifiers. Remove only
    # explicit TOSEC requirement tags, preserving patches and disc qualifiers.
    stem = re.sub(r"\s*\[req\.\s*(?:keyboard|microphone|mouse)\]", "", stem, flags=re.I).strip()
    # Clean legacy importer names; collisions remain for manual review.
    stem = re.sub(r"\s+\(v\d+(?:\.\d+)+\)(?=\s|$)", "", stem, flags=re.I)
    stem = re.sub(r"\s*\[\d+S\](?=\s|$)", "", stem, flags=re.I).strip()
    if not REGION.search(stem) and not ("(Region Unknown)" in stem and re.search(r"\b(?:patch|region-free)\b", stem, re.I)):
        raise ValueError("No explicit region; requires catalogue or manual identification")
    if re.search(r'[<>:"/\\|?*\x00-\x1f]', stem) or stem.endswith((".", " ")):
        raise ValueError("Unsafe Windows filename")
    if stem.split(".")[0].upper() in {"CON","PRN","AUX","NUL", *("COM"+str(i) for i in range(1,10)), *("LPT"+str(i) for i in range(1,10))}:
        raise ValueError("Reserved Windows filename")
    m = re.fullmatch(r"(.+?), (The|A|An)(\s*\(.*)", stem, re.I)
    return m[2]+" "+m[1]+m[3] if m else stem


def regular(path):
    return not path.is_symlink() and path.is_file()


def tracks(descriptor):
    lines = descriptor.read_text(encoding="utf-8-sig").splitlines()
    if not lines or not lines[0].strip().isdigit():
        raise ValueError("Invalid GDI track count")
    count = int(lines[0])
    if count < 1 or len(lines[1:]) != count:
        raise ValueError("GDI track count mismatch")
    names = []
    for i, line in enumerate(lines[1:], 1):
        fields = shlex.split(line, posix=True)
        if len(fields) != 6 or int(fields[0]) != i:
            raise ValueError("Invalid GDI track descriptor")
        for j in (1,2,3,5):
            if int(fields[j]) < 0:
                raise ValueError("Invalid negative GDI field")
        name = fields[4]
        if not name or name in (".","..") or any(c in name for c in "/\\:"):
            raise ValueError("Unsafe GDI track path")
        p = descriptor.parent / name
        if not regular(p) or p.stat().st_size == 0:
            raise ValueError("Missing or empty GDI track: "+name)
        names.append(name)
    if len({n.casefold() for n in names}) != len(names):
        raise ValueError("Repeated GDI track filename; review manually")
    return names


def discover(root, formats=(".chd", ".gdi")):
    """Root loose CHDs/GDIs, root game folders, and one level under format folders."""
    for child in sorted(root.iterdir()):
        if child.name.startswith((".", "OLD_", "NEW_")) or child.is_symlink():
            continue
        if child.is_file() and child.suffix.lower() in formats:
            yield child
        elif child.is_dir():
            if child.name.lower() in tuple(x[1:] for x in formats):
                for item in sorted(child.iterdir()):
                    if item.name.startswith((".", "OLD_", "NEW_")) or item.is_symlink():
                        continue
                    if item.is_file() and item.suffix.lower() in formats:
                        yield item
                    elif item.is_dir():
                        yield from descriptors(item, formats)
            else:
                yield from descriptors(child, formats)


def descriptors(folder, formats=(".chd", ".gdi")):
    for p in sorted(folder.iterdir()):
        if regular(p) and p.suffix.lower() in formats and not p.name.startswith(("OLD_", ".")):
            yield p


def reference_name(match):
    """Name a uniquely matched release, retaining format-independent variants."""
    title = match["title"]
    region = match.get("region")
    if not region:
        raise ValueError("Exact reference found but region unknown; requires review")
    name = f"{title} ({region})"
    if match["modification"] == "network":
        if title == "PBA Tour Bowling 2001":
            return name + " (DC Now)"
        if "English" in match["variant"]:
            name += " (English)"
        return name + " (DREAMPI)"
    if match["modification"] in ("translation", "mod"):
        return name + " (" + match["variant"] + ")"
    raise ValueError("Exact reference is a utility; requires review")


def plan(root, reference=None, resolver=None):
    # Share the read-only audit cache. Apply uses its separate writable mount
    # and independently revalidates identity instead of trusting the preview.
    root = Path(root).resolve()
    if reference is not None:
        return _plan(root, reference, resolver or ReleaseNames())
    reference = ReferenceMatcher(root)
    try:
        return _plan(root, reference, resolver or ReleaseNames())
    finally:
        reference.report()


def _plan(root, reference, resolver):
    candidates = list(discover(root))
    parent_counts = collections.Counter(p.parent for p in candidates)
    gdi_counts = collections.Counter(p.parent for p in candidates if p.suffix.lower() == ".gdi")
    claimed = collections.Counter()
    rows = []
    for p in candidates:
        fmt = p.suffix.lower()[1:]
        row = dict(source=p.relative_to(root).as_posix(), format=fmt,
                   destination="", status="REVIEW", reason="", files=[], size_bytes=0)
        rows.append(row)
        try:
            if p.stat().st_size == 0:
                raise ValueError("Empty image")
            if fmt == "gdi" and gdi_counts[p.parent] > 1:
                raise ValueError("Multiple GDI descriptors share a directory; isolate releases first")
            names = tracks(p) if fmt == "gdi" else []
            sources = [p, *(p.parent/n for n in names)]
            if fmt == "chd":
                with p.open("rb") as f:
                    if f.read(8)!=b"MComprHD":
                        raise ValueError("Not a CHD header")
            # Resolve exact binary identity before requiring a region in the
            # descriptor name or using a potentially shared RA hash.
            match = reference.match(p, sources)
            if match:
                title = reference_name(match)
                evidence = "Exact Dreamcast Live reference: " + match["archive"] + " (" + match["method"] + ")"
            else:
                title = canonical(p.stem)
                if p.parent not in (root, root/"gdi", root/"chd") and SPECIAL.search(p.parent.name) and not SPECIAL.search(title):
                    raise ValueError("Special release indicated by parent folder; exact reference not established; preserve for review")
                title, evidence, _, _ = resolver.resolve(p, title)
            title = canonical(title)
            row["reason"] = evidence
            target = root / fmt / title
            dest = target / (title+"."+fmt)
            row["destination"] = dest.relative_to(root).as_posix()
            row["size_bytes"] = sum(x.stat().st_size for x in sources)
            row["files"] = [(x.relative_to(root).as_posix(),
                              (target/(dest.name if x == p else x.name)).relative_to(root).as_posix(),
                              x.stat().st_size, x.stat().st_mtime_ns) for x in sources]
            if any(q.is_symlink() for q in (target, target.parent)):
                raise ValueError("Symlink destination")
            if p == dest:
                row["status"] = "VALID"
                continue
            if p.parent not in (root, root/"chd", root/"gdi"):
                if parent_counts[p.parent] != 1:
                    raise ValueError("Folder contains other files or images; leave untouched")
                extras = sorted(set(p.parent.iterdir()) - set(sources))
                if extras:
                    if fmt != "gdi" or not match:
                        raise ValueError("Folder contains other files or images; leave untouched")
                    verified = reference.verified_ancillary(match, p, extras)
                    sources.extend(verified)
                    row["files"].extend(
                        (x.relative_to(root).as_posix(), (target/x.name).relative_to(root).as_posix(),
                         x.stat().st_size, x.stat().st_mtime_ns) for x in verified)
                    row["size_bytes"] += sum(x.stat().st_size for x in verified)
                    row["reason"] += "; verified IP.BIN preserved"
                if set(p.parent.iterdir()) != set(sources):
                    raise ValueError("Folder contents changed; leave untouched")
            if any(q.is_symlink() for q in (target, target.parent)):
                raise ValueError("Symlink destination")
            case_only = (p.parent != target and
                         p.parent.parent == target.parent and
                         p.parent.name.casefold() == target.name.casefold())
            if case_only:
                siblings = [q for q in target.parent.iterdir() if q.name.casefold() == target.name.casefold()]
                if len(siblings) != 1 or siblings[0].name != p.parent.name:
                    raise ValueError("Distinct case-insensitive destination exists")
                if set(p.parent.iterdir()) != set(sources):
                    raise ValueError("Case rename requires isolated release")
                row["case_only"] = True
            elif target.exists():
                raise ValueError("Destination folder exists; no overwrite")
            row["status"] = "PROPOSED"
            for key in {v.casefold() for pair in row["files"] for v in pair[:2]}:
                claimed[key] += 1
        except (ValueError, OSError, UnicodeError, subprocess.SubprocessError) as e:
            row["reason"] = str(e)
    for row in rows:
        if row["status"] == "PROPOSED" and any(claimed[p.casefold()] > 1 for pair in row["files"] for p in pair[:2]):
            row.update(status="REVIEW", reason="Multiple images claim same source or destination")
    # A valid/review descriptor may also reference a source claimed by another proposal.
    source_owners = collections.Counter(src.casefold() for r in rows for src,_,_,_ in r["files"])
    for row in rows:
        if row["status"] == "PROPOSED" and any(source_owners[src.casefold()] > 1 for src,_,_,_ in row["files"]):
            row.update(status="REVIEW", reason="Shared track or descriptor")
    return rows


def apply_case_only(root, row, record):
    source = root / row["source"]
    destination = root / row["destination"]
    old, target = source.parent, destination.parent
    if old.parent != target.parent or old.name.casefold() != target.name.casefold() or old == target:
        raise RuntimeError("Invalid case-only plan")
    if old.is_symlink() or old.parent.is_symlink() or target.is_symlink():
        raise RuntimeError("Unsafe case-only path")
    siblings = [q for q in old.parent.iterdir() if q.name.casefold() == target.name.casefold()]
    if len(siblings) != 1 or siblings[0].name != old.name:
        raise RuntimeError("Case-only destination collision")
    for src, dst, size, mtime in row["files"]:
        p = root/src
        if not regular(p) or (p.stat().st_size, p.stat().st_mtime_ns) != (size, mtime):
            raise RuntimeError("Source changed: " + src)
    if set(old.iterdir()) != {root/x[0] for x in row["files"]}:
        raise RuntimeError("Source directory contents changed")
    # Reserve a private temporary directory on the same share.
    stage = Path(tempfile.mkdtemp(prefix=".retrodb-case-", dir=old.parent))
    staged = stage / "release"
    renamed = False
    published = False
    try:
        record(event="begin_case_rename", source=str(old), destination=str(target), staging=str(staged), files=row["files"])
        old.rename(staged)
        record(event="case_stage", source=str(old), destination=str(staged))
        if source.name != destination.name:
            # Use a second temporary name to force case changes on SMB.
            temp_file = stage / "descriptor"
            (staged/source.name).rename(temp_file)
            try:
                if (staged/destination.name).exists():
                    raise RuntimeError("Descriptor destination occupied")
                temp_file.rename(staged/destination.name)
                renamed = True
            except BaseException:
                temp_file.rename(staged/source.name)
                raise
        if target.exists() or any(q.name.casefold() == target.name.casefold() for q in target.parent.iterdir()):
            raise RuntimeError("Destination appeared during case rename")
        staged.rename(target)
        published = True
        if row["format"] == "gdi":
            tracks(destination)
        record(event="complete", destination=row["destination"])
    except BaseException:
        if published:
            target.rename(staged)
        if staged.exists():
            if renamed:
                (staged/destination.name).rename(stage/"descriptor")
                (stage/"descriptor").rename(staged/source.name)
            if old.exists():
                raise RuntimeError("Rollback collision; inspect journal: " + str(stage))
            staged.rename(old)
        record(event="rollback_case_rename", source=str(old))
        raise
    finally:
        if stage.exists() and not any(stage.iterdir()):
            stage.rmdir()
    print("DONE", row["destination"])


def apply(root, rows, journal):
    with journal.open("x", encoding="utf-8") as log:
        def record(**event):
            log.write(json.dumps(event)+"\n")
            log.flush()
            os.fsync(log.fileno())
        for row in rows:
            if row["status"] != "PROPOSED":
                continue
            files = row["files"]
            dest = root/row["destination"]
            target = dest.parent
            if row.get("case_only"):
                apply_case_only(root, row, record)
                continue
            for src, dst, size, mtime in files:
                p = root/src
                if not regular(p) or (p.stat().st_size,p.stat().st_mtime_ns)!=(size,mtime):
                    raise RuntimeError("Source changed: "+src)
                if (root/dst).exists() or (root/dst).is_symlink():
                    raise RuntimeError("Destination changed: "+dst)
            if target.parent.is_symlink():
                raise RuntimeError("Unsafe format directory")
            target.parent.mkdir(exist_ok=True)
            target.mkdir()  # exclusive reservation; never overwrite an existing game
            moved = []
            try:
                record(event="begin", source=row["source"], destination=row["destination"], files=files)
                # Descriptor is moved last, after the tracks.
                for src,dst,_,_ in reversed(files):
                    if (root/dst).exists() or (root/dst).is_symlink():
                        raise RuntimeError("Destination collision: "+dst)
                    (root/src).rename(root/dst)
                    moved.append((src,dst))
                    record(event="move", source=src, destination=dst)
                if row["format"] == "gdi":
                    tracks(dest)
                record(event="complete", destination=row["destination"])
                print("DONE",row["destination"])
            except BaseException:
                for src,dst in reversed(moved):
                    if (root/src).exists() or (root/src).is_symlink():
                        raise RuntimeError("Rollback collision; inspect journal: "+src)
                    (root/dst).rename(root/src)
                    record(event="rollback", source=dst, destination=src)
                target.rmdir()
                raise
            # Remove only the now-empty source game directory, never a format root.
            old_parent = (root / row["source"]).parent
            protected = {root, root / "gdi", root / "chd"}
            if old_parent not in protected and old_parent != target and not old_parent.is_symlink():
                try:
                    old_parent.rmdir()
                    record(event="remove_empty_directory", source=str(old_parent.relative_to(root)))
                except OSError as exc:
                    print("[INFO] Source directory retained:", old_parent, str(exc))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("operation",choices=("preview","apply","audit"))
    parser.add_argument("--root",required=True,type=Path)
    parser.add_argument("--journal",type=Path)
    parser.add_argument("--confirm")
    parser.add_argument("--output",type=Path)
    parser.add_argument("--exit-if-no-changes", action="store_true", help="Return 3 for an empty preview")
    args=parser.parse_args()
    if not args.root.is_dir() or args.root.is_symlink():
        parser.error("Dreamcast root unavailable")
    rows=plan(args.root)
    for row in rows:
        if args.operation == "audit" or row["status"] != "VALID":
            print(row["status"],row["source"],"->",row["destination"],row["reason"])
    counts = collections.Counter(r["status"] for r in rows)
    print(f'[SUMMARY] Already correct: {counts["VALID"]} | Proposed: {counts["PROPOSED"]} | Review: {counts["REVIEW"]}')
    if args.output:
        with args.output.open("w",newline="",encoding="utf-8") as f:
            cols=["source","format","destination","status","reason","size_bytes"]
            writer=csv.DictWriter(f,fieldnames=cols,extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    if args.operation=="preview" and args.exit_if_no_changes and not counts["PROPOSED"]:
        raise SystemExit(3)
    if args.operation=="apply":
        if args.confirm!="RENAME DREAMCAST" or not args.journal:
            parser.error("Explicit confirmation and journal required")
        apply(args.root,rows,args.journal)

if __name__=="__main__":
    main()
