"""RetroDB v1 browser pages: read-only library, release details, and service overview."""
from __future__ import annotations

import json
import re
from pathlib import Path
from collections import Counter
from functools import lru_cache
from html import escape
from pathlib import PurePosixPath
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import func, select, or_
from sqlalchemy.orm import Session

from retrodb.database import get_session
from retrodb.models import LibraryItem, Platform
from retrodb.console_profiles import PROFILES, HARDWARE_NAMES
from retrodb.providers.gamedb import load as load_gamedb
from retrodb.dreamcast_online import (
    classify as dreamcast_online, matches_filter as dreamcast_online_matches,
    display_name as dreamcast_display_name, FILTERS as DREAMCAST_ONLINE_FILTERS,
    SOURCE as DREAMCAST_ONLINE_SOURCE, DCNET_SOURCE, DREAMPI_SOURCE, DOWNLOADS_SOURCE,
    indicators as dreamcast_indicators,
)

router = APIRouter(include_in_schema=False)

CSS = """
.dash-dat{font-size:12px;color:#9cc5b2}.dash-dat-summary{font-size:14px;color:#a8b9d0;padding:12px 0;border-bottom:1px solid #293952}.dash-dat-summary strong{color:#eaf0fc}

.dash-hero{padding:32px 0 26px;border-bottom:1px solid #293952;margin-bottom:20px}.dash-hero h1{font-size:clamp(32px,5vw,54px);letter-spacing:-2px;margin:8px 0}.dash-hero p{margin:8px 0 20px}.dash-actions{display:flex;flex-wrap:wrap;gap:10px}.dash-actions .secondary{background:transparent}.dash-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}.dash-metrics .card{min-height:0;padding:18px}.dash-metrics .metric{font-size:clamp(26px,4vw,42px);margin:6px 0;font-variant-numeric:tabular-nums}.dash-metrics .muted{font-size:13px}.dash-head{display:flex;align-items:baseline;justify-content:space-between;gap:8px;flex-wrap:wrap}.dash-head h2,.dash-head h3{margin:0}.dash-main{margin:30px 0 14px}.dash-main a{font-size:13px;color:#9ebeff}.dash-maker{margin-bottom:20px}.dash-maker .dash-head{margin:0 0 9px}.dash-maker h3{font-size:16px}.dash-maker .muted{font-size:12px}.dash-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px}.dash-system,.dash-link{position:relative;display:flex;flex-direction:column;gap:6px;padding:15px 17px;border:1px solid #293952;border-radius:12px;background:#151f32;min-width:0;overflow-wrap:anywhere}.dash-system:hover,.dash-link:hover{border-color:#527cc6;background:#1b2940}.dash-system strong,.dash-link strong{font-size:15px;padding-right:12px}.dash-year,.dash-link span{font-size:12px;color:#9daeca}.dash-count{font-size:22px;font-weight:700;font-variant-numeric:tabular-nums}.dash-arrow{position:absolute;right:14px;top:13px;color:#9ebeff}.dash-ra{font-size:12px;color:#f5ca65}.dash-status{font-size:12px;color:#9daeca}.dash-status.ready{color:#8ad6ac}.dash-foot{font-size:12px;margin-top:22px}.dash a:focus-visible{outline:2px solid #9ebeff;outline-offset:3px}@media(max-width:600px){.dash-hero{padding-top:12px}.dash-metrics{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.dash-metrics .card:last-child{grid-column:1/-1}.dash-metrics .card{padding:13px}.dash-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.dash-system,.dash-link{padding:12px}.dash-system strong{font-size:14px}}

:root{color-scheme:dark;font:16px system-ui,-apple-system,Segoe UI,sans-serif;background:#0b1020;color:#eaf0fc}
*{box-sizing:border-box}html{width:100%;max-width:100%;overflow-x:clip}body{margin:0;width:100%;max-width:100%;overflow-x:clip}a{color:inherit;text-decoration:none}a:hover{color:#9ebeff}
header{position:sticky;top:0;z-index:20;border-bottom:1px solid #263047;background:#11192c;padding:18px max(24px,calc((100vw - 1200px)/2))}
header .bar{display:flex;gap:26px;align-items:center;flex-wrap:wrap}
.brand{font-size:22px;font-weight:800;letter-spacing:-1px;color:#f6f8ff;white-space:nowrap}
.mobile-nav,.mobile-actions{display:none}nav{display:flex;flex-wrap:wrap;gap:5px;min-width:0;max-width:100%;color:#afc0da;font-size:13px;align-items:center}header nav a,header nav button{padding:9px 11px;border-radius:9px}header nav a:hover,header nav button:hover{background:#21314f;color:#fff}nav a,nav button{overflow-wrap:normal}main{max-width:1200px;margin:auto;padding:24px 24px 70px}
h1{font-size:34px;letter-spacing:-1.3px;margin:0 0 8px}h2{font-size:21px;margin:28px 0 16px}
p{line-height:1.6}.muted{color:#9daeca}.eyebrow{color:#7caeff;text-transform:uppercase;font-size:12px;font-weight:700;letter-spacing:1.7px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px}
.card{display:block;min-width:0;max-width:100%;overflow-wrap:anywhere;background:#151f32;border:1px solid #293952;border-radius:15px;padding:22px;min-height:120px}
.card:hover{border-color:#527cc6}.card h2{margin:4px 0 9px}.metric{font-size:34px;font-weight:750}
.pill{background:#243651;color:#c4daff;padding:4px 9px;border-radius:30px;font-size:12px;white-space:nowrap}
table{width:100%;border-collapse:collapse;font-size:14px}th{text-align:left;color:#91a8c8;font-weight:600;background:#17233a}
th,td{padding:13px 12px;border-bottom:1px solid #27334a}tr:hover td{background:#18243a}
.panel.library-scroll{max-height:70vh;overflow:auto;-webkit-overflow-scrolling:touch;touch-action:pan-x pan-y;overscroll-behavior:contain}
.library-scroll thead th{position:sticky;top:0;z-index:2;box-shadow:0 1px #344760}
.library-scroll table{min-width:0;table-layout:fixed}
.library-scroll td[data-column="title"]{overflow-wrap:anywhere;word-break:normal;line-height:1.4}
.library-scroll th[data-column="title"]{width:47%}
.library-scroll th[data-column="disc"]{width:31%}
.library-scroll th[data-column="region"]{width:11%}
.library-scroll th[data-column="ra"]{width:11%}

.library-scroll td[data-column="disc"]{overflow-wrap:anywhere}
.library-scroll .pill.serial{white-space:normal;overflow-wrap:anywhere;line-height:1.3}
.region-icon{font-size:19px;line-height:1;white-space:nowrap}.ra-icon{display:inline-block;position:relative;font-size:19px;line-height:1;white-space:nowrap}
.ra-icon.yes{filter:sepia(1) saturate(3);color:#f5ca65}
.ra-icon.no{filter:grayscale(1);opacity:.35}
.ra-icon.no::after{content:"×";position:absolute;right:-4px;bottom:-7px;font-size:15px;font-weight:900;color:#e4e8f0;text-shadow:0 0 2px #10192d}
.ra-soft{display:inline-block;background:#294364;color:#c4ddff;border:1px solid #57739d;border-radius:9px;padding:5px 7px;font-size:11px;font-weight:700;line-height:1.1;white-space:nowrap}
@media(max-width:760px){
 .library-scroll table{width:100%;min-width:0;font-size:12px}
 .library-scroll th,.library-scroll td{padding:9px 4px}
 .library-scroll th[data-column="title"]{width:44%}
 .library-scroll th[data-column="disc"]{width:30%}
 .library-scroll th[data-column="region"]{width:13%}
 .library-scroll th[data-column="ra"]{width:13%}

 .library-scroll .pill.serial{padding:3px 5px;font-size:11px}
 .library-scroll td[data-column="region"]{text-align:center}
 .library-scroll td[data-column="ra"],.library-scroll th[data-column="ra"]{text-align:center}
}
/* Dreamcast has five columns rather than the standard four. Reserve space
   for compact metadata columns and let the game title take the remainder. */
.library-scroll.dreamcast-library th[data-column="title"]{width:auto}
.library-scroll.dreamcast-library th[data-column="disc"]{width:5rem}
.library-scroll.dreamcast-library th[data-column="region"]{width:7rem}
.library-scroll.dreamcast-library th[data-column="ra"]{width:11rem}
.library-scroll.dreamcast-library th[data-column="flycast"]{width:15rem}
.library-scroll.dreamcast-library th:not([data-column="title"]),
.library-scroll.dreamcast-library td:not([data-column="title"]):not([colspan]){text-align:center;vertical-align:middle;overflow-wrap:anywhere}
.library-scroll.dreamcast-library .ra-soft{max-width:100%;white-space:normal;overflow-wrap:anywhere;line-height:1.3;text-align:center}
.library-scroll.dreamcast-library .region-icon{white-space:normal}
.dc-online-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));align-items:center;justify-items:center;gap:3px}
.dc-online-head{font-size:10px;letter-spacing:0;line-height:1.2;white-space:nowrap}
.dc-online-short{display:none}
.dc-status-dot{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:50%;font-size:10px;line-height:1;font-weight:800;color:#101b2c;flex:none}
.dc-status-dot.green{background:#66d39a}
.dc-status-dot.red{background:#e67f83}
.dc-status-dot.amber{background:#edc36a}
.dc-status-dot.na{background:#45546b;color:#d6e1f4}
.dc-online-legend{display:flex;gap:8px 14px;flex-wrap:wrap;align-items:center;font-size:12px;color:#a9b9d1;margin:12px 0}
.dc-online-legend span{display:inline-flex;gap:5px;align-items:center}
.dc-online-legend .dc-status-dot{width:13px;height:13px;font-size:9px}
.dc-online-detail{display:flex;align-items:flex-start;gap:8px;margin:10px 0;font-size:14px;line-height:1.45}
.dc-online-detail strong{color:#d6e4f9}
@media(max-width:900px){
 .library-scroll.dreamcast-library th[data-column="disc"]{width:12%}
 .library-scroll.dreamcast-library th[data-column="region"]{width:13%}
 .library-scroll.dreamcast-library th[data-column="ra"]{width:18%}
 .library-scroll.dreamcast-library th[data-column="flycast"]{width:29%}
 .library-scroll.dreamcast-library .pill{padding:3px 5px;font-size:11px}
 .library-scroll.dreamcast-library .ra-soft{padding:3px 4px;font-size:10px}
 .library-scroll.dreamcast-library .region-icon{font-size:16px}
 .dc-online-grid{gap:1px}
 .dc-online-head .dc-online-long{display:none}
 .dc-online-head .dc-online-short{display:inline}
 .dc-online-grid .dc-status-dot{width:12px;height:12px;font-size:8px}
}
.library-scroll [hidden]{display:none}
.pill.serial{font-family:monospace;background:#263d61}
.achievement{color:#f5ca65;font-weight:700}
.column-picker{display:flex;align-items:center;gap:15px;flex-wrap:wrap;margin:15px 0;font-size:13px}
.column-picker label{white-space:nowrap;display:inline-flex;align-items:center;gap:5px}
.column-picker input[type=checkbox]{min-width:0;width:16px;height:16px;flex:none;margin:0;accent-color:#77a9ff}
@media(max-width:760px){.panel.library-scroll{max-height:65vh}}
.panel{background:#121c2e;border:1px solid #2a3851;border-radius:14px;overflow:hidden;margin-top:22px}
.toolbar{display:flex;gap:12px;flex-wrap:wrap;margin:23px 0}
input,select{color:#f0f5ff;background:#141d2f;border:1px solid #3a4d6b;padding:11px 13px;border-radius:10px;font-size:14px}
input{min-width:240px;flex:1}.btn{padding:11px 16px;border:1px solid #466ca4;background:#294671;border-radius:10px;color:white;cursor:pointer}
.btn:hover{background:#365c91}.label{font-size:13px;color:#aabbd2}.crumb{margin-bottom:18px;color:#9badc7}
.player-switch{display:flex;align-items:center;justify-content:space-between;gap:18px;flex-wrap:wrap}
.switch-dialog{width:min(calc(100% - 28px),430px);max-height:85vh;padding:26px;background:#151f32;color:#eaf0fc;border:1px solid #425d85;border-radius:18px;box-shadow:0 15px 60px #0008}
.switch-dialog::backdrop{background:#020715bb}
.switch-dialog h2{margin:8px 0 15px}
.switch-actions{display:flex;justify-content:flex-end;gap:10px;flex-wrap:wrap;margin-top:22px}
.switch-actions button{flex:1;min-width:110px}
.switch-actions button:disabled{opacity:.6;cursor:wait}
.game-title-row{display:grid;grid-template-columns:82px minmax(0,1fr);align-items:center;gap:16px;margin-bottom:18px;min-width:0;max-width:100%}.game-title-row:not(:has(.game-ra-icon:not([hidden]))){grid-template-columns:minmax(0,1fr)}.game-title-row:not(:has(.game-ra-icon:not([hidden])))>div{grid-column:1}.game-ra-icon[hidden],.game-cover[hidden]{display:none!important}.game-title-row h1{margin-bottom:4px}.game-ra-icon{width:82px;height:82px;object-fit:contain;border-radius:14px;background:#101a2c}.game-art-grid{display:flex;align-items:center;justify-content:center;min-height:140px;max-width:100%;overflow:hidden}.game-art-card{text-align:center;min-width:0;overflow:hidden}.game-art-card h2{text-align:center;margin:0 0 16px}.game-art-grid figure{margin:0;flex:1 1 145px;max-width:270px}.game-cover{display:block;width:auto;max-width:100%;height:auto;max-height:280px;margin:0 auto;object-fit:contain;border-radius:10px;background:#0b1020}.ps3-list-cover{float:left;width:38px;height:52px;object-fit:contain;margin:0 10px 3px 0;border-radius:4px}.game-art-grid figcaption{margin-top:9px;text-align:center}
.detail{columns:2;column-gap:18px;min-width:0;max-width:100%}.detail>section{break-inside:avoid;display:inline-block;width:100%;vertical-align:top;margin-bottom:18px}.detail .card{min-height:0;min-width:0;max-width:100%}.detail .card p{overflow-wrap:anywhere;word-break:normal}.detail-field{min-width:0;max-width:100%;overflow-wrap:anywhere;white-space:normal}.game-title-row>div{grid-column:2;min-width:0;max-width:100%;overflow-wrap:anywhere}.game-title-row .muted{margin:8px 0 0}.game-title-row h1,.crumb{overflow-wrap:anywhere}
.feature-strip{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 20px}.feature-chip{display:inline-flex;align-items:center;gap:7px;background:#1c2c45;border:1px solid #395476;border-radius:9px;padding:9px 12px;font-size:13px;color:#d6e5ff}.feature-chip .feature-glyph{font-size:18px;color:#91c5ff}.info-pairs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 16px}.info-pairs .detail-field{margin:5px 0;padding:7px 0}.meta-source{font-size:12px;margin:8px 0 0}.technical-details summary{cursor:pointer;font-weight:600;color:#bfd2f1;padding:9px 0}.technical-details .detail-field{margin:9px 0}.detail .card{padding:20px}.detail .card h2{margin:0 0 14px}header nav form{margin:0}
@media(max-width:760px){
 .detail{columns:1}
 .game-title-row{grid-template-columns:64px minmax(0,1fr);gap:12px;align-items:center}
 .game-title-row:not(:has(.game-ra-icon:not([hidden]))){grid-template-columns:minmax(0,1fr)}.game-title-row:not(:has(.game-ra-icon:not([hidden])))>div{grid-column:1}.game-ra-icon[hidden],.game-cover[hidden]{display:none!important}
 .game-title-row .game-ra-icon{width:64px;height:64px}
 .game-title-row h1{font-size:clamp(19px,5.5vw,27px);line-height:1.18;letter-spacing:-.5px}
 .game-title-row .muted{font-size:12px;line-height:1.35}
 .info-pairs{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
 .detail .card{padding:16px}
 .detail .card h2{margin-bottom:10px}
 .feature-strip{gap:6px;margin:9px 0 14px}
 .feature-chip{font-size:11px;padding:7px 9px}
 .game-art-card{padding:18px 16px}
 .game-art-card h2{margin-bottom:12px}
 .game-cover{max-height:230px;max-width:min(100%,230px)}
 main{padding:14px 14px calc(80px + env(safe-area-inset-bottom, 0px));min-width:0;max-width:100%;overflow-x:clip}
 h1{font-size:27px;letter-spacing:-.7px}
 h2{font-size:19px}
 th,td{padding:9px 6px}
 header{position:relative;padding:10px 14px;border-bottom:1px solid #263047}
 header .bar{display:flex;flex-direction:row;justify-content:space-between;align-items:center;gap:8px;min-width:0}
 header .brand{font-size:20px;letter-spacing:-.6px;white-space:nowrap}
 header nav{display:none}
 .mobile-actions{display:flex;align-items:center;gap:10px;font-size:12px;color:#afc0da}
 .mobile-actions form{margin:0}
 .mobile-actions button{font:inherit;color:#afc0da;background:transparent;border:0;padding:8px 3px;cursor:pointer}
 .mobile-nav{display:grid;position:fixed;z-index:40;bottom:0;left:0;right:0;width:100%;grid-template-columns:repeat(5,minmax(0,1fr));gap:1px;align-items:stretch;padding:7px 5px max(8px, calc(env(safe-area-inset-bottom, 0px) - 20px));border-top:1px solid #2a3851;background:#10192df5;backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px)}
 .mobile-nav a{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:4px;padding:8px 2px;border-radius:10px;color:#afc0da;min-width:0;font-size:10px;line-height:1.15;overflow-wrap:anywhere}
 .mobile-nav a .nav-icon{font-size:19px;line-height:1}
 .mobile-nav a[data-nav="/profile"] .nav-icon{font-size:26px;line-height:19px}
 .mobile-nav a[aria-current="page"]{background:#294671;color:#fff}
 .crumb{font-size:13px}
}
@media(max-width:360px){.mobile-nav a{font-size:9px}.mobile-nav a .nav-icon{font-size:17px}.mobile-nav a[data-nav="/profile"] .nav-icon{font-size:24px;line-height:17px}}

"""

