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

def release_index():
    """Cache public MobCat table; match only exact executable checksums."""
    from html.parser import HTMLParser
    import time
    path = CACHE / "releases.json"
    try:
        if time.time() - path.stat().st_mtime < 7 * 86400:
            return json.loads(path.read_text())
    except (OSError, ValueError):
        pass
    class Table(HTMLParser):
        def __init__(self):
            super().__init__()
            self.rows = []
            self.row = None
            self.cell = None
        def handle_starttag(self, tag, attrs):
            if tag == "tr":
                self.row = []
            elif tag == "td" and self.row is not None:
                self.cell = []
        def handle_data(self, data):
            if self.cell is not None:
                self.cell.append(data)
        def handle_endtag(self, tag):
            if tag == "td" and self.cell is not None:
                self.row.append(" ".join(" ".join(self.cell).split()))
                self.cell = None
            elif tag == "tr" and self.row is not None:
                self.rows.append(self.row)
                self.row = None
    try:
        response = httpx.get(MOB, timeout=45, follow_redirects=True)
        response.raise_for_status()
        parser = Table()
        parser.feed(response.text)
        result = {}
        for row in parser.rows:
            if len(row) != 12 or not re.fullmatch(r"[0-9A-Fa-f]{8}", row[1]):
                continue
            digest = re.search(r"\b[0-9A-Fa-f]{32}\b", row[11])
            region = re.search(r"\((USA|Europe|Japan|World|Asia|Australia|Germany|France|Spain|Italy|Korea|Brazil|Canada)(?:,\s*(?:USA|Europe|Japan|World|Asia|Australia|Germany|France|Spain|Italy|Korea|Brazil|Canada))*\)", row[4], re.I)
            if digest and region:
                key = digest[0].upper()
                value = {"id": row[1].upper(), "region": region[0][1:-1], "publisher": row[6]}
                if key in result and result[key] != value:
                    result[key] = {}
                else:
                    result[key] = value
        if len(result) < 100:
            raise ValueError("Unexpected MobCat table format")
        CACHE.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(result))
        temp.replace(path)
        return result
    except (httpx.HTTPError, OSError, ValueError) as exc:
        print("[WARN] MobCat release cache:", type(exc).__name__)
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return {}
