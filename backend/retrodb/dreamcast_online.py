"""Historical Dreamcast network features (not a Flycast compatibility test).

Curated release-name/region hints from https://dreamcastlive.net/games/
and https://www.sega-dreamcast.com/softonline.htm, checked 2026-12-17.
Additional feature-only references: https://en.wikipedia.org/wiki/List_of_Dreamcast_online_games
No network requests, ROM reads or hash changes are performed at runtime.
N/A means no documented functionality in this reference, not a proven negative.
"""
from dataclasses import dataclass, replace
import re
import unicodedata

SOURCE = "https://dreamcastlive.net/games/"
DCNET_SOURCE = "https://github.com/TheArcadeStriker/flycast-wiki/wiki/DCNet"
DREAMPI_SOURCE = "https://dreamcastlive.net/connection-guide/"
DOWNLOADS_SOURCE = "https://dreamcastlive.net/downloads/"

# These are explicit labels supplied by the collector, not binary verification.
# Keep DCNet and DreamPi separate; generic "Patched" proves neither.
_PATCH = re.compile(r"[\[(]\s*(?:(?:patched?\s+(?:for\s+)?)?(DC[ -]?NET|DREAM[ -]?PI|FLYCAST)(?:\s+(?:online\s+)?patch(?:ed)?)?)\s*[\])]", re.I)
def patch_tags(filename: str) -> tuple[str, ...]:
    tags = {re.sub(r"[ -]", "", match[1]).upper() for match in _PATCH.finditer(filename)}
    return tuple(tag for tag in ("DCNET", "DREAMPI", "FLYCAST") if tag in tags)

