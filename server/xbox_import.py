#!/usr/bin/env python3
"""Preview-first Xbox archive importer. Originals are retained in z-done."""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

WORKSPACE = Path('/var/lib/retrodb/work/xbox')
RESERVE = 1024 ** 3

class SpaceError(ValueError):
    def __init__(self, path, message):
        super().__init__(message)
        self.path = Path(path)

def require_space(path, needed):
    free = shutil.disk_usage(path).free
    if free < needed + RESERVE:
        raise SpaceError(path, f'Insufficient space on {path}: {free / 1024**3:.2f} GiB free; {(needed + RESERVE) / 1024**3:.2f} GiB required including reserve')

def archive_size(seven, source):
    result = subprocess.run([seven, 'l', '-slt', '--', str(source.resolve())], capture_output=True, text=True, errors='replace')
    if result.returncode not in (0, 1):
        return None
    # Technical listing has one Size field per member, not Physical Size.
    sizes = re.findall(r'^Size = (\d+)\s*$', result.stdout, re.M)
    return sum(map(int, sizes)) if sizes else None

ARCHIVES = {".zip", ".7z"}
EXEMPT = {"z-done", "z-error", "god"}

def run(*args):
    subprocess.run([str(a) for a in args], check=True)

def move_new(src, dst):
    if any(p.name.casefold() == dst.name.casefold() for p in dst.parent.iterdir()):
        raise FileExistsError(dst)
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(src), -100, os.fsencode(dst), 1):
        n = ctypes.get_errno()
        raise OSError(n, os.strerror(n), str(dst))

def candidates(root):
    return sorted(p for p in root.iterdir() if p.is_file() and not p.is_symlink()
                  and p.suffix.lower() in ARCHIVES and not p.name.startswith("."))

def game_root(folder):
    matches = [p.parent for p in folder.rglob("*") if p.name.lower() == "default.xbe" and p.is_file()]
    if len(matches) != 1:
        raise ValueError("Expected exactly one game root")
    return matches[0]

def manifest(root):
    result = {}
    for p in root.rglob("*"):
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            raise ValueError("Unsupported filesystem entry: " + str(p))
        if p.is_file():
            with p.open("rb") as f:
                result[p.relative_to(root).as_posix()] = hashlib.file_digest(f, "sha256").hexdigest()
    return result

def title_name(source):
    # Preserve known region tags, never invent a region from an archive name.
    name = re.sub(r"\s*\[!\]", "", source.stem).strip()
    if not name or name in {".", ".."}:
        raise ValueError("Invalid title")
    return name + ".iso"

def archive_dir(root, name):
    p = root / name
    p.mkdir(exist_ok=True)
    if p.is_symlink() or not p.is_dir():
        raise ValueError("Invalid archive destination")
    return p