def is_guest(request: Request) -> bool:
    from retrodb.session_auth import COOKIE, user_from_cookie
    return user_from_cookie(request.cookies.get(COOKIE, "")) == "__retrodb_guest__"

def page(title: str, body: str, guest: bool = False) -> HTMLResponse:
    from retrodb.session_auth import csrf_token
    signout_csrf = csrf_token()
    private_nav = '' if guest else '<a href="/profile">My profile</a><a href="/settings">Settings</a><a href="/online-services">Online services</a>'
    logout_label = "Leave guest view" if guest else "Sign out"
    heading = escape(title)
    mobile_links = [
        ("/", "⌂", "Dashboard"),
        ("/library", "▤", "Library"),
        ("/profile", "♙", "Profile"),
        ("/online-services", "◉", "Online"),
        ("/settings", "⚙", "Settings"),
    ]
    if guest:
        mobile_links = [item for item in mobile_links if item[0] not in ("/profile", "/online-services", "/settings")]
    mobile_nav = ''.join(
        f'<a href="{path}" data-nav="{path}"><span class="nav-icon" aria-hidden="true">{icon}</span><span>{label}</span></a>'
        for path, icon, label in mobile_links
    )
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>{heading} · RetroDB</title>
<meta name="theme-color" content="#10192d">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="RetroDB">
<meta name="application-name" content="RetroDB">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">
<style>{CSS}</style></head><body><header><div class="bar"><a class="brand" href="/">◈ RetroDB</a><div class="mobile-actions"><a href="https://github.com/theretrobristolian/retrodb" target="_blank" rel="noopener">GitHub ↗</a><form method="post" action="/logout"><input type="hidden" name="csrf_token" value="{signout_csrf}"><button type="submit">{logout_label}</button></form></div>
<nav><a href="/">Dashboard</a><a href="/library">Library</a><a href="/consoles">Systems</a>{private_nav}
<a href="https://github.com/theretrobristolian/retrodb" target="_blank" rel="noopener">GitHub ↗</a><form method="post" action="/logout" style="display:inline"><input type="hidden" name="csrf_token" value="{signout_csrf}"><button type="submit" style="border:0;color:#afc0da;background:transparent;cursor:pointer">{logout_label}</button></form></nav></div></header>
<main>{body}</main><div class="mobile-nav" aria-label="Mobile navigation">{mobile_nav}</div><script>(function(){{const p=location.pathname;document.querySelectorAll(".mobile-nav a").forEach(a=>{{const h=a.getAttribute("href");if((h==="/"&&p==="/")||(h==="/library"&&(p.startsWith("/library")||p.startsWith("/game/")))||(h!=="/"&&h!=="/library"&&p.startsWith(h)))a.setAttribute("aria-current","page");}})}})();</script></body></html>""")

PSP_SERIAL_RE = re.compile(r"(?<![A-Z0-9])([A-Z]{4})[-_ .]?(\d{5})(?![A-Z0-9])", re.I)
PS3_SERIAL_RE = re.compile(r"(?<![A-Z0-9])((?:BL|BC)[A-Z]{2})[-_ .]?(\d{5})(?![A-Z0-9])", re.I)
SERIAL_RE = re.compile(r"(SLUS|SLES|SCES|SCUS|SLPS|SLPM|SCAJ|SCPS|SLKA|SCKA|SCED|SCZS)[_. -]*([0-9]{3})[. -]*([0-9]{2})", re.I)

def disc_id(item: LibraryItem) -> str:
    if item.relative_path.startswith("roms/sony/playstationvita/app/"):
        return item.filename.upper()
    if any("/roms/sega/"+system+"/" in "/"+item.relative_path for system in ("atomiswave","model2","model3")):
        return PurePosixPath(item.filename).stem
    if "/roms/microsoft/xbox/" in "/" + item.relative_path:
        match = re.search(r"Xbox ID: ([0-9A-F]{8})", item.ra_hash_error or "")
        return match[1] if match else ""
    if "/roms/nintendo/gamecube/" in "/" + item.relative_path:
        match = re.search(r"GameCube ID: ([A-Z0-9]{6})(?:;|$)", item.ra_hash_error or "")
        return match[1] if match else ""
    if "/roms/sega/saturn/" in "/" + item.relative_path:
        match = re.search(r"Saturn product number: ([^;]+)", item.ra_hash_error or "")
        return match[1].strip() if match else ""
    if "/roms/sega/megacd/" in "/" + item.relative_path:
        match = re.search(r"Sega CD serial: ([^;]+)", item.ra_hash_error or "")
        return re.sub(r"\s*-\s*", "-", " ".join(match[1].split())) if match else ""
    if re.search(r"/roms/nintendo/wii/", "/" + item.relative_path, re.I):
        match = re.fullmatch(r"([A-Z0-9]{6})\.(?:wbfs|iso|rvz)", item.filename, re.I)
        return match.group(1).upper() if match else ""
    if re.search(r"/playstationportable/", item.relative_path, re.I):
        match_psp = PSP_SERIAL_RE.search(item.filename)
        return (match_psp.group(1) + match_psp.group(2)).upper() if match_psp else ""
    match3 = PS3_SERIAL_RE.search(item.filename)
    if match3:
        return (match3.group(1) + match3.group(2)).upper()
    match = SERIAL_RE.search(item.filename) or SERIAL_RE.search(item.relative_path)
    return f"{match.group(1).upper()}-{match.group(2)}{match.group(3)}" if match else ""

def sega32x_regions(filename: str) -> list[str]:
    """Read explicit region tokens; multi-region labels remain multi-region."""
    region_map = {"usa": "USA", "u": "USA", "europe": "Europe", "e": "Europe",
                  "japan": "Japan", "j": "Japan", "world": "World",
                  "asia": "Asia", "brazil": "Brazil", "australia": "Australia"}
    regions = []
    for group in re.findall(r"\(([^()]*)\)", filename):
        for token in re.split(r"[,/]", group):
            token = token.strip().lower()
            # GoodTools labels: JU = Japan/USA, JUE = Japan/USA/Europe.
            codes = {"ju": ("Japan", "USA"), "jue": ("Japan", "USA", "Europe")}.get(token)
            candidates = codes or (region_map[token],) if token in region_map or token in ("ju", "jue") else ()
            for candidate in candidates:
                if candidate not in regions:
                    regions.append(candidate)
    return regions


def sega32x_type(filename: str, ra_title: str = "") -> str:
    """Classify release type only from explicit ROM/RA naming evidence."""
    evidence = filename + " " + ra_title
    if re.search(r"~\s*hack\s*~|\bhack\b|\bpatch(?:ed)?\b|resurrection", evidence, re.I):
        return "Hack"
    if re.search(r"~\s*prototype\s*~|\bproto(?:type)?\b", evidence, re.I):
        return "Prototype"
    if re.search(r"\bhomebrew\b", evidence, re.I):
        return "Homebrew"
    return "Retail"


def sega32x_soft_pass(item: LibraryItem) -> bool:
    """Status is persisted in audit diagnostics, not inferred from title alone."""
    return ((item.ra_match_status or "").lower() == "review"
            and "Compatible alternate ZIP:" in (item.ra_hash_error or ""))


def sega32x_alternative_paths(item: LibraryItem) -> list[str]:
    """Extract audit-provided paths; they are only hints until DB verification."""
    if not sega32x_soft_pass(item):
        return []
    detail = item.ra_hash_error or ""
    match = re.search(r"(?:^|;\s*)Compatible alternate ZIP:\s*(.*?)(?:;\s*Suggested RA ID:|$)", detail)
    if not match:
        return []
    return [value.strip() for value in match.group(1).split(";") if value.strip()]


def sega32x_verified_alternative(db: Session, item: LibraryItem):
    """Link only a live exact-match ZIP from the same platform and suggested RA ID."""
    if not sega32x_soft_pass(item):
        return None
    match = re.search(r"(?:^|;\s*)Suggested RA ID:\s*(\d+)(?:;|$)", item.ra_hash_error or "")
    if not match:
        return None
    game_id = int(match.group(1))
    for relative in sega32x_alternative_paths(item):
        path = PurePosixPath(relative)
        if (path.is_absolute() or ".." in path.parts or path.suffix.lower() != ".zip"):
            continue
        db_path = (PurePosixPath("roms/sega/32x") / path).as_posix()
        alternative = db.scalar(select(LibraryItem).where(
            LibraryItem.source_id == item.source_id,
            LibraryItem.platform_id == item.platform_id,
            LibraryItem.relative_path == db_path,
            LibraryItem.is_missing.is_(False),
            LibraryItem.ra_game_id == game_id,
            func.lower(LibraryItem.ra_match_status) == "matched",
            LibraryItem.id != item.id,
        ).limit(1))
        if alternative is not None:
            return alternative
    return None


def sega32x_ra_label(item: LibraryItem, supported: bool) -> str:
    """Do not mistake title suggestions or exact no-set hashes for RA support."""
    if supported:
        return "Verified ROM hash; achievement set available"
    if item.ra_game_id and (item.ra_match_status or "").lower() == "matched":
        return "Verified ROM hash; no achievement set"
    detail = item.ra_hash_error or ""
    if "Compatible alternate ZIP:" in detail:
        return "Unverified local ROM; an exact verified alternative exists in your collection"
    if "Suggested RA ID:" in detail:
        return "Known title/alternative; local ROM MD5 is not registered with RA"
    return "No verified RetroAchievements match"


def disc_region(serial: str, platform_slug: str | None) -> tuple[str, str]:
    """Conservative region hints from filename/disc ID, not verified provenance."""
    if platform_slug == "playstation-vita":
        from retrodb.vita_sync import region
        label = region(serial)
        return {"North America":"🇺🇸","Europe":"🇪🇺","Japan":"🇯🇵","Asia":"🌏"}.get(label,"🌐"), label + " (title ID prefix)"
    if platform_slug == "wii" and len(serial) == 6:
        hints = {"E": ("🇺🇸", "USA"), "P": ("🇪🇺", "Europe"),
                 "J": ("🇯🇵", "Japan"), "K": ("🇰🇷", "Korea"),
                 "D": ("🇩🇪", "Germany"), "F": ("🇫🇷", "France"),
                 "I": ("🇮🇹", "Italy"), "S": ("🇪🇸", "Spain"),
                 "U": ("🇦🇺", "Australia"), "A": ("🌐", "World")}
        flag, label = hints.get(serial[3].upper(), ("🌐", "Unknown"))
        return flag, f"{label} (disc ID hint)"
    if platform_slug == "playstation-3" and serial:
        prefix = serial[:4].upper()
        if prefix in ("BLUS", "BCUS"):
            return ("🇺🇸", "North America (disc prefix)")
        if prefix in ("BLES", "BCES"):
            return ("🇪🇺", "Europe / PAL (disc prefix)")
        if prefix in ("BLJS", "BLJM", "BCJS", "BCJM"):
            return ("🇯🇵", "Japan (disc prefix)")
        return ("🌐", "Region unknown")
    if platform_slug == "playstation-portable" and serial:
        prefix = serial[:4].upper()
        if prefix in ("ULUS", "UCUS", "NPUH", "NPUG"):
            return ("🇺🇸", "North America (disc prefix)")
        if prefix in ("ULES", "UCES", "NPEH", "NPEG"):
            return ("🇪🇺", "Europe (disc prefix)")
        if prefix in ("ULJS", "ULJM", "UCJS", "UCJM", "NPJH", "NPJQ"):
            return ("🇯🇵", "Japan (disc prefix)")
        return ("🌐", "Region unknown")
    if platform_slug in ("sega-32x", "sg1000", "gamegear", "master-system", "gameboy", "gameboycolor", "gameboyadvance", "megacd", "saturn", "dreamcast", "gamecube"):
        # Region labels are filename claims, not proof of RA compatibility.
        regions = sega32x_regions(serial)
        if not regions:
            return ("🌐", "Region unknown")
        flags = {"USA": "🇺🇸", "Europe": "🇪🇺", "Japan": "🇯🇵",
                 "World": "🌐", "Asia": "🌏", "Brazil": "🇧🇷",
                 "Australia": "🇦🇺"}
        return (" ".join(flags[x] for x in regions),
                ", ".join(regions) + " (filename)")
    if platform_slug not in ("playstation", "playstation-2") or not serial:
        return ("🌐", "Region unknown")
    prefix = serial.split("-", 1)[0].upper()
    if prefix in ("SLUS", "SCUS"):
        return ("🇺🇸", "North America (disc prefix)")
    if prefix in ("SLES", "SCES", "SCED"):
        return ("🇪🇺", "Europe / PAL (disc prefix)")
    if prefix in ("SLPS", "SLPM", "SCPS"):
        return ("🇯🇵", "Japan (disc prefix)")
    return ("🌐", "Region unknown")

GAMEDB_CACHE = Path("/var/cache/retrodb/providers/gamedb")

@lru_cache(maxsize=8)
def _gamedb_titles(slug: str, mtime_ns: int) -> dict[str, str]:
    try:
        return load_gamedb(GAMEDB_CACHE, slug)
    except (OSError, ValueError):
        return {}

def gamedb_title(item: LibraryItem, slug: str | None) -> str:
    if slug not in ("playstation", "playstation-2", "playstation-3", "playstation-portable"):
        return ""
    serial = disc_id(item)
    if not serial:
        return ""
    cache = GAMEDB_CACHE / f"{slug}.json"
    try:
        titles = _gamedb_titles(slug, cache.stat().st_mtime_ns)
    except OSError:
        return ""
    return titles.get(serial, "")

# Only verified PS1 disc-to-volume identities. Extend as catalogues are reviewed;
# never assign disc order alphabetically or from unverified region variants.
PS1_DISC_NUMBERS = {
    "SLUS-00594": 1, "SLUS-00776": 2,  # Metal Gear Solid
    "SLUS-00544": 1, "SLUS-00556": 2,  # G-Police
    "SLUS-00710": 1, "SLUS-00731": 2,  # Abe's Exoddus
    "SLPS-01995": 1, "SLPS-01996": 2,  # Geppy-X (four discs)
    "SLPS-01997": 3, "SLPS-01998": 4,
    "SLUS-00920": 1, "SLUS-01056": 2,  # Fear Effect (USA)
    "SLUS-01057": 3, "SLUS-01058": 4,
    "SLUS-01266": 1, "SLUS-01275": 2,  # Fear Effect 2: Retro Helix (USA)
    "SLUS-01276": 3, "SLUS-01277": 4,
    "SLUS-01201": 1, "SLUS-01377": 2,  # Alone in the Dark: The New Nightmare (USA)
    "SLES-02801": 1, "SLES-12801": 2,  # UK / English
    "SLES-02802": 1, "SLES-12802": 2,  # French
    "SLES-02803": 1, "SLES-12803": 2,  # German
    "SLES-02804": 1, "SLES-12804": 2,  # Spanish
    "SLES-02805": 1, "SLES-12805": 2,  # Italian
}
DISC_MARKER = re.compile(r"\\((?:Disc|Disk|CD)\\s*(\\d+)(?:\\s*(?:of|/)\\s*\\d+)?\\)", re.I)
REV_MARKER = re.compile(r"\\s*\\((?:Rev(?:ision)?\\s*\\d+(?:\\.\\d+)?|v\\d+(?:\\.\\d+)?)\\)", re.I)


# Display aliases only: never rename ROMs or change verified RA identities.
MEGACD_DISPLAY_ALIASES = {
    "beastii": "Shadow of the Beast II",
    "shadowofthebeastii": "Shadow of the Beast II",
    "battlefrenzy": "Bloodshot / Battle Frenzy",
    "bloodshot": "Bloodshot / Battle Frenzy",
    "bloodshotbattlefrenzy": "Bloodshot / Battle Frenzy",
    "battlefrenzybloodshot": "Bloodshot / Battle Frenzy",
    "blackholeassault": "Black Hole Assault",
    "ah3thunderstrike": "AH-3 ThunderStrike",
    "sonicmegamix": "Sonic the Hedgehog - Megamix",
    "sonicthehedgehogmegamix": "Sonic the Hedgehog - Megamix",
    "battlecorps": "BattleCorps",
    "flink": "The Misadventures of Flink",
    "themisadventuresofflink": "The Misadventures of Flink",
    "mickeymania": "Mickey Mania: The Timeless Adventures of Mickey Mouse",
    "mickeymaniathetimelessadventuresofmickeymouse": "Mickey Mania: The Timeless Adventures of Mickey Mouse",
    "championshipsoccer94": "Championship Soccer '94 / Sensible Soccer",
    "sensiblesoccer": "Championship Soccer '94 / Sensible Soccer",
    "eccothetidesoftime": "Ecco: The Tides of Time",
    "earthwormjimspecialedition": "Earthworm Jim: Special Edition",
    "wwfrageinthecage": "WWF: Rage in the Cage",
    "theadventuresofbatmanandrobin": "The Adventures of Batman & Robin",
    "theadventuresofbatmanrobin": "The Adventures of Batman & Robin",
}


def megacd_display_alias(title: str, filename: str) -> str:
    """Display-only canonical titles; filename is authoritative for edition details."""
    def key(value):
        base = re.sub(r"\s*\([^()]*\)", "", value)
        base = re.sub(r"^\s*~\s*(?:Hack|Unlicensed|Prototype|Homebrew|Demo)\s*~\s*", "", base, flags=re.I)
        base = re.sub(r"^(.+?), (The|A|An)$", r"\2 \1", base.strip(), flags=re.I)
        return re.sub(r"[^a-z0-9]", "", base.casefold())

    # Use the filename before the RA title, which can describe multiple editions.
    canonical = next((MEGACD_DISPLAY_ALIASES[k] for k in (key(filename), key(title))
                      if k in MEGACD_DISPLAY_ALIASES), None)
    result = canonical or title
    result = re.sub(r"^\s*~\s*(?:Hack|Unlicensed|Prototype|Homebrew|Demo)\s*~\s*", "", result, flags=re.I)
    regions = {"usa", "europe", "japan", "world", "brazil", "asia", "australia",
               "korea", "canada", "france", "germany", "spain", "italy", "uk"}
    def is_region(group):
        tokens = [p.strip().casefold() for p in re.split(r"[,/]", group)]
        return bool(tokens) and all(p in regions for p in tokens)

    # Retain every non-region filename qualifier except release types shown in pills.
    # This covers Disc 1/2, RE3, 32X CD, magazine demo names and language codes.
    release_types = {"unl", "unlicensed", "hack", "prototype", "proto", "homebrew"}
    qualifiers = []
    for group in re.findall(r"\(([^()]*)\)", filename):
        if not is_region(group) and group.strip().casefold() not in release_types:
            qualifiers.append("(" + group + ")")

    def clean_group(match):
        group = match.group(1)
        return "" if is_region(group) or group.strip().casefold() in release_types else match.group(0)

    result = re.sub(r"\(([^()]*)\)", clean_group, result)
    # Preserve explicit 32X CD and demo markers even when outside parentheses.
    for marker in (r"\b(?:Sega\s+CD\s+32X|32X\s+CD|32X)\b", r"\bDemo\b"):
        match = re.search(marker, filename, re.I)
        if match and not re.search(marker, result, re.I):
            # Parenthesized variants are appended below without duplication.
            if not any(re.search(marker, q, re.I) for q in qualifiers):
                qualifiers.append("(" + match.group(0) + ")")
    for qualifier in qualifiers:
        if qualifier.casefold() not in result.casefold():
            result += " " + qualifier
    return re.sub(r"\s{2,}", " ", result).strip()



def dreamcast_region(item):
    reference = getattr(item, "dreamcast_reference", None)
    region = reference.get("region") if reference else None
    if region in ("Japan", "USA"):
        return {"Japan": "🇯🇵", "USA": "🇺🇸"}[region], region + " (matched reference release hint)"
    return disc_region(item.filename, "dreamcast")


def name(item: LibraryItem, slug: str | None = None) -> str:
    filename = PurePosixPath(item.filename).stem
    title = (filename if slug == "playstation-3" else
             ((item.ra_game_title or "").strip() or gamedb_title(item, slug) or filename))
    if slug == "dreamcast":
        return dreamcast_display_name(item.filename, title, getattr(item, "dreamcast_reference", None))
    if slug == "playstation" and disc_id(item) == "SLES-03120":
        title = "3, 2, 1, Smurf! My First Racing Game"
    title = re.sub(r"^(?:OLD_|NEW_)", "", title, flags=re.I)
    title = SERIAL_RE.sub("", title)
    if slug == "sega-32x":
        title = re.sub(r"^\s*\[32X\]\s*", "", title, flags=re.I)
        title = re.sub(r"^\s*~\s*(?:Prototype|Hack|Homebrew)\s*~\s*", "", title, flags=re.I)
        # Prefer the searchable short title over official alias lists.
        if "|" in title:
            title = title.split("|")[-1].strip()
        title = re.sub(r"\s*\([^)]*\)\s*$", "", title) if not item.ra_game_title else title
    if slug == "megacd":
        title = re.sub(r"^~(?:Hack|Unlicensed|Prototype|Homebrew)~\s*", "", title, flags=re.I)
        title = re.sub(r"\s*\((?:USA|Europe|Japan|World|Brazil|USA, Brazil|En,Fr,De,Es|Unl)\)", "", title, flags=re.I)
        match = re.match(r"^(.+?), (The|A|An)(.*)$", title, re.I)
        if match:
            title = match[2] + " " + match[1] + match[3]
    if slug == "playstation-portable":
        title = PSP_SERIAL_RE.sub("", title)
        title = re.sub(r"\s*\[\s*(?:[A-Z]{4}[-_. ]?\d{5}|(?:RA[-_. ]?)?\d{4,8})\s*\]", "", title, flags=re.I)
    if slug == "playstation-3":
        title = PS3_SERIAL_RE.sub("", title)
        title = re.sub(r"\[\s*\]", "", title)
    # A removed disc serial can leave an empty [] in a display title.
    title = re.sub(r"\[\s*\]|\{\s*\}|\(\s*\)", " ", title)
    title = title.replace("_", " ")
    title = REV_MARKER.sub("", title)
    title = re.sub(r"\\s*\\((?:USA|Europe|Japan|World|En|Fr|De)\\)\\s*$", "", title, flags=re.I)
    title = re.sub(r"\s{2,}", " ", title).strip(" -._")
    if slug == "playstation":
        serial = disc_id(item)
        # A visible filename disc number remains useful even when RA/GameDB
        # supplies a shared title for every disc of the same game.
        disc = (PS1_DISC_NUMBERS.get(serial)
                or (int(DISC_MARKER.search(filename).group(1)) if DISC_MARKER.search(filename) else None))
        if disc:
            title = DISC_MARKER.sub("", title).strip()
            title += f" (Disc {disc})"
    if slug == "megacd":
        title = megacd_display_alias(title, filename)
    if slug == "gamecube":
        title = re.sub(r"\\s*\\((?:USA|Europe|Japan|World|Asia|Australia|Brazil)(?:,\\s*(?:USA|Europe|Japan|World|Asia|Australia|Brazil))*\\)", "", title, flags=re.I)
        for qualifier in re.findall(r"\\((?:Disc[^)]*|Rev[^)]*|v\\d[^)]*|Version[^)]*|Alt[^)]*)\\)", filename, re.I):
            if qualifier.casefold() not in title.casefold():
                title += " " + qualifier
    return title or filename

RA_CACHE = Path("/var/cache/retrodb/providers/retroachievements")


@lru_cache(maxsize=8)
def _ra_achievement_counts(slug: str, mtime_ns: int) -> dict[int, int]:
    try:
        rows = json.loads((RA_CACHE / f"{slug}.json").read_text(encoding="utf-8"))
        return {int(row["ID"]): int(row.get("NumAchievements", 0))
                for row in rows if isinstance(row, dict) and "ID" in row}
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def ra_supported(item: LibraryItem, slug: str | None = None) -> bool:
    """Gold means a matched disc AND a confirmed nonempty achievement set."""
    if not item.ra_game_id or (item.ra_match_status or "").lower() != "matched":
        return False
    if slug not in ("playstation", "playstation-2", "playstation-portable", "sega-32x", "sg1000", "gamegear", "master-system", "gameboy", "gameboycolor", "gameboyadvance", "megacd", "saturn", "dreamcast", "gamecube"):
        return False
    path = RA_CACHE / f"{slug}.json"
    try:
        counts = _ra_achievement_counts(slug, path.stat().st_mtime_ns)
    except OSError:
        return False  # Missing catalogue is not proof of achievements.
    return counts.get(int(item.ra_game_id), 0) > 0

def platform_counts(db: Session):
    stmt = (select(Platform, func.count(LibraryItem.id))
            .outerjoin(LibraryItem, (LibraryItem.platform_id == Platform.id) & (LibraryItem.is_missing.is_(False))
                       & or_(Platform.slug != "playstation",
                             func.lower(LibraryItem.extension).in_(("cue", "chd", "pbp", "iso", "cso", "zso"))))
            .group_by(Platform.id).order_by(Platform.name))
    return db.execute(stmt).all()

def media_verification_snapshots():
    """Read bounded, aggregate-only snapshots; never expose local paths or errors."""
    allowed = {"playstation", "playstation-2", "playstation-3", "playstation-portable",
               "megacd", "saturn", "dreamcast", "gamecube", "wii", "xbox"}
    states = {"EXACT", "STRUCTURE_CHECKED", "DESCRIPTOR_CHECKED", "NOT_HASHED",
              "SIZE_NOT_IN_DAT", "NO_REFERENCE_MATCH", "FORMAT_NOT_CHECKED", "STRUCTURE_REVIEW", "ERROR"}
    try:
        path = Path("/var/lib/retrodb/reports/media-verification-summary.json")
        with path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            return {}
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {}
        result = {}
        for slug, entry in data.items():
            if slug not in allowed or not isinstance(entry, dict):
                continue
            counts = entry.get("counts", {})
            if not isinstance(counts, dict):
                counts = {}
            result[slug] = {
                "state": entry.get("state"),
                "counts": {key: value for key, value in counts.items()
                           if key in states and type(value) is int and 0 <= value <= 10000000},
                "checked_at": str(entry.get("checked_at", ""))[:40],
            }
        return result
    except (OSError, ValueError, TypeError):
        return {}


@router.get("/", response_class=HTMLResponse)
def homepage(request: Request, db: Session = Depends(get_session)):
    """Collection-first dashboard using live inventory and cached RA metadata."""
    platforms = [(p, int(n)) for p, n in platform_counts(db) if n]
    total = sum(n for _, n in platforms)
    guest = is_guest(request)
    playable = (LibraryItem.is_missing.is_(False) &
                or_(Platform.slug != "playstation",
                    func.lower(LibraryItem.extension).in_(("cue", "chd", "pbp", "iso", "cso", "zso"))))
    matched = db.execute(select(Platform.slug, LibraryItem.ra_game_id, func.count(LibraryItem.id))
                         .join(Platform, Platform.id == LibraryItem.platform_id)
                         .where(playable, LibraryItem.ra_game_id.is_not(None),
                                func.lower(LibraryItem.ra_match_status) == "matched")
                         .group_by(Platform.slug, LibraryItem.ra_game_id)).all()
    achievements = Counter()
    catalogues = {}
    supported = {"playstation", "playstation-2", "playstation-portable", "sega-32x",
                 "sg1000", "gamegear", "master-system", "gameboy", "gameboycolor", "gameboyadvance", "megacd", "saturn", "dreamcast", "gamecube"}
    for slug, game_id, count in matched:
        if slug not in supported:
            continue
        if slug not in catalogues:
            try:
                catalogues[slug] = _ra_achievement_counts(slug, (RA_CACHE / f"{slug}.json").stat().st_mtime_ns)
            except OSError:
                catalogues[slug] = {}
        if catalogues[slug].get(int(game_id), 0) > 0:
            achievements[slug] += int(count)
    dat_systems = {"gameboy", "gameboycolor", "gameboyadvance", "gamegear", "master-system", "sg1000", "sega-32x"}
    dat_counts = dict(db.execute(select(Platform.slug, func.count(LibraryItem.id))
                      .join(Platform, Platform.id == LibraryItem.platform_id)
                      .where(playable, Platform.slug.in_(dat_systems),
                             LibraryItem.ra_hash_error.like("%No-Intro DAT: EXACT%"))
                      .group_by(Platform.slug)).all())
    dat_checked = dict(db.execute(select(Platform.slug, func.count(LibraryItem.id))
                       .join(Platform, Platform.id == LibraryItem.platform_id)
                       .where(playable, Platform.slug.in_(dat_systems),
                              or_(*[LibraryItem.ra_hash_error.like("%No-Intro DAT: " + state + "%")
                                    for state in ("EXACT", "UNMATCHED", "AMBIGUOUS")]))
                       .group_by(Platform.slug)).all())
    media = media_verification_snapshots()
    media_totals = Counter()
    for snapshot in media.values():
        if snapshot["state"] == "completed":
            media_totals.update(snapshot["counts"])
    media_summary = ""
    if media:
        completed = sum(x["state"] == "completed" for x in media.values())
        media_summary = (
            f'<div class="dash-dat-summary"><strong>Disc media verification</strong> · '
            f'{completed}/{len(media)} platform reports completed · '
            f'{media_totals["EXACT"]:,} exact file/track matches · '
            f'{media_totals["STRUCTURE_CHECKED"]:,} container checks · '
            f'{media_totals["DESCRIPTOR_CHECKED"]:,} descriptor checks · '
            f'{media_totals["NOT_HASHED"]:,} awaiting hashes · '
            f'{media_totals["ERROR"] + media_totals["STRUCTURE_REVIEW"]:,} read/structure reviews'
            '<div class="muted">Latest platform snapshots; media files and tracks, not unique games. '
            'Structural checks do not verify payload integrity.</div></div>')
    groups = {}
    for p, count in platforms:
        maker = (p.manufacturer or "Other").strip()
        if p.slug in {"atomiswave", "model2", "model3", "naomi", "naomi2", "model1"}:
            maker = "Arcade"
        elif maker.casefold().startswith("sony"):
            maker = "Sony"
        groups.setdefault(maker, []).append((p, count))
    sections = []
    for maker, systems in sorted(groups.items(), key=lambda pair: (pair[0] == "Arcade", -sum(n for _, n in pair[1]), pair[0])):
        subtotal = sum(n for _, n in systems)
        cards = []
        for p, count in sorted(systems, key=lambda pair: (pair[0].release_date is None, str(pair[0].release_date or ""), pair[0].name)):
            year = str(p.release_date.year) if p.release_date else "Arcade / console"
            ra = achievements[p.slug]
            badge = f'<span class="dash-ra">★ {ra:,} with achievements</span>' if ra else ''
            verified = dat_counts.get(p.slug, 0)
            checked = dat_checked.get(p.slug, 0)
            dat_badge = (f'<span class="dash-dat">✓ DAT: {verified:,}/{count:,} verified</span>'
                         if checked else '<span class="muted">DAT not yet checked</span>' if p.slug in dat_systems else '')
            snapshot = media.get(p.slug)
            if snapshot:
                if snapshot["state"] == "completed":
                    mc = snapshot["counts"]
                    dat_badge += (f'<span class="dash-dat">Media: {mc.get("EXACT", 0):,} exact · '
                                  f'{mc.get("STRUCTURE_CHECKED", 0)+mc.get("DESCRIPTOR_CHECKED", 0):,} structure/descriptor</span>'
                                  f'<span class="muted">Checked {escape(snapshot["checked_at"][:10])}</span>')
                else:
                    dat_badge += '<span class="muted">Media audit incomplete</span>'
            cards.append(f'<a class="dash-system" href="/library/{quote(p.slug)}">'
                         f'<span class="dash-year">{escape(year)}</span>'
                         f'<strong>{escape(p.name)}</strong><span class="dash-count">{count:,} entries</span>'
                         f'{badge}{dat_badge}<span class="dash-arrow" aria-hidden="true">↗</span></a>')
        sections.append(f'<section class="dash-maker"><div class="dash-head"><h3>{escape(maker)}</h3>'
                        f'<span class="muted">{len(systems)} {"system" if len(systems) == 1 else "systems"} · {subtotal:,} entries</span></div>'
                        f'<div class="dash-grid">{"".join(cards)}</div></section>')
    try:
        mounts = Path("/proc/mounts").read_text(encoding="utf-8")
        nas_mounted = any(line.split()[1:3] == ["/mnt/retrodb-retronas", "cifs"] for line in mounts.splitlines())
    except OSError:
        nas_mounted = False
    nas_status = "RetroNAS mounted" if nas_mounted else "RetroNAS mount not confirmed"
    nas_class = "ready" if nas_mounted else "unknown"
    private = "" if guest else (
        '<a class="dash-link" href="/profile"><strong>My profile</strong><span>Achievement progress →</span></a>'
        '<a class="dash-link" href="/online-services"><strong>Online services</strong><span>xeRAbora &amp; XLink Kai →</span></a>'
        '<a class="dash-link" href="/settings"><strong>Settings</strong><span>Library &amp; server management →</span></a>')
    return page("Dashboard", f"""<div class="dash">