# J = Japan, U = USA, E = Europe/PAL. M = modem, B = broadband adapter.
# Exact aliases separated by |; do not collapse distinct online editions.
# Competitive asynchronous modes and DLC/leaderboards are features, not
# real-time multiplayer. Community homebrew/prototypes are included where listed.
_DATA = """
multiplayer U M 4x4 Evolution|4x4 Evo
multiplayer J M Aero Dancing FSD|Aero Dancing F Todoroki Tsubasa no Hatsu Hikou
multiplayer J MB Aero Dancing i
multiplayer J MB Aero Dancing iSD|Aero Dancing i Jikai Saku Made Matemasen
multiplayer U M Alien Front Online
multiplayer U MB Bomberman Online
multiplayer J M Capcom vs SNK|Capcom vs SNK Millennium Fight 2000|Capcom vs SNK Millenium Fight 2000
multiplayer J M Capcom vs SNK Millennium Fight 2000 Pro|Capcom vs SNK Pro
multiplayer J M Capcom vs SNK 2|Capcom vs SNK 2 Millionaire Fighting 2001
multiplayer JUE M ChuChu Rocket|Chu Chu Rocket
multiplayer UE MB ClassiCube
multiplayer J MB Culdcept II|Culdcept Second|Culdcept 2
multiplayer JU M Daytona USA|Daytona USA 2001
features E M Daytona USA|Daytona USA 2001
multiplayer J M Dee Dee Planet
multiplayer UE MB Driving Strikers
features JUE M F355 Challenge|F355 Challenge Passione Rossa
multiplayer J M Frame Gride
multiplayer J M Golf Shiyouyo 2 The New Challenge|Golf Shiyouyo 2 Aratanaru Chousen
multiplayer J M Gundam Battle Online
multiplayer J M Guru Guru Onsen|Atsumare Guruguru Onsen
multiplayer J MB Guru Guru Onsen 2
multiplayer J MB Guru Guru Onsen 3
multiplayer J B Guru Guru BB|Atsumare Guruguru Onsen BB|Guru Guru Onsen BB
multiplayer J M Hanagumi Taisen Columns 2
multiplayer J M Heavy Metal Geomatrix
multiplayer J M Hundred Swords
multiplayer U M Internet Game Pack
multiplayer J M JoJo's Bizarre Adventure For Matching Service|JoJo no Kimyou na Bouken For Matching Service
multiplayer J M Kitaihei Gold|Kitahei Gold
multiplayer J M Marvel vs Capcom 2|Marvel vs Capcom 2 New Age of Heroes
multiplayer U M Maximum Pool
multiplayer J M Mobile Suit Gundam Federation vs Zeon DX|Kidou Senshi Gundam Renpou vs Zeon & DX
multiplayer E M Monaco Grand Prix Online|Racing Simulation 2 Monaco Grand Prix Online|Racing Simulation 2 Online Monaco Grand Prix|Monaco Racing Simulation 2
multiplayer U M NBA 2K1
multiplayer U M NBA 2K2
multiplayer U M NCAA 2K2|NCAA College Football 2K2|NCAA College Football 2K2 Road to the Rose Bowl
multiplayer J M Net de Para Nekosogi Paradise
multiplayer J M Netto de Tennis|Net de Tennis
multiplayer J M Nettou Golf
multiplayer U M NFL 2K1
multiplayer U M NFL 2K2
multiplayer U M The Next Tetris Online Edition|Next Tetris Online Edition|Next Tetris The Online Edition|The Next Tetris On-Line Edition
multiplayer J M Nippon Pro Mahjong Renmei Dankurai Nintei Heisei Mahjong Shou|Heisei Mahjong Shou|Nippon Pro Mahjong
multiplayer J M Net Versus Chess
multiplayer J M Net Versus Hanafuda
multiplayer J M Net Versus Igo
multiplayer J M Net Versus Mahjong
multiplayer J M Net Versus Renju Gomoku Narabe|Net Versus Gomoku Narabe to Renju
multiplayer J M Net Versus Reversi
multiplayer J M Net Versus Shogi
multiplayer U M Ooga Booga
multiplayer JU MB Outtrigger
multiplayer U M PBA Tour Bowling 2001|PBA Bowling 2001
multiplayer JUE MB Phantasy Star Online|Phantasy Star Online Ver 1|Phantasy Star Online Ver 2|Phantasy Star Online Version 2|Phantasy Star Online v2
multiplayer E M Planet Ring
multiplayer UE MB POD Speedzone|POD 2|POD 2 Multiplayer Online
multiplayer J M Power Smash Tennis|Power Smash Sega Professional Tennis|Virtua Tennis|Power Smash
multiplayer J M Power Stone 2
multiplayer J M Project Justice|Project Justice Rival Schools|Moero Justice Gakuen
multiplayer U MB Propeller Arena|Propeller Arena Aviation Battle Championship
multiplayer J M Pro Yakyuu Team de Asobou Net|Pro Yakyu Team de Asobou Net
multiplayer UE MB Quake III Arena|Quake 3 Arena
multiplayer U MB QuakeWorld
multiplayer J M Rune Jade
multiplayer J MB Sakura Taisen Online Paris no Nagai Hibi
multiplayer J MB Sakura Taisen Online Teito no Yuugana Hibi
multiplayer J M Sega Rally 2|Sega Rally 2 Sega Rally Championship|Sega Rally Championship 2
features UE M Sega Swirl
multiplayer J M Sega Tetris
multiplayer J M Spawn In the Demon's Hand
multiplayer UE M Speed Devils Online|Speed Devils Online Racing
multiplayer UE M Starlancer|Star Lancer
multiplayer J M Street Fighter III 3rd Strike|Street Fighter III 3rd Strike Fight for the Future
multiplayer J M Street Fighter Zero 3 For Matching Service
multiplayer J M Super Puzzle Fighter II X For Matching Service
multiplayer J M Super Street Fighter II X For Matching Service
multiplayer J M Taisen Net Gimmick Capcom & Psikyo All Stars
multiplayer J M Tech Romancer For Matching Service|Choukou Senki Kikaioh For Matching Service
multiplayer J M Toukon Retsuden 4
multiplayer E MB Toy Racer
multiplayer J M Treasure Strike
multiplayer U MB Unreal Tournament
multiplayer J M Vampire Chronicle For Matching Service
multiplayer J M Virtual On Oratorio Tangram|Cyber Troopers Virtual On Oratorio Tangram|Cyber Troopers Virtual On Oratorio Tangram M.S.B.S. Ver 5.66|Dennou Senki Virtual On Oratorio Tangram
multiplayer U M World Series Baseball 2K2
multiplayer UE M Worms World Party
features J M 18 Wheeler American Pro Trucker
features J M Cool Cool Toon
features J M Cosmic Smash
features JUE M Crazy Taxi 2
features J M Derby Tsuku 2
features U M Floigan Bros Episode 1|Floigan Bros Episode One
features JUE M Jet Set Radio|Jet Grind Radio
features J M De La Jet Set Radio
features JUE M Metropolis Street Racer
features UE MB Monkey Ball
features UE M Rayman 2|Rayman 2 The Great Escape
features JUE M Samba de Amigo
features J M Samba de Amigo Ver 2000|Samba de Amigo 2000
features UE M San Francisco Rush 2049
features JUE M Sega GT
features JU M Sega Marine Fishing
features JUE M Shenmue Passport
features JUE M Sonic Adventure
features JUE M Sonic Adventure 2
features JUE M Skies of Arcadia|Eternal Arcadia
features UE M Star Wars Episode I Racer|Star Wars Episode 1 Racer
features JUE M Tokyo Xtreme Racer 2|Tokyo Highway Challenge 2|Shutokou Battle 2
features UE M Vanishing Point
features JUE M Virtua Athlete 2000|Virtua Athlete 2K
features J M World Neverland Plus
features J M World Neverland 2 Plus
features J M Biohazard 3 Last Escape
features J M Buggy Heat
features JE M Confidential Mission
features J M Death Crimson 2
features J M Dreamstudio 3D Adventure Construction
features J M Giga Wing 2
features J M Guilty Gear X
features J M Gunspike
features J M Napple Tale Arsia in Daydream
features J M Sega Kara for Dreamcast
features J M Visual Park
features E M UEFA Dream Soccer
"""

