"""Preview-first Recalbox gamelist sync; never read or modify ROM contents."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from retrodb.dreamcast_online import display_name as dreamcast_name

SYSTEMS = {
    "dreamcast": ("dreamcast", "roms/sega/dreamcast", {".gdi", ".chd", ".cdi", ".cue", ".m3u", ".elf"}),
    "ps2": ("playstation-2", "roms/sony/playstation2", {".iso", ".chd", ".cso", ".cue", ".m3u", ".elf", ".bin", ".gz", ".zso"}),
}
DEFAULT_ENV_FILE = Path("/etc/retrodb/retrodb.env")
SERIAL = re.compile(r"^(?:SLUS|SLES|SCES|SCUS|SLPS|SLPM|SCAJ|SCPS|SLKA|SCKA|SCED|SCZS)[_. -]*\d{3}[. -]*\d{2}[ ._-]*", re.I)
REGION = re.compile(r"\s*\((?:USA|Europe|Japan|World|Asia|Australia|Brazil|Korea|France|Germany|Italy|Spain|United Kingdom|Region Unknown)(?:\s*,\s*(?:USA|Europe|Japan|World|Asia|Australia|Brazil|Korea|France|Germany|Italy|Spain|United Kingdom))*\)", re.I)
LANG = re.compile(r"\s*\((?:En|Ja|Fr|De|Es|It|Nl|Pt|Sv|No|Da|Fi|Ko|Zh|Ru)(?:\s*,\s*(?:En|Ja|Fr|De|Es|It|Nl|Pt|Sv|No|Da|Fi|Ko|Zh|Ru))*\)", re.I)
REVISION = re.compile(r"\s*\(Rev(?:ision)?\s+[A-Z0-9]+(?:[.-][A-Z0-9]+)*\)", re.I)
DISC = re.compile(r"\((?:Disc|Disk|CD)\s*\d+(?:\s*of\s*\d+)?\)", re.I)
# These are user preferences, not scraper-supplied identity evidence.
USER_FIELDS = {"favorite", "hidden", "playcount", "lastplayed", "timeplayed", "emulator", "core", "ratio"}
MEDIA_FIELDS = {"image", "box", "logo", "video", "thumbnail", "manual", "map", "marquee", "fanart", "mix", "screenshot", "titleshot"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def local_title(path, system):
    stem = PurePosixPath(path).stem
    if system == "dreamcast":
        return dreamcast_name(PurePosixPath(path).name)
    text = SERIAL.sub("", stem)
    text = REGION.sub("", LANG.sub("", text))
    text = re.sub(r"^(.+?), (The|A|An)(?=\s*(?:[-:(]|$))", r"\2 \1", text, flags=re.I)
    return text.replace("_", " ").strip(" .-_") or stem


def identity(text):
    # Compare game names, not disc/region/network labels or punctuation.
    text = SERIAL.sub("", text or "")
    text = REGION.sub("", LANG.sub("", text))
    text = DISC.sub("", text)
    # Explicit dump revision tags are not a different game title. Keep them
    # in the displayed title, but do not discard game-level media over them.
    text = REVISION.sub("", text)
    text = re.sub(r"\s*\((?:DreamPi|DCNet|Flycast|English|DC Now)\)", "", text, flags=re.I)
    text = re.sub(r"^(.+?), (The|A|An)(?=\s*(?:[-:(]|$))", r"\2 \1", text.strip(), flags=re.I)
    return "".join(c for c in text.casefold() if c.isalnum())


def relative(value):
    raw = value.removeprefix("./")
    p = PurePosixPath(raw)
    if not raw or p.is_absolute() or any(x in ("", ".", "..") for x in raw.split("/")) or "\\" in raw or ":" in raw:
        raise ValueError("Unsafe gamelist path: " + value)
    return p.as_posix()


def live_file(root, value):
    path = root / relative(value)
    if any((root / Path(*Path(value).parts[:i])).is_symlink() for i in range(1, len(Path(value).parts)+1)):
        return False
    return path.is_file() and path.resolve().is_relative_to(root.resolve())


def catalogue(system, env_file=DEFAULT_ENV_FILE):
    """Read titles under the database service identity, not the NAS writer."""
    if os.geteuid() == 0:
        # The manager needs root to access the protected NAS mount and export
        # folder. PostgreSQL uses peer auth, so only the DB reader changes UID.
        command = ["/usr/sbin/runuser", "-u", "retrodb", "--", "/usr/bin/env",
                   f"PYTHONPATH={Path(__file__).resolve().parents[1]}", sys.executable,
                   "-m", "retrodb.recalbox_sync", "catalogue",
                   "--system", system, "--env-file", str(env_file)]
        result = subprocess.run(command, stdout=subprocess.PIPE, text=True, cwd="/")
        if result.returncode:
            raise ValueError("Catalogue read failed as retrodb service user; no gamelist written")
        titles = json.loads(result.stdout)
        if not isinstance(titles, dict) or not titles or not all(
            isinstance(path, str) and isinstance(title, str) for path, title in titles.items()
        ):
            raise ValueError("Invalid or empty catalogue from service user")
        return titles
    return _catalogue(system, env_file)


def _catalogue(system, env_file):
    # Import deployment dependencies only for DB access; pure planner is testable.
    from retrodb.cli import load_environment_file
    load_environment_file(env_file)
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    from retrodb.database import get_engine
    from retrodb.models import CollectionSource, LibraryItem, Platform
    from retrodb.web_ui import gamedb_title
    slug, prefix, types = SYSTEMS[system]
    result = {}
    with Session(get_engine()) as session:
        items = session.scalars(select(LibraryItem).join(Platform, Platform.id == LibraryItem.platform_id)
            .join(CollectionSource, CollectionSource.id == LibraryItem.source_id)
            .where(Platform.slug == slug, CollectionSource.slug == "retronas", LibraryItem.is_missing.is_(False))).all()
        for item in items:
            if not item.relative_path.startswith(prefix + "/"):
                continue
            path = relative(item.relative_path[len(prefix)+1:])
            if PurePosixPath(path).suffix.lower() not in types:
                continue
            matched = item.ra_match_status == "matched" and bool(item.ra_game_id)
            # A suggested RA title is not a verified identity.
            official = (item.ra_game_title or "") if matched else ""
            if system == "dreamcast":
                title = dreamcast_name(item.filename, official, item.dreamcast_reference)
            else:
                title = gamedb_title(item, slug) or official or local_title(path, system)
                title = SERIAL.sub("", title).strip(" .-_")
                # Retain explicit disc/edition qualifiers carried by the filename.
                for qualifier in DISC.findall(PurePosixPath(path).stem):
                    if qualifier.casefold() not in title.casefold():
                        title += " " + qualifier
                # Do not collapse collector-labelled patches into the retail game.
                if re.search(r"\b(?:patch(?:ed)?|hack|translation|prototype|beta|demo|modded)\b", PurePosixPath(path).stem, re.I):
                    title = local_title(path, system)
            result[path] = title or local_title(path, system)
    if not result:
        raise ValueError("No active catalogue entries; audit the system first")
    return result


def set_text(game, tag, value):
    field = game.find(tag)
    if field is None:
        field = ET.SubElement(game, tag)
    field.text = value


def same_live_file(root, first, second):
    # CIFS can resolve differently cased names to one file. Verify via stat,
    # not contents, and never collapse independently indexed case variants.
    try:
        return (root / relative(first)).samefile(root / relative(second))
    except OSError:
        return False


def accepted_identities(path, title, system):
    return {identity(title), identity(local_title(path, system)), identity(PurePosixPath(path).stem)}


def reconcile_case_aliases(tree, index, titles, system, exists, same_file, counts, review):
    indexed = defaultdict(list)
    for path in titles:
        indexed[path.casefold()].append(path)
    for alias in sorted(index):
        if alias in titles:
            continue
        candidates = indexed.get(alias.casefold(), [])
        if len(candidates) != 1:
            continue
        canonical = candidates[0]
        if not exists(canonical) or not same_file(alias, canonical):
            review.append("Unverified case variant retained: " + alias)
            continue
        stale = index.pop(alias)
        if canonical not in index:
            prefix = "./" if stale.findtext("path", "").startswith("./") else ""
            set_text(stale, "path", prefix + canonical)
            index[canonical] = stale
            counts["case_paths_corrected"] += 1
        else:
            keep = index[canonical]
            accepted = accepted_identities(canonical, titles[canonical], system)
            # Carry over missing user preferences; keep canonical values when
            # they conflict. Never transfer scrape fields from a wrong game.
            good_names = (identity(keep.findtext("name", "")) in accepted
                          and identity(stale.findtext("name", "")) in accepted)
            for child in stale:
                if child.tag not in USER_FIELDS and not (good_names and child.tag in MEDIA_FIELDS):
                    continue
                existing = keep.find(child.tag)
                if existing is None:
                    keep.append(deepcopy(child))
                elif not existing.text and child.text:
                    existing.text = child.text
                elif child.tag in USER_FIELDS and child.text and existing.text != child.text:
                    review.append(f"Conflicting {child.tag}; canonical value kept: {canonical}")
            tree.remove(stale)
            counts["case_duplicates_removed"] += 1
        review.append(f"Verified case alias: {alias} -> {canonical}")


def plan(root, system, original, titles, exists=None, same_file=None):
    exists = exists or (lambda path: live_file(root, path))
    same_file = same_file or (lambda first, second: same_live_file(root, first, second))
    if not any(exists(path) for path in titles):
        raise ValueError("No indexed games reachable; refusing to generate a catalogue")
    tree = ET.fromstring(original) if original else ET.Element("gameList")
    if tree.tag != "gameList":
        raise ValueError("Unexpected gamelist XML root")
    types = SYSTEMS[system][2]
    index = {}
    counts = Counter()
    review = []
    for game in list(tree.findall("game")):
        path = relative(game.findtext("path", ""))
        suffix = PurePosixPath(path).suffix.lower()
        if system == "dreamcast" and suffix in {".bin", ".iso", ".raw"}:
            tree.remove(game)
            counts["excluded_tracks"] += 1
            continue
        if suffix not in types:
            review.append("Unsupported existing path retained: " + path)
            continue
        if path in index:
            raise ValueError("Duplicate exact game path; review before syncing: " + path)
        if not exists(path):
            # Do not silently discard metadata for moved/temporarily inaccessible ROMs.
            review.append("Existing path not found; retained: " + path)
            continue
        index[path] = game

    reconcile_case_aliases(tree, index, titles, system, exists, same_file, counts, review)

    for path, title in sorted(titles.items()):
        if not exists(path):
            review.append("Indexed path not found; skipped: " + path)
            continue
        if path not in index:
            if any(old.casefold() == path.casefold() for old in index):
                review.append("Case-variant existing path; not adding duplicate: " + path)
                continue
            game = ET.SubElement(tree, "game")
            set_text(game, "path", path)
            set_text(game, "name", title)
            index[path] = game
            counts["added"] += 1

    for path, game in index.items():
        if path not in titles:
            counts["unindexed"] += 1
            review.append("Unindexed playable path retained: " + path)
        title = titles.get(path, local_title(path, system))
        previous = game.findtext("name", "")
        accepted = accepted_identities(path, title, system)
        if previous and identity(previous) not in accepted:
            # No claim that an alias/translation is wrong; ambiguous associations
            # are deliberately discarded from the export, not from the media disk.
            if any(c.tag not in USER_FIELDS | {"path", "name"} for c in game):
                review.append(f"Unconfirmed scraped identity: {previous} -> {title} [{path}]")
                counts["metadata_reset"] += 1
                for child in list(game):
                    if child.tag not in USER_FIELDS | {"path", "name"}:
                        game.remove(child)
                game.attrib.clear()
        # Descriptor checksums are not Dreamcast disc identities. Never export
        # them as a hint to later scrapers, even if the displayed title agreed.
        if system == "dreamcast" and PurePosixPath(path).suffix.lower() == ".gdi":
            for tag in ("hash", "md5"):
                for child in game.findall(tag):
                    game.remove(child)
                    counts["descriptor_hashes_removed"] += 1
        if previous != title:
            set_text(game, "name", title)
            counts["renamed"] += 1
        if not any(game.findtext(tag) for tag in MEDIA_FIELDS):
            counts["without_art"] += 1

    counts["games"] = len(tree.findall("game"))
    data = ET.tostring(tree, encoding="utf-8", xml_declaration=True)
    # Avoid rewriting unchanged metadata merely due to XML formatting.
    if original and ET.tostring(ET.fromstring(original), encoding="utf-8", xml_declaration=True) == data:
        data = original
    return data, dict(counts), review


def system_root(mount, system):
    if not os.path.ismount(mount):
        raise ValueError("RetroNAS mount unavailable")
    root = mount / SYSTEMS[system][1]
    if not root.is_dir() or root.resolve() != root.absolute():
        raise ValueError("Unsafe or unavailable system directory")
    return root


def read_existing(root):
    path = root / "gamelist.xml"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("Unsafe gamelist.xml")
    return path.read_bytes() if path.exists() else b""


def write_exclusive(path, data):
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def preview(mount, system, folder, env_file=DEFAULT_ENV_FILE):
    root = system_root(mount, system)
    original = read_existing(root)
    data, counts, review = plan(root, system, original, catalogue(system, env_file))
    previous = sorted(folder.parent.glob(system + "-*/applied.json"), reverse=True)
    drift = None
    if previous:
        try:
            drift = json.loads(previous[0].read_text())["sha256"] != digest(original)
        except (OSError, ValueError, KeyError):
            print("[WARN] Previous sync manifest unreadable")
        if drift:
            print("[INFO] Live gamelist bytes differ from last applied export (may include formatting changes).")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    write_exclusive(folder / "proposed.xml", data)
    manifest = {"system": system, "before": digest(original), "after": digest(data),
                "existed": (root / "gamelist.xml").exists(), "changed_since_last_export": drift,
                "counts": counts, "review": review}
    write_exclusive(folder / "plan.json", json.dumps(manifest, indent=2).encode())
    print("[PREVIEW]", system, json.dumps(counts))
    for line in review[:20]:
        print("[REVIEW]", line)
    if len(review) > 20:
        print(f"[INFO] {len(review)-20} additional review entries in plan.json")
    print("[READY]", folder)
    print("[INFO] No NAS writes, no artwork downloads, no ROM hashing.")
    return manifest


def apply(mount, system, folder, env_file=DEFAULT_ENV_FILE):
    root = system_root(mount, system)
    manifest = json.loads((folder / "plan.json").read_text())
    data = (folder / "proposed.xml").read_bytes()
    if manifest["system"] != system or digest(data) != manifest["after"]:
        raise ValueError("Invalid or modified preview")
    original = read_existing(root)
    if digest(original) != manifest["before"] or (root / "gamelist.xml").exists() != manifest["existed"]:
        raise ValueError("Live gamelist changed since preview; stop Recalbox and preview again")
    if original == data:
        print("[OK] No changes required")
        return
    # Recompute against current DB and file existence on writable mount; apply
    # only exactly the content previewed, not a new unapproved proposal.
    again, _, _ = plan(root, system, original, catalogue(system, env_file))
    if again != data:
        raise ValueError("Catalogue or collection changed since preview; retry")
    write_exclusive(folder / "original.xml", original)
    target = root / "gamelist.xml"
    fd, filename = tempfile.mkstemp(prefix=".retrodb-gamelist-", dir=root)
    temporary = Path(filename)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if read_existing(root) != original or target.exists() != manifest["existed"]:
            raise ValueError("Live gamelist changed while staging; retry")
        os.replace(temporary, target)
        if read_existing(root) != data:
            raise ValueError("Published gamelist verification failed; backup retained")
        write_exclusive(folder / "applied.json", json.dumps({"sha256": digest(data)}).encode())
    finally:
        if temporary.exists():
            temporary.unlink()
    print("[OK] Gamelist updated; original backup:", folder / "original.xml")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("preview", "apply", "catalogue"))
    parser.add_argument("--system", choices=SYSTEMS, required=True)
    parser.add_argument("--mount", type=Path)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV_FILE)
    args = parser.parse_args()
    if args.operation != "catalogue" and (args.mount is None or args.folder is None):
        parser.error("--mount and --folder are required for preview/apply")
    try:
        if args.operation == "catalogue":
            if os.geteuid() == 0:
                raise ValueError("Catalogue worker must run as the retrodb service user")
            print(json.dumps(_catalogue(args.system, args.env_file)))
        else:
            (preview if args.operation == "preview" else apply)(
                args.mount, args.system, args.folder, args.env_file)
    except (ValueError, OSError) as exc:
        print(f"[STOP] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
