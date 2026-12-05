#!/usr/bin/env python3
"""Preview-first Xbox archive importer. Originals are retained in z-done."""
import argparse
import ctypes
import hashlib
import struct
import json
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
import threading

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

def run(*args, stage=None, label="", output=None, expected=None):
    # Tool output remains in the diagnostic log. Filesystem growth is an
    # estimate only; successful process exit is the completion signal.
    if stage is None:
        subprocess.run([str(a) for a in args], check=True, **tool_output())
        return
    with subprocess.Popen([str(a) for a in args], **tool_output()) as child:
        try:
            while True:
                try:
                    rc = child.wait(timeout=2)
                    break
                except subprocess.TimeoutExpired:
                    if output is not None and expected:
                        try:
                            size = (output.stat().st_size if output.is_file() else
                                    sum(p.stat().st_size for p in output.rglob("*") if p.is_file()))
                            stage(label, min(0.99, size / expected), force=False, bytes_done=size)
                        except OSError:
                            pass
            if rc:
                raise subprocess.CalledProcessError(rc, child.args)
        except BaseException:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
            raise
    stage(label, 1)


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
    """Single-line batch display; a heartbeat also covers blocking I/O."""
    def __init__(self, total, console):
        self.total = total
        self.console = console
        self.completed = 0
        self.name = ""
        self.converted = self.deferred = self.failed = 0
        self.started = self.stage_started = time.monotonic()
        self.stage = ""
        self.fraction = None
        self.bytes_done = None
        self.last = 0
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.thread = None

    def __enter__(self):
        if self.console.isatty():
            self.thread = threading.Thread(target=self.heartbeat, daemon=True)
            self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        if self.thread:
            self.thread.join()

    def heartbeat(self):
        while not self.stop.wait(1):
            with self.lock:
                if self.stage:
                    self.render()

    @staticmethod
    def bar(fraction, width=12):
        if fraction is None:
            return "?" * width
        filled = int(max(0, min(1, fraction)) * width)
        return "#" * filled + "-" * (width - filled)

    @staticmethod
    def elapsed(seconds):
        seconds = int(seconds)
        return f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"

    def render(self):
        now = time.monotonic()
        self.last = now
        overall = self.completed / max(1, self.total)
        detail = "working" if self.fraction is None else f"{self.fraction:.0%}"
        speed = ""
        if self.bytes_done is not None and now - self.stage_started >= 1:
            speed = f" | {self.bytes_done / (now-self.stage_started) / 1024**2:.1f} MiB/s"
        status = (f"Batch [{self.bar(overall)}] {overall:.0%} {self.completed}/{self.total}"
                  f" | OK {self.converted} Deferred {self.deferred} Failed/review {self.failed}"
                  f" | {self.elapsed(now-self.started)}")
        detail = (f"{self.stage} [{self.bar(self.fraction)}] {detail}"
                  f" | {self.elapsed(now-self.stage_started)}{speed}")
        if self.console.isatty():
            width = max(1, shutil.get_terminal_size((100, 24)).columns - 1)
            # Redraw a fixed three-line display; never let a long title wrap.
            if getattr(self, "drawn", False):
                self.console.write("\r\033[2A")
            for index, line in enumerate((status, self.name, detail)):
                self.console.write("\r\033[2K" + line[:width])
                if index < 2:
                    self.console.write("\n")
            self.drawn = True
        else:
            self.console.write(f"{status} | {self.name} | {detail}\n")
        self.console.flush()

    def show(self, stage, fraction=None, force=True, bytes_done=None):
        with self.lock:
            changed = stage != self.stage
            if changed:
                self.stage_started = time.monotonic()
            self.stage = stage
            self.fraction = fraction
            self.bytes_done = bytes_done
            if changed or force or (self.console.isatty() and time.monotonic()-self.last >= 0.5):
                self.render()

    def finish(self, message):
        with self.lock:
            self.stage = ""
            if self.console.isatty() and getattr(self, "drawn", False):
                self.console.write("\r\033[2K\033[1A\r\033[2K\033[1A\r\033[2K")
                self.drawn = False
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