def _key(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold().replace("×", "x"))
    return "".join(ch for ch in value if ch.isascii() and ch.isalnum())


@dataclass(frozen=True)
class OnlineCapability:
    kind: str
    connection: str = ""
    reason: str = ""
    dcnet: str = ""
    dreampi: str = ""
    patches: tuple[str, ...] = ()
    community: str = ""
    patch_available: str = ""
    reference: dict | None = None

    @property
    def label(self) -> str:
        return {"multiplayer": "Not tested", "features": "Extras only",
                "review": "Review", "na": "N/A"}[self.kind]

    @property
    def description(self) -> str:
        if self.kind in ("multiplayer", "features"):
            mode = "Original online multiplayer" if self.kind == "multiplayer" else "Online extras or asynchronous modes only"
            return f"{mode}; {self.connection}; Flycast not tested."
        return self.reason


def _build_index():
    index = {}
    for line in _DATA.strip().splitlines():
        kind, regions, connection, aliases = line.split(" ", 3)
        record = (kind, regions, connection)
        for alias in aliases.split("|"):
            records = index.setdefault(_key(alias), [])
            if record not in records:
                records.append(record)
    return index


_INDEX = _build_index()
_REGION = {"usa": "U", "us": "U", "north america": "U", "u": "U",
           "japan": "J", "jp": "J", "j": "J",
           "europe": "E", "pal": "E", "e": "E", "australia": "E",
           "world": "JUE", "ntsc-u": "U", "ntsc-j": "J", "ntsc-u/c": "U"}
# Keep edition qualifiers (e.g. For Matching Service, Online Edition) intact.
_SUFFIX = re.compile(
    r"\s*\((?:disc\s*\d+(?:\s*of\s*\d+)?|rev\s*[\w.]+|v(?:er(?:sion)?\.?\s*)?\s*\d+\.\d+|"
    r"\d{4}-\d{2}-\d{2}|\d{4}-\d{2}|(?:en|fr|de|es|it|ja)(?:\s*,\s*(?:en|fr|de|es|it|ja))*|"
    r"beta[^)]*|proto(?:type)?[^)]*|unl|alt[^)]*)\)\s*$", re.I)


def _release(filename: str):
    stem = re.sub(r"\.(?:chd|gdi|cdi|cue|iso|zip)$", "", filename, flags=re.I)
    stem = _PATCH.sub(" ", stem)
    regions = set()
    def region_group(match):
        parts = [part.strip().casefold() for part in match[1].split(",")]
        if parts and all(part in _REGION for part in parts):
            for part in parts:
                regions.update(_REGION[part])
            return " "
        return match[0]
    stem = re.sub(r"\(([^()]*)\)", region_group, stem).strip()
    # Passport was a separate disc; do not mark Shenmue's gameplay discs online.
    if re.match(r"^Shenmue\b", stem, re.I) and re.search(r"\bpassport\b", stem, re.I):
        stem = "Shenmue Passport"
    elif re.fullmatch(r"Shenmue\s*\(Disc\s*4(?:\s*of\s*4)?\)", stem, re.I):
        stem = "Shenmue Passport"
    while True:
        cleaned = _SUFFIX.sub("", stem).strip()
        if cleaned == stem:
            break
        stem = cleaned
    return _key(stem), regions