<div class="dash-hero"><div class="eyebrow">The Retro Bristolian · Digital collection</div>
<h1>Explore your collection.</h1><p class="muted">Your games, classic hardware and RetroAchievements in one place.</p>
<div class="dash-actions"><a class="btn" href="/library">Browse library →</a><a class="btn secondary" href="/consoles">Explore systems →</a></div></div>
<div class="dash-metrics">
<div class="card"><span class="label">Playable entries</span><div class="metric">{total:,}</div><span class="muted">Games &amp; disc entries</span></div>
<div class="card"><span class="label">Systems</span><div class="metric">{len(platforms)}</div><span class="muted">{len(groups)} collection groups</span></div>
<div class="card"><span class="label">Achievement-ready entries</span><div class="metric achievement">{sum(achievements.values()):,}</div><span class="muted">Verified matches with achievement sets</span></div></div>
<div class="dash-dat-summary"><strong>ROM verification</strong> · {sum(dat_counts.values()):,} exact DAT matches / {sum(dat_checked.values()):,} checked entries · {sum(n for p,n in platforms if p.slug in dat_systems):,} eligible cartridge entries</div>
{media_summary}
<div class="dash-head dash-main"><h2>Your systems</h2><a href="/consoles">Hardware catalogue →</a></div>
{"".join(sections) or '<p class="muted">No active library entries yet.</p>'}
<div class="dash-head dash-main"><h2>Collection &amp; services</h2><span class="dash-status {nas_class}">{nas_status}</span></div>
<div class="dash-grid">{private}<a class="dash-link" href="https://retroachievements.org/" target="_blank" rel="noopener"><strong>RetroAchievements</strong><span>Community &amp; game sets ↗</span></a></div>
<p class="muted dash-foot">Live database counts · PlayStation track files excluded · Achievement totals reflect cached verified sets.</p>
</div>""", guest=guest)


@router.get("/consoles", response_class=HTMLResponse)
def consoles(request: Request, db: Session = Depends(get_session),
             manufacturer: str = "", generation: str = "", sort: str = "release"):
    """Platform catalogue, separate from the dashboard."""
    platforms = platform_counts(db)
    arcade_slugs = {"atomiswave","model2","model3"}
    makers = sorted({p.manufacturer for p, _ in platforms if p.manufacturer})
    generations = sorted({p.generation for p, _ in platforms if p.generation is not None})
    def option(value, label, current):
        selected = ' selected' if str(value) == str(current) else ''
        return f'<option value="{escape(str(value), quote=True)}"{selected}>{escape(str(label))}</option>'
    maker_options = option("", "All manufacturers", manufacturer) + "".join(
        option(m, m, manufacturer) for m in makers)
    gen_options = option("", "All generations", generation) + "".join(
        option(g, f"Generation {g}", generation) for g in generations)
    sort_options = "".join(option(v, lbl, sort) for v, lbl in (
        ("release", "Release year"), ("name", "Name"), ("manufacturer", "Manufacturer"),
        ("generation", "Generation"), ("collection", "Collection size")))
    filtered = [(p, count) for p, count in platforms
                if (not manufacturer or p.manufacturer == manufacturer)
                and (not generation or str(p.generation) == generation)]
    if sort == "name":
        filtered.sort(key=lambda x: x[0].name.casefold())
    elif sort == "manufacturer":
        filtered.sort(key=lambda x: ((x[0].manufacturer or "").casefold(), x[0].name.casefold()))
    elif sort == "generation":
        filtered.sort(key=lambda x: (x[0].generation is None, x[0].generation or 0, x[0].name))
    elif sort == "collection":
        filtered.sort(key=lambda x: (-x[1], x[0].name))
    else:
        filtered.sort(key=lambda x: (x[0].release_date is None, str(x[0].release_date or ""), x[0].name))
    cards = []
    for p, count in filtered:
        subtitle = " · ".join(v for v in (
            p.manufacturer or "", "Arcade" if p.slug in arcade_slugs else "Console", f"Generation {p.generation}" if p.generation and p.slug not in arcade_slugs else "",
            str(p.release_date.year) if p.release_date else "") if v)
        cards.append(f'<a class="card" href="/consoles/{quote(p.slug)}">'
                     f'<div class="eyebrow">{escape(subtitle or "Console")}</div>'
                     f'<h2>{escape(p.name)}</h2><div class="metric">{count:,}</div>'
                     '<span class="muted">games · Explore →</span></a>')
    return page("Systems", f"""<div class="eyebrow">Systems catalogue</div>