def folder_game_roots(folder):
    """Find outermost executable-bearing directories without following links."""
    matches = []
    for directory, dirs, files in os.walk(folder, followlinks=False):
        here = Path(directory)
        dirs[:] = sorted(d for d in dirs if not (here / d).is_symlink())
        if any(n.casefold() == "default.xbe" and (here / n).is_file()
               and not (here / n).is_symlink() for n in files):
            matches.append(here)
            # Nested demos/updaters belong to this game, not separate imports.
            dirs[:] = []
    return matches

def folder_candidates(root):
    base = root / "z-files"
    if not base.is_dir() or base.is_symlink():
        raise ValueError("Xbox z-files staging directory unavailable or unsafe")
    # Keep the outer title directory as the source, even if the executable
    # lives several levels deeper. Ambiguous wrappers require review.
    return sorted(p for p in base.iterdir() if p.is_dir() and not p.is_symlink()
                  and folder_game_roots(p))

def folder_payload(source):
    matches = folder_game_roots(source)
    if len(matches) != 1:
        raise ValueError(f"Expected one game in wrapper; found {len(matches)} game roots")
    return matches[0]

def game_root(folder):
    matches = [p.parent for p in folder.rglob("*") if p.name.lower() == "default.xbe" and p.is_file()]
    if len(matches) != 1:
        raise ValueError("Expected exactly one game root")
    return matches[0]

def hash_stream(handle, stage, label, total, offset=0):
    digest = hashlib.sha256()
    done = offset
    while chunk := handle.read(4 * 1024**2):
        digest.update(chunk)
        done += len(chunk)
        stage(label, min(1, done / max(1, total)), force=False, bytes_done=done)
    return digest.hexdigest(), done


def manifest(root, stage=lambda *a, **kw: None, label="Hashing files"):
    stage(label + " (inventory)")
    files = []
    total = 0
    for p in root.rglob("*"):
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            raise ValueError("Unsupported filesystem entry: " + str(p))
        if p.is_file():
            files.append(p)
            total += p.stat().st_size
    result = {}
    done = 0
    stage(label, 0, bytes_done=0)
    for p in files:
        with p.open("rb") as f:
            result[p.relative_to(root).as_posix()], done = hash_stream(f, stage, label, total, done)
    stage(label, 1, bytes_done=done)
    return result


def title_name(source):
    # Preserve known region tags, never invent a region from an archive name.
    name = re.sub(r"\s*\[(?:!|ISO)\]", "", source.name if source.is_dir() else source.stem, flags=re.I).strip()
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
    stage("Extracting (estimated)")
    print("[RUN] Extracting", source.name, flush=True)
    with tempfile.TemporaryDirectory(prefix="retrodb-xbox-", dir=WORKSPACE) as work:
        work = Path(work)
        extracted = work / "source"
        extracted.mkdir()
        try:
            run(seven, "x", "-y", "-o" + str(extracted), "--", source.resolve(), stage=stage, label="Extracting (estimated)", output=extracted, expected=size)
        except subprocess.CalledProcessError:
            # Test independently: a disk-full or permission failure is not a corrupt archive.
            test = subprocess.run([seven, "t", "--", str(source.resolve())], **tool_output())
            if test.returncode == 2 and source.stat() == before:
                move_new(source, archive_dir(root, "z-error") / source.name)
                print("ERROR ARCHIVE", source.name)
                return False
            raise
        manifest(extracted, stage, "Validating extracted files")
        # Detect payload by contents rather than archive filename. Only accept
        # a single disc image when no loose game executable exists.
        loose = [p for p in extracted.rglob("*") if p.is_file() and p.name.lower() == "default.xbe"]
        images = [p for p in extracted.rglob("*") if p.is_file() and p.suffix.lower() == ".iso"]
        if loose:
            if images:
                raise ValueError("Mixed loose game and ISO payload; manual review required")
            game = game_root(extracted)
        elif len(images) == 1:
            payload = images[0]
            # extract-xiso recognises Xbox disc filesystems, including supported
            # full-disc layouts. Never publish an unvalidated inner ISO.
            payload_size = payload.stat().st_size
            require_space(work, payload_size + 64 * 1024**2)
            decoded = work / "decoded"
            decoded.mkdir()
            stage("Extracting embedded Xbox ISO (estimated)")
            run(xiso, "-q", "-x", "-d", decoded, payload, stage=stage,
                label="Extracting embedded Xbox ISO (estimated)", output=decoded, expected=payload_size)
            game_root(decoded)
            # Free the local inner ISO only after successful extraction.
            shutil.rmtree(extracted)
            decoded.rename(extracted)
            game = game_root(extracted)
            print("[OK] Embedded Xbox ISO extracted; rebuilding verified XISO", flush=True)
        else:
            raise ValueError(f"Expected one loose game or one Xbox ISO; found {len(images)} ISO images")
        print("[OK] Archive extracted; game root identified", flush=True)
        target = root / title_name(source)
        done = archive_dir(root, "z-done") / source.name
        if target.exists() or done.exists():
            raise FileExistsError("Output or archived source already exists")
        return build_publish(root, source, game, work, extracted, before, target, done, xiso, stage)