def _classify(filename: str, alternative_title: str = "") -> OnlineCapability:
    """Match the release filename, never a shared RA title as proof of an edition."""
    key, regions = _release(filename)
    records = _INDEX.get(key, [])
    if not records:
        alt = _release(alternative_title)[0]
        if alt in _INDEX or (key and any(key.startswith(k) for k in _INDEX if len(k) >= 8)):
            return OnlineCapability("review", reason="Possible online title; filename edition needs review.")
        return OnlineCapability("na", reason="No online mode documented in the historical reference.")
    if not regions:
        return OnlineCapability("review", reason="Online title found, but release region is unknown.")
    matches = [r for r in records if regions <= set(r[1])]
    if not matches:
        if any(regions & set(r[1]) for r in records):
            return OnlineCapability("review", reason="Online capability differs by region; check this release.")
        return OnlineCapability("na", reason="Online mode not documented for this release region.")
    kind, _, connection = matches[0]
    label = {"M": "Modem", "B": "BBA", "MB": "Modem / BBA"}[connection]
    # Service support is a reference hint, not a local connectivity test.
    dcnet = _service_match(_DCNET, key, regions)
    if kind == "features" and not dcnet.startswith("External") and key not in (_key("F355 Challenge"), _key("F355 Challenge Passione Rossa")):
        dcnet = ""
    dreampi = _service_match(_DREAMPI, key, regions)
    canonical = _CANONICAL.get(key, key)
    community = _service_match(_COMMUNITY, canonical, regions)
    patch_available = _service_match(_PATCH_DOWNLOADS, canonical, regions)
    if community == "live" and canonical in _DCNET_HOSTED:
        dcnet = "Hosted"
    return OnlineCapability(kind, label, dcnet=dcnet, dreampi=dreampi, patches=patch_tags(filename),
                            community=community, patch_available=patch_available)


