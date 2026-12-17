#!/usr/bin/env python3
"""Build a shareable checksum register from locally supplied Dreamcast Live ZIPs.

No downloads or writes to the ROM collection. JSON on stdout, progress on stderr.
Archive names describe claimed provenance, not independently authenticated releases.
"""
import argparse
import hashlib
import json
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

SOURCE = "https://dreamcastlive.net/downloads/"
CHUNK = 1024 * 1024
MAX_EXPANDED = 8 * 1024**3
MAX_MEMBERS = 4096
VARIANTS = {
    "aero-fsd-patched": ("Aero Dancing FSD", "Private-server patch", "network"),
    "aero-isd-patched": ("Aero Dancing iSD", "Japanese private-server patch", "network"),
    "aero-isd-english": ("Aero Dancing iSD", "English menus and private-server patch", "network"),
    "daytona_jp_patched": ("Daytona USA 2001", "Japanese private-server patch", "network"),
    "golf-shiyouyo-2-patched": ("Golf Shiyouyo 2", "Japanese private-server patch", "network"),
    "golf-shiyouyo-2-english": ("Golf Shiyouyo 2", "English menus and private-server patch", "network"),
    "igp-patched": ("Internet Game Pack", "Custom private-server image", "network"),
    "rune-jade-patched": ("Rune Jade", "Private-server patch and partial English translation", "network"),
    "sega-tetris-patched": ("Sega Tetris", "Japanese private-server patch", "network"),
    "sega-tetris-english": ("Sega Tetris", "English menus and private-server patch", "network"),
    "ddp-patched": ("Dee Dee Planet", "Custom private-server image", "network"),
    "hundred-swords-patched": ("Hundred Swords", "Private-server patch", "network"),
    "pba-2001-dcnow-patched": ("PBA Tour Bowling 2001", "DC Now support and region protection removed", "network"),
    "culdcept-ii-english": ("Culdcept II", "English translation", "translation"),
    "q3a-custom-8p": ("Quake III Arena", "Custom maps and 8-player mod", "mod"),
    "q3a-retail-8p": ("Quake III Arena", "Retail maps and 8-player mod", "mod"),
}
# Map only the actual listed archive names; don't infer from arbitrary filenames.
KNOWN = {}
for stem, info in VARIANTS.items():
    formats = ("gdi",) if stem == "daytona_jp_patched" else (
        ("cdi",) if stem.startswith("q3a-") else ("gdi", "cdi"))
    for fmt in formats:
        sep = "_" if stem == "daytona_jp_patched" else "-"
        KNOWN[f"{stem}{sep}{fmt}.zip"] = (*info, fmt)
KNOWN["pso_patcher_2.0_cdi.zip"] = ("Sylverant PSO Patcher v2.0", "Private-server boot utility", "utility", "cdi")
KNOWN["dream-explorer.zip"] = ("Dream Explorer / VMU Tool", "Utility", "utility", None)
KNOWN["xdp_le_r4.zip"] = ("XDP Web Browser", "Custom browser", "utility", None)


def digest_stream(source, destination=None):
    sha = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    size = 0
    while block := source.read(CHUNK):
        sha.update(block)
        md5.update(block)
        size += len(block)
        if destination is not None:
            destination.write(block)
    return {"size_bytes": size, "sha256": sha.hexdigest(), "md5": md5.hexdigest()}


def safe_member(info):
    name = info.filename
    p = PurePosixPath(name)
    mode = info.external_attr >> 16
    if (not name or p.is_absolute() or "\\" in name or ":" in name
            or any(x in ("", ".", "..") for x in name.rstrip("/").split("/"))
            or any(ord(x) < 32 for x in name)
            or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)):
        raise ValueError("Unsafe ZIP member")
    return p


