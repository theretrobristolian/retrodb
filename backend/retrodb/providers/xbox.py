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
    """Read the public MobCat SQLite catalogue, not its presentation HTML."""
    import sqlite3
    import tempfile
    import time
    path = CACHE / "releases-v2.json"
    try:
        if time.time() - path.stat().st_mtime < 7 * 86400:
            return json.loads(path.read_text())
    except (OSError, ValueError):
        pass
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        response = httpx.get(MOB + "titleIDs.db", timeout=60, follow_redirects=True)
        response.raise_for_status()
        if not response.content.startswith(b"SQLite format 3\x00") or len(response.content) > 64 * 1024**2:
            raise ValueError("Invalid MobCat database")
        with tempfile.TemporaryDirectory() as work:
            dbpath = Path(work) / "titles.db"
            dbpath.write_bytes(response.content)
            with sqlite3.connect(dbpath.as_uri() + "?mode=ro&immutable=1", uri=True) as db:
                db.row_factory = sqlite3.Row
                cursor = db.execute("SELECT * FROM TitleIDs")
                columns = [x[0] for x in cursor.description]
                print("[INFO] MobCat columns:", ", ".join(columns))
                result = {}
                for row in cursor:
                    fields = {re.sub(r"[^a-z0-9]", "", k.lower()): str(row[k] or "").strip() for k in columns}
                    ident = fields.get("titleid", "").upper().removeprefix("0X")
                    if not re.fullmatch(r"[0-9A-F]{8}", ident):
                        continue
                    digest = next((v.upper() for k,v in fields.items() if "md5" in k and "iso" not in k and re.fullmatch(r"[0-9a-fA-F]{32}", v)), "")
                    if not digest:
                        continue
                    # Prefer a named Redump field, otherwise look for an explicit region suffix.
                    title = next((v for k,v in fields.items() if "redump" in k and ("name" in k or "title" in k) and v), "")
                    if not title:
                        title = next((v for v in fields.values() if re.search(r"\((?:USA|Europe|Japan|World|Asia|Australia|Germany|France|Spain|Italy|Korea|Brazil|Canada)(?:, [^()]*)?\)", v)), "")
                    region_match = re.search(r"\((?:USA|Europe|Japan|World|Asia|Australia|Germany|France|Spain|Italy|Korea|Brazil|Canada)(?:, [^()]*)?\)", title)
                    region = region_match[0][1:-1] if region_match else ""
                    value = {"id": ident, "region": region, "publisher": fields.get("publisher", ""), "canonical": title if region else ""}
                    if digest in result and result[digest] != value:
                        result[digest] = {}
                    else:
                        result[digest] = value
        if len(result) < 100:
            raise ValueError("Unexpected MobCat schema or missing XBE hashes")
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(result))
        temp.replace(path)
        print(f"[OK] MobCat: {len(result)} executable hashes indexed")
        return result
    except (httpx.HTTPError, OSError, ValueError, sqlite3.Error) as exc:
        print("[WARN] MobCat release cache:", str(exc))
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return {}