# DCNet wiki (maintainer-edited March 2025), Flycast release notes and
# Dreamcast Live. For multi-region titles the listed service does not establish
# every region/revision. Report unconfirmed regions as a region check.
# Format: status, regions supported by the reference (or ? = unspecified),
# aliases. Single-region entries use the historic release region as a hint.
_DCNET_DATA = """
Listed U 4x4 Evolution|4x4 Evo
Listed ? ChuChu Rocket|Chu Chu Rocket
Listed J Dee Dee Planet
Listed U Internet Game Pack
Listed E Monaco Grand Prix Online|Racing Simulation 2 Monaco Grand Prix Online|Racing Simulation 2 Online Monaco Grand Prix|Monaco Racing Simulation 2
Listed U NBA 2K1|NBA 2K2|NFL 2K1|NFL 2K2|NCAA 2K2|NCAA College Football 2K2|NCAA College Football 2K2 Road to the Rose Bowl|Ooga Booga|World Series Baseball 2K2
Listed U PBA Tour Bowling 2001|PBA Bowling 2001
Listed E Planet Ring|Toy Racer
Listed ? POD Speedzone|POD 2|POD 2 Multiplayer Online|Starlancer|Star Lancer|Worms World Party
Beta ? Daytona USA|Daytona USA 2001
Beta J Sega Tetris|Golf Shiyouyo 2 The New Challenge|Golf Shiyouyo 2 Aratanaru Chousen|Aero Dancing i|Aero Dancing iSD|Aero Dancing i Jikai Saku Made Matemasen|Hundred Swords
Alpha ? Speed Devils Online|Speed Devils Online Racing
External ? F355 Challenge|F355 Challenge Passione Rossa|Phantasy Star Online|Phantasy Star Online Ver 1|Phantasy Star Online Ver 2|Phantasy Star Online Version 2|Phantasy Star Online v2|Quake III Arena|Quake 3 Arena
Review J Mobile Suit Gundam Federation vs Zeon DX|Kidou Senshi Gundam Renpou vs Zeon & DX
Beta U Propeller Arena|Propeller Arena Aviation Battle Championship
Beta ? Outtrigger
Listed U Bomberman Online
"""
# DreamPi community connection guide describes these as separate disc patches,
# not requirements for DCNet. Sega Tetris and Golf have a date workaround.
_DREAMPI_DATA = """
Patch-required J Aero Dancing FSD|Aero Dancing F Todoroki Tsubasa no Hatsu Hikou|Aero Dancing i|Aero Dancing iSD|Aero Dancing i Jikai Saku Made Matemasen|Hundred Swords|Rune Jade|Dee Dee Planet
Patch-required U Internet Game Pack
Patch-required J Daytona USA|Daytona USA 2001
Setup U Daytona USA|Daytona USA 2001
Patch-optional J Sega Tetris|Golf Shiyouyo 2 The New Challenge|Golf Shiyouyo 2 Aratanaru Chousen
Setup-listed U 4x4 Evolution|4x4 Evo|Alien Front Online|Bomberman Online|Maximum Pool|The Next Tetris Online Edition|Next Tetris Online Edition|Next Tetris The Online Edition|NBA 2K1|NBA 2K2|NFL 2K1|NFL 2K2|NCAA 2K2|NCAA College Football 2K2|NCAA College Football 2K2 Road to the Rose Bowl|Ooga Booga|PBA Tour Bowling 2001|PBA Bowling 2001|World Series Baseball 2K2|Propeller Arena|Propeller Arena Aviation Battle Championship
Original-listed E Planet Ring|Toy Racer|Monaco Grand Prix Online|Racing Simulation 2 Monaco Grand Prix Online|Racing Simulation 2 Online Monaco Grand Prix|Monaco Racing Simulation 2
Original-listed JUE ChuChu Rocket|Chu Chu Rocket|F355 Challenge|F355 Challenge Passione Rossa|Phantasy Star Online|Phantasy Star Online Ver 1|Phantasy Star Online Ver 2|Phantasy Star Online Version 2|Phantasy Star Online v2
Original-listed UE Quake III Arena|Quake 3 Arena|POD Speedzone|POD 2|POD 2 Multiplayer Online|Starlancer|Star Lancer|Worms World Party|Speed Devils Online|Speed Devils Online Racing
Original-listed JU Outtrigger
Setup-listed UE Driving Strikers|ClassiCube
Setup-listed U Sega Swirl
Original-listed J Culdcept II|Culdcept Second|Culdcept 2|Power Smash Tennis|Power Smash Sega Professional Tennis|Power Smash|Virtua Tennis|Mobile Suit Gundam Federation vs Zeon DX|Kidou Senshi Gundam Renpou vs Zeon & DX|Sega Rally 2|Sega Rally 2 Sega Rally Championship|Sega Rally Championship 2|Pro Yakyuu Team de Asobou Net|Pro Yakyu Team de Asobou Net
"""
def _service_index(data):
    result = {}
    for line in data.strip().splitlines():
        status, region, aliases = line.split(" ", 2)
        for alias in aliases.split("|"):
            entries = result.setdefault(_key(alias), [])
            if (status, region) not in entries:
                entries.append((status, region))
    return result


_DCNET = _service_index(_DCNET_DATA)
_DREAMPI = _service_index(_DREAMPI_DATA)

# Match the dated Dreamcast Live status snapshot through the same release
# alias table as hardware support. These values are not live server probes.
_CANONICAL = {}
for _line in _DATA.strip().splitlines():
    _names = _line.split(" ", 3)[3].split("|")
    for _alias in _names:
        _CANONICAL[_key(_alias)] = _key(_names[0])

_DCNET_HOSTED = {_key(name) for name in ("Bomberman Online", "F355 Challenge", "Outtrigger", "Propeller Arena", "Speed Devils Online")}

