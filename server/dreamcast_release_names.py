"""Naming evidence from RA catalogue and registered hash descriptions, not full dump verification."""
import json
import re
import subprocess
from pathlib import Path

HASH = re.compile(r"\b[0-9a-fA-F]{32}\b")
CACHE = Path("/var/cache/retrodb/providers/retroachievements")
SPECIAL = re.compile(r"\b(?:patch|patched|dc[ -]?net|dc[ -]?now|dream[ -]?pi|flycast|hack|translation|translated|prototype|beta|demo|homebrew|unlicensed|trainer|modified)\b|\[(?:b|h|t|f|o)[^\]]*\]", re.I)
REGION = re.compile(r"\((?:USA|Europe|Japan|World|Asia|Australia|Brazil|France|Germany|Spain|Italy|Korea|United Kingdom)(?:,\s*(?:USA|Europe|Japan|World|Asia|Australia|Brazil|France|Germany|Spain|Italy|Korea|United Kingdom))*\)", re.I)

class ReleaseNames:
    def __init__(self, catalogue=CACHE/"dreamcast.json", descriptions=CACHE/"games",
                 hasher=Path("/opt/retrodb-tools/RAHasher")):
        self.descriptions = descriptions
        self.hasher = hasher
        self.lookup = {}
        if catalogue.is_file():
            games = json.loads(catalogue.read_text(encoding="utf-8"))
            for game in games:
                if int(game.get("ConsoleID", 40)) != 40:
                    continue
                for h in game.get("Hashes", []):
                    if isinstance(h, str) and HASH.fullmatch(h):
                        self.lookup.setdefault(h.lower(), set()).add(int(game["ID"]))

    def identify(self, image):
        if not self.lookup or not self.hasher.is_file():
            return "", None
        try:
            result = subprocess.run([str(self.hasher), "40", str(image)],
                                    capture_output=True, text=True, timeout=180)
            hashes = {h.lower() for h in HASH.findall(result.stdout)}
            if result.returncode or len(hashes) != 1:
                return "", None
            h = hashes.pop()
            ids = self.lookup.get(h, set())
            return h, next(iter(ids)) if len(ids) == 1 else None
        except (OSError, subprocess.TimeoutExpired):
            return "", None

    def resolve(self, image, fallback):
        # A patched image may share the same RA hash as an original.
        # Do not erase meaningful evidence from the existing filename.
        if SPECIAL.search(image.stem) or SPECIAL.search(fallback):
            return fallback, "Special release name preserved", "", None
        h, gid = self.identify(image)
        if gid is None:
            return fallback, "No unique registered RA hash; filename naming", h, gid
        try:
            entries = json.loads((self.descriptions/f"{gid}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return fallback, "Registered hash; release metadata not cached", h, gid
        if not isinstance(entries, list):
            return fallback, "Registered hash; invalid release metadata", h, gid
        names = set()
        for entry in entries:
            if not isinstance(entry, dict) or str(entry.get("MD5") or entry.get("Hash") or "").lower() != h:
                continue
            name = str(entry.get("Name") or entry.get("Description") or "").strip()
            if name:
                names.add(name)
        if len(names) != 1:
            return fallback, "Registered hash; release description missing or ambiguous", h, gid
        name = names.pop()
        # Keep canonical region, disc and revision syntax. Reject arbitrary
        # descriptions, unsafe filenames and a conflicting local region.
        region = REGION.search(name)
        current = REGION.search(fallback)
        if not region or (current and current.group().casefold() != region.group().casefold()):
            return fallback, "Registered hash; region absent or differs", h, gid
        if SPECIAL.search(name) or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or len(name) > 180 or name.endswith((".", " ")):
            return fallback, "Registered hash; description needs review", h, gid
        disc = re.search(r"\(Disc\s+\d+[^)]*\)", fallback, re.I)
        if disc and disc.group().casefold() not in name.casefold():
            return fallback, "Registered hash; disc qualifier differs", h, gid
        # RA descriptions establish a registered hash identity, not a full
        # Redump track match. Preserve explicit local revisions if different.
        revision = re.search(r"\(Rev[^)]*\)", fallback, re.I)
        if revision and revision.group().casefold() not in name.casefold():
            return fallback, "Registered hash; existing revision differs", h, gid
        return name, "Unique registered RA release description (not full dump verification)", h, gid
