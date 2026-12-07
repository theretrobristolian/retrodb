"""Cache successful cartridge content hashes, not catalogue matching decisions."""
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import stat

CACHE = Path("/var/cache/retrodb/rom-checksums")

def signature(st):
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("Not a regular ROM file")
    return (st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_dev, st.st_ino)

class RomHashCache:
    def __init__(self, root, namespace, force=False, cache_dir=CACHE):
        self.root = Path(root).resolve()
        self.force = force
        self.hits = self.reads = 0
        self.db = None
        try:
            cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            key = hashlib.sha256(str(self.root).encode()).hexdigest()[:24]
            self.db = sqlite3.connect(cache_dir / (namespace + "-v1-" + key + ".sqlite"), timeout=5)
            self.db.execute("CREATE TABLE IF NOT EXISTS hashes (path TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, member TEXT NOT NULL, size INTEGER NOT NULL, md5 TEXT NOT NULL)")
        except (OSError, sqlite3.Error) as exc:
            print(f"[HASH CACHE] Unavailable; using fresh hashes: {exc}")
            self.close()

    def get(self, path, reader):
        path = Path(path)
        if path.is_symlink() or not path.resolve().is_relative_to(self.root):
            raise ValueError("Unsafe ROM path")
        key = path.relative_to(self.root).as_posix()
        before = signature(path.stat())
        fingerprint = repr(before)
        if self.db is not None and not self.force:
            try:
                row = self.db.execute("SELECT member,size,md5 FROM hashes WHERE path=? AND fingerprint=?", (key, fingerprint)).fetchone()
                if row and isinstance(row[1], int) and 0 < row[1] <= 64 * 1024 * 1024 and re.fullmatch(r"[0-9a-f]{32}", row[2]) and signature(path.stat()) == before:
                    self.hits += 1
                    return row
            except sqlite3.Error:
                self.close()
        self.reads += 1
        result = reader(path)
        if signature(path.stat()) != before:
            raise ValueError("ROM changed during hashing")
        if self.db is not None:
            try:
                self.db.execute("INSERT OR REPLACE INTO hashes VALUES (?,?,?,?,?)", (key, fingerprint, *result))
                self.db.commit()
            except sqlite3.Error:
                self.close()
        return result

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None

    def report(self):
        print(f"[HASH CACHE] {self.hits} reused | {self.reads} freshly read")
        self.close()
