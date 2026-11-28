"""Cache original Xbox metadata by title ID; release region by exact XBE hash."""
import hashlib
import json
import re
from pathlib import Path
import httpx

CACHE = Path("/var/cache/retrodb/providers/xbox")
BASE = "https://raw.githubusercontent.com/xemu-project/xdb/main/titles/"
MOB = "https://www.mobcat.zip/XboxIDs/"

def lookup(ident, digest):
    CACHE.mkdir(parents=True, exist_ok=True)
    if not re.fullmatch(r"[0-9A-F]{8}", ident):
        return {}
    prefix = bytes.fromhex(ident[:4]).decode("ascii", errors="replace")
    if not re.fullmatch(r"[A-Z]{2}", prefix):
        return {}
    key = prefix + "/" + str(int(ident[4:], 16)).zfill(3)
    dest = CACHE / (ident + ".json")
    with httpx.Client(timeout=20, follow_redirects=True) as client:
        if not dest.exists():
            response = client.get(BASE + key + "/info.json")
            if response.status_code == 404:
                return {}
            response.raise_for_status()
            data = response.json()
            if str(data.get("title_id", "")).upper() != ident:
                return {}
            temp = dest.with_suffix(".tmp")
            temp.write_text(json.dumps(data), encoding="utf-8")
            temp.replace(dest)
        data = json.loads(dest.read_text(encoding="utf-8"))
        art = CACHE / (ident + ".jpg")
        if not art.exists():
            response = client.get(BASE + key + "/cover_front.jpg")
            if response.status_code == 200 and 8 <= len(response.content) <= 8_000_000 and response.content.startswith(b"\xff\xd8\xff"):
                temp = art.with_suffix(".tmp")
                temp.write_bytes(response.content)
                temp.replace(art)
    return {"title": data.get("name", ""), "artwork": art.name if art.is_file() else "",
            "source": "xemu XDB", "releases": data.get("releases", [])}