<h1>Systems</h1><p class="muted">Discover platforms by manufacturer, generation or release year.</p>
<form action="/consoles" method="get" class="panel" style="display:flex;gap:12px;flex-wrap:wrap;align-items:end">
<label>Manufacturer <select name="manufacturer">{maker_options}</select></label>
<label>Generation <select name="generation">{gen_options}</select></label>
<label>Sort <select name="sort">{sort_options}</select></label>
<button type="submit">Apply filters</button></form>
<p class="muted">{len(filtered)} of {len(platforms)} platforms</p>
<div class="grid">{''.join(cards) or '<p class="muted">No consoles match these filters.</p>'}</div>""",
                guest=is_guest(request))


def dc_status_dot(indicator):
    glyph = {"green": "✓", "red": "×", "amber": "?", "na": "–"}[indicator.state]
    label = escape(f"{indicator.label}: {indicator.detail}", quote=True)
    return f'<span class="dc-status-dot {indicator.state}" role="img" aria-label="{label}" title="{label}">{glyph}</span>'


def dc_online_header():
    columns = (("BBA", "B", "Original broadband adapter support"), ("Modem", "M", "Original modem support"), ("Patch", "P", "DreamPi patched image"), ("DreamPi", "D", "DreamPi online candidate"), ("DCNet", "C", "DCNet / Flycast online candidate"))
    return '<th data-column="flycast" scope="col" aria-label="Online: BBA, modem, DreamPi patch, DreamPi, DCNet"><div class="dc-online-grid dc-online-head">' + "".join(
        f'<span title="{description}"><span class="dc-online-long">{label}</span><span class="dc-online-short">{short}</span></span>'
        for label, short, description in columns) + '</div></th>'


def browse(request: Request, db: Session, slug: str | None, q: str, letter: str,
           page_number: int, ra_filter: str = "all", sort_by: str = "title", order: str = "asc",
           console_filter: str = "", generation: str = "", region: str = "", online_filter: str = "all"):
    dreamcast_only = slug == "dreamcast"
    if not dreamcast_only:
        online_filter = "all"
    platform = None
    if slug:
        platform = db.scalar(select(Platform).where(Platform.slug == slug))
        if platform is None:
            raise HTTPException(404, "Console not found")
    stmt = select(LibraryItem).where(LibraryItem.is_missing.is_(False))
    # A PS1 BIN is a track payload, not an additional game. Display its CUE
    # entry point instead; keep BIN records in storage for diagnostics.
    ps1_id = db.scalar(select(Platform.id).where(Platform.slug == "playstation"))
    if ps1_id is not None:
        stmt = stmt.where(or_(LibraryItem.platform_id != ps1_id,
                              func.lower(LibraryItem.extension).in_(("cue", "chd", "pbp", "iso", "cso", "zso"))))
    if platform:
        stmt = stmt.where(LibraryItem.platform_id == platform.id)
    elif console_filter:
        stmt = stmt.where(LibraryItem.platform_id.in_(
            select(Platform.id).where(Platform.slug == console_filter)))
    if generation:
        stmt = stmt.where(LibraryItem.platform_id.in_(
            select(Platform.id).where(Platform.generation == int(generation))))
    if region:
        prefixes = {"usa": ("SLUS", "SCUS", "BLUS", "BCUS"), "europe": ("SLES", "SCES", "BLES", "BCES"),
                    "japan": ("SLPS", "SLPM", "SCPS", "BLJS", "BLJM", "BCJS", "BCJM")}.get(region, ())
        if prefixes:
            stmt = stmt.where(or_(*(LibraryItem.filename.ilike(f"%{prefix}%")
                                    for prefix in prefixes),
                                    LibraryItem.filename.op("~*")(r"\((?:[^()]*,\s*)?" + {"usa":"USA","europe":"Europe","japan":"Japan"}[region] + r"(?:\s*,[^()]*)?\)")))
    # Sort on the same basic cleanup used to display filename fallbacks.
    # This avoids sorting missing-RA titles under their disc serial rather than title.
    filename_stem = func.regexp_replace(LibraryItem.filename, r"\.[^.]+$", "", "g")
    no_serial = func.regexp_replace(filename_stem,
                                    r"(SLUS|SLES|SCES|SCUS|SLPS|SLPM|SCAJ|SCPS|SLKA|SCKA|SCED|SCZS)[_. -]*[0-9]{3}[. -]*[0-9]{2}",
                                    "", "gi")
    fallback_title = func.btrim(func.replace(no_serial, "_", " "), " .-_")
    display_title = func.coalesce(func.nullif(LibraryItem.ra_game_title, ""), fallback_title)
    platform_names = {p.id: p.slug for p in db.scalars(select(Platform)).all()} if not platform else {}
    def item_slug(item):
        return platform.slug if platform else platform_names.get(item.platform_id)
    # GameDB cache lookup is local and deterministic. Resolve before paging so
    # alphabet filtering and sorting use exactly the title displayed to users.
    if sort_by == "title" or letter or q or online_filter != "all" or ra_filter in ("yes", "other", "unmatched", "review"):
        candidate_items = db.scalars(stmt.order_by(LibraryItem.id.asc())).all()
        if q:
            term = q.casefold()
            candidate_items = [i for i in candidate_items if term in name(i, item_slug(i)).casefold()
                               or term in i.filename.casefold() or term in disc_id(i).casefold()]
        if letter:
            candidate_items = [i for i in candidate_items if name(i, item_slug(i)).casefold().startswith(letter.casefold())]
        if online_filter != "all":
            candidate_items = [i for i in candidate_items if dreamcast_online_matches(
                dreamcast_online(i.filename, i.ra_game_title or "", getattr(i, "dreamcast_reference", None)), online_filter)]
        matched_filter = lambda i: ra_supported(i, item_slug(i))
        if ra_filter == "yes":
            candidate_items = [i for i in candidate_items if matched_filter(i)]
        elif ra_filter == "other":
            candidate_items = [i for i in candidate_items if not matched_filter(i)]
        elif ra_filter == "unmatched":
            candidate_items = [i for i in candidate_items if i.ra_match_status == "unmatched"]
        elif ra_filter == "review":
            candidate_items = [i for i in candidate_items if "Collection status: REVIEW" in (i.ra_hash_error or "") or i.ra_match_status == "review"]
        if sort_by == "title":
            candidate_items.sort(key=lambda i: (name(i, item_slug(i)).casefold(), i.id), reverse=(order == "desc"))
        elif sort_by == "disc":
            candidate_items.sort(key=lambda i: (disc_id(i).casefold(), i.id), reverse=(order == "desc"))
        elif sort_by == "id":
            candidate_items.sort(key=lambda i: (i.ra_game_id is None, i.ra_game_id or 0, i.id), reverse=(order == "desc"))
        else:
            candidate_items.sort(key=lambda i: ((i.ra_match_status or "").casefold(), i.id), reverse=(order == "desc"))
        count = len(candidate_items)
        items = candidate_items[(page_number-1)*100:page_number*100]
    else:
        matched = (LibraryItem.ra_game_id.is_not(None) & (func.lower(LibraryItem.ra_match_status) == "matched"))
        if ra_filter == "yes":
            stmt = stmt.where(matched)
        elif ra_filter == "other":
            stmt = stmt.where(~matched)
        count = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        sort_expr = {"id": LibraryItem.ra_game_id,
                     "ra": func.lower(func.coalesce(LibraryItem.ra_match_status, "")),
                     "disc": func.lower(LibraryItem.filename)}.get(sort_by, LibraryItem.filename)
        items = db.scalars(stmt.order_by((sort_expr.desc() if order == "desc" else sort_expr.asc()).nulls_last(),
                                         LibraryItem.id.asc()).limit(100).offset((page_number-1)*100)).all()
    base = "/library" + ("/" + quote(slug) if slug else "")
    from urllib.parse import urlencode
    def link(**changes):
        args = dict(q=q,letter=letter,ra=ra_filter,sort=sort_by,order=order,page=page_number,console=console_filter,generation=generation,region=region)
        if dreamcast_only:
            args["online"] = online_filter
        args.update(changes)
        return base + "?" + urlencode(args)
    alphabet = ' '.join(f'<a class="pill" href="{escape(link(letter=c,page=1), quote=True)}">{c}</a>' for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')
    xbox_only = slug == "xbox"
    ps3_only = slug == "playstation-3"
    no_ra = ps3_only or xbox_only or slug in ("atomiswave","model2","model3","playstation-vita")
    sega32_only = slug == "sega-32x"
    gamecube_only = slug == "gamecube"
    rows = []
    for item in items:
        disc = disc_id(item)
        supported = ra_supported(item, item_slug(item))
        region_flag, region_label = disc_region(item.filename if item_slug(item) in ("sega-32x", "sg1000", "gamegear", "master-system", "gameboy", "gameboycolor", "gameboyadvance", "megacd", "saturn", "dreamcast", "gamecube") else disc, item_slug(item))
        if item_slug(item) == "dreamcast":
            region_flag, region_label = dreamcast_region(item)
        badge = sega32x_ra_label(item, supported) if item_slug(item) == "sega-32x" else ('Verified RetroAchievements hash and achievement set' if supported else ('Registered hash; no achievement set' if item_slug(item) in ('sg1000', 'gamegear', 'master-system', 'gameboy', 'gameboycolor', 'gameboyadvance', 'megacd', 'saturn', 'dreamcast', 'gamecube') and item.ra_game_id and item.ra_match_status == 'matched' else 'No verified RetroAchievements match: ' + (item.ra_match_status or 'unknown')))
        disc_cell = ('<span class="pill serial" title="Release type inferred from filename and RA catalogue">' +
                     escape(sega32x_type(item.filename, item.ra_game_title or "")) + '</span>') if item_slug(item) == "sega-32x" else ('<span class="pill serial">' + escape(disc) + '</span>' if disc else '—')
        if item_slug(item) == "sega-32x" and sega32x_soft_pass(item):
            ra_cell = ('<span class="ra-soft" role="img" aria-label="' +
                       escape(badge, quote=True) + '" title="' +
                       escape(badge, quote=True) + '">Soft pass</span>')
        else:
            ra_cell = ('<span class="ra-icon ' + ('yes' if supported else 'no') +
                       '" role="img" aria-label="' + escape(badge, quote=True) +
                       '" title="' + escape(badge, quote=True) + '">🏆</span>')
        if item_slug(item) in ("sg1000", "gamegear", "master-system", "gameboy", "gameboycolor", "gameboyadvance"):
            release_type = (item.ra_hash_error or "Type: Unknown").split(";", 1)[0].removeprefix("Type: ")
            disc_cell = '<span class="pill">' + escape(release_type) + '</span>'
        if item_slug(item) in ("gameboy", "gameboycolor", "gameboyadvance", "gamegear", "master-system", "sg1000", "sega-32x"):
            dat_match = re.search(r"No-Intro DAT: (EXACT|UNMATCHED|AMBIGUOUS|NOT_CHECKED|NOT_HASHED)", item.ra_hash_error or "")
            if dat_match:
                dat_state = dat_match.group(1)
                dat_label = {"EXACT": "DAT verified", "UNMATCHED": "DAT unmatched", "AMBIGUOUS": "DAT ambiguous", "NOT_CHECKED": "DAT unchecked", "NOT_HASHED": "DAT not hashed"}[dat_state]
                disc_cell += f' <span class="dash-dat" title="Independent ROM hash verification">{dat_label}</span>'
        if item_slug(item) == "saturn":
            release_type = "Homebrew" if "Homebrew ISO/CUE" in (item.ra_hash_error or "") else "Translation" if re.search(r"\((?:English|Translation|English Translation)\)", item.filename, re.I) else "Unlicensed" if "(Unl)" in item.filename else "Retail"
            disc_cell += ' <span class="pill">' + escape(release_type) + '</span>'
            if release_type == "Homebrew":
                ra_cell = '<span class="pill" title="Homebrew ISO/CUE; achievement hashing not required">N/A</span>'
        if item_slug(item) == "megacd":
            detail = item.ra_hash_error or ""
            if "Collection status: SOFT_PASS" in detail:
                label = "Local no-set alternative" if "Collection status: SOFT_PASS_NO_SET" in detail else "Soft pass"
                ra_cell = '<span class="ra-soft" title="' + escape(detail, quote=True) + '">' + label + '</span>'
            release_type = sega32x_type(item.filename, item.ra_game_title or "")
            if release_type == "Retail" and re.search(r"\(Unl\)|~Unlicensed~", item.filename + " " + (item.ra_game_title or ""), re.I):
                release_type = "Unlicensed"
            disc_cell += ' <span class="pill">' + escape(release_type) + '</span>'
        if item_slug(item) in ("dreamcast", "gamecube"):
            details = item.ra_hash_error or ""
            disc_cell = '<span class="pill">' + escape(item.extension.upper()) + '</span>'
            if item_slug(item) == "gamecube" and disc:
                disc_cell += ' <span class="pill serial">' + escape(disc) + '</span>'
            if item_slug(item) == "gamecube":
                tooltip = escape(badge + ("; " + details if details else ""), quote=True)
                ra_cell = ('<span class="ra-icon ' + ('yes' if supported else 'no') +
                           '" role="img" aria-label="' + tooltip +
                           '" title="' + tooltip + '">🏆</span>')
            if "Collection status: SOFT_PASS" in details:
                label = "Local no-set alternative" if "Collection status: SOFT_PASS_NO_SET" in details else "Soft pass"
                ra_cell = '<span class="ra-soft" title="' + escape(details, quote=True) + '">' + label + '</span>'
        if item_slug(item) in ("atomiswave","model2","model3"):
            state = re.search(r"ROM audit: ([A-Z_]+)", item.ra_hash_error or "")
            disc_cell += ' <span class="pill" title="MAME ROM checksum audit">' + escape(state[1] if state else "Not checked") + "</span>"
            ra_cell = "N/A"
        if item_slug(item) == "xbox":
            disc_cell = '<span class="pill">XISO</span>'
            retail = re.search(r"Retail region: ([^;]+)", item.ra_hash_error or "")
            region_flag, region_label = disc_region("(" + retail[1] + ")" if retail else item.filename, "sega-32x")
            if retail:
                region_label = retail[1] + " (MobCat exact XBE checksum)"
            if region_label == "Region unknown":
                match = re.search(r"XBE region mask: ([0-9A-F]+)", item.ra_hash_error or "")
                if match:
                    mask = int(match[1], 16)
                    regions = [(flag, label) for bit, flag, label in ((1,"🇺🇸","North America"),(2,"🇯🇵","Japan"),(4,"🇪🇺","PAL")) if mask & bit]
                    if regions:
                        region_flag = " ".join(x[0] for x in regions)
                        region_label = ", ".join(x[1] for x in regions) + " (XBE permitted regions; not release region)"
        if item_slug(item) == "playstation-vita":
            ra_cell = "N/A"
        flycast_cell = ""
        if dreamcast_only:
            capability = dreamcast_online(item.filename, item.ra_game_title or "", getattr(item, "dreamcast_reference", None))
            dots = "".join(dc_status_dot(indicator) for indicator in dreamcast_indicators(capability))
            flycast_cell = f'<td data-column="flycast"><div class="dc-online-grid">{dots}</div></td>'
        thumbnail = (f'<img src="/art/vita/{item.id}/icon" alt="" loading="lazy" style="width:28px;height:28px;object-fit:contain;vertical-align:middle;margin-right:8px" onerror="this.hidden=true">' if item_slug(item) == "playstation-vita" else "")
        rows.append(f"""<tr><td data-column="title"><a href="/game/{item.id}">{thumbnail}{escape(name(item, item_slug(item)))}</a></td>
