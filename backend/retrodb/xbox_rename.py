"""Preview-first canonical naming for verified Xbox XISOs."""
import argparse
import ctypes
import contextlib
import sys
import termios
import uuid
import os
from pathlib import Path
import re
import httpx
from retrodb.xbox_sync import identity
from retrodb.providers.xbox import lookup, release_index

def filename(title):
    title = re.sub(r'[:]', ' - ', title)
    title = re.sub(r'[<>"/\\|?*\x00-\x1f]', '', title)
    title = re.sub(r'\s+', ' ', title).strip(' .')
    if not title or len(title.encode()) > 240:
        raise ValueError("Invalid canonical filename")
    return title + ".iso"

def proposed(path, releases):
    internal, ident, mask, digest = identity(path)
    release = releases.get(digest) or {}
    if release.get("id") != ident:
        release = {}
    if release.get("canonical"):
        return filename(release["canonical"]), "exact XBE release"
    meta = lookup(ident, digest)
    title = meta.get("title")
    if not title:
        return path.name, "no authoritative title"
    # Do not discard known edition/disc/region qualifiers from existing names
    # when title-ID-only identification cannot distinguish releases.
    if re.search(r'\(|\b(?:disc|disk|limited|edition|demo|prototype|bonus|revision|rev)\b', path.stem, re.I):
        return path.name, "existing qualifier retained"
    return filename(title), "title ID only; region unknown"

def move_new(src, dst):
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(src), -100, os.fsencode(dst), 1):
        n = ctypes.get_errno()
        raise OSError(n, os.strerror(n), str(dst))

@contextlib.contextmanager
def quiet_terminal():
    # sudo may allocate its own PTY; suppress echo there as well as in
    # the calling manager. Keep Ctrl-C and restore/flush on exit.
    if not sys.stdin.isatty():
        yield
        return
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    quiet = saved.copy()
    quiet[3] &= ~(termios.ECHO | termios.ECHONL)
    termios.tcsetattr(fd, termios.TCSANOW, quiet)
    try:
        yield
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, saved)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("operation", choices=("preview", "apply"))
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--confirm")
    p.add_argument("--journal", type=Path)
    a = p.parse_args()
    if not a.root.is_dir() or a.root.is_symlink():
        p.error("Xbox directory unavailable")
    if a.operation == "apply" and (a.confirm != "RENAME XBOX" or not a.journal):
        p.error("Explicit confirmation and journal required")
    releases = release_index()
    paths = sorted(a.root.iterdir())
    occupied = {}
    for entry in paths:
        occupied.setdefault(entry.name.casefold(), set()).add(entry.name)
    plans = []
    kept = review = scanned = 0
    for path in paths:
        if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".iso" or path.name.startswith((".", "OLD_", "NEW_")):
            continue
        scanned += 1
        try:
            name, reason = proposed(path, releases)
            if name == path.name:
                kept += 1
            elif occupied.get(name.casefold(), set()) - {path.name}:
                review += 1
                print("[REVIEW] Name collision:", path.name, "->", name)
            else:
                occupied.setdefault(name.casefold(), set()).add(name)
                plans.append((path, name, path.stat()))
                print("[PROPOSED]", path.name, "->", name, "(" + reason + ")")
        except (OSError, ValueError, httpx.HTTPError) as exc:
            review += 1
            print("[REVIEW]", path.name, str(exc))
    print(f"[SUMMARY] Scanned: {scanned} | Unchanged: {kept} | Proposed renames: {len(plans)} | Review: {review}")
    if a.operation == "preview":
        return
    import json
    def record(log, **entry):
        log.write(json.dumps(entry) + "\n")
        log.flush()
        os.fsync(log.fileno())

    with a.journal.open("x") as log:
        for path, name, before in plans:
            after = path.stat()
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                print("[REVIEW] Source changed:", path.name)
                continue
            target = path.with_name(name)
            # Recheck live names before changing anything, including on SMB.
            if any(p.name != path.name and p.name.casefold() == name.casefold()
                   for p in path.parent.iterdir()):
                print("[REVIEW] Name collision:", path.name, "->", name)
                continue
            record(log, source=path.name, target=name, state="planned")
            if path.name.casefold() == name.casefold():
                # Case-insensitive filesystems need a distinct intermediate
                # name. Journal it before moving so interruptions are recoverable.
                temporary = path.with_name(".xbox-case-" + uuid.uuid4().hex + ".iso")
                record(log, source=path.name, target=name, temporary=temporary.name,
                       state="case-temporary-planned")
                move_new(path, temporary)
                try:
                    record(log, source=path.name, target=name, temporary=temporary.name,
                           state="case-temporary")
                    if any(p.name.casefold() == name.casefold() for p in path.parent.iterdir()):
                        raise FileExistsError(target)
                    move_new(temporary, target)
                except BaseException:
                    if temporary.exists():
                        try:
                            if any(p.name.casefold() == path.name.casefold() for p in path.parent.iterdir()):
                                raise FileExistsError(path)
                            move_new(temporary, path)
                            record(log, source=path.name, target=name, state="rolled-back")
                        except Exception as exc:
                            print("[STOP] Restore original filename from", temporary,
                                  "using journal:", a.journal, str(exc), file=sys.stderr)
                    raise
            else:
                move_new(path, target)
            record(log, source=path.name, target=name, state="done")
            print("[RENAMED]", name)

if __name__ == "__main__":
    with quiet_terminal():
        main()
