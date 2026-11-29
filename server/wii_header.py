"""Read Wii identity from ISO or single-disc WBFS without modifying images."""
from pathlib import Path
import re
ID = re.compile(r"^[A-Z0-9]{6}$")

WII_MAGIC = bytes.fromhex("5d1c9ea3")


def disc_id(path: Path) -> str:
    if path.is_symlink() or not path.is_file() or path.suffix.lower() not in (".iso", ".wbfs"):
        raise ValueError("Not a regular ISO or WBFS")
    size = path.stat().st_size
    if size < 0x20:
        raise ValueError("Image too small for a Wii header")
    with path.open("rb") as handle:
        header = handle.read(0x20)
        if path.suffix.lower() == ".wbfs":
            if header[:4] != b"WBFS" or not 9 <= header[8] <= 16 or not header[8] <= header[9] <= 31:
                raise ValueError("Invalid WBFS header")
            sector = 1 << header[8]
            # Standard single-game WBFS: exactly one occupied disc-table entry.
            handle.seek(12)
            table = handle.read(sector - 12)
            occupied = [i for i, value in enumerate(table) if value]
            if len(occupied) != 1:
                raise ValueError("WBFS must contain exactly one disc")
            if occupied[0] != 0:
                raise ValueError("Nonstandard WBFS disc slot; manual review required")
            offset = sector
            if offset + 0x20 > size:
                raise ValueError("WBFS disc header outside file")
            handle.seek(offset)
            header = handle.read(0x20)
    try:
        name = header[:6].decode("ascii")
    except UnicodeDecodeError:
        raise ValueError("Invalid Wii disc ID encoding") from None
    if not ID.fullmatch(name) or header[0x18:0x1c] != WII_MAGIC:
        raise ValueError("Invalid Wii disc ID or Wii magic")
    return name

