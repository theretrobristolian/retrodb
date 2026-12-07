"""Lightweight media structure checks, not full content verification."""
from pathlib import Path
import re
import shlex
import struct
import os

def member(descriptor, name):
    if not name or "/" in name or "\\" in name or name in (".", ".."):
        raise ValueError("Unsafe track reference")
    p = descriptor.parent / name
    if p.is_symlink() or not p.is_file() or p.stat().st_size == 0:
        raise ValueError("Missing or empty track: " + name)
    return p

def descriptor(path):
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("Descriptor exceeds size limit")
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    if path.suffix.lower() == ".cue":
        refs = []
        tracks = 0
        for line in lines:
            if re.match(r"^\s*FILE\s+", line, re.I):
                fields = shlex.split(line, posix=True)
                if len(fields) != 3:
                    raise ValueError("Unsupported CUE FILE declaration")
                refs.append(member(path, fields[1]))
            elif re.match(r"^\s*TRACK\s+\d+\s+", line, re.I):
                if not refs:
                    raise ValueError("TRACK before FILE")
                tracks += 1
        if not refs or not tracks:
            raise ValueError("No CUE tracks")
        return f"CUE references present: {tracks} tracks, {len(set(refs))} files; boundaries not verified"
    lines = [line for line in lines if line.strip()]
    if not lines or not lines[0].strip().isdigit():
        raise ValueError("Invalid GDI track count")
    expected = int(lines[0])
    if not 1 <= expected <= 99 or len(lines) != expected + 1:
        raise ValueError("GDI track count mismatch")
    for line in lines[1:]:
        fields = shlex.split(line)
        if len(fields) != 6:
            raise ValueError("Invalid GDI track declaration")
        member(path, fields[4])
    return f"GDI references present: {expected} tracks; boundaries not verified"

def check(path, platform):
    ext = path.suffix.lower()
    if ext in (".cue", ".gdi"):
        return "DESCRIPTOR_CHECKED", descriptor(path)
    if platform == "xbox" and ext in (".iso", ".xiso"):
        with path.open("rb") as stream:
            stream.seek(0x10000)
            header = stream.read(2048)
        if header[:20] == b"MICROSOFT*XBOX*MEDIA":
            from xbox_import import iso_identity
            ident, title, _ = iso_identity(path)
            return "STRUCTURE_CHECKED", f"XISO root default.xbe readable; title ID {ident}; {title}; payload not verified"
        return None
    if ext == ".wbfs":
        with path.open("rb") as stream:
            header = stream.read(12)
        if len(header) < 12 or header[:4] != b"WBFS":
            raise ValueError("Invalid WBFS header")
        sectors = int.from_bytes(header[4:8], "big")
        if not sectors or not 9 <= header[8] <= header[9] <= 31:
            raise ValueError("Invalid WBFS sector geometry")
        return "STRUCTURE_CHECKED", "WBFS header and sector geometry recognised; blocks and split parts not verified"
    if ext == ".chd":
        with path.open("rb") as stream:
            header = stream.read(16)
        if len(header) != 16 or header[:8] != b"MComprHD":
            raise ValueError("Invalid CHD header")
        length, version = struct.unpack(">II", header[8:])
        if version not in (1, 2, 3, 4, 5) or not 16 <= length <= path.stat().st_size:
            raise ValueError("Invalid CHD header length/version")
        return "STRUCTURE_CHECKED", f"CHD v{version} header recognised; compressed hunks not verified"
    return None