def gdi_layout(descriptor, hashes):
    lines = descriptor.read_text(encoding="utf-8-sig").splitlines()
    if not lines or not lines[0].strip().isdigit() or int(lines[0]) != len(lines)-1 or len(lines) < 2:
        raise ValueError("Invalid GDI track count")
    tracks = []
    seen = set()
    last_lba = -1
    for i, line in enumerate(lines[1:], 1):
        fields = shlex.split(line)
        if len(fields) != 6:
            raise ValueError("Invalid GDI descriptor")
        number, lba, kind, sector, offset = (int(fields[x]) for x in (0, 1, 2, 3, 5))
        name = fields[4]
        if (number != i or lba <= last_lba or kind not in (0, 4)
                or sector not in (2048, 2336, 2352, 2448) or offset < 0
                or not name or name in (".", "..") or any(c in name for c in "/\\:")
                or name.casefold() in seen):
            raise ValueError("Unsupported or invalid GDI track layout")
        seen.add(name.casefold())
        last_lba = lba
        data = hashes.get(descriptor.parent / name)
        if not data or data["size_bytes"] <= offset or (data["size_bytes"]-offset) % sector:
            raise ValueError("Missing, empty or incomplete GDI track")
        tracks.append(dict(number=number, lba=lba, type=kind, sector_size=sector,
                           offset=offset, **data))
    # Ignore descriptor and track filenames, but retain exact track bytes and layout.
    canonical = json.dumps(tracks, sort_keys=True, separators=(",", ":")).encode()
    return {"tracks": tracks, "layout_sha256": hashlib.sha256(canonical).hexdigest()}


def chd_info(tool, path):
    completed = subprocess.run([tool, "info", "-i", str(path)], capture_output=True,
                               text=True, check=True, timeout=120)
    fields = {}
    for key, value in re.findall(r"^\s*(SHA1|Data SHA1):\s*([a-fA-F0-9]{40})\s*$",
                                 completed.stdout, re.M):
        fields["data_sha1" if key == "Data SHA1" else "sha1"] = value.lower()
    if set(fields) != {"sha1", "data_sha1"}:
        raise ValueError("chdman did not return both SHA-1 digests")
    version = re.search(r"chdman.*?([0-9]+\.[0-9]+(?:\.[0-9]+)?)", completed.stdout, re.I)
    if version:
        fields["chdman_version"] = version.group(1)
    return fields