_COMMUNITY = _service_index("""
live E Monaco Grand Prix Online|Planet Ring|Toy Racer
live EJU ChuChu Rocket|F355 Challenge|Phantasy Star Online|Crazy Taxi 2|Jet Set Radio|Samba de Amigo|Sega GT|Sonic Adventure|Sonic Adventure 2
live EU ClassiCube|Driving Strikers|POD Speedzone|Quake III Arena|Speed Devils Online|Starlancer|Worms World Party|Metropolis Street Racer|Monkey Ball|Rayman 2|San Francisco Rush 2049|Shenmue Passport|Star Wars Episode I Racer|Vanishing Point
live J Aero Dancing FSD|Aero Dancing i|Aero Dancing iSD|Culdcept II|Dee Dee Planet|Golf Shiyouyo 2 The New Challenge|Hundred Swords|Mobile Suit Gundam Federation vs Zeon DX|Power Smash Tennis|Pro Yakyuu Team de Asobou Net|Rune Jade|Sega Rally 2|Sega Tetris|Cool Cool Toon|Cosmic Smash
live JU Daytona USA|Outtrigger|Sega Marine Fishing
live U 4x4 Evolution|Alien Front Online|Bomberman Online|Internet Game Pack|Maximum Pool|NBA 2K1|NBA 2K2|NCAA 2K2|NFL 2K1|NFL 2K2|The Next Tetris Online Edition|Ooga Booga|PBA Tour Bowling 2001|Propeller Arena|Sega Swirl|World Series Baseball 2K2|Floigan Bros Episode 1
offline EJU Tokyo Xtreme Racer 2|Virtua Athlete 2000
offline J Gundam Battle Online|Kitaihei Gold|Net de Para Nekosogi Paradise|Nippon Pro Mahjong Renmei Dankurai Nintei Heisei Mahjong Shou|Net Versus Chess|Net Versus Hanafuda|Net Versus Igo|Net Versus Mahjong|Net Versus Renju Gomoku Narabe|Net Versus Reversi|Net Versus Shogi|Toukon Retsuden 4|Derby Tsuku 2|World Neverland Plus|World Neverland 2 Plus
wip J Capcom vs SNK|Capcom vs SNK Millennium Fight 2000 Pro|Capcom vs SNK 2|Frame Gride|Guru Guru Onsen|Guru Guru Onsen 2|Guru Guru Onsen 3|Guru Guru BB|Hanagumi Taisen Columns 2|Heavy Metal Geomatrix|JoJo's Bizarre Adventure For Matching Service|Marvel vs Capcom 2|Netto de Tennis|Nettou Golf|Power Stone 2|Project Justice|Sakura Taisen Online Paris no Nagai Hibi|Sakura Taisen Online Teito no Yuugana Hibi|Spawn In the Demon's Hand|Street Fighter III 3rd Strike|Street Fighter Zero 3 For Matching Service|Super Puzzle Fighter II X For Matching Service|Super Street Fighter II X For Matching Service|Taisen Net Gimmick Capcom & Psikyo All Stars|Tech Romancer For Matching Service|Treasure Strike|Vampire Chronicle For Matching Service|Virtual On Oratorio Tangram
wip U QuakeWorld|Unreal Tournament
""")

# Downloads page: server-redirected images are separate from VMU tools,
# translations-only and gameplay mods. The PBA custom build is optional.
_PATCH_DOWNLOADS = _service_index("""
redirect J Aero Dancing FSD|Aero Dancing iSD|Daytona USA|Golf Shiyouyo 2 The New Challenge|Rune Jade|Sega Tetris|Dee Dee Planet|Hundred Swords
redirect U Internet Game Pack
optional U PBA Tour Bowling 2001
""")


def _service_match(index, key, regions):
    records = index.get(key, [])
    for status, supported in records:
        if supported != "?" and regions <= set(supported):
            return status
    if records:
        if index is _DCNET and len(records) == 1 and records[0][1] == "?":
            return records[0][0] + " · region check"
        return "Region check"
    return ""


def classify(filename: str, alternative_title: str = "", reference: dict | None = None) -> OnlineCapability:
    tags = patch_tags(filename)
    if reference:
        # A verified release takes precedence over a misleading local filename.
        title = reference["title"]
        region = reference.get("region")
        if title == "Golf Shiyouyo 2":
            title = "Golf Shiyouyo 2 The New Challenge"
        # No source-region claim for custom Quake editions or utilities.
        result = _classify(f"{title} ({region})", title) if region else _classify(filename, title)
        if reference["modification"] == "utility":
            result = OnlineCapability("na", reason="Reference-identified utility, not a multiplayer game.")
        tags = ("DREAMPI",) if reference["modification"] == "network" and reference["title"] != "PBA Tour Bowling 2001" else ()
        return replace(result, patches=tags, reference=reference)
    return replace(_classify(filename, alternative_title), patches=tags)



