"""Read-only, cached matching against the community Dreamcast Live register."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import subprocess

from dreamcast_patch_reference import chd_info, digest_stream, gdi_layout
from rom_hash_cache import signature

REGISTER = Path(__file__).resolve().parents[1] / "docs/dreamcast-live-reference.json"
CACHE = Path("/var/cache/retrodb/dreamcast-reference")
# Release-region hints documented in the Dreamcast online catalogue; English
# menu translations are still Japanese releases. Do not infer from language.
REGIONS = {
    "Aero Dancing FSD": "Japan", "Aero Dancing iSD": "Japan",
    "Daytona USA 2001": "Japan", "Dee Dee Planet": "Japan",
    "Golf Shiyouyo 2": "Japan", "Hundred Swords": "Japan",
    "Internet Game Pack": "USA", "PBA Tour Bowling 2001": "USA",
    "Rune Jade": "Japan", "Sega Tetris": "Japan", "Culdcept II": "Japan",
}
GEOMETRY = ("number", "lba", "type", "sector_size", "offset", "size_bytes")


def geometry(tracks):
    return tuple(tuple(t[k] for k in GEOMETRY) for t in tracks)


def fingerprint(members):
    return repr([(p.name, signature(p.stat())) for p in members])


def unique(records):
    return records[0] if len(records) == 1 else None


class ReferenceMatcher:
    def __init__(self, root, register=REGISTER, cache_dir=CACHE, force=False, chdman=None):
        self.root = Path(root).resolve()
        self.force = force
        self.tool = shutil.which("chdman") if chdman is None else chdman
        self.db = None
        self.hits = self.checked = self.matched = self.errors = 0
        raw = Path(register).read_bytes()
        data = json.loads(raw)
        if data.get("schema_version") != 1:
            raise ValueError("Unsupported Dreamcast Live reference schema")
        self.version = hashlib.sha256(raw).hexdigest()
        self.gdi, self.cdi, self.chd = {}, {}, {}
        self.boot_members = {}
        for a in data["archives"]:
            # Unknown-source entries remain in the register for review, never
            # asserted as Dreamcast Live releases by the automatic matcher.
            if not a.get("source") or a.get("modification") not in {"network", "translation", "mod", "utility"}:
                continue
            title = a["title"]
            meta = dict(archive=a["archive"], title=title, variant=a["variant"],
                        modification=a["modification"], region=REGIONS.get(title, ""))
            # Only a single GDI and a single explicitly registered boot file
            # in its directory can establish ancillary-file identity.
            gdis = [i for i in a["images"] if i["format"] == "gdi"]
            if len(gdis) == 1 and gdis[0].get("name"):
                folder = PurePosixPath(gdis[0]["name"]).parent
                boot = [m for m in a.get("members", [])
                        if PurePosixPath(m["name"]).parent == folder
                        and PurePosixPath(m["name"]).name.casefold() == "ip.bin"]
                if (len(boot) == 1 and boot[0].get("size_bytes") == 32768
                        and re.fullmatch(r"[0-9a-f]{64}", boot[0].get("sha256", ""))):
                    self.boot_members[a["archive"]] = boot[0]
            for image in a["images"]:
                def add(index, key, method):
                    entry = dict(meta, method=method)
                    group = index.setdefault(key, [])
                    if entry not in group:
                        group.append(entry)
                if image["format"] == "gdi":
                    add(self.gdi, (geometry(image["tracks"]), image["layout_sha256"]), "GDI_TRACKS")
                    if image.get("reference_chd"):
                        chd = image["reference_chd"]
                        add(self.chd, (chd["sha1"], chd["data_sha1"]), "CHD_VERIFIED")
                elif image["format"] == "cdi":
                    add(self.cdi, (image["size_bytes"], image["sha256"]), "CDI_SHA256")
        self.layouts = {key[0] for key in self.gdi}
        self.cdi_sizes = {key[0] for key in self.cdi}
        try:
            cache_dir = Path(cache_dir)
            cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            key = hashlib.sha256(str(self.root).encode()).hexdigest()[:24]
            self.db = sqlite3.connect(cache_dir / ("reference-v1-" + key + ".sqlite"), timeout=5)
            self.db.execute("CREATE TABLE IF NOT EXISTS matches (path TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, catalogue TEXT NOT NULL, result TEXT NOT NULL)")
        except (OSError, sqlite3.Error):
            self.close()

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None

    def match(self, path, members):
        path = Path(path)
        members = list(members)
        if any(p.is_symlink() or not p.resolve().is_relative_to(self.root) for p in members):
            raise ValueError("Unsafe reference candidate")
        if path.suffix.lower() == ".chd" and not self.tool:
            return None  # Don't cache missing tooling.
        before = fingerprint(members)
        key = path.relative_to(self.root).as_posix()
        if self.db is not None and not self.force:
            try:
                row = self.db.execute("SELECT result FROM matches WHERE path=? AND fingerprint=? AND catalogue=?",
                                      (key, before, self.version)).fetchone()
                if row and fingerprint(members) == before:
                    result = json.loads(row[0])
                    self.hits += 1
                    self.matched += bool(result)
                    return result
            except (sqlite3.Error, ValueError):
                self.close()
        self.checked += 1
        fmt = path.suffix.lower()
        result = None
        if fmt == ".gdi":
            # Geometry-only pass: no reads of track contents unless sizes and
            # ordered layout could match a known reference.
            sizes = {p: {"size_bytes": p.stat().st_size, "md5": "", "sha256": ""} for p in members[1:]}
            layout = geometry(gdi_layout(path, sizes)["tracks"])
            if layout in self.layouts:
                hashes = {}
                for p in members[1:]:
                    with p.open("rb") as f:
                        hashes[p] = digest_stream(f)
                exact = gdi_layout(path, hashes)
                result = unique(self.gdi.get((layout, exact["layout_sha256"]), []))
        elif fmt == ".cdi" and path.stat().st_size in self.cdi_sizes:
            with path.open("rb") as f:
                h = digest_stream(f)
            result = unique(self.cdi.get((h["size_bytes"], h["sha256"]), []))
        elif fmt == ".chd":
            info = chd_info(self.tool, path)
            candidate = unique(self.chd.get((info["sha1"], info["data_sha1"]), []))
            if candidate:
                # Header hashes alone are not proof of intact image contents.
                subprocess.run([self.tool, "verify", "-i", str(path)], capture_output=True,
                               check=True, timeout=1800)
                result = candidate
        if fingerprint(members) != before:
            raise ValueError("Reference candidate changed during scan")
        if self.db is not None:
            try:
                self.db.execute("INSERT OR REPLACE INTO matches VALUES (?,?,?,?)",
                                (key, before, self.version, json.dumps(result)))
                self.db.commit()
            except sqlite3.Error:
                self.close()
        self.matched += bool(result)
        return result

    def verified_ancillary(self, match, descriptor, extras):
        """Allow only a byte-exact, registered standalone IP.BIN beside a GDI."""
        expected = self.boot_members.get(match["archive"]) if match and match["method"] == "GDI_TRACKS" else None
        if not expected or len(extras) != 1:
            raise ValueError("Folder contains other files or images; leave untouched")
        p = extras[0]
        if (p.name.casefold() != "ip.bin" or p.parent != descriptor.parent
                or p.is_symlink() or not p.is_file()
                or not p.resolve().is_relative_to(self.root)):
            raise ValueError("Folder contains unverified extra file: " + p.name)
        before = signature(p.stat())
        if before[0] != expected["size_bytes"]:
            raise ValueError("IP.BIN size does not match Dreamcast Live reference")
        with p.open("rb") as f:
            actual = digest_stream(f)
        if signature(p.stat()) != before or actual["sha256"] != expected["sha256"]:
            raise ValueError("IP.BIN SHA-256 does not match Dreamcast Live reference or file changed")
        return [p]

    def report(self):
        print(f"[DREAMCAST LIVE] {self.matched} exact matches | {self.hits} cached | {self.checked} checked | {self.errors} review")
        if not self.tool:
            print("[WARN] chdman missing; CHD reference verification skipped (install mame-tools)")
        self.close()
