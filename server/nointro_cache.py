#!/usr/bin/env python3
"""Download public No-Intro-derived DAT metadata, never ROMs."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

SYSTEMS = {
    "gameboy": ("Nintendo - Game Boy", ".gb"),
    "gameboycolor": ("Nintendo - Game Boy Color", ".gbc"),
    "gameboyadvance": ("Nintendo - Game Boy Advance", ".gba"),
    "sg1000": ("Sega - SG-1000", (".sg", ".sf")),
    "sega32x": ("Sega - 32X", ".32x"),
    "gamegear": ("Sega - Game Gear", ".gg"),
    "mastersystem": ("Sega - Master System - Mark III", ".sms"),
}
DISC_SYSTEMS = {
    "playstation": ("Sony - PlayStation", ".bin"),
    "playstation-2": ("Sony - PlayStation 2", (".iso", ".bin")),
    "playstation-3": ("Sony - PlayStation 3", ".iso"),
    "playstation-portable": ("Sony - PlayStation Portable", ".iso"),
    "megacd": ("Sega - Mega-CD - Sega CD", ".bin"),
    "saturn": ("Sega - Saturn", ".bin"),
    "dreamcast": ("Sega - Dreamcast", ".bin"),
    "gamecube": ("Nintendo - GameCube", ".iso"),
    "wii": ("Nintendo - Wii", ".iso"),
    "xbox": ("Microsoft - Xbox", ".iso"),
}
SYSTEMS.update(DISC_SYSTEMS)
BASE = "https://raw.githubusercontent.com/libretro/libretro-database/master/metadat/"
CACHE = Path("/var/cache/retrodb/providers/nointro")
MAX_BYTES = 64 * 1024 * 1024
WEEK = 7 * 86400

def atomic(path, content):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".dat-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def convert(raw, system):
    label, suffix = SYSTEMS[system]
    suffixes = (suffix,) if isinstance(suffix, str) else suffix
    data = raw.decode("utf-8-sig")
    header = re.search(r'clrmamepro\s*\(\s*name\s+"([^"]+)"', data)
    if not header or header.group(1) != label:
        raise ValueError("unexpected DAT header")
    root = ET.Element("datafile")
    hdr = ET.SubElement(root, "header")
    ET.SubElement(hdr, "name").text = label
    ET.SubElement(hdr, "description").text = label + (" (Libretro Redump snapshot)" if system in DISC_SYSTEMS else " (Libretro No-Intro snapshot)")
    version = re.search(r'version\s+"([^"]+)"', data)
    ET.SubElement(hdr, "version").text = version.group(1) if version else "unknown"
    count = 0
    # The upstream format has one ROM declaration per line. Use the ROM
    # filename (not the game display name, which may omit release qualifiers).
    for line in data.splitlines():
        match = re.match(r'\s*rom\s*\(\s*name\s+"([^"]+)"\s+size\s+(\d+)\s+crc\s+([0-9a-fA-F]{8})\s+md5\s+([0-9a-fA-F]{32})\s+sha1\s+([0-9a-fA-F]{40})(?:\s+serial\s+"[^"]*")?\s*\)\s*$', line)
        if not match:
            continue
        filename, size, crc, md5, sha1 = match.groups()
        if not filename.lower().endswith(suffixes) or any(c in filename for c in "/\\") or int(size) <= 0:
            continue
        game = ET.SubElement(root, "game", name=Path(filename).stem)
        ET.SubElement(game, "rom", name=filename, size=size, crc=crc.lower(), md5=md5.lower(), sha1=sha1.lower())
        count += 1
    if count < (20 if system == "sega32x" else 100):
        raise ValueError("DAT unexpectedly incomplete")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), count

def valid(path, system):
    try:
        label, suffix = SYSTEMS[system]
        root = ET.parse(path).getroot()
        name = root.findtext("header/name", "").casefold()
        expected = label.casefold() if system in DISC_SYSTEMS else {"gameboy": "game boy", "gameboycolor": "game boy color", "gameboyadvance": "game boy advance", "gamegear": "game gear", "mastersystem": "master system", "sg1000": "sg-1000", "sega32x": "32x"}[system]
        if expected not in name or (system == "gameboy" and re.search(r"game boy (color|colour|advance)", name)):
            return False
        return any(re.fullmatch(r"[0-9a-fA-F]{32}", r.get("md5", "")) and r.get("name", "").lower().endswith(suffix) for r in root.iter("rom"))
    except (OSError, ET.ParseError):
        return False

def ensure(system, cache=None):
    disc = system in DISC_SYSTEMS
    provider = "Redump" if disc else "No-Intro"
    cache = cache if cache is not None else (CACHE.parent / "redump" if disc else CACHE)
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / (system + ".dat")
    state_path = cache / (system + ".download.json")
    good = valid(path, system)
    try:
        state = json.loads(state_path.read_text())
    except (OSError, ValueError):
        state = {}
    now = time.time()
    # Never overwrite a manually supplied valid DAT.
    if good and not state.get("managed"):
        print("[DAT] Using manually supplied DAT")
        return True
    if good and now - path.stat().st_mtime < WEEK:
        print(f"[DAT] Using cached {provider}-derived Libretro DAT")
        return True
    if now < state.get("retry_after", 0):
        print("[DAT] Download cooldown active: " + str(state.get("reason", "previous failure")))
        print("[DAT] Using cached DAT" if good else "[DAT] Continuing with RA-only audit")
        return good
    url = BASE + ("redump/" if disc else "no-intro/") + quote(SYSTEMS[system][0] + ".dat")
    reason, delay = "unavailable", 3600
    for attempt in range(2):
        try:
            with urlopen(Request(url, headers={"User-Agent": "RetroDB/1.0 (metadata cache)"}), timeout=12) as response:
                raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("DAT exceeds size limit")
            if b"banned by admin" in raw.lower():
                reason, delay = "Provider reports an administrator ban; contact provider", 3 * 86400
                break
            xml, count = convert(raw, system)
            atomic(path, xml)
            atomic(state_path, json.dumps({"managed": True, "source": url, "fetched_at": now}).encode())
            print(f"[DAT] Downloaded and validated {count} {provider}-derived media entries (Libretro)")
            return True
        except HTTPError as exc:
            reason = f"Provider HTTP {exc.code}"
            if exc.code in (401, 403, 429):
                reason += " (access denied or rate limited; no immediate retry)"
                delay = 3 * 86400 if exc.code in (401, 403) else 86400
                break
            if exc.code < 500:
                break
        except (URLError, TimeoutError) as exc:
            reason = "Temporary connection failure: " + str(exc.reason if isinstance(exc, URLError) else exc)
        except (ValueError, OSError) as exc:
            reason = "DAT rejected: " + str(exc)
            break
        if attempt == 0:
            print("[DAT] Temporary failure; retrying once in 3 seconds", flush=True)
            time.sleep(3)
    atomic(state_path, json.dumps({"managed": bool(state.get("managed")), "retry_after": now + delay, "reason": reason}).encode())
    print("[DAT] " + reason)
    print("[DAT] Using last valid cached DAT" if good else "[DAT] Continuing with RetroAchievements-only verification")
    return good

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("system", choices=SYSTEMS)
    args = p.parse_args()
    try:
        ok = ensure(args.system)
    except (OSError, ValueError, TypeError) as exc:
        print("[DAT] Optional metadata unavailable: " + str(exc))
        ok = False
    raise SystemExit(0 if ok else 3)
