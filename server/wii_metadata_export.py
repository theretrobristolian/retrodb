#!/usr/bin/env python3
"""Export portable EmulationStation metadata without modifying the ROM share.

A supplied existing gamelist can be merged offline; all existing metadata
except verified game names is preserved. No Recalbox connection is needed.
"""
import argparse
import csv
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET
import os
import tempfile

def export(audit, output, existing=None):
    if existing and output.resolve() == existing.resolve():
        raise ValueError("Choose a separate output file; original metadata is preserved")
    if output.exists():
        raise FileExistsError("Choose a new output path")
    root = ET.parse(existing).getroot() if existing else ET.Element("gameList")
    if root.tag != "gameList":
        raise ValueError("Expected EmulationStation gameList XML")
    index = {}
    for game in root.findall("game"):
        key = (game.findtext("path") or "").removeprefix("./")
        if key in index:
            raise ValueError("Duplicate existing game path: " + key)
        index[key] = game
    count = 0
    seen = set()
    with audit.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            if row.get("header_status") != "VERIFIED" or row.get("status") == "REVIEW":
                continue
            title = row.get("canonical_title") or ""
            if not title:
                continue
            path = PurePosixPath(row["relative_path"])
            if path.is_absolute() or ".." in path.parts or len(path.parts) != 2 or path.suffix.lower() not in (".wbfs", ".iso"):
                raise ValueError("Unsafe audit path")
            key = path.as_posix()
            if key in seen:
                raise ValueError("Duplicate audit path")
            seen.add(key)
            game = index.get(key)
            if game is None:
                game = ET.SubElement(root, "game")
                ET.SubElement(game, "path").text = "./" + key
            name = game.find("name")
            if name is None:
                name = ET.SubElement(game, "name")
            name.text = title
            count += 1
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as handle:
        ET.ElementTree(root).write(handle, encoding="utf-8", xml_declaration=True)
    print(f"[OK] {count} verified GameTDB titles exported to {output}")
    print("[INFO] Original images and gamelist unchanged. Paths are relative to Wii ROM root.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--existing", type=Path)
    args = parser.parse_args()
    export(args.audit, args.output, args.existing)

if __name__ == "__main__":
    main()
