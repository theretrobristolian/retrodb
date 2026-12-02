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
import sys
import time
import contextlib
import termios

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

def tool_output():
    if sys.stdout is not sys.__stdout__ and hasattr(sys.stdout, "name") and isinstance(sys.stdout.name, str):
        return {"stdout": sys.stdout, "stderr": sys.stdout}
    return {}

def run(*args):
    # Preserve tool output in the diagnostic log, not the interactive display.
    subprocess.run([str(a) for a in args], check=True, **tool_output())

@contextlib.contextmanager
def quiet_terminal():
    """Suppress accidental input echo while retaining terminal signals."""
    if not sys.stdin.isatty():
        yield
        return
    fd = sys.stdin.fileno()
    try:
        saved = termios.tcgetattr(fd)
        quiet = saved.copy()
        quiet[3] &= ~(termios.ECHO | termios.ECHONL)
        termios.tcsetattr(fd, termios.TCSANOW, quiet)
    except OSError:
        yield
        return
    try:
        yield
    finally:
        # Discard queued scroll/arrow events before returning to menu prompts.
        try:
            termios.tcsetattr(fd, termios.TCSAFLUSH, saved)
        except OSError:
            pass


class Progress:
    def __init__(self, total, console):
        self.total = total
        self.console = console
        self.completed = 0
        self.name = ""
        self.last = 0

    def show(self, stage, fraction=None, force=True):
        now = time.monotonic()
        if not force and now - self.last < 0.25:
            return
        self.last = now
        percent = 100 * self.completed // max(1, self.total)
        bar = "#" * (percent // 5) + "-" * (20 - percent // 5)
        detail = "working" if fraction is None else f"{int(fraction * 100)}%"
        line = f"Overall [{bar}] {percent}% ({self.completed}/{self.total}) | {self.name} | {stage}: {detail}"
        if self.console.isatty():
            width = shutil.get_terminal_size((100, 24)).columns
            self.console.write("\r\033[2K" + line[:max(1, width - 1)])
        else:
            self.console.write(line + "\n")
        self.console.flush()

    def finish(self, message):
        if self.console.isatty():
            self.console.write("\r\033[2K")
        self.console.write(message + "\n")
        self.console.flush()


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

def process(root, source, seven, xiso, progress=None):
    stage = progress.show if progress else lambda *args, **kwargs: None
    stage("Preflight")
    before = source.stat()
    WORKSPACE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if WORKSPACE.is_symlink() or not WORKSPACE.is_dir():
        raise ValueError("Invalid Xbox workspace")
    size = archive_size(seven, source)
    if size is None:
        test = subprocess.run([seven, 't', '--', str(source.resolve())], **tool_output())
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
    stage("Extracting")
    print("[RUN] Extracting", source.name, flush=True)
    with tempfile.TemporaryDirectory(prefix="retrodb-xbox-", dir=WORKSPACE) as work:
        work = Path(work)
        extracted = work / "source"
        extracted.mkdir()
        try:
            run(seven, "x", "-y", "-o" + str(extracted), "--", source.resolve())
        except subprocess.CalledProcessError:
            # Test independently: a disk-full or permission failure is not a corrupt archive.
            test = subprocess.run([seven, "t", "--", str(source.resolve())], **tool_output())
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
        stage("Creating XISO")
        print("[RUN] Creating XISO", flush=True)
        run(xiso, "-q", "-m", "-c", game, image)
        # The manifest is retained in memory; discard only our temporary extraction.
        shutil.rmtree(extracted)
        require_space(work, size + 64 * 1024**2)
        stage("Verifying XISO")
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
        stage("Publishing")
        print("[RUN] Publishing verified XISO to RetroNAS", flush=True)
        with tempfile.NamedTemporaryFile(dir=root, prefix=".xbox-", suffix=".partial", delete=False) as out:
            staged = Path(out.name)
            try:
                with image.open("rb") as f:
                    copied = 0
                    total = image.stat().st_size
                    while chunk := f.read(4 * 1024**2):
                        out.write(chunk)
                        copied += len(chunk)
                        stage("Publishing", copied / max(1, total), force=False)
                    stage("Verifying NAS copy")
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
    if a.operation == "preview":
        for source in sources:
            print("PROPOSED", source.name, "->", title_name(source))
        print(f"[SUMMARY] {len(sources)} eligible archives")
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
    WORKSPACE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if WORKSPACE.is_symlink() or not WORKSPACE.is_dir():
        raise ValueError("Invalid Xbox workspace")
    console = sys.stdout
    progress = Progress(len(selected), console)
    with quiet_terminal(), tempfile.NamedTemporaryFile(mode="w", prefix="import-", suffix=".log", dir=WORKSPACE, delete=False) as log:
        progress.finish(f"[INFO] Diagnostic log: {log.name}")
        for i, source in enumerate(selected, 1):
            progress.name = source.name
            attempted += 1
            stop = False
            try:
                with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                    if process(a.root, source, seven, xiso, progress):
                        done += 1
                    else:
                        errors += 1
                        progress.finish(f"[ERROR] Archive: {source.name}")
            except SpaceError as e:
                print(str(e), file=log)
                if e.path.is_relative_to(WORKSPACE):
                    skipped += 1
                    skipped_names.append(source.name)
                    progress.finish(f"[DEFERRED] {source.name}: {e}")
                else:
                    review += 1
                    progress.finish(f"[STOP] NAS capacity: {source.name}: {e}")
                    stop = True
            except (OSError, ValueError, subprocess.CalledProcessError) as e:
                review += 1
                print(str(e), file=log)
                progress.finish(f"[REVIEW] {source.name}: {e}")
            finally:
                log.flush()
                progress.completed = i
            if stop:
                break
        progress.finish(f"[INFO] Processed {progress.completed}/{len(selected)} archives")
    print(f'[SUMMARY] Converted: {done} | Archive errors: {errors} | Review: {review} | Skipped (local space): {skipped} | Not attempted: {len(selected)-attempted}')
    for name in skipped_names:
        print('[DEFERRED]', name)
    if errors or review:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