<td data-column="disc">{disc_cell}</td>
<td data-column="region"><span class="region-icon" role="img" aria-label="{escape(region_label,quote=True)}" title="{escape(region_label,quote=True)}">{region_flag}</span></td>
{'' if no_ra else '<td data-column="ra">' + ra_cell + '</td>'}{flycast_cell}
</tr>""")
    prev_link = f'<a class="btn" href="{escape(link(page=page_number-1),quote=True)}">← Previous</a>' if page_number > 1 else ''
    next_link = f'<a class="btn" href="{escape(link(page=page_number+1),quote=True)}">Next →</a>' if count > page_number*100 else ''
    heading = escape(platform.name if platform else "Library")
    available_platforms = db.scalars(select(Platform).order_by(Platform.name)).all()
    console_options = '<option value="">All systems</option>' + "".join(
        f'<option value="{escape(p.slug, quote=True)}"{" selected" if console_filter == p.slug else ""}>{escape(p.name)}</option>'
        for p in available_platforms)
    generation_options = '<option value="">All generations</option>' + "".join(
        f'<option value="{g}"{" selected" if generation == str(g) else ""}>Generation {g}</option>'
        for g in sorted({p.generation for p in available_platforms if p.generation is not None}))
    region_options = '<option value="">All regions</option>' + "".join(
        f'<option value="{code}"{" selected" if region == code else ""}>{label}</option>'
        for code, label in (("usa", "USA"), ("europe", "Europe / PAL"), ("japan", "Japan")))
    online_options = "".join(
        f'<option value="{code}"{" selected" if online_filter == code else ""}>{label}</option>'
        for code, label in DREAMCAST_ONLINE_FILTERS)
    return page(heading, f"""<div class="crumb"><a href="/">Dashboard</a> / {heading}</div>
