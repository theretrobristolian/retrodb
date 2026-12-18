"""Original-title artwork and release facts for exact Dreamcast Live references.

No RA identity, hash or compatibility is inferred. Only curated source URLs
are fetched and no game images or artwork binaries are distributed in RetroDB.
"""
from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass
import os
from pathlib import Path
import tempfile
import time
from urllib.parse import quote

import httpx

CACHE = Path("/var/cache/retrodb/artwork/dreamcast-reference")
MAX_BYTES = 4_000_000
FAIL_TTL = 3600
LIBRETRO = "https://raw.githubusercontent.com/libretro-thumbnails/Sega_-_Dreamcast/28b140d16f188301ad697e5935c6dbb412a4ceda/Named_Boxarts/"
LIBRETRO_PAGE = "https://github.com/libretro-thumbnails/Sega_-_Dreamcast"
DCL = "https://dreamcastlive.net/"
DCL_UPLOAD = DCL + "wp-content/uploads/"


@dataclass(frozen=True)
class ReleaseArt:
    key: str
    title: str
    region: str
    image: str
    page: str
    developer: str
    publisher: str
    released: str = ""
    libretro: bool = True
    source_label: str = "Dreamcast Live"

    @property
    def url(self):
        return (LIBRETRO + quote(self.image, safe="")) if self.libretro else DCL_UPLOAD + self.image

    @property
    def cover_source(self):
        return "Libretro thumbnails" if self.libretro else "Dreamcast Live"

    @property
    def cover_page(self):
        return LIBRETRO_PAGE if self.libretro else self.page

    @property
    def cover_caption(self):
        return "Original Japanese release artwork" if self.libretro else "Community title artwork (not retail packaging verified)"

    @property
    def extension(self):
        return ".png" if self.libretro else ".jpg"

    @property
    def metadata(self):
        return {key: value for key, value in (
            ("Developer", self.developer), ("Publisher", self.publisher),
            ("Released", self.released)) if value}


# Paths checked against the Libretro Dreamcast Named_Boxarts tree at the
# pinned commit. For non-retail titles use the actual Dreamcast Live game
# page image, explicitly labelled community artwork rather than a box scan.
ART = (
    ReleaseArt("aero-fsd", "Aero Dancing FSD", "Japan",
               "Aero Dancing F - Todoroki Tsubasa no Hatsu Hikou (Japan).png",
               DCL+"aero-dancing-fsd/", "CRI Middleware", "CRI Middleware", "16 November 2000"),
    ReleaseArt("aero-isd", "Aero Dancing iSD", "Japan",
               "Aero Dancing i - Jikai-saku made Matemasen (Japan).png",
               DCL+"aero-dancing-isd/", "CRI Middleware", "CRI Middleware", "23 August 2001"),
    ReleaseArt("daytona-jp", "Daytona USA 2001", "Japan",
               "Daytona USA 2001 (Japan).png",
               "https://www.timeextension.com/games/dreamcast/daytona_usa_2001",
               "Amusement Vision / Genki", "Sega", "21 December 2000", source_label="Time Extension"),
    ReleaseArt("golf-2", "Golf Shiyouyo 2", "Japan",
               "Golf Shiyou yo 2 - Aratanaru Chousen (Japan).png",
               DCL+"golf-shiyouyo-2/", "Softmax", "Softmax", "25 January 2001"),
    ReleaseArt("hundred-swords", "Hundred Swords", "Japan",
               "Hundred Swords (Japan).png",
               DCL+"hundred-swords/", "Smilebit", "Sega", "8 February 2001"),
    ReleaseArt("rune-jade", "Rune Jade", "Japan",
               "Rune Jade (Japan).png",
               DCL+"rune-jade/", "Hudson Soft", "Hudson Soft", "24 August 2000"),
    ReleaseArt("sega-tetris", "Sega Tetris", "Japan",
               "Sega Tetris (Japan) (Rev A).png",
               DCL+"sega-tetris/", "Sega", "Sega", "23 November 2000"),
    ReleaseArt("culdcept-ii", "Culdcept II", "Japan",
               "Culdcept II (Japan).png",
               DCL+"culdcept-ii/", "OmiyaSoft", "Media Factory", "12 July 2001"),
    ReleaseArt("dee-dee-planet", "Dee Dee Planet", "Japan",
               "2021/12/Dee-Dee-Planet-200x200-1.jpg",
               DCL+"dee-dee-planet/", "Dori Dock", "Sega", "Cancelled", False),
    ReleaseArt("internet-game-pack", "Internet Game Pack", "USA",
               "2020/07/Internet-Game-Pack-Cover-200x200-1.jpg",
               DCL+"internet-game-pack/", "Visual Concepts", "Sega", "Unreleased", False),
    ReleaseArt("pba-tour-bowling", "PBA Tour Bowling 2001", "USA",
               "2020/07/PBA-Bowling-Cover-200x200-1.jpg",
               DCL+"pba-tour-bowling-2001/", "Bethesda Softworks", "Bethesda Softworks", "Cancelled", False),
    # Region is unspecified in the two community mod references. Use the
    # title's community illustration rather than asserting a regional cover.
    ReleaseArt("quake-iii", "Quake III Arena", "",
               "2020/01/Q3A-Cover-200x200-1.jpg", DCL+"quake-iii-arena/",
               "Raster Productions", "Sega", "", False),
)
BY_KEY = {record.key: record for record in ART}
BY_TITLE = {(record.title, record.region): record for record in ART}