def process_folder(root, source, xiso, progress=None):
    stage = progress.show if progress else lambda *args, **kwargs: None
    stage("Preflight")
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Unsafe game directory")
    game = folder_payload(source)
    print("[INFO] Game payload:", game.relative_to(source), flush=True)
    target = root / title_name(source)
    done = archive_dir(root, "z-done") / source.name
    for dest in (target, done):
        if any(p.name.casefold() == dest.name.casefold() for p in dest.parent.iterdir()):
            raise FileExistsError(f"Destination already exists: {dest}")
    # Validate entries before invoking the image builder.
    size = 0
    for p in source.rglob("*"):
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            raise ValueError(f"Unsupported filesystem entry: {p}")
        if p.is_file():
            size += p.stat().st_size
    overhead = max(64 * 1024**2, size // 20)
    require_space(WORKSPACE, 2 * (size + overhead))
    require_space(root, size + overhead)
    with tempfile.TemporaryDirectory(prefix="retrodb-xbox-", dir=WORKSPACE) as work:
        return build_publish(root, source, game, Path(work), None, None, target, done, xiso, stage, folder_mode=True)

def build_publish(root, source, game, work, extracted, before, target, done, xiso, stage, folder_mode=False):
    # Keep executable bytes unchanged for this first verified importer.
    # Updater removal requires known hashes; never delete by basename alone.
    expected = manifest(game, stage, "Hashing source game")
    image = work / "game.iso"
    size = sum(p.stat().st_size for p in game.rglob("*") if p.is_file())
    require_space(work, size + 64 * 1024**2)
    stage("Creating XISO (estimated)")
    print("[RUN] Creating XISO", flush=True)
    run(xiso, "-q", "-m", "-c", game, image, stage=stage, label="Creating XISO (estimated)", output=image, expected=size)
    # The manifest is retained in memory; discard only our temporary extraction.
    if extracted is not None:
        shutil.rmtree(extracted)
    require_space(work, size + 64 * 1024**2)
    stage("Extracting XISO for verification (estimated)")
    print("[RUN] Verifying XISO", flush=True)
    verify = work / "verify"
    verify.mkdir()
    run(xiso, "-q", "-x", "-d", verify, image, stage=stage, label="Extracting XISO for verification (estimated)", output=verify, expected=size)
    # extract-xiso may wrap the extracted tree in an image-named directory.
    if folder_mode:
        roots = [p for p in verify.iterdir()]
        if any(p.name.casefold() == "default.xbe" and p.is_file() for p in roots):
            verify_game = verify
        elif len(roots) == 1 and roots[0].is_dir() and any(
                p.name.casefold() == "default.xbe" and p.is_file() for p in roots[0].iterdir()):
            verify_game = roots[0]
        else:
            raise ValueError("Cannot identify verified XISO root")
    else:
        verify_game = game_root(verify)
    actual = manifest(verify_game, stage, "Hashing round-trip files")
    if expected != actual:
        raise ValueError("XISO round-trip verification failed")
    shutil.rmtree(verify)
    print("[OK] Round-trip verification passed", flush=True)
    if not folder_mode and (source.stat().st_size, source.stat().st_mtime_ns) != (before.st_size, before.st_mtime_ns):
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
                    stage("Publishing", copied / max(1, total), force=False, bytes_done=copied)
                stage("Flushing NAS copy")
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
    try:
        with image.open("rb") as a, staged.open("rb") as b:
            total = image.stat().st_size
            stage("Verifying local XISO", 0, bytes_done=0)
            local_hash, _ = hash_stream(a, stage, "Verifying local XISO", total)
            stage("Verifying NAS copy", 0, bytes_done=0)
            nas_hash, _ = hash_stream(b, stage, "Verifying NAS copy", total)
            if local_hash != nas_hash:
                raise ValueError("NAS copy verification failed")
        if folder_mode and (folder_payload(source) != game or manifest(game, stage, "Rechecking original game") != expected):
            raise ValueError("Original game folder changed during import")
        stage("Publishing verified filename")
        move_new(staged, target)
        move_new(source, done)
    finally:
        staged.unlink(missing_ok=True)
    print("DONE", target.name, "source retained:", done.name)
    return True


def xbe_identity(read, size):
    if not 0x11c <= size <= 128 * 1024**2:
        raise ValueError("Invalid XBE size")
    head = read(0, 0x11c)
    if head[:4] != b"XBEH":
        raise ValueError("Invalid XBE header")
    cert = struct.unpack_from("<I", head, 0x118)[0] - struct.unpack_from("<I", head, 0x104)[0]
    if cert < 0 or cert + 0xa4 > size:
        raise ValueError("Invalid XBE certificate")
    data = read(cert, 0xa4)
    ident = f'{struct.unpack_from("<I", data, 8)[0]:08X}'
    title = data[12:92].decode("utf-16-le", errors="replace").split("\0", 1)[0].strip()
    digest = hashlib.sha256()
    for offset in range(0, size, 1024**2):
        digest.update(read(offset, min(1024**2, size-offset)))
    return ident, title, digest.hexdigest()

def bounded_reader(handle, start, size):
    def read(offset, count):
        if offset < 0 or count < 0 or offset + count > size:
            raise ValueError("Read outside image extent")
        handle.seek(start + offset)
        data = handle.read(count)
        if len(data) != count:
            raise ValueError("Truncated image")
        return data
    return read

def iso_identity(path):
    # Same bounded root-directory layout as the Xbox catalogue reader.
    with path.open("rb") as handle:
        length = os.fstat(handle.fileno()).st_size
        read = bounded_reader(handle, 0, length)
        header = read(0x10000, 2048)
        magic = b"MICROSOFT*XBOX*MEDIA"
        if header[:20] != magic or header[-20:] != magic:
            raise ValueError("Not an unsplit XISO")
        sector, size = struct.unpack_from("<II", header, 20)
        if not 14 <= size <= 16 * 1024**2:
            raise ValueError("Invalid root directory")
        directory = read(sector * 2048, size)
        pending, visited = [0], set()
        while pending:
            offset = pending.pop()
            if offset in visited or offset + 14 > len(directory):
                raise ValueError("Invalid directory tree")
            visited.add(offset)
            left, right, sector, size, attr, n = struct.unpack_from("<HHIIBB", directory, offset)
            if offset + 14 + n > len(directory):
                raise ValueError("Invalid directory entry")
            pending.extend(v * 4 for v in (left, right) if v)
            if directory[offset+14:offset+14+n].lower() == b"default.xbe" and not attr & 0x10:
                start = sector * 2048
                if start + size > length:
                    raise ValueError("XBE outside image")
                return xbe_identity(bounded_reader(handle, start, size), size)
        raise ValueError("No root default.xbe")

def loose_identity(source):
    game = folder_payload(source)
    entries = [p for p in game.iterdir() if p.name.casefold() == "default.xbe"
               and p.is_file() and not p.is_symlink()]
    if len(entries) != 1:
        raise ValueError("Expected one root default.xbe")
    with entries[0].open("rb") as handle:
        size = os.fstat(handle.fileno()).st_size
        return xbe_identity(bounded_reader(handle, 0, size), size)

def title_key(value):
    return re.sub(r"[^a-z0-9]", "", value.casefold())

def canonical_title(ident):
    # Read existing XDB cache only; no network or root-owned cache writes.
    try:
        data = json.loads((Path("/var/cache/retrodb/providers/xbox") / (ident + ".json")).read_text())
        if str(data.get("title_id", "")).upper() == ident:
            return str(data.get("name") or "")
    except (OSError, ValueError, AttributeError):
        pass
    return ""

class DuplicateIndex:
    def __init__(self, root):
        self.names = {}
        self.ids = {}
        self.hashes = {}
        self.titles = {}
        self.unreadable = 0
        for path in sorted(root.iterdir()):
            if path.suffix.casefold() != ".iso" or not path.is_file() or path.is_symlink() or path.name.startswith("."):
                continue
            self.add(self.names, path.name.casefold(), path.name)
            self.add(self.titles, title_key(path.stem), path.name)
            try:
                self.register(path.name, iso_identity(path))
            except (OSError, ValueError, struct.error) as exc:
                self.unreadable += 1
                print("[WARN] Cannot read existing XISO identity:", path.name, str(exc), flush=True)
        print(f"[INFO] Duplicate index: {sum(map(len, self.names.values()))} existing ISOs; {self.unreadable} unreadable identities", flush=True)

    @staticmethod
    def add(index, key, name):
        if key:
            index.setdefault(key, set()).add(name)

    def register(self, name, identity):
        ident, title, digest = identity
        self.add(self.names, name.casefold(), name)
        if ident not in ("00000000", "FFFFFFFF"):
            self.add(self.ids, ident, name)
        self.add(self.hashes, digest, name)
        for value in (title, canonical_title(ident), Path(name).stem):
            self.add(self.titles, title_key(value), name)

    def check(self, source):
        name = title_name(source)
        matches = {}
        def collect(index, key, reason):
            for existing in index.get(key, ()):
                matches.setdefault(existing, set()).add(reason)
        collect(self.names, name.casefold(), "filename")
        collect(self.titles, title_key(Path(name).stem), "title")
        identity = loose_identity(source)
        ident, title, digest = identity
        if ident not in ("00000000", "FFFFFFFF"):
            collect(self.ids, ident, "Xbox Title ID " + ident)
        collect(self.hashes, digest, "default.xbe SHA-256")
        for value in (title, canonical_title(ident)):
            collect(self.titles, title_key(value), "internal/canonical title")
        return identity, matches

def describe_duplicate(source, matches):
    return "[SKIP] Potential duplicate: " + source.name + " | " + "; ".join(
        name + " (" + ", ".join(sorted(reasons)) + ")" for name, reasons in sorted(matches.items()))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("operation", choices=("preview", "apply"))
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--confirm")
    p.add_argument("--folders", action="store_true", help="Convert extracted games recursively under z-files")
    p.add_argument("--verbose", action="store_true", help="List every proposed archive in preview")
    p.add_argument("--limit", type=int, default=None, help="Optional maximum number of archives")
    a = p.parse_args()
    if not a.root.is_dir() or a.root.is_symlink():
        p.error("Xbox root unavailable")
    sources = folder_candidates(a.root) if a.folders else candidates(a.root)
    kind = "game folders" if a.folders else "archives"
    if a.operation == "preview":
        index = DuplicateIndex(a.root) if a.folders and sources else None
        duplicates = blocked = 0
        if a.verbose or a.folders:
            for source in sources:
                if a.folders:
                    try:
                        game = folder_payload(source)
                        identity, matches = index.check(source)
                        if matches:
                            print(describe_duplicate(source, matches))
                            duplicates += 1
                            continue
                    except (ValueError, OSError, struct.error) as exc:
                        blocked += 1
                        print("[REVIEW]", source.relative_to(a.root), str(exc))
                        continue
                    print("[PROPOSED]", source.relative_to(a.root), "->", title_name(source),
                          "| payload:", game.relative_to(source))
                else:
                    print("PROPOSED", source.relative_to(a.root), "->", title_name(source))
        print(f"[SUMMARY] {len(sources)-duplicates-blocked} eligible {kind} | Potential duplicates: {duplicates} | Review: {blocked}")
        return
    if a.confirm != ("IMPORT XBOX FOLDERS" if a.folders else "IMPORT XBOX") or (a.limit is not None and a.limit < 1):
        p.error("Explicit confirmation and positive limit required")
    seven = shutil.which("7zz") or shutil.which("7z")
    xiso = shutil.which("extract-xiso")
    if (not a.folders and not seven) or not xiso:
        p.error("Install 7z/7zz and extract-xiso first")
    for name in ("z-done", "z-error"):
        archive_dir(a.root, name)
    selected = sources[:a.limit]
    done = errors = review = skipped = attempted = duplicates = 0
    skipped_names = []
    WORKSPACE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if WORKSPACE.is_symlink() or not WORKSPACE.is_dir():
        raise ValueError("Invalid Xbox workspace")
    console = sys.stdout
    progress = Progress(len(selected), console)
    with quiet_terminal(), progress, tempfile.NamedTemporaryFile(mode="w", buffering=1, prefix="import-", suffix=".log", dir=WORKSPACE, delete=False) as log:
        progress.finish(f"[INFO] Diagnostic log: {log.name}")
        index = DuplicateIndex(a.root) if a.folders and selected else None
        for i, source in enumerate(selected, 1):
            with progress.lock:
                progress.stage = ""
                progress.name = source.name
            attempted += 1
            stop = False
            try:
                if index is not None:
                    progress.show("Checking potential duplicates")
                    output_name = title_name(source)
                    identity, matches = index.check(source)
                    if matches:
                        duplicates += 1
                        message = describe_duplicate(source, matches)
                        print(message, file=log)
                        progress.finish(message)
                        continue
                with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                    if (process_folder(a.root, source, xiso, progress) if a.folders else process(a.root, source, seven, xiso, progress)):
                        done += 1
                        if index is not None:
                            index.register(output_name, identity)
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
            except (OSError, ValueError, struct.error, subprocess.CalledProcessError) as e:
                review += 1
                print(str(e), file=log)
                progress.finish(f"[REVIEW] {source.name}: {e}")
            finally:
                log.flush()
                with progress.lock:
                    progress.completed = i
                    progress.converted = done
                    progress.deferred = skipped
                    progress.failed = errors + review
                    progress.stage = ""
            if stop:
                break
        progress.finish(f"[INFO] Processed {progress.completed}/{len(selected)} {kind}")
    print(f'[SUMMARY] Converted: {done} | Archive errors: {errors} | Review: {review} | Skipped (local space): {skipped} | Potential duplicates: {duplicates} | Not attempted: {len(selected)-attempted}')
    for name in skipped_names:
        print('[DEFERRED]', name)
    if errors or review or skipped or duplicates or attempted < len(selected):
        raise SystemExit(10)  # Batch completed with exceptions; not a fatal worker error.

if __name__ == "__main__":
    main()
