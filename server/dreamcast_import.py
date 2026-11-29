#!/usr/bin/env python3
"""Preview and move isolated Dreamcast releases from staging into the active library."""
import argparse
import collections
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shlex

from dreamcast_rename import canonical, regular, tracks
from dreamcast_release_names import ReleaseNames

def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()

def title_for(path):
    stem = path.stem.strip()
    if stem.casefold() in ("disc", "disk", "game") and path.suffix.lower() == ".gdi":
        parent = re.sub(r"\s*\[GDI\]$", "", path.parent.name, flags=re.I).strip()
        # Scene-style translation names: replace separator dots, not version dots.
        translation = re.fullmatch(r"(.+?)[ .(]+English[ .]+(?:v)?(\d+(?:\.\d+)*)(?:[ .]+(beta))?\)?", parent, re.I)
        if translation:
            name, version, beta = translation.groups()
            name = name.replace(".", " ").strip()
            name = re.sub(r"\s+", " ", name)
            name = re.sub(r"\bDe\b", "de", name)
            name = re.sub(r"\bVer\s+(\d+)", r"Ver. \1", name, flags=re.I)
            # These are known Japanese-original releases; do not infer region
            # for other translations solely from their English label.
            known = {"death crimson 2 - altar of melanito", "samba de amigo ver. 2000", "space channel 5 part 2"}
            if name.casefold() in known:
                name = {"death crimson 2 - altar of melanito":"Death Crimson 2 - Altar of Melanito", "samba de amigo ver. 2000":"Samba de Amigo Ver. 2000", "space channel 5 part 2":"Space Channel 5 Part 2"}[name.casefold()]
                return canonical(name + " (Japan) (English Translation v" + version + (" Beta" if beta else "") + ")")
        if re.search(r"\b(?:patch|region-free)\b", parent, re.I):
            # A region-free patch may alter the header area flags; do not
            # mistake compatibility flags for the original release region.
            return canonical(parent + " (Region Unknown)")
    # Recognise the full TOSEC grammar rather than stripping arbitrary tags.
    match = re.fullmatch(r"(.+?)\s+v(\d+(?:\.\d+)+)\s*\((\d{4}(?:-\d{2}(?:-\d{2})?)?)\)\s*\(([^()]+)\)\s*\(([^()]+)\)(.*)", stem, re.I)
    if match:
        title, version, year, publisher, region, tail = match.groups()
        aliases = {"US":"USA","USA":"USA","EU":"Europe","EUR":"Europe","PAL":"Europe","JP":"Japan","JPN":"Japan","WORLD":"World","AU":"Australia","BR":"Brazil","ASIA":"Asia","KR":"Korea"}
        tokens = re.split(r"[-,/]", region)
        mapped = [aliases.get(x.strip().upper()) for x in tokens]
        if all(mapped):
            # Preserve all edition/patch/disc qualifiers and the revision.
            # Remove only the verified-dump marker, not bad-dump or hack tags.
            tail = re.sub(r"\[(?:!|\d+S)\]", "", tail, flags=re.I).strip()
            tail = re.sub(r"\(M\d+\)", "", tail, flags=re.I).strip()
            tail = re.sub(r"\)\s*\(", ") (", tail)
            tail = re.sub(r"\]\s*\[", "] [", tail)
            return canonical(f"{title.strip()} ({', '.join(dict.fromkeys(mapped))})" + (" " + tail if tail else ""))
    stem = re.sub(r"\s*\[!\]$", "", stem)
    aliases = {"US":"USA","EU":"Europe","EUR":"Europe","PAL":"Europe","JP":"Japan","JPN":"Japan"}
    stem = re.sub(r"\((US|EU|EUR|PAL|JP|JPN)\)", lambda m: "(" + aliases[m[1].upper()] + ")", stem, flags=re.I)
    stem = re.sub(r"\)\(", ") (", stem)
    return canonical(stem)


def inspect_gdi(path):
    names = tracks(path)
    lines = path.read_text(encoding="utf-8-sig").splitlines()[1:]
    previous = -1
    for line, name in zip(lines, names):
        n, lba, kind, sector, _, offset = shlex.split(line)
        lba, kind, sector, offset = map(int, (lba, kind, sector, offset))
        if lba <= previous or kind not in (0, 4) or sector not in (2048, 2352):
            raise ValueError("Unexpected GDI track layout")
        size = (path.parent / name).stat().st_size
        if offset >= size or (size-offset) % sector:
            raise ValueError("Track size not aligned to declared sector size: " + name)
        previous = lba
    return [path, *(path.parent / n for n in names)]