def process(root, source, seven, xiso):
    before = source.stat()
    WORKSPACE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if WORKSPACE.is_symlink() or not WORKSPACE.is_dir():
        raise ValueError("Invalid Xbox workspace")
    size = archive_size(seven, source)
    if size is None:
        test = subprocess.run([seven, 't', '--', str(source.resolve())])
        if test.returncode == 2 and source.stat() == before:
            move_new(source, archive_dir(root, 'z-error') / source.name)
            print('[ERROR] Archive test failed:', source.name)
            return False
        raise ValueError('Cannot determine uncompressed archive size; extraction not attempted')
    overhead = max(64 * 1024**2, size // 20)
    print(f'[CHECK] Extracted size: {size / 1024**3:.2f} GiB | Local free: {shutil.disk_usage(WORKSPACE).free / 1024**3:.2f} GiB | NAS free: {shutil.disk_usage(root).free / 1024**3:.2f} GiB', flush=True)
    require_space(WORKSPACE, 2 * (size + overhead))
    require_space(root, size + overhead)
    print('[OK] Disk space preflight passed', flush=True)
    print("[RUN] Extracting", source.name, flush=True)
    with tempfile.TemporaryDirectory(prefix="retrodb-xbox-", dir=WORKSPACE) as work:
        work = Path(work)
        extracted = work / "source"
        extracted.mkdir()
        try:
            run(seven, "x", "-y", "-o" + str(extracted), "--", source.resolve())
        except subprocess.CalledProcessError:
            # Test independently: a disk-full or permission failure is not a corrupt archive.
            test = subprocess.run([seven, "t", "--", str(source.resolve())])
            if test.returncode == 2 and source.stat() == before:
                move_new(source, archive_dir(root, "z-error") / source.name)
                print("ERROR ARCHIVE", source.name)
                return False
            raise
        manifest(extracted)
        game = game_root(extracted)
        print("[OK] Archive extracted; game root identified", flush=True)
        target = root / title_name(source)
        done = archive_dir(root, "z-done") / source.name
        if target.exists() or done.exists():
            raise FileExistsError("Output or archived source already exists")
        # Keep executable bytes unchanged for this first verified importer.
        # Updater removal requires known hashes; never delete by basename alone.
        expected = manifest(game)
        image = work / "game.iso"
        size = sum(p.stat().st_size for p in game.rglob("*") if p.is_file())
        require_space(work, size + 64 * 1024**2)
        print("[RUN] Creating XISO", flush=True)
        run(xiso, "-q", "-m", "-c", game, image)
        # The manifest is retained in memory; discard only our temporary extraction.
        shutil.rmtree(extracted)
        require_space(work, size + 64 * 1024**2)
        print("[RUN] Verifying XISO", flush=True)
        verify = work / "verify"
        verify.mkdir()
        run(xiso, "-q", "-x", "-d", verify, image)
        actual = manifest(game_root(verify))
        if expected != actual:
            raise ValueError("XISO round-trip verification failed")
        shutil.rmtree(verify)
        print("[OK] Round-trip verification passed", flush=True)
        if (source.stat().st_size, source.stat().st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            raise ValueError("Source changed during import")
        require_space(root, image.stat().st_size)
        print("[RUN] Publishing verified XISO to RetroNAS", flush=True)
        with tempfile.NamedTemporaryFile(dir=root, prefix=".xbox-", suffix=".partial", delete=False) as out:
            staged = Path(out.name)
            try:
                with image.open("rb") as f:
                    shutil.copyfileobj(f, out)
                out.flush()
                os.fsync(out.fileno())
            except BaseException:
                staged.unlink(missing_ok=True)
                raise
        try:
            with image.open("rb") as a, staged.open("rb") as b:
                if hashlib.file_digest(a, "sha256").digest() != hashlib.file_digest(b, "sha256").digest():
                    raise ValueError("NAS copy verification failed")
            move_new(staged, target)
            move_new(source, done)
        finally:
            staged.unlink(missing_ok=True)
        print("DONE", target.name, "source retained:", done.name)
        return True

def main():
    p = argparse.ArgumentParser()
    p.add_argument("operation", choices=("preview", "apply"))
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--confirm")
    p.add_argument("--limit", type=int, default=None, help="Optional maximum number of archives")
    a = p.parse_args()
    if not a.root.is_dir() or a.root.is_symlink():
        p.error("Xbox root unavailable")
    sources = candidates(a.root)
    for source in sources:
        print("PROPOSED", source.name, "->", title_name(source))
    if a.operation == "preview":
        return
    if a.confirm != "IMPORT XBOX" or (a.limit is not None and a.limit < 1):
        p.error("Explicit confirmation and positive limit required")
    seven = shutil.which("7zz") or shutil.which("7z")
    xiso = shutil.which("extract-xiso")
    if not seven or not xiso:
        p.error("Install 7z/7zz and extract-xiso first")
    for name in ("z-done", "z-error"):
        archive_dir(a.root, name)
    selected = sources[:a.limit]
    done = errors = review = skipped = attempted = 0
    skipped_names = []
    for i, source in enumerate(selected, 1):
        print(f'\n[{i}/{len(selected)}] {source.name}', flush=True)
        attempted += 1
        try:
            if process(a.root, source, seven, xiso):
                done += 1
            else:
                errors += 1
        except SpaceError as e:
            if e.path.is_relative_to(WORKSPACE):
                skipped += 1
                skipped_names.append(source.name)
                print("[SKIP] Local workspace:", source.name, e, flush=True)
                continue
            review += 1
            print("[STOP] NAS capacity:", source.name, e, flush=True)
            break
        except (OSError, ValueError, subprocess.CalledProcessError) as e:
            review += 1
            print("REVIEW", source.name, e)
    print(f'[SUMMARY] Converted: {done} | Archive errors: {errors} | Review: {review} | Skipped (local space): {skipped} | Not attempted: {len(selected)-attempted}')
    for name in skipped_names:
        print('[DEFERRED]', name)
    if errors or review:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