<h1>{heading}</h1><p class="muted">{count:,} indexed game entries · Up to 100 per page</p>
<form class="toolbar" action="{base}">
<input name="q" value="{escape(q,quote=True)}" placeholder="Search games or serials">
<input type="hidden" name="letter" value="{escape(letter,quote=True)}">
{f'<label class="label">Console <select name="console">{console_options}</select></label>' if not slug else ''}
<label class="label">Generation <select name="generation">{generation_options}</select></label>
<label class="label">Region <select name="region">{region_options}</select></label>
{f'<label class="label">Online <select name="online">{online_options}</select></label>' if dreamcast_only else ''}
{'' if no_ra else '<label class="label">RA <select name="ra">' + ''.join('<option value="' + k + '"' + (' selected' if ra_filter == k else '') + '>' + v + '</option>' for k,v in (("all","All"),("yes","Verified"),("other","Other / unknown"),("unmatched","Unmatched hashes"),("review","Needs review"))) + '</select></label>'}
<label class="label">Sort <select name="sort">
<option value="title" {'selected' if sort_by=='title' else ''}>Game name</option>
<option value="disc" {'selected' if sort_by=='disc' else ''}>Filename</option>
{'' if no_ra else '<option value="id">RA ID</option><option value="ra">RA status</option>'}</select></label>
<select name="order"><option value="asc">Ascending</option><option value="desc" {'selected' if order=='desc' else ''}>Descending</option></select>
<button class="btn" type="submit">Apply</button><a class="btn" href="{base}">Reset</a></form>
<div class="column-picker"><span class="label">Columns</span>
<label><input type="checkbox" data-toggle="disc" checked> {'Type' if sega32_only or dreamcast_only or gamecube_only or xbox_only else 'Disc ID'}</label>
<label><input type="checkbox" data-toggle="region" checked> Region</label>
{'' if no_ra else '<label><input type="checkbox" data-toggle="ra" checked> Achievements</label>'}
{'<label><input type="checkbox" data-toggle="flycast" checked> Online</label>' if dreamcast_only else ''}
</div>
<div class="toolbar"><a class="pill" href="{escape(link(letter='',page=1),quote=True)}">All</a>{alphabet}</div>
<div class="panel library-scroll{' dreamcast-library' if dreamcast_only else ''}"><table><thead><tr><th data-column="title" scope="col">Game</th><th data-column="disc" scope="col">{"Type" if sega32_only or dreamcast_only or gamecube_only or xbox_only else "Disc ID"}</th>
<th data-column="region" scope="col">Region</th>{'' if no_ra else '<th data-column="ra" scope="col" title="RetroAchievements">RA</th>'}{dc_online_header() if dreamcast_only else ''}</tr></thead>
<tbody>{''.join(rows) or ('<tr><td data-empty-library colspan="' + str(3 if no_ra else 5 if dreamcast_only else 4) + '">No games match the current filters.</td></tr>')}</tbody></table></div>
{'<div class="dc-online-legend"><span><i class="dc-status-dot green">✓</i> Documented / verified</span><span><i class="dc-status-dot red">×</i> Unsupported / offline / no patch listed</span><span><i class="dc-status-dot amber">?</i> Check / unverified label / patch needed</span><span><i class="dc-status-dot na">–</i> N/A</span></div>' if dreamcast_only else ''}
<p class="muted">{'Xbox retail regions use exact XBE checksum matches when available; other labels are filename or permitted-region hints.' if xbox_only else 'PS3 regions are estimated from disc prefixes; no RetroAchievements data is shown for PS3.' if ps3_only else '32X regions and release types are inferred from filenames; gold 🏆 requires a verified ROM hash and an achievement set. Other statuses explain themselves on hover.' if sega32_only else 'Mega CD regions are inferred from release filenames. Gold trophies require an exact hash and an achievement set; soft passes indicate a verified local alternative.' if slug == 'megacd' else 'CHD, GDI and reference-matched CDI are separate images. Gold trophies require verified RA hashes and achievements. Green Patch means an exact Dreamcast Live network-image reference match. Online dots are not local gameplay tests. B/M/P/D/C = BBA, modem, DreamPi patch, DreamPi, DCNet. Open a game for details.' if dreamcast_only else 'GameCube disc IDs come from ISO headers. Gold trophies require an exact RA hash and an available achievement set. No set is a registered hash, not an incompatible dump.' if gamecube_only else 'Region flags are inferred from recognised disc prefixes; unknown prefixes show 🌐. Gold 🏆 indicates a verified RA disc hash and RA game ID.'}</p>
{f'<p class="muted meta-source">Network references: <a href="{DREAMCAST_ONLINE_SOURCE}" target="_blank" rel="noopener noreferrer">Dreamcast Live</a> · <a href="{DCNET_SOURCE}" target="_blank" rel="noopener noreferrer">DCNet</a> · <a href="{DREAMPI_SOURCE}" target="_blank" rel="noopener noreferrer">DreamPi guide</a> · <a href="{DOWNLOADS_SOURCE}" target="_blank" rel="noopener noreferrer">Patch reference</a></p>' if dreamcast_only else ''}
<div class="toolbar">{prev_link}{next_link}</div>
<script>
(function() {{
 const toggles=[...document.querySelectorAll('[data-toggle]')];
 let stored={{}};try{{stored=JSON.parse(localStorage.getItem('retrodb-columns')||'{{}}')||{{}}}}catch(e){{}}
 function show(){{
  const settings={{...stored}};
  toggles.forEach(box=>{{const id=box.dataset.toggle;settings[id]=box.checked;
   document.querySelectorAll('[data-column="'+id+'"]').forEach(cell=>cell.hidden=!box.checked);}});
  const empty=document.querySelector('[data-empty-library]');
  if(empty)empty.colSpan=1+toggles.filter(box=>box.checked).length;
  try{{localStorage.setItem('retrodb-columns',JSON.stringify(settings))}}catch(e){{}}
 }}
 toggles.forEach(box=>{{if(Object.prototype.hasOwnProperty.call(stored,box.dataset.toggle))box.checked=!!stored[box.dataset.toggle];box.addEventListener('change',show);}});
 show();
}})();
</script>""", guest=is_guest(request))

@router.get("/consoles/{slug}", response_class=HTMLResponse)
def console_profile(slug: str, request: Request, db: Session = Depends(get_session),
                    tab: str = Query("overview", pattern="^(overview|games|guides|modifications)$"),
                    region: str = Query("uk", pattern="^(uk|us|jp)$")):
    """Console landing page; games remain accessible through the existing library."""
    platform=db.scalar(select(Platform).where(Platform.slug==slug))
    if platform is None:
        raise HTTPException(404,"Unknown console")
    profile=PROFILES.get(slug,{})
    count=db.scalar(select(func.count(LibraryItem.id)).where(
        LibraryItem.platform_id==platform.id, LibraryItem.is_missing.is_(False))) or 0
    release=profile.get(region) or (str(platform.release_date) if platform.release_date else "Not documented")
    def field(label,value):
        return f'<div class="card"><div class="eyebrow">{escape(label)}</div><p>{escape(str(value if value is not None and value != "" else "Not yet documented"))}</p></div>'
    def console_link(other):
        if not other:
            return '<span class="muted">None / not applicable</span>'
        target=db.scalar(select(Platform).where(Platform.slug==other))
        if not target:
            return escape(HARDWARE_NAMES.get(other, other.replace("-", " ").title())) + ' <span class="muted">(not catalogued)</span>'
        return f'<a href="/consoles/{quote(target.slug)}">{escape(target.name)} →</a>'
    tabs=''.join(f'<a class="pill" style="margin-right:9px;'+
                 ('background:#426da5;color:white;' if tab==key else '')+
                 f'" href="/consoles/{quote(slug)}?tab={key}&region={region}">{label}</a>'
                 for key,label in (("overview","Overview"),("games","Games"),("guides","Guides")) + ((("modifications","Modifications"),) if profile.get("modifications") else ()))
    region_nav=' '.join(
        f'<a class="pill" style="{("background:#426da5;color:white;" if key==region else "")}" href="/consoles/{quote(slug)}?tab={tab}&region={key}">{label}</a>'
        for key,label in (("uk","UK / Europe"),("us","North America"),("jp","Japan")))
    heading=f"""<div class="eyebrow"><a href="/consoles">Systems</a> / {escape(platform.manufacturer or "Console")}</div>