# Only collapse known equivalent names. Do not use the first alias of every
# row: some rows cover different editions (e.g. PSO v1 and v2).
_DISPLAY_ALIASES = {
    "4x4evo": "4x4 Evolution", "4x4evolution": "4x4 Evolution",
    "daytonausa": "Daytona USA", "daytonausa2001": "Daytona USA",
    "chuchurocket": "ChuChu Rocket!",
}
_DISPLAY_REGIONS = set(_REGION) | {"asia", "brazil", "france", "germany", "spain", "italy", "korea", "united kingdom", "region unknown"}
_DISPLAY_PATCH_LABELS = {"DREAMPI": "DreamPi", "DCNET": "DCNet", "FLYCAST": "Flycast"}
_DISPLAY_QUALIFIER = re.compile(r"\((?:Disc\s+\d+[^)]*|Rev[^)]*|v\d[^)]*|Version[^)]*|Alt[^)]*)\)", re.I)


def display_name(filename: str, title: str = "", reference: dict | None = None) -> str:
    """Clean presentation only; preserve local edition identifiers and patch labels."""
    if reference:
        title = reference["title"]
        variant = reference["variant"]
        if reference["modification"] == "network":
            if title == "PBA Tour Bowling 2001":
                return title + " (DC Now)"
            if "English" in variant:
                title += " (English)"
            return title + " (DreamPi)"
        if reference["modification"] in ("translation", "mod"):
            return f"{title} ({variant})"
        return title
    stem = re.sub(r"\.(?:chd|gdi|cdi|cue|iso|zip)$", "", filename, flags=re.I)
    def clean(value):
        value = _PATCH.sub(" ", value)
        value = re.sub(r"\(([^()]*)\)", lambda match: " " if
                       all(part.strip().casefold() in _DISPLAY_REGIONS for part in match[1].split(","))
                       else match[0], value)
        return re.sub(r"\s+", " ", value.replace("_", " ")).strip(" -._")
    local = clean(stem)
    shown = clean(title) or local
    key, _ = _release(filename)
    # Alias is based on filename, not an ambiguous shared RA title.
    if key in _DISPLAY_ALIASES:
        shown = _DISPLAY_ALIASES[key]
    elif key == _key("Shenmue Passport"):
        # The fourth disc is Passport, not another gameplay disc. Keep its
        # disc number but leave the legacy bracketed revision in the filename.
        shown = "Shenmue Passport"
    for qualifier in _DISPLAY_QUALIFIER.findall(stem):
        if qualifier.casefold() not in shown.casefold():
            shown += " " + qualifier
    # Unverified collector-labelled editions retain their full local name rather
    # than being silently replaced with an original title by RA.
    tags = patch_tags(filename)
    if (tags or re.search(r"\b(?:patch(?:ed)?|hack|translation|translated|prototype|beta|demo|homebrew|modified)\b", stem, re.I)) and key not in _DISPLAY_ALIASES:
        shown = local
    return shown + "".join(f" ({_DISPLAY_PATCH_LABELS[tag]})" for tag in tags)


@dataclass(frozen=True)
class Indicator:
    label: str
    state: str
    detail: str