def for_reference(reference):
    """Select artwork only for a recorded exact library reference."""
    if not isinstance(reference, dict) or any(
            not isinstance(reference.get(field, ""), str)
            for field in ("method", "modification", "title", "region")):
        return None
    if reference.get("method") not in {"GDI_TRACKS", "CHD_VERIFIED", "CDI_SHA256"}:
        return None
    if reference.get("modification") not in {"network", "translation", "mod"}:
        return None
    return BY_TITLE.get((reference.get("title"), reference.get("region", "")))


def valid_image(payload, extension):
    if not 8 < len(payload) <= MAX_BYTES:
        return False
    if extension == ".png":
        return payload.startswith(b"\x89PNG\r\n\x1a\n")
    return payload.startswith(b"\xff\xd8\xff") and payload.endswith(b"\xff\xd9")


def cached_cover(key, cache_dir=None, client=None):
    """Fetch a fixed, title-keyed image at most once per cache lifetime."""
    record = BY_KEY.get(key)
    if record is None:
        return None
    cache_dir = Path(cache_dir or CACHE)
    path = cache_dir / (key + record.extension)
    absent = cache_dir / (key + ".missing")
    try:
        if path.is_file() and path.stat().st_size <= MAX_BYTES and valid_image(path.read_bytes(), record.extension):
            return path
        if absent.is_file() and time.time() - absent.stat().st_mtime < FAIL_TTL:
            return None
    except OSError:
        pass
    temporary = None
    try:
        with (nullcontext(client) if client is not None else httpx.Client(
                timeout=8, follow_redirects=False, headers={"User-Agent": "RetroDB-reference-art/1.0"})) as http:
            payload = bytearray()
            with http.stream("GET", record.url) as response:
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    payload.extend(chunk)
                    if len(payload) > MAX_BYTES:
                        raise ValueError("Image exceeds size limit")
        if not valid_image(payload, record.extension):
            raise ValueError("Unexpected artwork format")
        cache_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=cache_dir, prefix=".cover-", delete=False) as out:
            temporary = Path(out.name)
            out.write(payload)
        os.replace(temporary, path)
        temporary = None
        absent.unlink(missing_ok=True)
        return path
    except (httpx.HTTPError, OSError, ValueError):
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            absent.touch()
        except OSError:
            pass
        return None
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