<h1>{escape(platform.name)}</h1><p class="muted">{escape(profile.get("overview") or "Console hardware profile — curated information coming soon.")}</p>
<div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:20px 0">{tabs}</div>"""
    if tab=="games":
        body=f'<div class="card"><h2>Your game collection</h2><p>{count:,} files currently catalogued for this system.</p><a class="btn" href="/library/{quote(slug)}">Browse {escape(platform.name)} games →</a></div>'
        if slug in ("atomiswave","model2","model3"):
            import csv
            directory=Path("/var/lib/retrodb/reports/arcade")
            try:
                summary=json.loads((directory/(slug+".json")).read_text())
                with (directory/(slug+".csv")).open(newline="",encoding="utf-8") as handle:
                    catalogue=list(csv.DictReader(handle))
                target=int(summary["target"])
                verified=int(summary["verified"])
                percent=100*verified/target if target else 0
                body += f'<h2>Emulator DAT collection completeness</h2><div class="card"><h3>{verified} / {target} verified ({percent:.1f}%)</h3><progress value="{verified}" max="{max(target,1)}" style="width:100%"></progress><p class="muted">Reference: {escape(summary["reference"])} · Last audit snapshot, not live gameplay verification.</p></div>'
                body += '<div class="grid">'+field("Rebuildable locally",summary["rebuildable"])+field("Fix required",summary["fix_required"])+field("Missing",summary["missing"])+field("Excluded by reference",summary["excluded"])+field("Supporting dependencies",summary["dependencies"])+field("Source read errors",summary["source_errors"])+'</div>'
                body += '<h2>Outstanding ROM sets and exclusions</h2><div class="panel library-scroll"><table><thead><tr><th>Game</th><th>ROM set</th><th>Status</th><th>Reason</th></tr></thead><tbody>'
                for row in sorted(catalogue,key=lambda row:(row["status"],row["title"].casefold())):
                    if row["status"]=="VERIFIED":continue
                    body += "<tr>"+ "".join("<td>"+escape(row.get(k,""))+"</td>" for k in ("title","romset","status","detail"))+"</tr>"
                body += "</tbody></table></div>"
            except (OSError,ValueError,KeyError,TypeError):
                body += '<p class="muted">DAT completeness report not available. Run the arcade completeness audit first.</p>'
        if slug == "gamecube":
            active = db.scalars(select(LibraryItem).where(LibraryItem.platform_id == platform.id, LibraryItem.is_missing.is_(False))).all()
            verified = sum(ra_supported(i, slug) for i in active)
            registered = sum(bool(i.ra_game_id and i.ra_match_status == "matched") for i in active)
            body += '<div class="grid">' + field("Verified achievements", verified) + field("Registered RA hashes", registered) + field("No exact RA match", len(active)-registered) + '</div>'
    elif tab=="modifications":
        mods = profile.get("modifications", [])
        body = '<h2>Modifications and upgrades</h2><p class="muted">Reference catalogue, not installation instructions. Verify your hardware revision, firmware compatibility and recovery options before making changes.</p>'
        for category in dict.fromkeys(m["category"] for m in mods):
            body += f'<h2>{escape(category)}</h2><div class="grid">'
            for mod in mods:
                if mod["category"] != category:
                    continue
                body += (f'<div class="card"><div class="eyebrow">{escape(mod["difficulty"])}</div>'
                         f'<h3>{escape(mod["title"])}</h3><p>{escape(mod["description"])}</p>'
                         f'<a href="{escape(mod["url"], quote=True)}" target="_blank" rel="noopener noreferrer">Documentation ↗</a></div>')
            body += "</div>"
        if not mods:
            body += '<p class="muted">No modification reference available yet.</p>'
    elif tab=="guides":
        guides=profile.get("guides",[])
        body='<h2>Console guides</h2><div class="grid">'+''.join(
            field("Planned guide",guide) for guide in guides
        )+'</div><p class="muted">Guide pages are planned; these headings are not yet full instructions.</p>'
    else:
        specs=(("Processor",profile.get("cpu")),("Memory",profile.get("memory")),
               ("Media",profile.get("media")),("Video outputs",profile.get("video")),
               ("Audio outputs",profile.get("audio")),("Controllers & ports",profile.get("ports")),
               ("Storage",profile.get("storage")))
        if profile.get("gpu"):
            specs = specs[:1] + (("Graphics processor", profile["gpu"]),) + specs[1:]
        body=f"""<div class="grid">
{field("Release · "+region.upper(),release)}
{field("Generation",profile.get("generation") or platform.generation)}
{field("Your collection",f"{count:,} catalogued files")}
</div><h2>Release dates</h2><p>{region_nav}</p>
<div class="grid">{field("UK / Europe",profile.get("uk"))}{field("North America",profile.get("us"))}{field("Japan",profile.get("jp"))}</div>
<h2>Hardware specifications</h2><div class="grid">{''.join(field(k,v) for k,v in specs)}</div>
<h2>Hardware family</h2><div class="grid">
<div class="card"><div class="eyebrow">Predecessor</div><p>{console_link(profile.get("predecessor")) if "predecessor" in profile else "Not yet documented"}</p></div>
<div class="card"><div class="eyebrow">Successor</div><p>{console_link(profile.get("successor")) if "successor" in profile else "Not yet documented"}</p></div>
{f'<div class="card"><div class="eyebrow">Host console</div><p>{console_link(profile["host"])}</p></div>' if profile.get("host") else ""}</div>
{f'<p class="muted">{escape(profile["lineage_note"])}</p>' if profile.get("lineage_note") else ""}
<h2>History and revisions</h2><p>{escape(profile.get("revisions","Research in progress."))}</p>
<h2>Common accessories</h2><p>{escape(profile.get("accessories","Research in progress."))}</p>
<p class="muted">Curated starting data; exact launch prices, sales, discontinued dates and imagery may be added later.</p>"""
        if profile.get("sources"):
            body += '<h2>Reference sources</h2><div class="card">' + " · ".join(f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>' for label,url in profile["sources"]) + "</div>"
        if profile.get("modifications"):
            body += f'<h2>Modifications and upgrades</h2><div class="card"><p>{len(profile["modifications"])} reference entries covering hardware, firmware and software.</p><a href="/consoles/{quote(slug)}?tab=modifications&amp;region={region}">Browse modifications and upgrades →</a></div>'
    from retrodb.session_auth import user_from_cookie, COOKIE
    guest = user_from_cookie(request.cookies.get(COOKIE, "")) == "__retrodb_guest__"
    return page(platform.name,heading+body,guest=guest)


@router.get("/library", response_class=HTMLResponse)
def all_games(request: Request, db: Session = Depends(get_session), q: str = Query("", max_length=100),
              letter: str = Query("", pattern="^[A-Za-z]?$"),
              page_number: int = Query(1, alias="page", ge=1, le=10000),
              ra: str = Query("all", pattern="^(all|yes|other|unmatched|review)$"),
              sort: str = Query("title", pattern="^(title|disc|id|ra)$"),
              order: str = Query("asc", pattern="^(asc|desc)$"),
              console: str = Query("", max_length=80),
              generation: str = Query("", pattern=r"^([0-9]{1,2})?$"),
              region: str = Query("", pattern="^(|usa|europe|japan)$")):
    return browse(request, db, None, q, letter.upper(), page_number, ra, sort, order,
                  console, generation, region)

@router.get("/library/{slug}", response_class=HTMLResponse)
def console_games(slug: str, request: Request, db: Session = Depends(get_session), q: str = Query("", max_length=100),
                  letter: str = Query("", pattern="^[A-Za-z]?$"),
                  page_number: int = Query(1, alias="page", ge=1, le=10000),
                  ra: str = Query("all", pattern="^(all|yes|other|unmatched|review)$"),
                  sort: str = Query("title", pattern="^(title|disc|id|ra)$"),
                  order: str = Query("asc", pattern="^(asc|desc)$"),
                  generation: str = Query("", pattern=r"^([0-9]{1,2})?$"),
                  region: str = Query("", pattern="^(|usa|europe|japan)$"),
                  online: str = Query("all", pattern="^(all|candidate|multiplayer|features|bba|modem|dcnet|dreampi|dreampi-ready|patch-required|patch-available|dreampi-patched|patched|review|na)$")):
    return browse(request, db, slug, q, letter.upper(), page_number, ra, sort, order,
                  "", generation, region, online)

PS2_SERIAL = re.compile(r"(SLUS|SLES|SCES|SCUS|SLPS|SLPM|SCAJ|SCPS|SLKA|SCKA|SCED|SCZS)[_. -]*([0-9]{3})[. -]*([0-9]{2})", re.I)
DATA_DIR = Path("/var/cache/retrodb/web")

def online_record(item):
    serial_match = PS2_SERIAL.search(item.filename)
    if not serial_match:
        serial_match = PS2_SERIAL.search(item.relative_path)
    if not serial_match:
        return None
    disc = f"{serial_match.group(1).upper()}-{serial_match.group(2)}{serial_match.group(3)}"
    try:
        data = json.loads((DATA_DIR / "online-compatibility.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for record in data.get("records", []):
        if record.get("disc_id") == disc and record.get("platform") == "playstation-2":
            return record
    return None

def online_details(record):
    if not record:
        return '<p class="muted">No release-specific PS2 online record published. Unknown does not mean unsupported.</p>'
    lines = [
        ("Historical online", record.get("historical_online", "UNKNOWN")),
        ("Original provider", record.get("original_host", "Unknown")),
        ("Community DNS report", record.get("dns_compatible", "UNKNOWN")),
        ("Server / DNS reference", record.get("dns_address_or_provider", "")),
        ("XLink (community)", record.get("xlink_kai", "UNKNOWN")),
        ("Player count", record.get("max_players", "")),
        ("Configuration", record.get("requirements", "")),
        ("Current playability", "UNVERIFIED"),
    ]
    content = "".join(f"<p><span class='label'>{escape(k)}</span><br>{escape(str(v or 'Unknown'))}</p>" for k,v in lines)
    return content + '<p><a href="https://docs.google.com/spreadsheets/d/15pfhL36qmC-iKr8MNjNXNLwgacG4VOmkfvwVxV5vGzo/edit?gid=0" target="_blank" rel="noopener">Community compatibility source ↗</a></p>'

@router.get("/online-services", response_class=HTMLResponse)
def online_services(request: Request):
    return page("Online services", """<div class="eyebrow">Networking and RetroAchievements</div>
<h1>Online services</h1><p class="muted">Quick launch links for your local services. Service health and secure profile switching are planned; links are not live health checks.</p>
<div class="grid"><div class="card"><h2>xeRAbora</h2><p class="muted">Achievement relay and local web dashboard.</p>
<a href="http://retrodb.it.gattaca.house:18280/" target="_blank" rel="noopener">Open xeRAbora ↗</a>
<p class="label">Current player selection remains in the xeRAbora console; web switching requires authentication and a dedicated privileged helper.</p></div>
<div class="card"><h2>XLink Kai</h2><p class="muted">System-link LAN tunnelling via RetroNAS.</p>
<a href="http://xlinkkai:34522/" target="_blank" rel="noopener">Open XLink Kai ↗</a></div>
<div class="card"><h2>RetroAchievements</h2><a href="https://retroachievements.org/" target="_blank" rel="noopener">Website ↗</a></div>
<div class="card"><h2>RetroDB source</h2><a href="https://github.com/theretrobristolian/retrodb" target="_blank" rel="noopener">GitHub repository ↗</a></div></div>""", guest=is_guest(request))

@router.get("/game/{item_id}", response_class=HTMLResponse)
def game_details(item_id: int, request: Request, db: Session = Depends(get_session)):
    item = db.get(LibraryItem, item_id)
    if item is None:
        raise HTTPException(404, "Game not found")
    platform = db.get(Platform, item.platform_id)
    label = escape(name(item, platform.slug if platform else None))
    def detail(k, v):
        if v is None or v == "":
            return ""
        return f"<p class='detail-field'><span class='label'>{escape(k)}</span><br>{escape(str(v))}</p>"
    slug = platform.slug if platform else ""
    vita_meta = {}
    if slug == "playstation-vita":
        try:
            from retrodb.vita_sync import CACHE
            vita_meta = json.loads(CACHE.read_text(encoding="utf-8")).get(str(item.id), {})
        except (OSError, ValueError):
            pass
    local_hash = (item.ra_hash or "").strip().lower()
    hash_panel = ""
    if slug in ("playstation", "playstation-2", "playstation-portable", "sega-32x", "sg1000", "gamegear", "master-system", "gameboy", "gameboycolor", "gameboyadvance", "megacd", "saturn", "dreamcast", "gamecube", "wii"):
        valid_hash = bool(re.fullmatch(r"[0-9a-f]{32}", local_hash))
        if valid_hash:
            hash_panel = (
                '<div class="detail-field"><span class="label">Local RetroAchievements hash</span>'
                '<div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px">'
                f'<input readonly aria-label="Local RetroAchievements hash" value="{local_hash}" '
                'style="font-family:monospace;min-width:0;width:33ch;max-width:100%;color:inherit;background:transparent;border:1px solid #52657c;padding:6px;border-radius:4px">'
                '<button type="button" class="btn" onclick="var b=this,i=b.previousElementSibling;'
                'function fallback(){i.select();try{b.textContent=document.execCommand(&quot;copy&quot;)?&quot;Copied&quot;:&quot;Select and copy&quot;}catch(e){b.textContent=&quot;Select and copy&quot;}}'
                'if(navigator.clipboard&amp;&amp;window.isSecureContext){navigator.clipboard.writeText(i.value).then(function(){b.textContent=&quot;Copied&quot;},fallback)}else{fallback()}">Copy hash</button></div></div>'
            )
        else:
            hash_panel = detail("Local RetroAchievements hash", "Not calculated")
        if item.ra_game_id and item.ra_match_status == "matched" and valid_hash:
            result = "Registered hash — achievements supported" if ra_supported(item, slug) else "Registered hash — achievement set not confirmed"
        elif valid_hash:
            result = "No verified registered hash match"
        else:
            result = "Not hash verified"
        hash_panel += detail("Hash match", result)
        if item.ra_game_id and item.ra_match_status == "matched" and valid_hash:
            try:
                registered = json.loads((RA_CACHE / "games" / f"{int(item.ra_game_id)}.json").read_text(encoding="utf-8"))
                if isinstance(registered, list):
                    descriptions = sorted({str(x.get("Name") or x.get("Description") or "").strip() for x in registered
                                           if isinstance(x, dict) and str(x.get("MD5") or x.get("Hash") or "").lower() == local_hash})
                    hash_panel += detail("Registered release", "; ".join(x for x in descriptions if x))
            except (OSError, ValueError, TypeError):
                pass
    technical = (detail("Size (GiB)", f"{item.size_bytes / 1024**3:.2f}") +
                 detail("Collection path", item.relative_path))
    from retrodb.artwork import game_metadata, art_location, serial_key, thegamesdb_metadata
    meta = game_metadata(item.ra_game_id)
    has_ra_metadata = bool(meta)
    from retrodb.providers.dreamcast_art import for_reference
    dc_original = for_reference(getattr(item, "dreamcast_reference", None)) if slug == "dreamcast" else None
    if dc_original:
        # These facts describe the original title, not the patched binary.
        # Never use them to assign an RA ID or change achievement status.
        meta = {**meta, **dc_original.metadata}
    tgdb = thegamesdb_metadata(item.id) if platform and platform.slug in ("playstation-3", "xbox") else {}
    serial = serial_key(item.filename) or serial_key(item.relative_path)
    icon_url = art_location(item.ra_game_id, "icon", meta.get("ImageIcon"))
    box_url = art_location(item.ra_game_id, "box", meta.get("ImageBoxArt"))
    psbbn_url = "/art/psbbn/" + serial if serial else None
    ps3_cover_url = f"/art/ps3/{item.id}" if platform and platform.slug == "playstation-3" else None
    header_icon = (f'<img class="game-ra-icon" src="{escape(icon_url, quote=True)}" '
                   'alt="RetroAchievements game icon" loading="lazy">' if icon_url else '')
    # Choose only one cover, with RA preferred and PSBBN on load failure.
    # The fallback is never displayed alongside the preferred artwork.
    if slug == "playstation-vita":
        header_icon = f'<img class="game-ra-icon" src="/art/vita/{item.id}/icon" alt="Vita application icon" onerror="this.hidden=true">'
        artwork = f'<img class="game-cover" src="/art/vita/{item.id}/background" alt="Original Vita LiveArea artwork" loading="lazy" onerror="this.hidden=true;this.nextElementSibling.hidden=false"><p class="muted" hidden>Original Vita artwork unavailable.</p>'
    elif platform and platform.slug == "wii" and disc_id(item):
        artwork = (f'<img class="game-cover" src="/art/wii/{disc_id(item)}" alt="Wii game cover" loading="lazy" '
                   'onerror="this.hidden=true;this.nextElementSibling.hidden=false">'
                   '<p class="muted" hidden>No GameTDB Wii cover cached yet.</p>')
    elif platform and platform.slug == "xbox" and disc_id(item):
        artwork = (f'<img class="game-cover" src="/art/xbox/{disc_id(item)}" alt="Xbox game cover" loading="lazy" '
                   'onerror="this.hidden=true;this.nextElementSibling.hidden=false">'
                   '<p class="muted" hidden>No Xbox cover cached yet.</p>')
    elif ps3_cover_url:
        artwork = (f'<img class="game-cover" src="/art/thegamesdb/{item.id}" alt="Game box art" loading="lazy">'
                   if tgdb.get("artwork") else '<p class="muted">No verified cover art cached for this release yet.</p>')
    elif dc_original and not box_url:
        artwork = (
            f'<figure><img class="game-cover" src="/art/dreamcast-reference/{escape(dc_original.key, quote=True)}" '
            f'alt="{escape(dc_original.title + " artwork", quote=True)}" loading="lazy" '
            'onerror="this.hidden=true;this.nextElementSibling.hidden=false">'
            '<p class="muted" hidden>Reference artwork unavailable.</p>'
            f'<figcaption class="muted">{escape(dc_original.cover_caption)} · '
            f'<a href="{escape(dc_original.cover_page, quote=True)}" target="_blank" rel="noopener noreferrer">{escape(dc_original.cover_source)}</a></figcaption></figure>')
    elif box_url:
        fallback_url = "/art/dreamcast-reference/" + dc_original.key if dc_original else psbbn_url
        fallback_attr = (f' data-fallback="{escape(fallback_url, quote=True)}"'
                         if fallback_url else "")
        artwork = (f'<img class="game-cover" src="{escape(box_url, quote=True)}"'
                   f'{fallback_attr} alt="Game cover" loading="lazy" '
                   'onerror="if(this.dataset.fallback){this.src=this.dataset.fallback;'
                   'delete this.dataset.fallback;}else{this.hidden=true;'
                   'this.nextElementSibling.hidden=false;}">'
                   '<p class="muted" hidden>Cover art unavailable for this release.</p>')
    elif psbbn_url:
        artwork = (f'<img class="game-cover" src="{escape(psbbn_url, quote=True)}"'
                   ' alt="Game cover" loading="lazy" '
                   'onerror="this.hidden=true;this.nextElementSibling.hidden=false">'
                   '<p class="muted" hidden>Cover art unavailable for this release.</p>')
    else:
        artwork = '<p class="muted">Cover art unavailable for this release.</p>'
    from retrodb.providers.lizardbyte import load as game_db_extra
    extra = game_db_extra(item.id)
    ratings = extra.get("age_ratings", [])
    modes = extra.get("game_modes", [])
    release_years = extra.get("release_dates", [])
    release = (detail("Released", tgdb.get("release_date") or meta.get("Released")) +
               detail("Publisher", meta.get("Publisher")) +
               detail("Developer", meta.get("Developer")) +
               detail("Genre", meta.get("Genre")) +
               detail("Players", tgdb.get("players")) )
    online = online_record(item)
    flags = []
    def badge(symbol, text):
        flags.append(f'<span class="feature-chip"><span class="feature-glyph" aria-hidden="true">{symbol}</span>{escape(text)}</span>')
    if ra_supported(item, platform.slug if platform else None):
        badge("🏆", "RetroAchievements verified")
    elif platform and platform.slug == "sega-32x" and sega32x_soft_pass(item):
        badge("↔", "Soft pass · verified alternative in collection")
    elif item.ra_game_id and platform and platform.slug in ("playstation", "playstation-2"):
        # Only label redundant copies when BOTH records share a confirmed RA ID.
        # Never infer coverage from matching titles or disc serials.
        verified_copy = db.scalar(
            select(LibraryItem).where(
                LibraryItem.platform_id == item.platform_id,
                LibraryItem.id != item.id,
                LibraryItem.is_missing.is_(False),
                LibraryItem.ra_game_id == item.ra_game_id,
                func.lower(LibraryItem.ra_match_status) == "matched",
            ).order_by(LibraryItem.id).limit(1)
        )
        if verified_copy is not None:
            flags.append(
                '<a class="feature-chip" href="/game/' + str(verified_copy.id) +
                '" title="This image is not verified, but another copy of this RA game is. No additional RA copy is needed.">'
                '<span class="feature-glyph" aria-hidden="true">▣</span>'
                'RA covered by another copy</a>'
            )
    if online:
        if str(online.get("historical_online", "")).upper() in ("YES", "TRUE", "SUPPORTED"):
            badge("◎", "Original online play")
        if str(online.get("xlink_kai", "")).upper() in ("YES", "TRUE", "SUPPORTED"):
            badge("⇄", "XLink Kai listed")
        players = str(online.get("max_players") or "").strip()
        if players and players.lower() not in ("unknown", "n/a", "none"):
            badge("♟", "Online players: " + players)
    for mode in modes:
        if mode in ("Single player", "Multiplayer", "Co-operative"):
            badge("♟", mode)
    for age in ratings:
        badge("▣", str(age.get("system", "")) + " " + str(age.get("rating", "")))
    capabilities = ('<div class="feature-strip" aria-label="Known game features">' +
                    "".join(flags) + '</div>') if flags else ""
    extra_info = ""
    if release_years:
        years = sorted({int(v["year"]) for v in release_years if isinstance(v.get("year"), int)})
        if years:
            extra_info += detail("Platform release year", ", ".join(map(str, years)))
    if not meta.get("Genre") and extra.get("genres"):
        extra_info += detail("Genres", ", ".join(extra["genres"][:4]))
    meta_panel = ('<div class="info-pairs">' + release + '</div>') if release else '<p class="muted">No release metadata available yet.</p>'
    online_panel = online_details(online) if online else ""
    source_label = ("Embedded Vita PARAM.SFO and local LiveArea artwork" if slug == "playstation-vita" else "Xbox XBE, xemu XDB and MobCat release catalogue" if platform and platform.slug == "xbox" else "Wii disc ID / folder; GameTDB titles and covers; RetroAchievements title catalogue (unverified hash)" if platform and platform.slug == "wii"
                    else "MAME XML ROM catalogue and ZIP member checksums" if platform and platform.slug in ("atomiswave","model2","model3") else "Saturn disc headers and RetroAchievements catalogue" if platform and platform.slug == "saturn" else "RetroAchievements Sega CD disc hash catalogue" if platform and platform.slug == "megacd" else "RetroAchievements 32X ROM hash catalogue" if platform and platform.slug == "sega-32x" else "TheGamesDB cache and local GameDB" if tgdb else "Local ISO filename and GameDB catalogue" if platform and platform.slug == "playstation-3"
                    else "RetroAchievements")
    if dc_original:
        source_label = ("RetroAchievements + " if has_ra_metadata else "") + dc_original.source_label + " (original release)"
    if extra:
        source_label += " + GameDB/IGDB"
    game_panel = (f'<section class="card"><h2>Game information</h2>{meta_panel}'
                  f'{extra_info}<p class="muted meta-source">Sources: {escape(source_label)}'
                  + (f' · <a href="{escape(dc_original.page, quote=True)}" target="_blank" rel="noopener noreferrer">Original release details</a>' if dc_original else "")
                  + '</p></section>')
    alternative_panel = ""
    if platform and platform.slug == "sega-32x" and sega32x_soft_pass(item):
        verified = sega32x_verified_alternative(db, item)
        if verified is not None:
            alternative_name = escape(name(verified, "sega-32x"))
            alternative_file = escape(verified.filename)
            alternative_panel = (
                '<section class="card"><h2>Verified alternative in your collection</h2>'
                '<p>This ROM is not an exact RetroAchievements hash match. '
                'Another ZIP in your collection is verified for the same RA game.</p>'
                f'<p><a class="btn" href="/game/{int(verified.id)}">'
                f'View {alternative_name} · {alternative_file}</a></p>'
                '</section>'
            )
        else:
            alternative_panel = (
                '<section class="card"><h2>Alternative needs verification</h2>'
                '<p>The audit reported another matching ZIP, but it is not currently '
                'verified in the catalogue. Re-run the 32X audit to refresh the status.</p>'
                '</section>'
            )
    vita_panel = ""
    if slug == "playstation-vita":
        vita_panel = "".join(detail(k, v) for k,v in (("Region", disc_region(disc_id(item),slug)[1]), ("Base version", vita_meta.get("version")), ("Update version", vita_meta.get("update_version")), ("DLC folders", vita_meta.get("dlc_count")), ("Required firmware (SFO)", vita_meta.get("firmware")), ("Application category (SFO)", vita_meta.get("category")), ("Layout audit", vita_meta.get("status")), ("Audit issues", vita_meta.get("issues")), ("PS TV compatibility", "Not verified"), ("Vita3K compatibility", "Not verified")))
        vita_panel += '<p><a href="https://vita3k.org/compatibility.html" target="_blank" rel="noopener noreferrer">Check Vita3K compatibility ↗</a></p>'
    collection_panel = (f'<section class="card"><h2>Your copy</h2>'
                        f'{detail("Console", platform.name if platform else None)}'
                        f'{detail("Filename", item.filename)}{detail("Format", item.extension.upper())}{hash_panel}{vita_panel}'
                        f'{detail("Region", dreamcast_region(item)[1]) if slug == "dreamcast" else ""}'
                        f'{detail("Dump verification", "Reference-matched images are separately identified below; full TOSEC / Redump verification not established") if slug == "dreamcast" else ""}'
                        f'{detail("Title ID" if platform and platform.slug in ("xbox","playstation-vita") else "Disc ID", disc_id(item)) if not (platform and platform.slug == "sega-32x") else detail("Release type", sega32x_type(item.filename, item.ra_game_title or ""))}'
                        f'{detail("Region", disc_region(disc_id(item), platform.slug)[0] + " " + disc_region(disc_id(item), platform.slug)[1]) if platform and platform.slug in ("playstation-3", "wii") else ""}'
                        f'{detail("RA result", sega32x_ra_label(item, ra_supported(item, "sega-32x"))) if platform and platform.slug == "sega-32x" else ""}'
                        f'{detail("RA result", "Wii disc identified; RA title candidate only — disc hash not verified") if platform and platform.slug == "wii" else ""}'
                        f'{detail("Audit details", item.ra_hash_error) if platform and platform.slug in ("sega-32x", "sg1000", "gamegear", "master-system", "gameboy", "gameboycolor", "gameboyadvance", "wii", "megacd", "saturn", "dreamcast", "gamecube", "xbox", "atomiswave", "model2", "model3") else ""}'
                        f'<details class="technical-details"><summary>File and collection details</summary>{technical}</details></section>')
    online_section = (f'<section class="card"><h2>Online compatibility</h2>{online_panel}</section>' if online else "")
    if slug == "dreamcast":
        capability = dreamcast_online(item.filename, item.ra_game_title or "", getattr(item, "dreamcast_reference", None))
        online_indicators = "".join(
            f'<div class="dc-online-detail">{dc_status_dot(indicator)}<div><strong>{escape(indicator.label)}</strong><br>{escape(indicator.detail)}</div></div>'
            for indicator in dreamcast_indicators(capability))
        online_section = (
            '<section class="card"><h2>Online compatibility</h2>'
            f'{detail("Historical online", capability.description)}'
            f'{detail("Flycast", "Not tested" if capability.connection else capability.label)}'
            f'{online_indicators}'
            f'{detail("Dreamcast Live reference", capability.reference["archive"] + " · " + capability.reference["variant"] + " · " + capability.reference["method"] + " (exact local reference match; publisher provenance and connection not verified)" if capability.reference else "No exact reference match recorded")}'
            f'{detail("Image patch label", ", ".join(capability.patches) if capability.reference else (", ".join(capability.patches) + " (filename only; not verified)" if capability.patches else "No explicit network patch label; contents unknown"))}'
            f'<p class="muted"><a href="{DREAMCAST_ONLINE_SOURCE}" target="_blank" rel="noopener noreferrer">Dreamcast Live</a> · '
            f'<a href="{DCNET_SOURCE}" target="_blank" rel="noopener noreferrer">DCNet reference</a> · '
            f'<a href="{DREAMPI_SOURCE}" target="_blank" rel="noopener noreferrer">DreamPi guide</a> · <a href="{DOWNLOADS_SOURCE}" target="_blank" rel="noopener noreferrer">Patch reference</a></p></section>')
    ra_link = (f'<a href="https://retroachievements.org/game/{int(item.ra_game_id)}"'
               ' target="_blank" rel="noopener noreferrer">View achievements on RetroAchievements ↗</a>'
               if item.ra_game_id else "")
    body = f"""<div class="crumb"><a href="/">Systems</a> /
<a href="/library/{quote(platform.slug) if platform else ''}">{escape(platform.name if platform else 'Library')}</a> / {label}</div>
<div class="game-title-row">{header_icon}<div><h1>{label}</h1>
<p class="muted">{escape(platform.name if platform else 'Game library')}{' · ' + escape(serial) if serial else ''}</p></div></div>
{capabilities}
<div class="detail"><section class="card game-art-card"><h2>Cover art</h2><div class="game-art-grid">{artwork}</div></section>
{game_panel}{collection_panel}{alternative_panel}
{f'<section class="card"><h2>Achievements</h2>{ra_link}</section>' if ra_link else ''}
{online_section}</div>"""
    return page(name(item, platform.slug if platform else None), body, guest=is_guest(request))

@router.get("/settings", response_class=HTMLResponse)
def settings_home(request: Request):
    if is_guest(request):
        raise HTTPException(403, "Settings are not available to guests")
    from retrodb.server_management import render_settings
    return render_settings(request)


@router.get("/management", response_class=HTMLResponse)
def management_legacy():
    """Keep bookmarks working, but restore the Settings navigation structure."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/settings/library", status_code=307)


@router.get("/settings/library", response_class=HTMLResponse)
def management(request: Request, db: Session = Depends(get_session)):
    if is_guest(request):
        raise HTTPException(403, "Settings are not available to guests")
    indexed = db.scalar(select(func.count(LibraryItem.id)).where(LibraryItem.is_missing.is_(False))) or 0
    missing = db.scalar(select(func.count(LibraryItem.id)).where(LibraryItem.is_missing.is_(True))) or 0
    rows = "".join(f"<tr><td>{escape(p.name)}</td><td>{c:,}</td></tr>" for p,c in platform_counts(db))
    return page("Library management", f"""<div class="crumb"><a href="/settings">Settings</a> / Library management</div>\n<div class="eyebrow">Administration · Read-only preview</div>
<h1>Library management</h1><p class="muted">v1 exposes status without executing shell commands or modifying RetroNAS files.
Web-triggered jobs will require authenticated, permission-scoped background workers.</p>
<div class="grid"><div class="card"><div class="label">Indexed files</div><div class="metric">{indexed:,}</div></div>
<div class="card"><div class="label">Marked missing</div><div class="metric">{missing:,}</div></div>
<div class="card"><div class="label">RetroDB API</div><h2>Connected</h2><a href="/health">Database health →</a></div></div>
<h2>Library sources</h2><div class="panel"><table><thead><tr><th>Console</th><th>Indexed files</th></tr></thead>
<tbody>{rows or '<tr><td colspan="2">No indexed games yet</td></tr>'}</tbody></table></div>
<h2>Maintenance actions (coming next)</h2><div class="grid">
<div class="card"><h2>↻ Rescan library</h2><p class="muted">Queue a safe read-only RetroNAS inventory scan, then show progress and logs.</p><span class="pill">Not yet enabled</span></div>
<div class="card"><h2>↻ Refresh compatibility</h2><p class="muted">Refresh RetroAchievements, community DNS and XLink source evidence.</p><span class="pill">Not yet enabled</span></div>
<div class="card"><h2>↑ Update RetroDB</h2><p class="muted">Review and explicitly approve application updates; never auto-update xeRAbora binaries.</p><span class="pill">Not yet enabled</span></div></div>
<h2>Project resources</h2><p><a href="https://github.com/theretrobristolian/retrodb" target="_blank" rel="noopener">RetroDB on GitHub ↗</a></p>""")

@router.get("/art/vita/{item_id}/{kind}")
def vita_art(item_id: int, kind: str, db: Session = Depends(get_session)):
    from retrodb.vita_sync import ROOT, safe_file
    item = db.get(LibraryItem, item_id)
    if not item or item.is_missing or not item.relative_path.startswith((ROOT/"app").as_posix()+"/"):
        raise HTTPException(404, "Vita artwork unavailable")
    if kind not in ("icon","background"):
        raise HTTPException(404, "Vita artwork unavailable")
    root = Path("/mnt/retrodb-retronas") / ROOT / "app"
    app = root / item.filename
    if app.parent != root or app.is_symlink() or not app.is_dir():
        raise HTTPException(404, "Vita artwork unavailable")
    candidates = ["sce_sys/icon0.png"] if kind == "icon" else ["sce_sys/livearea/contents/bg.png","sce_sys/pic0.png","sce_sys/livearea/contents/startup.png","sce_sys/icon0.png"]
    for relative in candidates:
        path = app / relative
        try:
            if safe_file(path, root) and path.stat().st_size <= 8*1024*1024:
                data = path.read_bytes()
                if data.startswith(b"\x89PNG\r\n\x1a\n"):
                    return Response(data,media_type="image/png",headers={"X-Content-Type-Options":"nosniff"})
        except (OSError, ValueError):
            pass
    raise HTTPException(404, "Vita artwork unavailable")