def indicators(capability: OnlineCapability) -> tuple[Indicator, ...]:
    """Five independent, accessible traffic lights; never imply a local test."""
    c = capability
    active = c.kind in ("multiplayer", "features")
    if not active:
        state = "amber" if c.kind == "review" else "na"
        base = tuple(Indicator(label, state, c.description) for label in ("BBA", "Modem"))
    else:
        base = tuple(Indicator(label, "green" if label in c.connection else "red",
                               f"Original release: {label} " + ("supported (not a modern server test)" if label in c.connection else "not listed as supported"))
                     for label in ("BBA", "Modem"))

    verified_network = bool(c.reference and c.reference["modification"] == "network")
    verified_dreampi = verified_network and c.reference["title"] != "PBA Tour Bowling 2001"
    if verified_network:
        patch = Indicator("Patch", "green", "Exact Dreamcast Live reference match: " +
                          c.reference["variant"] + " (" + c.reference["method"] + "); connectivity not tested")
    elif "DREAMPI" in c.patches:
        patch = Indicator("Patch", "amber", "DreamPi patch filename label only; no exact reference match")
    elif c.reference and c.reference["modification"] != "network":
        patch = Indicator("Patch", "na" if not active else "red", "Exact reference match is a translation, mod or utility, not a network patch")
    elif c.patch_available in ("redirect", "optional"):
        patch = Indicator("Patch", "amber", "Dreamcast Live lists a " +
                          ("server-redirection patch" if c.patch_available == "redirect" else "custom optional image") +
                          "; this file has no DreamPi patch label")
    elif c.dreampi.startswith("Patch-"):
        patch = Indicator("Patch", "amber", "Patch mentioned in connection guide; no matching download or local DreamPi label confirmed")
    elif not active:
        patch = Indicator("Patch", "amber" if c.kind == "review" else "na", c.description)
    elif c.dreampi and c.dreampi != "Region check" and not c.patch_available:
        patch = Indicator("Patch", "red", "No DreamPi patched image listed for this release; an original-image setup is documented")
    else:
        patch = Indicator("Patch", "amber", "No release-specific DreamPi patch evidence confirmed")

    if not active:
        dp = Indicator("DreamPi", "amber" if c.kind == "review" else "na", c.description)
    elif c.community == "offline":
        dp = Indicator("DreamPi", "red", "Dreamcast Live lists this release's online service as offline")
    elif c.community == "wip":
        dp = Indicator("DreamPi", "amber", "Community server restoration is work in progress")
    elif c.community == "live":
        if c.dreampi == "Patch-required" and not verified_dreampi:
            dp = Indicator("DreamPi", "amber", "Server reported online; DreamPi patch required, local patch not identified")
        elif c.dreampi == "Patch-required":
            dp = Indicator("DreamPi", "green", "Server reported online; exact Dreamcast Live patch reference verified; local connection not tested")
        elif c.dreampi and c.dreampi != "Region check":
            dp = Indicator("DreamPi", "green", "Server reported online and DreamPi setup documented; local test outstanding" +
                           ("; optional patch/date workaround" if c.dreampi == "Patch-optional" else "") +
                           ("; online extras only" if c.kind == "features" else ""))
        else:
            dp = Indicator("DreamPi", "amber", "Online service reported; precise DreamPi setup not confirmed" +
                           ("; online extras only" if c.kind == "features" else ""))
    else:
        dp = Indicator("DreamPi", "amber", "Current community status or release region not confirmed")

    if not active:
        dc = Indicator("DCNet", "amber" if c.kind == "review" else "na", c.description)
    elif c.dcnet in ("Listed", "Hosted"):
        detail = "Dreamcast Live reports a DCNet-hosted server online for this release region" if c.dcnet == "Hosted" else "DCNet reference lists this title and region"
        dc = Indicator("DCNet", "green", detail + "; exact image not tested")
    elif c.dcnet:
        dc = Indicator("DCNet", "amber", "DCNet reference: " + c.dcnet + "; exact image not tested")
    else:
        dc = Indicator("DCNet", "amber", "No release-specific DCNet / Flycast online evidence; not tested")
    return (*base, patch, dp, dc)


FILTERS = (("all", "All games"), ("candidate", "Online candidates"),
           ("multiplayer", "Online multiplayer"), ("features", "Online extras only"),
           ("bba", "BBA-capable"), ("modem", "Modem-capable"),
           ("dcnet", "DCNet candidates"), ("dreampi", "DreamPi candidates"),
           ("dreampi-ready", "DreamPi ready to try"), ("patch-required", "DreamPi patch required"),
           ("patch-available", "DreamPi patched image available"), ("dreampi-patched", "DreamPi labelled or verified"),
           ("reference-verified", "Exact Dreamcast Live reference"),
           ("patch-verified", "Verified network patches"),
           ("patched", "All labelled or verified patched editions"),
           ("review", "Needs review"), ("na", "N/A"))


def matches_filter(capability: OnlineCapability, selected: str) -> bool:
    if selected == "all":
        return True
    if selected == "reference-verified":
        return bool(capability.reference)
    if selected == "patch-verified":
        return bool(capability.reference and capability.reference["modification"] == "network")
    if selected == "patched":
        return bool(capability.patches) or matches_filter(capability, "patch-verified")
    if selected == "dcnet":
        return bool(capability.dcnet) and not capability.dcnet.startswith("Review")
    if selected == "dreampi":
        return capability.community == "live" and bool(capability.dreampi) and capability.dreampi != "Region check"
    if selected == "dreampi-ready":
        return indicators(capability)[3].state == "green"
    if selected == "patch-available":
        return capability.patch_available in ("redirect", "optional")
    if selected == "dreampi-patched":
        return "DREAMPI" in capability.patches
    if selected == "patch-required":
        return capability.dreampi == "Patch-required"
    if selected == "candidate":
        return capability.kind in ("multiplayer", "features")
    if selected in ("bba", "modem"):
        return capability.kind in ("multiplayer", "features") and (
            "BBA" if selected == "bba" else "Modem") in capability.connection
    return capability.kind == selected