def plan(incoming, active):
    rows = []
    resolver = ReleaseNames()
    if not incoming.is_dir() or incoming.is_symlink() or not active.is_dir() or active.is_symlink():
        raise ValueError(f"Incoming or active Dreamcast directory unavailable: {incoming} (exists={incoming.is_dir()}), {active} (exists={active.is_dir()})")
    for folder, dirs, files in os.walk(incoming, followlinks=False):
        parent = Path(folder)
        dirs[:] = sorted(d for d in dirs if not (parent/d).is_symlink() and not d.startswith((".", "OLD_", "NEW_")))
        images = [parent/f for f in sorted(files) if Path(f).suffix.lower() in (".gdi", ".chd", ".cue", ".cdi")]
        for image in images:
            row = dict(source=str(image.relative_to(incoming)), status="REVIEW", reason="", destination="", files=[])
            rows.append(row)
            try:
                if not regular(image):
                    raise ValueError("Unsafe descriptor")
                fmt = image.suffix.lower()[1:]
                if fmt == "gdi":
                    members = inspect_gdi(image)
                    if len(images) != 1 or set(parent.iterdir()) != set(members):
                        raise ValueError("GDI directory contains extra files; isolate release first")
                elif fmt == "chd":
                    with image.open("rb") as f:
                        if f.read(8) != b"MComprHD":
                            raise ValueError("Invalid CHD header")
                    members = [image]
                else:
                    raise ValueError("CUE/CDI import not implemented; retained for review")
                title = title_for(image)
                title, evidence, _, _ = resolver.resolve(image, title)
                title = canonical(title)
                dest = active / fmt / title
                row["destination"] = str(dest.relative_to(active))
                if any(p.is_symlink() for p in (dest, dest.parent)):
                    raise ValueError("Unsafe destination")
                if dest.parent.exists() and any(x.name.casefold() == dest.name.casefold() for x in dest.parent.iterdir()):
                    raise ValueError("Destination already exists; no overwrite")
                row["files"] = [(str(x.relative_to(incoming)), title + "." + fmt if x == image else x.name, x.stat().st_size, x.stat().st_mtime_ns) for x in members]
                row["status"] = "PROPOSED"
                row["reason"] = evidence + "; full dump provenance not verified"
            except (OSError, ValueError, UnicodeError) as exc:
                row["reason"] = str(exc)
    counts = collections.Counter(r["destination"].casefold() for r in rows if r["status"] == "PROPOSED")
    for r in rows:
        if r["status"] == "PROPOSED" and counts[r["destination"].casefold()] > 1:
            r.update(status="REVIEW", reason="Multiple incoming releases target same destination")
    return rows

def apply(incoming, active, rows, journal):
    with journal.open("x", encoding="utf-8") as log:
        def record(**event):
            log.write(json.dumps(event) + "\n")
            log.flush()
            os.fsync(log.fileno())
        for row in rows:
            if row["status"] != "PROPOSED":
                continue
            target = active / row["destination"]
            if target.parent.is_symlink():
                raise ValueError("Unsafe destination parent")
            target.parent.mkdir(exist_ok=True)
            hashes = {}
            for src, dst, size, mtime in row["files"]:
                p = incoming / src
                if not regular(p) or not p.resolve().is_relative_to(incoming.resolve()) or (p.stat().st_size,p.stat().st_mtime_ns)!=(size,mtime):
                    raise ValueError("Source changed: " + src)
                hashes[src] = digest(p)
            if any(x.name.casefold() == target.name.casefold() for x in target.parent.iterdir()):
                raise ValueError("Destination occupied")
            record(event="begin", source=row["source"], target=str(target), files=row["files"], sha256=hashes)
            target.mkdir()
            moved = []
            try:
                for src,dst,_,_ in reversed(row["files"]):
                    p, q = incoming/src, target/dst
                    if q.exists() or q.is_symlink():
                        raise ValueError("Destination occupied")
                    p.rename(q)
                    moved.append((p,q))
                    record(event="move", source=str(p), destination=str(q))
                    if digest(q) != hashes[src]:
                        raise ValueError("SHA256 mismatch after move")
                if target.parent.name == "gdi":
                    inspect_gdi(target / row["files"][0][1])
                record(event="complete", target=str(target))
                print("[IMPORTED]", target, flush=True)
            except BaseException:
                for p,q in reversed(moved):
                    if p.exists() or p.is_symlink():
                        raise RuntimeError("Rollback collision; inspect journal")
                    q.rename(p)
                    record(event="rollback", source=str(q), destination=str(p))
                target.rmdir()
                raise

        # Clean up previous and current imports, deepest folders first.
        # rmdir is atomic and refuses non-empty directories, including hidden
        # files. Never remove incoming itself or follow symbolic links.
        removed = 0
        for folder, dirs, files in os.walk(incoming, topdown=False, followlinks=False):
            directory = Path(folder)
            if directory == incoming or directory.is_symlink():
                continue
            if not directory.resolve().is_relative_to(incoming.resolve()):
                continue
            try:
                directory.rmdir()
            except OSError as exc:
                if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                    print("[WARN] Incoming directory retained:", directory, str(exc), flush=True)
            else:
                record(event="remove_empty_directory", source=str(directory.relative_to(incoming)))
                print("[REMOVED EMPTY]", directory.relative_to(incoming), flush=True)
                removed += 1
        print(f"[CLEANUP] Removed {removed} empty incoming directories", flush=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incoming", type=Path, required=True)
    parser.add_argument("--active", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--metadata-scan", type=Path)
    parser.add_argument("--journal", type=Path)
    args = parser.parse_args()
    rows = plan(args.incoming, args.active)
    if args.metadata_scan:
        import csv
        resolver = ReleaseNames()
        with args.metadata_scan.open("x", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["ra_game_id", "ra_status"])
            writer.writeheader()
            for row in rows:
                if row["status"] != "PROPOSED":
                    continue
                _, gid = resolver.identify(args.incoming / row["source"])
                if gid is not None:
                    writer.writerow({"ra_game_id": gid, "ra_status": "SUPPORTED"})
        return
    for r in rows:
        print(r["status"], r["source"], "->", r["destination"], r["reason"])
    print("[SUMMARY]", dict(collections.Counter(r["status"] for r in rows)))
    if args.apply:
        if not args.journal:
            parser.error("Journal required")
        apply(args.incoming, args.active, rows, args.journal)
    else:
        print("[INFO] Preview only; no files changed")

if __name__ == "__main__":
    main()