def reference_chd(tool, descriptor, scratch):
    target = scratch / "reference.chd"
    subprocess.run([tool, "createcd", "-i", str(descriptor), "-o", str(target)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=1800)
    return chd_info(tool, target)


def inspect_archive(path, tool, scratch_root=None):
    before = path.stat()
    if path.is_symlink() or not stat.S_ISREG(before.st_mode):
        raise ValueError("Not a regular ZIP file")
    label = KNOWN.get(path.name.casefold())
    record = {"archive": path.name, "source": SOURCE if label else None,
              "provenance": "user-supplied; source filename matched only" if label else "unknown"}
    if label:
        record.update(title=label[0], variant=label[1], modification=label[2], expected_format=label[3])
    with tempfile.TemporaryDirectory(prefix="retrodb-dc-ref-", dir=scratch_root) as td:
        scratch = Path(td)
        if shutil.disk_usage(scratch).free < before.st_size + 64 * CHUNK:
            raise ValueError("Insufficient local scratch space for ZIP")
        archive = scratch / "archive.zip"
        with path.open("rb") as src, archive.open("xb") as dst:
            record["archive_hashes"] = digest_stream(src, dst)
        after = path.stat()
        if ((before.st_size, before.st_mtime_ns, before.st_ctime_ns, before.st_ino)
                != (after.st_size, after.st_mtime_ns, after.st_ctime_ns, after.st_ino)
                or record["archive_hashes"]["size_bytes"] != before.st_size):
            raise ValueError("ZIP changed during read")
        files = scratch / "files"
        files.mkdir()
        hashes = {}
        folded = set()
        with zipfile.ZipFile(archive) as z:
            members = z.infolist()
            expanded = sum(m.file_size for m in members)
            if len(members) > MAX_MEMBERS or expanded > MAX_EXPANDED:
                raise ValueError("ZIP exceeds safety limits")
            if shutil.disk_usage(scratch).free < expanded + 64 * CHUNK:
                raise ValueError("Insufficient local scratch space for extracted ZIP")
            for info in members:
                p = safe_member(info)
                if p.as_posix().casefold() in folded:
                    raise ValueError("Duplicate ZIP member")
                folded.add(p.as_posix().casefold())
                if info.is_dir():
                    continue
                dest = files.joinpath(*p.parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, dest.open("xb") as dst:
                    hashes[dest] = digest_stream(src, dst)
                if hashes[dest]["size_bytes"] != info.file_size:
                    raise ValueError("ZIP member size mismatch")
        record["members"] = [{"name": p.relative_to(files).as_posix(), **h}
                             for p, h in sorted(hashes.items())]
        images = []
        for p, h in sorted(hashes.items()):
            fmt = p.suffix.lower()[1:]
            if fmt not in ("gdi", "cdi", "chd", "iso"):
                continue
            if not h["size_bytes"]:
                raise ValueError("Empty disc image")
            item = {"name": p.relative_to(files).as_posix(), "format": fmt, **h}
            if fmt == "gdi":
                item.update(gdi_layout(p, hashes))
                if tool:
                    try:
                        with tempfile.TemporaryDirectory(dir=scratch) as conversion:
                            item["reference_chd"] = reference_chd(tool, p, Path(conversion))
                    except (OSError, ValueError, subprocess.SubprocessError):
                        item["chd_status"] = "conversion_failed"
                else:
                    item["chd_status"] = "chdman_unavailable"
            elif fmt == "chd" and tool:
                # Verify actual content, not simply stored header digests.
                subprocess.run([tool, "verify", "-i", str(p)], capture_output=True, check=True, timeout=1800)
                item["reference_chd"] = chd_info(tool, p)
            images.append(item)
        if not images or (label and label[3] and not any(x["format"] == label[3] for x in images)):
            raise ValueError("No expected disc image found")
        record["images"] = images
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, default=Path("/var/tmp"))
    parser.add_argument("--no-chd", action="store_true", help="Skip optional reference CHD conversion")
    args = parser.parse_args()
    if not args.root.is_dir() or args.root.is_symlink():
        parser.error("Reference directory unavailable")
    if not args.scratch.is_dir() or args.scratch.is_symlink():
        parser.error("Scratch directory unavailable")
    paths = sorted(p for p in args.root.iterdir() if p.suffix.lower() == ".zip")
    if not paths:
        parser.error("No ZIP archives found")
    tool = None if args.no_chd else shutil.which("chdman")
    print(f"[INFO] {len(paths)} ZIP archives; CHD conversion: {'enabled' if tool else 'disabled/unavailable'}",
          file=sys.stderr, flush=True)
    records, errors = [], []
    for i, path in enumerate(paths, 1):
        print(f"[{i}/{len(paths)}] {path.name}", file=sys.stderr, flush=True)
        try:
            entry = inspect_archive(path, tool, args.scratch)
            records.append(entry)
            for image in entry["images"]:
                if image.get("chd_status"):
                    print(f"[WARN] {image['name']}: {image['chd_status']}", file=sys.stderr)
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
            print(f"[ERROR] {path.name}: {exc}", file=sys.stderr)
            errors.append({"archive": path.name, "status": "read_or_validation_failed"})
    register = {"schema_version": 1, "reference_source": SOURCE,
                "provenance_note": "Locally calculated hashes of user-supplied archives; not publisher-authenticated or online-tested.",
                "archives": records, "errors": errors,
                "missing_listed_archives": sorted(set(KNOWN) - {r["archive"].casefold() for r in records})}
    print(json.dumps(register, indent=2, ensure_ascii=True, sort_keys=True))
    print(f"[SUMMARY] {len(records)} registered; {len(errors)} failed; "
          f"{sum(r['source'] is None for r in records)} unknown source", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
