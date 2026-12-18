#!/usr/bin/env bash
set -Eeuo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
# Refresh the checkout before opening the interactive manager. No sudo or
# background updates: clean main, trusted origin and fast-forward only.
auto_update_menu() {
  local root remote current target
  root="$(cd "$HERE/.." && pwd -P)"
  command -v git >/dev/null || { echo '[INFO] Git unavailable; opening installed menu.'; return 0; }
  [[ -d "$root/.git" ]] || { echo '[INFO] No Git checkout; opening installed menu.'; return 0; }
  [[ "$(git -C "$root" branch --show-current 2>/dev/null)" == main ]] || {
    echo '[INFO] Not on main; skipping automatic update.'; return 0;
  }
  remote="$(git -C "$root" remote get-url origin 2>/dev/null || true)"
  case "$remote" in
    https://github.com/theretrobristolian/retrodb|https://github.com/theretrobristolian/retrodb.git|git@github.com:theretrobristolian/retrodb.git)
      ;;
    *) echo '[WARN] Unexpected origin URL; skipping automatic update.'; return 0 ;;
  esac
  if [[ -n "$(git -C "$root" status --porcelain --untracked-files=no 2>/dev/null)" ]]; then
    echo '[WARN] Local tracked modifications found; skipping update to protect your changes.'
    return 0
  fi
  echo '[INFO] Checking GitHub for RetroDB updates...'
  if ! timeout 20 git -C "$root" -c credential.interactive=never fetch --quiet origin main; then
    echo '[WARN] Update check unavailable; opening existing menu.'
    return 0
  fi
  current="$(git -C "$root" rev-parse HEAD)"
  target="$(git -C "$root" rev-parse FETCH_HEAD)"
  [[ "$current" != "$target" ]] || { echo '[OK] RetroDB menu is up to date.'; return 0; }
  if ! git -C "$root" merge-base --is-ancestor "$current" "$target"; then
    echo '[WARN] Branch has diverged; refusing to overwrite local commits.'
    return 0
  fi
  # Fast-forward can fail if new tracked paths conflict with untracked files.
  if git -C "$root" merge --ff-only --quiet "$target"; then
    echo '[OK] RetroDB updated to the latest main commit.'
    exec /bin/bash "$root/server/manager.sh" "${ORIGINAL_MENU_ARGS[@]}"
  else
    echo '[WARN] Could not fast-forward; opening existing menu.'
  fi
}
# Persist the interactive console, not individual operations.
[[ $EUID -ne 0 ]] || { echo 'Run as normal user, not root.' >&2; exit 1; }
if [[ "${1:-menu}" == menu && -t 0 && -t 1 && -z "${TMUX:-}" ]]; then
  if command -v tmux >/dev/null; then
    exec tmux new-session -A -s retrodb /bin/bash "$HERE/manager.sh" "$@"
  fi
  echo '[WARN] tmux unavailable; SSH disconnects may interrupt operations.'
fi
# Capture trackpad wheel events in the dedicated session instead of sending
# arrow-key escape sequences to the foreground operation. Do not change
# unrelated tmux sessions or the user's global configuration.
if [[ "${1:-menu}" == menu && -n "${TMUX:-}" ]]; then
  if [[ "$(tmux display-message -p '#S' 2>/dev/null || true)" == retrodb ]]; then
    tmux set-option -t '=retrodb' mouse on || echo '[WARN] Could not enable tmux scrolling.'
  fi
fi
ORIGINAL_MENU_ARGS=("$@")
if [[ "${1:-menu}" == menu && "${RETRODB_AUTOUPDATED:-0}" != 1 ]]; then
  export RETRODB_AUTOUPDATED=1
  auto_update_menu
fi
REPORT=/var/lib/retrodb/reports/retroachievements-compatibility.csv
MOUNT=/mnt/retrodb-retronas
EXPORT="$HOME/retrodb-exports/retroachievements-compatibility.csv"
[[ $EUID -ne 0 ]] || { echo 'Run as normal user, not root.' >&2; exit 1; }
state() { systemctl is-active "$1" 2>/dev/null || true; }
web() {
  local status
  status="$(curl -sS -m 2 -o /dev/null -w '%{http_code}' "$1" 2>/dev/null)" || {
    echo unavailable
    return
  }
  case "$status" in
    200) echo responding ;;
    401|403) echo 'auth required' ;;
    *) echo "HTTP $status" ;;
  esac
}
retronas_mount_state() {
  if findmnt -rn -M "$MOUNT" -t cifs >/dev/null 2>&1; then
    echo mounted
  elif systemctl is-active --quiet "$(systemd-escape --path --suffix=automount "$MOUNT")"; then
    echo 'on-demand'
  else
    echo unmounted
  fi
}
protected_status() {
  local flag="$1" path="$2"
  if sudo -n test "$flag" "$path" 2>/dev/null; then
    echo present
  else
    echo "protected / unavailable"
  fi
}
screen_clear() {
  if [[ -t 0 && -t 1 && ${TERM:-dumb} != dumb ]]; then
    printf '\033[2J\033[H'
  fi
}
operation_screen() {
  screen_clear
  printf 'RetroDB / %s\n' "$1"
  printf '%s\n\n' '----------------------------------------------------------------'
}
header() {
  screen_clear
  cat <<'ART'
 ____      _             ____  ____
|  _ \ ___| |_ _ __ ___ |  _ \| __ )
| |_) / _ \ __| '__/ _ \| | | |  _ \
|  _ <  __/ |_| | | (_) | |_| | |_) |
|_| \_\___|\__|_|  \___/|____/|____/
ART
  echo '----------------------------------------------------------------'
  echo ' RetroDB | Community management console by The Retro Bristolian'
  echo '----------------------------------------------------------------'
  # Keep health rows compact; URLs remain available in service details.
  local hasher report
  hasher="$(protected_status -x /opt/retrodb-tools/RAHasher)"
  report="$(protected_status -f "$REPORT")"
  [[ "$hasher" == "protected / unavailable" ]] && hasher="unavailable"
  [[ "$report" == "protected / unavailable" ]] && report="unavailable"
  printf ' %-12s %-13s %-12s %s\n' 'RetroDB:' "$(state retrodb.service)" 'Local API:' "$(web http://127.0.0.1:8000/health)"
  printf ' %-12s %-13s %-12s %s\n' 'PostgreSQL:' "$(state postgresql.service)" 'RetroNAS:' "$(retronas_mount_state)"
  printf ' %-12s %-13s %-12s %s\n' 'RAHasher:' "$hasher" 'CSV report:' "$report"
  printf ' %-12s %-13s %-12s %s\n' 'xeRAbora:' "$(state xerabora.service)" 'Web UI:' "$(web http://retrodb.it.gattaca.house:18280/)"
  echo '----------------------------------------------------------------'
}
# Interactive prompts share a single input filter. Machine-readable reads
# and native password prompts are intentionally untouched.
prompt_read() {
  local prompt_text="$1" output_var="$2" entered
  if [[ ! -t 0 || ! -t 1 || "${TERM:-dumb}" == dumb ]]; then
    read -rp "$prompt_text" "$output_var"
    return $?
  fi
  entered="$(python3 - "$prompt_text" <<'PYPROMPT'
import os
import select
import sys
import termios
import tty

with open("/dev/tty", "r+b", buffering=0) as terminal:
    fd = terminal.fileno()
    saved = termios.tcgetattr(fd)
    data = bytearray()
    def emit(value):
        terminal.write(value)
    def discard_escape():
        # CSI (arrows, mouse reports, bracketed paste markers) and SS3.
        if not select.select([fd], [], [], 0.08)[0]:
            return
        prefix = os.read(fd, 1)
        if prefix not in (b"[", b"O"):
            return
        for _ in range(128):
            if not select.select([fd], [], [], 0.08)[0]:
                return
            char = os.read(fd, 1)
            if not char:
                return
            if b"\x40" <= char <= b"\x7e":
                # Legacy X10 mouse reports contain three extra bytes.
                if prefix == b"[" and char == b"M":
                    for _ in range(3):
                        if select.select([fd], [], [], 0.08)[0]:
                            os.read(fd, 1)
                return
    try:
        tty.setcbreak(fd, termios.TCSANOW)
        emit(b"\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1006l")
        emit(sys.argv[1].encode())
        while True:
            char = os.read(fd, 1)
            if char in (b"\r", b"\n"):
                emit(b"\r\n")
                break
            if char == b"\x1b":
                discard_escape()
                continue
            if char == b"\x04" or not char:
                if not data:
                    sys.exit(1)
                emit(b"\r\n")
                break
            if char in (b"\x7f", b"\x08"):
                if data:
                    while data and data[-1] & 0xc0 == 0x80:
                        data.pop()
                    if data:
                        data.pop()
                    # Redraw to avoid splitting UTF-8 characters.
                    emit(b"\r\x1b[2K" + sys.argv[1].encode() + data)
                continue
            if char == b"\x15":
                data.clear()
                emit(b"\r\x1b[2K" + sys.argv[1].encode())
                continue
            if char[0] >= 32 and len(data) < 8192:
                data.extend(char)
                emit(char)
    except KeyboardInterrupt:
        emit(b"\r\n")
        sys.exit(130)
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, saved)
    sys.stdout.buffer.write(data)
PYPROMPT
)" || return $?
  printf -v "$output_var" '%s' "$entered"
}

pause() { prompt_read 'Press Enter to return...' ignored || true; }
# Resolve the actual CIFS filesystem, never the enclosing systemd automount.
# --target without -t cifs can return both systemd-1 and //server/share.
retronas_cifs_source() {
  local source unit
  # The systemd .automount can shadow the actual CIFS mount, and the
  # audit path may be inaccessible to the ordinary user. Ask the .mount
  # unit for its configured What= instead of probing the directory.
  unit="$(systemd-escape --path --suffix=mount "$MOUNT")" || return 1
  source="$(systemctl show "$unit" -p What --value 2>/dev/null || true)"
  if [[ "$source" != //* ]]; then
    source="$(findmnt -rn -M "$MOUNT" -t cifs -o SOURCE 2>/dev/null || true)"
  fi
  if [[ "$source" != //* || "$source" == *$'\n'* || "$source" == *$'\r'* ]]; then
    echo "[STOP] Could not resolve one SMB //server/share source from $unit: ${source:-none}" >&2
    return 1
  fi
  printf '%s\n' "$source"
}

mount_ready() {
  mountpoint -q "$MOUNT" && return 0
  prompt_read 'RetroNAS unmounted. Mount it now? [y/n] (default: no) ' ans
  [[ "$ans" =~ ^[Yy]$ ]] || return 1
  sudo bash "$HERE/retronas.sh" mount && mountpoint -q "$MOUNT"
}
# Full-audit console presentation; underlying workers retain their diagnostics.
audit_log_init() {
  local dir="$HOME/retrodb-exports/logs"
  (umask 077; mkdir -p "$dir") || return 1
  AUDIT_LOG_DIR="$(mktemp -d "$dir/audit-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")" || return 1
  AUDIT_LOG_INDEX=0
  printf 'Logs: %s\n' "$AUDIT_LOG_DIR"
}
audit_section() { printf '\n%s\n' "$1"; }
audit_task() {
  local label="$1" report="$2"; shift 2
  local started=$SECONDS rc=0 log count="" line="" n="" total="" progress=""
  if [[ -z "${AUDIT_LOG_DIR:-}" ]]; then "$@"; return $?; fi
  AUDIT_LOG_INDEX=$((AUDIT_LOG_INDEX+1))
  log="$(mktemp "$AUDIT_LOG_DIR/$(printf '%02d' "$AUDIT_LOG_INDEX")-${label//[^a-zA-Z0-9]/_}-XXXXXX.log")" || return 1
  (umask 077; : > "$log") || return 1
  if [[ "${AUDIT_VERBOSE:-0}" == 1 ]]; then
    printf '  %s\n' "$label"
    # Preserve the worker exit status, including when logging fails.
    "$@" </dev/null 2>&1 | tee -a "$log" || rc=$?
  elif [[ -t 1 ]]; then
    printf '  %-26s Running' "$label"
    (
      while true; do
        sleep 1
        line="$(tail -n 100 "$log" | grep -E '^\[[0-9]+/[0-9]+\]|^\[RUN\].*[0-9]+/[0-9]+ checked|^\[PHASE\] ' | tail -n 1 || true)"
        progress=""
        if [[ "$line" == "[PHASE] "* ]]; then
          progress=" | ${line#*] }"
        elif [[ "$line" =~ ([0-9]+)/([0-9]+) ]]; then
          n="${BASH_REMATCH[1]}"; total="${BASH_REMATCH[2]}"
          if (( 10#$total > 0 && 10#$n <= 10#$total )); then
            progress=" | $((100*10#$n/10#$total))% scanned ($n/$total)"
          fi
        fi
        printf '\r\033[2K  %-26s Running%s | %ss' "$label" "$progress" "$((SECONDS-started))"
      done
    ) &
    local renderer=$!
    "$@" </dev/null >>"$log" 2>&1 || rc=$?
    kill "$renderer" 2>/dev/null || true
    wait "$renderer" 2>/dev/null || true
    printf '\r\033[2K'
  else
    "$@" </dev/null >>"$log" 2>&1 || rc=$?
  fi
  if (( rc != 0 )); then
    printf '  %-26s FAILED (%ss) — %s\n' "$label" "$((SECONDS-started))" "$log" >&2
    if grep -qiE 'sudo:.*(password|authentication|terminal)' "$log"; then
      printf '  [STOP] Sudo authentication unavailable. Reauthenticate and restart the audit.\n' >&2
    fi
    tail -n 5 "$log" >&2
    return "$rc"
  fi
  if [[ -n "$report" && -r "$report" ]]; then
    count="$(python3 -c 'import csv,sys; f=open(sys.argv[1],encoding="utf-8-sig",newline=""); print(sum(1 for _ in csv.DictReader(f)))' "$report" 2>>"$log" || true)"
  fi
  if [[ "$label" == Xbox && -z "$count" ]]; then
    count="$(sed -nE 's/^\[OK\] Xbox catalogue: ([0-9]+) XISOs indexed$/\1/p' "$log" | tail -n 1)"
  fi
  printf '  %-26s 100%% complete%s | %ss\n' "$label" "${count:+ | $count records}" "$((SECONDS-started))"
}

export_csv() {
  if ! sudo test -f "$REPORT"; then
    echo "Report not found. Run an RA match first." >&2
    return 1
  fi
  install -d -m 0700 "$HOME/retrodb-exports"
  sudo install -m 0600 -o "$(id -un)" -g "$(id -gn)" "$REPORT" "$EXPORT"
  local excel="$HOME/retrodb-exports/RetroDB-Compatibility.xlsx"
  audit_section Sony
  local ps1_csv="$HOME/retrodb-exports/RetroDB-PS1-Audit.csv"
  local ps1_root="$MOUNT/roms/sony/playstation1"
  audit_ps1_export() {
  if sudo test -d "$ps1_root"; then
    ( umask 077; sudo python3 "$HERE/report_ps1_audit.py" --root "$ps1_root" --output "$ps1_csv" ) || return 1
    sudo chown "$(id -un):$(id -gn)" "$ps1_csv" || return 1
    chmod 0600 "$ps1_csv" || return 1
  else
    echo '[WARNING] PS1 folder unavailable; export will omit the PS1 file audit.'
    rm -f "$ps1_csv"
  fi
  }
  if sudo test -d "$ps1_root"; then
    audit_task 'PlayStation' "$ps1_csv" audit_ps1_export || return 1
    if [[ -n "${AUDIT_LOG_DIR:-}" ]]; then AUDIT_COMPLETED_SLUGS+=(playstation); fi
  else
    printf '  %-26s SKIPPED (collection missing)\n' 'PlayStation'
    rm -f "$ps1_csv"
  fi
  if [[ -n "${AUDIT_LOG_DIR:-}" ]]; then
    local ps2_count
    ps2_count="$(python3 -c 'import csv,sys; f=open(sys.argv[1],encoding="utf-8-sig",newline=""); print(sum(r.get("platform")=="Sony PlayStation 2" for r in csv.DictReader(f)))' "$EXPORT")" || return 1
    if sudo test -d "$MOUNT/roms/sony/playstation2"; then
      printf '  %-26s 100%% complete | %s records (shared match)\n' 'PlayStation 2' "$ps2_count"
      AUDIT_COMPLETED_SLUGS+=(playstation-2)
    else
      printf '  %-26s SKIPPED (collection missing)\n' 'PlayStation 2'
    fi
  fi
  local ps3_csv="$HOME/retrodb-exports/RetroDB-PS3-Audit.csv"
  local ps3_iso="$MOUNT/roms/sony/playstation3/iso"
  local ps3_games="$MOUNT/roms/sony/playstation3/games"
  local ps3_cache="/var/cache/retrodb/providers/gamedb/playstation-3.json"
  audit_ps3_export() {
  if sudo test -d "$ps3_iso"; then
    sudo install -d -o retrodb -g retrodb -m 0750 /var/cache/retrodb/providers/gamedb || return 1
    sudo env PYTHONPATH="$HERE/../backend" /opt/retrodb/.venv/bin/python -m retrodb.providers.gamedb --platform playstation-3 || return 1
    ( umask 077; sudo python3 "$HERE/ps3_rename.py" audit --quiet --root "$ps3_iso" --games-root "$ps3_games" --catalogue "$ps3_cache" --output "$ps3_csv" ) || return 1
    sudo chown "$(id -un):$(id -gn)" "$ps3_csv" || return 1
    chmod 0600 "$ps3_csv" || return 1
  else
    echo '[WARNING] PS3 ISO directory unavailable; export will omit PS3 inventory.'
    rm -f "$ps3_csv"
  fi
  }
  if sudo test -d "$ps3_iso"; then
    audit_task 'PlayStation 3' "$ps3_csv" audit_ps3_export || return 1
    if [[ -n "${AUDIT_LOG_DIR:-}" ]]; then AUDIT_COMPLETED_SLUGS+=(playstation-3); fi
  else
    printf '  %-26s SKIPPED (collection missing)\n' 'PlayStation 3'
    rm -f "$ps3_csv"
  fi
  local psp_csv="$HOME/retrodb-exports/RetroDB-PSP-Audit.csv"
  local psp_root="$MOUNT/roms/sony/playstationportable/iso"
  local psp_cache="/var/cache/retrodb/providers/gamedb/playstation-portable.json"
  audit_psp_export() {
  if sudo test -d "$psp_root"; then
    sudo install -d -o retrodb -g retrodb -m 0750 /var/cache/retrodb/providers/gamedb || return 1
    sudo env PYTHONPATH="$HERE/../backend" /opt/retrodb/.venv/bin/python -m retrodb.providers.gamedb --platform playstation-portable || return 1
    sudo chown retrodb:retrodb "$psp_cache" || return 1
    ( umask 077; sudo python3 "$HERE/report_psp_audit.py" --root "$psp_root" --catalogue "$psp_cache" --ra-catalogue /var/cache/retrodb/providers/retroachievements/playstation-portable.json --hasher /opt/retrodb-tools/RAHasher --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games --output "$psp_csv" ) || return 1
    # Service account has access to PostgreSQL peer auth and RA API cache.
    # Stage the root-generated audit outside the user's private home directory.
    local psp_sync_csv="/var/lib/retrodb/reports/psp-audit-portal-sync.csv"
    sudo install -d -m 0750 -o retrodb -g retrodb /var/lib/retrodb/reports || return 1
    sudo install -m 0600 -o retrodb -g retrodb "$psp_csv" "$psp_sync_csv" || return 1
    local psp_sync_result=0
    sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python -m retrodb.psp_release_enrich --audit "$psp_sync_csv" || psp_sync_result=$?
    if [[ "$psp_sync_result" -eq 0 ]]; then
      sudo install -m 0600 -o "$(id -un)" -g "$(id -gn)" "$psp_sync_csv" "$psp_csv" || psp_sync_result=$?
      sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python -m retrodb.psp_sync --audit "$psp_sync_csv" || psp_sync_result=$?
    fi
    sudo rm -f "$psp_sync_csv"
    [[ "$psp_sync_result" -eq 0 ]] || return "$psp_sync_result"
    sudo chown "$(id -un):$(id -gn)" "$psp_csv" || return 1
    chmod 0600 "$psp_csv" || return 1
  else
    echo '[WARNING] PSP ISO directory unavailable; export will omit PSP inventory.'
    rm -f "$psp_csv"
  fi
  }
  if sudo test -d "$psp_root"; then
    audit_task 'PlayStation Portable' "$psp_csv" audit_psp_export || return 1
    if [[ -n "${AUDIT_LOG_DIR:-}" ]]; then AUDIT_COMPLETED_SLUGS+=(playstation-portable); fi
  else
    printf '  %-26s SKIPPED (collection missing)\n' 'PlayStation Portable'
    rm -f "$psp_csv"
  fi
  if sudo test -d "$MOUNT/roms/sony/playstationvita/app"; then
    audit_task 'PlayStation Vita' "$HOME/retrodb-exports/RetroDB-Sony-PlayStation-Vita-Audit.csv" vita_audit || return 1
    if [[ -n "${AUDIT_LOG_DIR:-}" ]]; then AUDIT_COMPLETED_SLUGS+=(playstation-vita); fi
  else
    printf '  %-26s SKIPPED (collection missing)\n' 'PlayStation Vita'
  fi
  # A previous patch-prepare.json can be stale after source files change.
  # Never display historic verification as current within the full audit.
  # A patch operation always verifies its own source again before use.
  local prep_arg="-"
  echo '[INFO] Patch-source verification is not part of the full audit; workbook marks it unverified.'
  local ps1_arg="-" ps3_arg="-"
  [[ -f "$ps1_csv" ]] && ps1_arg="$ps1_csv"
  [[ -f "$ps3_csv" ]] && ps3_arg="$ps3_csv"
  # Full-file SHA-256 is distinct from RetroAchievements' platform hashes.
  # First run reads the entire ISO/BIN collection; later runs reuse the
  # persistent cache for files with unchanged size and modification time.
  local sha_cache="/var/cache/retrodb/integrity-sha256.json"
  local sha_args=(--root "$MOUNT" --cache "$sha_cache" --ra "$EXPORT")
  [[ -f "$ps3_csv" ]] && sha_args+=(--ps3 "$ps3_csv")
  [[ -f "$psp_csv" ]] && sha_args+=(--psp "$psp_csv")
  if [[ "${RETRODB_FULL_SHA256:-0}" == "1" ]]; then
    echo '[INFO] Optional full SHA-256 integrity audit enabled: all uncached image contents will be read.'
  else
    echo '[INFO] Fast export: reuse existing SHA-256 checksums only; do not hash image contents.'
    sha_args+=(--cached-only)
  fi
  audit_task "Shared checksum export" "" sudo python3 "$HERE/report_sha256.py" "${sha_args[@]}" || return 1
  sudo chown "$(id -un):$(id -gn)" "$EXPORT" || return 1
  [[ -f "$ps3_csv" ]] && sudo chown "$(id -un):$(id -gn)" "$ps3_csv"
  [[ -f "$psp_csv" ]] && sudo chown "$(id -un):$(id -gn)" "$psp_csv"
  local wii_csv="-" cd_csv="-" dc_csv="-" gc_csv="-" x32_csv="-" saturn_csv="-"
  local spec name root routine report target
  # One ordered registry for the standalone platform audit handlers.
  # Future settings can supply enabled slugs here without changing handlers.
  local platforms=(
    'Sega|Master System|roms/sega/mastersystem|mastersystem_audit|RetroDB-Sega-Master System-Audit.csv|'
    'Sega|Game Gear|roms/sega/gamegear|gamegear_audit|RetroDB-Sega-Game Gear-Audit.csv|'
    'Sega|SG-1000|roms/sega/sg1000|sg1000_audit|RetroDB-Sega-SG-1000-Audit.csv|sg1000_csv'
    'Sega|Mega CD|roms/sega/megacd|megacd_audit|RetroDB-Sega-Mega-CD.csv|cd_csv'
    'Sega|32X|roms/sega/32x|sega32x_audit|RetroDB-Sega-32X-Audit.csv|x32_csv'
    'Sega|Saturn|roms/sega/saturn|saturn_audit|RetroDB-Sega-Saturn.csv|saturn_csv'
    'Sega|Dreamcast|roms/sega/dreamcast|dreamcast_audit|RetroDB-Sega-Dreamcast.csv|dc_csv'
    'Sega|Model 2|roms/sega/model2|model2_audit|RetroDB-Sega-Model-2.csv|'
    'Sega|Model 3|roms/sega/model3|model3_audit|RetroDB-Sega-Model-3.csv|'
    'Sammy|Atomiswave|roms/sega/atomiswave|atomiswave_audit|RetroDB-Sega-Atomiswave.csv|'
    'Nintendo|Game Boy|roms/nintendo/gameboy|gameboy_audit|RetroDB-Nintendo-Game Boy-Audit.csv|'
    'Nintendo|Game Boy Advance|roms/nintendo/gameboyadvance|gameboyadvance_audit|RetroDB-Nintendo-Game Boy Advance-Audit.csv|'
    'Nintendo|Game Boy Color|roms/nintendo/gameboycolor|gameboycolor_audit|RetroDB-Nintendo-Game Boy Color-Audit.csv|'
    'Nintendo|GameCube|roms/nintendo/gamecube/iso|gamecube_audit|RetroDB-Nintendo-GameCube.csv|gc_csv'
    'Nintendo|Wii|roms/nintendo/wii|wii_audit|RetroDB-Nintendo-Wii-Audit.csv|wii_csv'
    'Microsoft|Xbox|roms/microsoft/xbox|xbox_audit||'
  )
  local vendor previous=""
  for spec in "${platforms[@]}"; do
    IFS='|' read -r vendor name root routine report target <<< "$spec"
    if [[ "$vendor" != "$previous" ]]; then audit_section "$vendor"; previous="$vendor"; fi
    if sudo test -d "$MOUNT/$root"; then
      local report_path=""
      [[ -z "$report" ]] || report_path="$HOME/retrodb-exports/$report"
      audit_task "$name" "$report_path" "$routine" || return 1
      if [[ -n "${AUDIT_LOG_DIR:-}" ]]; then
        local slug="${root##*/}"
        case "$routine" in mastersystem_audit) slug=master-system ;; sega32x_audit) slug=sega-32x ;; gamecube_audit) slug=gamecube ;; esac
        AUDIT_COMPLETED_SLUGS+=("$slug")
      fi
      [[ -z "$target" ]] || printf -v "$target" '%s' "$report_path"
    else
      printf '  %-26s SKIPPED (collection missing)\n' "$name"
    fi
  done
  audit_section "Consolidated exports"
  ( umask 077; audit_task "Compatibility workbook" "" python3 "$HERE/report_excel.py" "$EXPORT" "$excel" "$prep_arg" "$ps1_arg" "$ps3_arg" "$psp_csv" "$wii_csv" "$cd_csv" "$dc_csv" "$gc_csv" "$x32_csv" ) || return 1
  local rename_report="$HOME/retrodb-exports/RetroDB-OPL-Rename-Proposals.csv"
  ( umask 077; audit_task "OPL rename proposals" "" sudo python3 "$HERE/report_opl_rename.py" "$EXPORT" "$rename_report" --verify-root "$MOUNT" ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$rename_report" || return 1
  chmod 0600 "$rename_report" || return 1
  local rename_xlsx="$HOME/retrodb-exports/RetroDB-OPL-Rename-Proposals.xlsx"
  ( umask 077; audit_task "OPL workbook" "" python3 "$HERE/report_opl_excel.py" "$rename_report" "$rename_xlsx" ) || return 1
  echo
  printf 'Reports: %s\n' "$HOME/retrodb-exports"
  printf '  Compatibility workbook: %s\n' "$excel"
  printf '  OPL rename workbook: %s\n' "$rename_xlsx"

}
stage() {
  printf '\n================================================================\n'
  printf ' [STAGE %s] %s\n' "$1" "$2"
  printf '================================================================\n'
}
step() {
  local number="$1" label="$2"; shift 2
  stage "$number" "$label"
  if "$@"; then
    printf '[OK] %s\n' "$label"
  else
    printf '[FAILED] %s — stopping this workflow.\n' "$label" >&2
    return 1
  fi
}
sync_gamedb() {
  sudo install -d -o retrodb -g retrodb -m 0750 /var/cache/retrodb/providers/gamedb || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python -m retrodb.providers.gamedb --platform playstation-2 || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python -m retrodb.providers.gamedb --platform playstation
}

audit() (
  local AUDIT_LOG_DIR="" AUDIT_LOG_INDEX=0 AUDIT_VERBOSE=0 audit_started=$SECONDS
  local -a AUDIT_COMPLETED_SLUGS=()
  case "${1:-}" in "") ;; --verbose) AUDIT_VERBOSE=1 ;; *) echo 'Usage: retrodb audit [--verbose]' >&2; return 2 ;; esac
  printf '\nRetroDB — Collection audit (read-only)\n'
  mount_ready || { echo 'Audit cancelled: RetroNAS unavailable.' >&2; return 1; }
  # Authenticate visibly before redirecting worker output. Refresh this
  # session's normal sudo timestamp without changing sudoers or storing passwords.
  command sudo -v || return 1
  local audit_owner=$BASHPID audit_keepalive
  (
    while kill -0 "$audit_owner" 2>/dev/null; do
      command sudo -n -v >/dev/null 2>&1 || exit 1
      sleep 30
    done
  ) &
  audit_keepalive=$!
  # During a noninteractive audit, disable input echo (including escape
  # sequences sent by macOS trackpad scrolling). Keep ISIG for Ctrl-C.
  # Do this only after authentication, and restore/flush before any menu.
  local audit_tty_state=""
  audit_cleanup() {
    kill "$audit_keepalive" 2>/dev/null || true
    wait "$audit_keepalive" 2>/dev/null || true
    if [[ -n "$audit_tty_state" ]]; then
      if ! python3 -c 'import sys,termios; fd=sys.stdin.fileno(); termios.tcflush(fd,termios.TCIFLUSH)' </dev/tty 2>/dev/null; then
        :
      fi
      stty "$audit_tty_state" </dev/tty 2>/dev/null || true
    fi
  }
  trap audit_cleanup EXIT
  if [[ -t 0 && -t 1 && ${TERM:-dumb} != dumb ]]; then
    audit_tty_state="$(stty -g </dev/tty 2>/dev/null)" || audit_tty_state=""
    if [[ -n "$audit_tty_state" ]]; then
      stty -echo -echonl </dev/tty 2>/dev/null || true
      # Disable terminal mouse reporting modes; leave tmux scrollback alone.
      printf '\033[?1000l\033[?1002l\033[?1003l\033[?1006l'
    fi
  fi
  trap 'exit 130' INT
  trap 'exit 143' TERM
  # Scope noninteractive sudo to this audit subshell.
  sudo() { command sudo -n "$@"; }
  sudo test -x /opt/retrodb-tools/RAHasher || { echo '[ERROR] RAHasher unavailable.' >&2; return 1; }
  audit_log_init || return 1
  audit_section "Shared preparation"
  audit_task "RA catalogues" "" sudo bash "$HERE/retroachievements.sh" sync || return 1
  audit_task "GameDB catalogues" "" sync_gamedb || return 1
  audit_task "Collection inventory" "" sudo bash "$HERE/retronas.sh" scan || return 1
  audit_task "PS1 / PS2 RA matching" "" sudo bash "$HERE/retronas.sh" match || return 1
  export_csv || { printf 'Audit incomplete. Logs: %s\n' "$AUDIT_LOG_DIR" >&2; return 1; }
  audit_section "Dashboard reconciliation"
  # Use the exact same counting function as the homepage (not CSV row totals).
  local reconcile_rc=0
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python - "${AUDIT_COMPLETED_SLUGS[@]}" <<'PY' || reconcile_rc=$?
import sys
from pathlib import Path
from sqlalchemy.orm import Session
from retrodb.cli import load_environment_file
from retrodb.database import get_engine
from retrodb.web_ui import platform_counts
from retrodb.models import LibraryItem
from sqlalchemy import select, func

load_environment_file(Path("/etc/retrodb/retrodb.env"))
completed = set(sys.argv[1:])
with Session(get_engine()) as db:
    rows = [(p.slug, p.name, int(count)) for p, count in platform_counts(db)]
    raw = db.scalar(select(func.count(LibraryItem.id)).where(LibraryItem.is_missing.is_(False))) or 0
populated = [(slug, name, count) for slug, name, count in rows if count]
missing = [(name, count) for slug, name, count in populated if slug not in completed]
print(f"  Indexed playable entries: {sum(count for _, _, count in populated):,}")
print(f"  Active inventory rows: {raw:,} (includes non-playable PS1 track files)")
print(f"  Populated systems audited: {sum(slug in completed for slug, _, _ in populated)}/{len(populated)}")
for name, count in missing:
    print(f"  [NOT AUDITED] {name}: {count:,} indexed entries")
if missing:
    sys.exit(1)
PY
  printf '  Elapsed: %ss\n' "$((SECONDS-audit_started))"
  if (( reconcile_rc != 0 )); then
    printf '\n[INCOMPLETE] Dashboard reconciliation failed or populated systems were not audited.\n' >&2
    return "$reconcile_rc"
  fi
  audit_section "Database housekeeping"
  local cleanup_journal="/var/lib/retrodb/reports/housekeeping-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python - "$MOUNT" "$cleanup_journal" "${AUDIT_COMPLETED_SLUGS[@]}" <<'PY' || return 1
import sys
from pathlib import Path
from sqlalchemy.orm import Session
from retrodb.cli import load_environment_file
from retrodb.database import get_engine
from retrodb.library_housekeeping import prune
load_environment_file(Path("/etc/retrodb/retrodb.env"))
with Session(get_engine()) as db:
    prune(db, Path(sys.argv[1]), set(sys.argv[3:]), Path(sys.argv[2]), apply=True)
PY
  printf '  Total elapsed: %ss\n' "$((SECONDS-audit_started))"
  printf '\n[COMPLETE] Collection audit and workbook ready. ROMs remained read-only.\n'
)

patch_audit() {
  # The full audit MUST NOT run patch-prepare: it reads whole ISO/BIN
  # contents over SMB, even when there is no eligible patch to apply.
  # Detailed source validation remains mandatory in patch_apply().
  echo '[INFO] Checking official patch packages. No source ISO/BIN hashes will be calculated.'
  sudo bash "$HERE/retronas.sh" patch-download || return 1
  echo '[INFO] Patch-source verification deferred until selecting Patch PS1 / PS2.'
}
patch_download() {
  mount_ready || return 1
  step "1/2" "Generate official patch manifest" sudo bash "$HERE/retronas.sh" patch-plan || return 1
  step "2/2" "Download / reuse safe patch packages" sudo bash "$HERE/retronas.sh" patch-download
  printf '\nPatches are stored locally under /var/lib/retrodb/patches/downloads.\n'
  echo 'No ISO has been patched and RetroNAS has not been modified.'
}
patch_apply() {
  local game_id confirm
  mount_ready || return 1
  echo 'Checking checksum-verified patch sources for PS1 and PS2...'
  step "1/2" "Refresh verified patch source list" sudo bash "$HERE/retronas.sh" patch-prepare || return 1
  echo
  echo 'READY TO PATCH (verified original checksum; no RetroNAS writes):'
  sudo python3 - <<'PYREADY'
import json
from pathlib import Path
w = Path('/var/lib/retrodb/patches')
try:
    plans = json.loads((w / 'patch-plan.json').read_text())
    prepared = json.loads((w / 'patch-prepare.json').read_text())
except (OSError, ValueError) as exc:
    print(f'[ERROR] Cannot load patch manifest: {exc}')
    raise SystemExit(1)
by_title = {str(p.get('title')): p for p in plans}
ready = {}
for entry in prepared:
    if entry.get('state') != 'clean-base-verified-ready-to-patch':
        continue
    plan = by_title.get(str(entry.get('title')), {})
    game_id = str(plan.get('ra_game_id', ''))
    if not game_id.isdecimal() or plan.get('platform') not in ('Sony PlayStation', 'Sony PlayStation 2'):
        continue
    if entry.get('candidate_path') != entry.get('collection_source'):
        continue
    ready.setdefault(game_id, []).append((plan, entry))
for game_id, variants in sorted(ready.items(), key=lambda x: int(x[0])):
    for plan, entry in variants:
        print(f"  RA ID {game_id} [{plan['platform']}]: {plan.get('required_release') or plan.get('title')} ")
if not ready:
    print('  None ready. Review patch-download.json and patch-prepare.json.')
PYREADY
  prompt_read 'Enter ONE RA game ID to patch (Enter cancels): ' game_id
  [[ "$game_id" =~ ^[0-9]{1,8}$ ]] || { echo 'Cancelled / invalid RA ID.'; return 0; }
  sudo python3 - "$game_id" <<'PYCHECK' || { echo '[STOP] No checksum-verified source for that RA game ID.'; return 1; }
import json, sys
from pathlib import Path
w=Path('/var/lib/retrodb/patches')
plans=json.loads((w/'patch-plan.json').read_text())
ready=json.loads((w/'patch-prepare.json').read_text())
titles={str(x.get('title')) for x in plans if str(x.get('ra_game_id')) == sys.argv[1]
        and x.get('platform') in ('Sony PlayStation', 'Sony PlayStation 2')}
ok=any(r.get('state')=='clean-base-verified-ready-to-patch'
       and r.get('title') in titles
       and r.get('candidate_path')==r.get('collection_source') for r in ready)
sys.exit(0 if ok else 1)
PYCHECK
  if sudo python3 - "$game_id" <<'PYEXIST'
import json, sys
from pathlib import Path
try:
    entries=json.loads(Path('/var/lib/retrodb/patches/patch-apply.json').read_text())
    found=[e for e in entries if str(e.get('ra_game_id'))==sys.argv[1] and e.get('status')=='patched-and-verified'
           and Path(e.get('output','')).is_file() and Path(e.get('cue','')).is_file()]
    sys.exit(0 if len(found)==1 else 1)
except (OSError, ValueError):
    sys.exit(1)
PYEXIST
  then
    echo '[OK] Existing verified local BIN/CUE available; skipping unnecessary patch repeat.'
  else
    echo 'Patch selected game locally; RetroNAS stays read-only until deployment confirmation.'
    prompt_read "Type PATCH-$game_id to confirm local patch: " confirm
    [[ "$confirm" == "PATCH-$game_id" ]] || { echo 'Cancelled.'; return 0; }
    step "2/2" "Apply selected patch and verify its RA hash" sudo bash "$HERE/retronas.sh" patch-apply --game-id "$game_id" || return 1
  fi
  echo '[OK] Local patch RA-verified.'
  sudo python3 - "$game_id" <<'PYPLATFORM'
import json,sys
from pathlib import Path
rows=json.loads(Path('/var/lib/retrodb/patches/patch-plan.json').read_text())
match=[r for r in rows if str(r.get('ra_game_id'))==sys.argv[1]]
print('[INFO] Patched game platform:', ', '.join(sorted({str(r.get('platform')) for r in match})))
PYPLATFORM
  if sudo python3 - "$game_id" <<'PYISPS1'
import json,sys
from pathlib import Path
rows=json.loads(Path('/var/lib/retrodb/patches/patch-plan.json').read_text())
sys.exit(0 if any(str(r.get('ra_game_id'))==sys.argv[1] and r.get('platform')=='Sony PlayStation' for r in rows) else 1)
PYISPS1
  then
    deploy_ps1_patch "$game_id"
  else
    echo '[INFO] PS2 local result ready. Existing PS2 network deployment remains a separate legacy workflow.'
  fi
}
deploy_ps1_patch() {
  local game_id answer source journal result=0
  mount_ready || return 1
  game_id="${1:-}"
  if [[ -z "$game_id" ]]; then
    prompt_read 'Enter the single PS1 RA game ID to deploy (e.g. 10907): ' game_id
  fi
  [[ "$game_id" =~ ^[0-9]{1,8}$ ]] || { echo 'Cancelled.'; return 0; }
  if ! sudo python3 - "$game_id" <<'PYPATCH'
import json,sys
from pathlib import Path
p=Path('/var/lib/retrodb/patches/patch-apply.json')
rows=json.loads(p.read_text())
assert any(str(r.get('ra_game_id'))==sys.argv[1] and r.get('status')=='patched-and-verified' for r in rows)
PYPATCH
  then
    echo '[INFO] No locally verified patch result for this ID (or not a PS1 patch).'
    return 0
  fi
  echo 'This PS1 deployment retains original BIN and CUE as OLD_ backups and replaces the active pair.'
  echo 'Patch must already be locally RA-verified. Existing OLD_ files are never overwritten.'
  prompt_read "Type DEPLOY-$game_id to confirm NAS changes: " answer
  [[ "$answer" == "DEPLOY-$game_id" ]] || { echo 'Cancelled.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  [[ "$source" == //* ]] || { echo "[STOP] Invalid CIFS source: $source"; return 1; }
  mountpoint -q "$PILOT_ROOT" && { echo '[STOP] Writable mount already active.'; return 1; }
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  sudo mount -t cifs "$source" "$PILOT_ROOT" -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  mkdir -p -m 0700 "$OPL_JOURNAL_DIR" || return 1
  journal="$OPL_JOURNAL_DIR/ps1-deploy-$(date -u +%Y%m%dT%H%M%SZ)-$game_id-$BASHPID.json"
  sudo env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    "$HERE/deploy_ps1_patch.py" --game-id "$game_id" --ro-mount "$MOUNT" \
    --rw-mount "$PILOT_ROOT" --journal "$journal" || result=$?
  sudo umount "$PILOT_ROOT" || { echo '[WARNING] Writable mount remains active.'; return 1; }
  echo "Deployment journal: $journal"
  return "$result"
}
# Separate, temporary CIFS write mount; the audit mount remains read-only.
PILOT_ROOT=/mnt/retrodb-retronas-pilot-rw
PILOT_CSV="$HOME/retrodb-exports/RetroDB-OPL-Rename-Proposals.csv"
OPL_JOURNAL_DIR="$HOME/retrodb-exports/opl-rename-journals"
ps1_rename_all() {
  local csv="$HOME/retrodb-exports/RetroDB-PS1-Audit.csv"
  local journal_dir="$HOME/retrodb-exports/ps1-rename-journals"
  local journal="" source result=0 answer
  [[ -r "$csv" ]] || { echo 'Export reports first to generate a current PS1 audit.'; return 1; }
  [[ -r "$EXPORT" ]] || { echo "Export reports first to generate the RA audit CSV."; return 1; }
  mountpoint -q "$MOUNT" || { echo 'RetroNAS read-only mount unavailable.'; return 1; }
  mkdir -p -m 0700 "$journal_dir" || return 1
  local prior
  while IFS= read -r prior; do
    if python3 - "$prior" <<'PYJ'
import json, sys
try:
    with open(sys.argv[1], encoding='utf-8') as stream:
        record = json.load(stream)
    if isinstance(record, dict) and record.get('operation') == 'lost-world-reviewed-archive':
        # One-off archival cleanup uses a single top-level state, not operations[].
        incomplete = record.get('state') != 'applied'
    elif isinstance(record, dict) and isinstance(record.get('operations'), list):
        operations = record['operations']
        # ps1_rename.py writes a valid journal even for an empty rename plan.
        # Zero operations mean no files were touched; do not block subsequent runs.
        # Require the script's timestamp to distinguish a legitimate empty
        # batch from an arbitrary or malformed journal.
        if not operations:
            incomplete = not isinstance(record.get('created_utc'), str) or not record['created_utc']
        else:
            incomplete = any(
                not isinstance(op, dict) or op.get('state') != 'applied'
                for op in operations)
    else:
        incomplete = True
except (OSError, ValueError, TypeError, KeyError):
    incomplete = True
sys.exit(0 if incomplete else 1)
PYJ
    then
      echo "[STOP] Incomplete PS1 rename journal: $prior"
      echo 'Inspect or recover the files before attempting another batch.'
      return 1
    fi
  done < <(find "$journal_dir" -maxdepth 1 -name '*.json' -type f | sort)
  # PS1 rename needs only the PlayStation (PS1) catalogue, not the PS2 cache.
  sudo install -d -o retrodb -g retrodb -m 0750 /var/cache/retrodb/providers/gamedb || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python -m retrodb.providers.gamedb --platform playstation || return 1
  # Always rescan before a rename; cached proposals can be stale after a prior run.
  ( umask 077; sudo python3 "$HERE/report_ps1_audit.py" --root "$MOUNT/roms/sony/playstation1" --output "$csv" ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$csv" || return 1
  chmod 0600 "$csv" || return 1
  sudo python3 "$HERE/ps1_rename.py" preview --csv "$csv" --root "$MOUNT/roms/sony/playstation1" || return 1
  echo "[CHECK] RA-verified name conflicts (preview only):"
  sudo python3 "$HERE/ps1_ra_conflict.py" preview --root "$MOUNT/roms/sony/playstation1" --audit "$EXPORT" --ps1-audit "$csv" || return 1
  echo "[CHECK] RA hash-verified PS1 titles without conventional disc serials:"
  sudo python3 "$HERE/ps1_ra_no_serial.py" preview --root "$MOUNT/roms/sony/playstation1" --audit "$EXPORT" || return 1
  local eligible conflict_count serialless_count
  eligible="$(sudo python3 - "$HERE" "$csv" "$MOUNT/roms/sony/playstation1" <<'PYCOUNT'
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from ps1_rename import parse
print(len(parse(SimpleNamespace(csv=Path(sys.argv[2]), root=Path(sys.argv[3]), limit=None))))
PYCOUNT
)" || return 1
  conflict_count="$(sudo python3 "$HERE/ps1_ra_conflict.py" count --root "$MOUNT/roms/sony/playstation1" --audit "$EXPORT" --ps1-audit "$csv")" || return 1
  serialless_count="$(sudo python3 "$HERE/ps1_ra_no_serial.py" count --root "$MOUNT/roms/sony/playstation1" --audit "$EXPORT")" || return 1
  local lost_world_cleanup=0
  if sudo test -f "$MOUNT/roms/sony/playstation1/iso/Lost World, The - Jurassic Park - Special Edition (USA).cue"; then
    echo '[CHECK] Lost World reviewed duplicate:'
    if sudo python3 "$HERE/ps1_lost_world_cleanup.py" preview --root "$MOUNT/roms/sony/playstation1"; then
      lost_world_cleanup=1
    else
      echo '[INFO] Lost World cleanup not eligible; left unchanged.'
    fi
  fi
  if [[ "$eligible" == 0 && "$conflict_count" == 0 && "$serialless_count" == 0 && "$lost_world_cleanup" == 0 ]]; then
    echo '[OK] No eligible PS1 renames remain; nothing changed and no journal created.'
    return 0
  fi
  echo '[BULK] Eligible PS1 renames, reviewed RA collisions and verified serial-less Calamity titles will be applied.'
  prompt_read 'Type RENAME ALL to rename eligible pairs: ' answer
  [[ "$answer" == "RENAME ALL" ]] || { echo 'Cancelled'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  [[ "$source" == //* ]] || { echo "Unexpected CIFS source: $source"; return 1; }
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo 'Temporary writable mount already active; refusing to proceed.'; return 1
  fi
  sudo mount -t cifs "$source" "$PILOT_ROOT" -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  # Resolve reviewed RA-verified same-disc collisions first. Keep their
  # recovery journal separate from the ordinary PS1 bulk-rename journals.
  # Never run a second collision operation with an incomplete journal.
  local conflict_dir="$HOME/retrodb-exports/ps1-conflict-journals"
  mkdir -p -m 0700 "$conflict_dir" || return 1
  local cj
  for cj in "$conflict_dir"/*.json; do
    [[ -f "$cj" ]] || continue
    if ! python3 - "$cj" <<'PYCONF'
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        state = json.load(f).get("state")
    sys.exit(0 if state == "applied" else 1)
except (OSError, ValueError):
    sys.exit(1)
PYCONF
    then
      echo "[STOP] Incomplete PS1 collision journal: $cj" >&2
      echo "[STOP] Inspect recovery before another writable rename." >&2
      result=1
      break
    fi
  done
  if [[ "$result" -eq 0 && "$conflict_count" != 0 ]]; then
    cj="$conflict_dir/ps1-conflict-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
    sudo python3 "$HERE/ps1_ra_conflict.py" apply --root "$PILOT_ROOT/roms/sony/playstation1" --journal "$cj" --audit "$EXPORT" --ps1-audit "$csv" || result=$?
    local created=0 conflict_journal
    for conflict_journal in "${cj%.json}"-*.json; do
      [[ -f "$conflict_journal" ]] || continue
      created=1
      sudo chown "$(id -un):$(id -gn)" "$conflict_journal" || result=1
      echo "Conflict journal: $conflict_journal"
    done
    if [[ "$created" == 0 ]]; then
      echo "[INFO] No conflict journal created (the operation stopped before any rename)." >&2
    fi
  fi
  if [[ "$result" -eq 0 ]]; then
    # A resolved collision changes file names, so regenerate proposals using
    # the writable view before applying the ordinary non-collision renames.
    ( umask 077; sudo python3 "$HERE/report_ps1_audit.py" --root "$PILOT_ROOT/roms/sony/playstation1" --output "$csv" && sudo chown "$(id -un):$(id -gn)" "$csv" ) || result=$?
  fi
  if [[ "$result" -eq 0 && "$eligible" != 0 ]]; then
    journal="$journal_dir/ps1-rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
    python3 "$HERE/ps1_rename.py" apply --csv "$csv" --root "$PILOT_ROOT/roms/sony/playstation1" --journal "$journal" || result=$?
  fi

  if [[ "$result" -eq 0 && "$serialless_count" != 0 ]]; then
    local ra_journal="$journal_dir/ps1-rename-ra-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
    sudo python3 "$HERE/ps1_ra_no_serial.py" apply --root "$PILOT_ROOT/roms/sony/playstation1" --audit "$EXPORT" --journal "$ra_journal" || result=$?
    if [[ -f "$ra_journal" ]]; then
      sudo chown "$(id -un):$(id -gn)" "$ra_journal" || result=1
      echo "RA-verified PS1 rename journal: $ra_journal"
    fi
  fi
  if [[ "$result" -eq 0 && "$lost_world_cleanup" == 1 ]]; then
    local lw_journal="$journal_dir/ps1-lost-world-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
    sudo python3 "$HERE/ps1_lost_world_cleanup.py" archive --root "$PILOT_ROOT/roms/sony/playstation1" --journal "$lw_journal" || result=$?
    if [[ -f "$lw_journal" ]]; then
      sudo chown "$(id -un):$(id -gn)" "$lw_journal" || result=1
      echo "Lost World recovery journal: $lw_journal"
    fi
  fi
  sudo umount "$PILOT_ROOT" || { echo '[WARNING] Writable mount remains active!'; return 1; }
  [[ -n "$journal" && -f "$journal" ]] && echo "PS1 rename journal: $journal"
  [[ "$result" -eq 0 ]] || echo '[WARNING] Incomplete operation: inspect journal before any rerun.'
  return "$result"
}
opl_update_all() {
  local source answer result=0 journal
  mountpoint -q "$MOUNT" || { echo 'RetroNAS read-only mount unavailable.'; return 1; }
  mkdir -p -m 0700 "$OPL_JOURNAL_DIR" || return 1
  # Preserve the completed 40-title journal; new bulk jobs always get a new name.
  local previous
  while IFS= read -r previous; do
    if python3 - "$previous" <<'PYJOURNAL'
import json, sys
with open(sys.argv[1], encoding="utf-8") as handle:
    ops = json.load(handle)["operations"]
sys.exit(0 if any(op["state"] != "applied" for op in ops) else 1)
PYJOURNAL
    then
      echo "[STOP] Incomplete rename journal: $previous"
      echo 'Use option 7 to inspect/recover before starting a new operation.'
      return 1
    fi
  done < <(find "$OPL_JOURNAL_DIR" -maxdepth 1 -type f -name 'opl-rename-*.json' | sort)
  echo '[CHECK] Refreshing PS2 GameDB metadata...'
  sudo install -d -o retrodb -g retrodb -m 0750 /var/cache/retrodb/providers/gamedb || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python -m retrodb.providers.gamedb --platform playstation-2 || return 1
  echo '[CHECK] Rescanning current PS2 ISO collection and rebuilding OPL proposals...'
  sudo python3 "$HERE/ps2_live_rename.py" --root "$MOUNT" --output "$PILOT_CSV" || return 1
  sudo chown "$(id -un):$(id -gn)" "$PILOT_CSV" || return 1
  chmod 0600 "$PILOT_CSV" || return 1
  journal="$OPL_JOURNAL_DIR/opl-rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
  echo 'OPL full-library rename — proposed changes (read-only):'
  python3 "$HERE/opl_pilot.py" preview --csv "$PILOT_CSV" --root "$MOUNT" --journal "$journal" || return 1
  local eligible
  eligible="$(python3 "$HERE/opl_pilot.py" count --csv "$PILOT_CSV" --root "$MOUNT" --journal "$journal")" || return 1
  if [[ "$eligible" == 0 ]]; then
    echo '[INFO] No eligible OPL renames. Nothing was changed; no rollback journal was created.'
    echo '[INFO] Live PS2 collection and current GameDB catalogue have been checked.'
    return 0
  fi
  echo 'All PROPOSED titles, including case-only changes, are eligible. REVIEW/COLLISION entries are skipped.'
  echo 'Original filenames are recorded in a NEW rollback manifest before any rename.'
  prompt_read 'Type RENAME ALL to proceed (anything else cancels): ' answer
  [[ "$answer" == "RENAME ALL" ]] || { echo 'Cancelled'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  [[ "$source" == //* ]] || { echo "Unexpected CIFS source: $source"; return 1; }
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo 'Temporary RW mount is already active; refusing to proceed.'; return 1
  fi
  sudo mount -t cifs "$source" "$PILOT_ROOT" -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  python3 "$HERE/opl_pilot.py" apply --csv "$PILOT_CSV" --root "$PILOT_ROOT" --journal "$journal" || result=$?
  sudo umount "$PILOT_ROOT" || { echo '[WARNING] Temporary RW mount still active; inspect manually.' >&2; return 1; }
  echo "Bulk rename rollback journal: $journal"
  echo 'The previous 40-game pilot journal is unchanged.'
  [[ $result -eq 0 ]] || echo '[WARNING] Rename was interrupted/failed. Keep the journal; inspect it before retrying.'
  return "$result"
}
patch_retronas_one() {
  local game_id confirm source result=0 journal
  mount_ready || return 1
  echo 'READY PS2 patch sources (checksum-verified from the existing audit):'
  sudo python3 - <<'PYREADY'
import json
from pathlib import Path
w=Path('/var/lib/retrodb/patches')
plans=json.loads((w/'patch-plan.json').read_text())
ready_count=0
for r in json.loads((w/'patch-prepare.json').read_text()):
    p=next((x for x in plans if x.get('title')==r.get('title') and x.get('local_path') and str((Path('/mnt/retrodb-retronas') / x['local_path'])) == r.get('collection_source')),None)
    if p and p.get('platform')=='Sony PlayStation 2' and r.get('state')=='clean-base-verified-ready-to-patch' and r.get('candidate_path')==r.get('collection_source'):
        ready_count += 1
        print(f"  RA ID {p['ra_game_id']}: {p['required_release']} -- {p['local_path']}")
if not ready_count:
    print('  None verified yet. Review /var/lib/retrodb/patches/patch-download.json')
    print('  and /var/lib/retrodb/patches/patch-prepare.json for individual failures.')
else:
    print(f'  {ready_count} checksum-verified sources ready.')
PYREADY
  prompt_read 'Enter the RA game ID to test (Enter cancels): ' game_id
  [[ "$game_id" =~ ^[0-9]{1,8}$ ]] || { echo 'Cancelled / invalid ID.'; return 0; }
  mkdir -p -m 0700 "$OPL_JOURNAL_DIR" || return 1
  journal="$OPL_JOURNAL_DIR/patch-$(date -u +%Y%m%dT%H%M%SZ)-$game_id-$BASHPID-$RANDOM.json"
  echo '[+] First patching locally and checking the resulting RA hash (no RetroNAS writes).'
  sudo env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    "$HERE/patch_retronas.py" --game-id "$game_id" --mount "$MOUNT" \
    --read-mount "$MOUNT" --journal "$journal" --dry-run || return 1
  echo
  echo 'Next: copy current ISO to OLD_<filename>, verify its SHA256,'
  echo 'copy the patched ISO to a temporary file, verify its RA hash,'
  echo 'and atomically replace the original filename. OLD_ is NEVER deleted.'
  prompt_read "Type PATCH-$game_id to proceed, or Enter to cancel: " confirm
  [[ "$confirm" == "PATCH-$game_id" ]] || { echo 'Cancelled: dry-run journal retained.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  [[ "$source" == //* ]] || { echo "Unexpected CIFS source: $source"; return 1; }
  mountpoint -q "$PILOT_ROOT" && { echo '[STOP] Temporary RW mount already active.'; return 1; }
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  sudo mount -t cifs "$source" "$PILOT_ROOT" -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  journal="$OPL_JOURNAL_DIR/patch-$(date -u +%Y%m%dT%H%M%SZ)-$game_id-$BASHPID.json"
  sudo env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    "$HERE/patch_retronas.py" --game-id "$game_id" --mount "$PILOT_ROOT" \
    --read-mount "$MOUNT" --journal "$journal" || result=$?
  sudo umount "$PILOT_ROOT" || { echo '[WARNING] RW mount still active!'; return 1; }
  echo "Patch operation journal: $journal"
  return "$result"
}

patch_journal_status() {
  local latest
  latest="$(find "$OPL_JOURNAL_DIR" -maxdepth 1 -type f -name 'patch-*.json' -printf '%T@ %p\n' 2>/dev/null | sort -nr | head -1 | cut -d' ' -f2-)"
  if [[ -z "$latest" ]]; then
    echo '[INFO] No patch deployment journals found.'
    return 0
  fi
  python3 - "$latest" <<'PY'
import json,sys
from pathlib import Path
path=Path(sys.argv[1])
record=json.loads(path.read_text())
print(f"Patch journal: {path}")
for key in ("game_id","source","backup","state","expected_ra_hash","actual_ra_hash","error"):
    if record.get(key):
        print(f"  {key}: {record[key]}")
PY
}
opl_recover() {
  local selected source result=0 answer
  mkdir -p -m 0700 "$OPL_JOURNAL_DIR" || return 1
  echo 'Available bulk rename journals:'
  find "$OPL_JOURNAL_DIR" -maxdepth 1 -type f -name 'opl-rename-*.json' -printf '%f\n' | sort
  prompt_read 'Enter the exact journal filename: ' selected
  [[ "$selected" =~ ^opl-rename-[A-Za-z0-9T-]+\.json$ ]] || { echo 'Invalid journal filename'; return 1; }
  local journal="$OPL_JOURNAL_DIR/$selected"
  [[ -f "$journal" ]] || { echo 'Journal not found.'; return 1; }
  echo 'Inspecting filesystem via the read-only mount (elevated read permissions):'
  sudo python3 "$HERE/opl_pilot.py" status --csv "$PILOT_CSV" --root "$MOUNT" --journal "$journal" || return 1
  prompt_read 'Type RESUME to finish pending renames, or press Enter to cancel: ' answer
  [[ "$answer" == RESUME ]] || return 0
  source="$(retronas_cifs_source)" || return 1
  [[ "$source" == //* ]] || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  mountpoint -q "$PILOT_ROOT" && { echo 'Temporary RW mount already active.'; return 1; }
  sudo mount -t cifs "$source" "$PILOT_ROOT" -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  python3 "$HERE/opl_pilot.py" resume --csv "$PILOT_CSV" --root "$PILOT_ROOT" --journal "$journal" || result=$?
  sudo umount "$PILOT_ROOT" || { echo 'WARNING: RW mount remains active.'; return 1; }
  echo "Journal: $journal"
  return "$result"
}

run() {
  local title="$1"
  case "$1" in
    audit) title="Collection audit" ;;
    patch_apply) title="Patch PlayStation games" ;;
    xbox_import) title="Xbox / Archive import" ;;
    xbox_import_folders) title="Xbox / Extracted folder conversion" ;;
    xbox_rename) title="Xbox / Canonical naming" ;;
    export_csv) title="Export reports" ;;
    ps1_rename_all) title="PlayStation / Rename games" ;;
    opl_update_all) title="PlayStation 2 / Rename games" ;;
    ps3_audit_rename) title="PlayStation 3 / Rename games" ;;
    permissions_menu) title="Server permissions" ;;
    bash) title="Maintenance / ${3:-Operation}" ;;
    *) title="${title//_/ }"; title="${title^}" ;;
  esac
  operation_screen "$title"
  local result=0
  "$@" || result=$?
  if (( result == 0 )); then
    echo '[OK] Operation completed.'
  elif [[ "$1" == xbox_import || "$1" == xbox_import_folders ]] && (( result == 10 )); then
    echo '[WARN] Operation completed with exceptions. Review the summary above.'
  else
    echo '[ERROR] Operation failed.' >&2
  fi
}
service_details() {
  echo
  systemctl --no-pager --full status retrodb.service xerabora.service || true
  echo
  sudo bash "$HERE/retronas.sh" status || true
}
retronas_details() {
  local unit source dialect opts
  unit="$(systemd-escape --path --suffix=mount "$MOUNT")"
  echo ' RetroNAS connection'
  echo '----------------------------------------------------------------'
  printf ' Mount path: %s\n' "$MOUNT"
  source="$(systemctl show "$unit" -p What --value 2>/dev/null || true)"
  printf ' SMB share: %s\n' "${source:-not configured}"
  printf ' Unit state: %s\n' "$(systemctl is-active "$unit" 2>/dev/null || true)"
  printf ' At startup: %s\n' "$(systemctl is-enabled "$unit" 2>/dev/null || true)"
  if mountpoint -q "$MOUNT"; then
    echo ' Mount: connected'
    printf ' Filesystem: %s\n' "$(findmnt -n -o FSTYPE -T "$MOUNT" 2>/dev/null || echo unknown)"
    opts="$(findmnt -n -o OPTIONS -T "$MOUNT" 2>/dev/null || true)"
    dialect="$(printf '%s' "$opts" | grep -oE 'vers=[0-9.]+' | head -n 1 || true)"
    printf ' Requested SMB dialect: %s\n' "${dialect:-not shown in mount options}"
    echo ' Negotiated SMB details: sudo cat /proc/fs/cifs/DebugData'
    echo ' Network link rate: not determined by SMB dialect'
  else
    echo ' Mount: DISCONNECTED'
    echo ' No active SMB dialect can be reported.'
    echo ' View failure: sudo journalctl -u "'"$unit"'" -n 50'
  fi
}
retronas_menu() {
  local choice confirm
  while true; do
    header
    retronas_details
    echo '----------------------------------------------------------------'
    echo ' RetroNAS settings'
    echo
    echo '  1) Refresh mount (start existing configuration)'
    echo '  2) View mount error log'
    echo '  3) Change server / share / SMB login'
    echo '  4) Enable reliable on-demand mount at boot'
    echo '  0) Back'
    echo
    echo '----------------------------------------------------------------'
    prompt_read 'Choose an option: ' choice || return 0
    case "$choice" in
      1) operation_screen "RetroNAS / Refresh mount"; sudo bash "$HERE/retronas.sh" mount; pause ;;
      2) operation_screen "RetroNAS / Mount error log"; sudo journalctl -u "$(systemd-escape --path --suffix=mount "$MOUNT")" -n 70 --no-pager; pause ;;
      3)
        operation_screen 'RetroNAS / Connection settings'
        echo ' This replaces the mount settings and saved SMB login.'
        echo ' It restarts the RetroNAS mount; do not run during an audit.'
        prompt_read 'Continue? [y/n] (default: no) ' confirm
        if [[ "$confirm" =~ ^[Yy]$ ]]; then
          sudo bash "$HERE/configure-retronas.sh"
        fi
        pause ;;
      4) operation_screen "RetroNAS / Startup configuration"; sudo bash "$HERE/enable-retronas-automount.sh"; pause ;;
      0|q|Q) return 0 ;;
      '') continue ;;
      *) echo 'Invalid option.'; pause ;;
    esac
  done
}
online_import_menu() {
  local source tmp csvurl
  csvurl='https://docs.google.com/spreadsheets/d/15pfhL36qmC-iKr8MNjNXNLwgacG4VOmkfvwVxV5vGzo/export?format=csv&gid=0'
  echo 'Import community PS2 online compatibility catalogue.'
  echo '  1) Fetch public community sheet now'
  echo '  2) Import an existing CSV file on this VM'
  echo '  0) Cancel'
  prompt_read 'Choose: ' choice
  case "$choice" in
    1)
      source="$(mktemp)"
      if ! curl -fLsS --connect-timeout 10 --max-time 60 "$csvurl" -o "$source"; then
        rm -f "$source"
        echo '[ERROR] Could not fetch the public CSV. Download it manually and use option 2.'
        return 1
      fi
      ;;
    2)
      prompt_read 'CSV path on this VM: ' source
      [[ -r "$source" && -f "$source" ]] || { echo '[ERROR] Cannot read CSV.'; return 1; }
      ;;
    0|'') return 0 ;;
    *) echo 'Invalid option.'; return 1 ;;
  esac
  tmp="$(mktemp)"
  if ! python3 "$HERE/online_catalogue.py" import-ps2 "$source" "$tmp"; then
    rm -f "$tmp"
    [[ "$choice" == 1 ]] && rm -f "$source"
    return 1
  fi
  if ! install -D -m 0600 "$tmp" "$HOME/.cache/retrodb/online-compatibility.json"; then
    rm -f "$tmp"
    [[ "$choice" == 1 ]] && rm -f "$source"
    return 1
  fi
  rm -f "$tmp"
  [[ "$choice" == 1 ]] && rm -f "$source"
  echo '[OK] Online catalogue updated in ~/.cache/retrodb.'
  echo '     Use More options -> Export reports to rebuild Excel.'
}
xlink_import_menu() {
  local tmp
  echo 'Import Team XLink verified PS2 LAN games (title-level evidence).'
  echo 'The source has no disc IDs; release/region support stays unverified.'
  tmp="$(mktemp)"
  if ! python3 "$HERE/import_xlink.py" "$tmp"; then
    rm -f "$tmp"
    echo '[WARN] XLink import failed; previous data (if any) was preserved.'
    return 1
  fi
  install -D -m 0600 "$tmp" "$HOME/.cache/retrodb/xlink-ps2.json" || { rm -f "$tmp"; return 1; }
  rm -f "$tmp"
  echo '[OK] XLink source imported. Re-export Excel reports to apply.'
}
sega32x_rename() {
  local root="$MOUNT/roms/sega/32x"
  local catalogue="/var/cache/retrodb/providers/retroachievements/sega-32x.json"
  local hashes="/var/cache/retrodb/providers/retroachievements/games"
  local rwroot="$PILOT_ROOT/roms/sega/32x"
  local source answer journal result=0

  sudo test -d "$root" || { echo '[STOP] Sega 32X directory missing; mount RetroNAS first.'; return 1; }
  sudo test -r "$catalogue" || {
    echo '[INFO] The 32X RA catalogue is missing; auditing first.'
    sega32x_audit || return 1
  }
  echo '[PREVIEW] Concise ZIP names with prototype, revision and hack qualifiers preserved.'
  echo '[INFO] Internal ZIP member filenames will remain unchanged.'
  sudo python3 "$HERE/sega32x_rename.py" preview \
    --root "$root" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" || return 1
  echo
  prompt_read 'Type RENAME 32X to apply eligible ZIP-only renames (Enter cancels): ' answer
  [[ "$answer" == "RENAME 32X" ]] || { echo 'Cancelled; no changes made.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable RetroNAS mount already active; do not proceed.'
    return 1
  fi
  mkdir -p -m 0700 "$HOME/retrodb-exports/32x-rename-journals" || return 1
  journal="$HOME/retrodb-exports/32x-rename-journals/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  sudo python3 "$HERE/sega32x_rename.py" apply \
    --root "$rwroot" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" --journal "$journal" --confirm "RENAME 32X" || result=$?
  sudo umount "$PILOT_ROOT" || {
    echo '[WARNING] Temporary writable mount remains active! Unmount it before retrying.'
    return 1
  }
  (( result == 0 )) || {
    echo "[STOP] Rename failed or was interrupted. Inspect journal (if created): $journal"
    return "$result"
  }
  if sudo test -f "$journal"; then
    sudo chown "$(id -un):$(id -gn)" "$journal" || return 1
    chmod 0600 "$journal" || return 1
    echo "[READY] Rename journal: $journal"
    echo '[NEXT] Re-running 32X audit to refresh web catalogue paths.'
    sega32x_audit
  else
    echo '[OK] No eligible archive renames; no journal was necessary.'
  fi
}

sega32x_audit() {
  local root="$MOUNT/roms/sega/32x"
  local catalogue="/var/cache/retrodb/providers/retroachievements/sega-32x.json"
  local report="$HOME/retrodb-exports/RetroDB-Sega-32X-Audit.csv"
  echo '[CHECK] Read-only Sega 32X ZIP inventory / RetroAchievements compatibility'
  if ! sudo test -d "$root"; then
    echo "[ERROR] Sega 32X folder not found: $root" >&2
    echo '[INFO] Check the RetroNAS ROM layout; no files were changed.'
    return 1
  fi
  if ! sudo test -r /etc/retrodb/retrodb.env; then
    echo '[ERROR] Missing RetroDB RetroAchievements credentials config.' >&2
    return 1
  fi
  # The service account may not traverse the invoking user's home checkout.
  # Always load the deployed backend from /opt/retrodb, as other RA actions do.
  if ! sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
      -c 'from retrodb.cli import main; import retrodb.cli as cli; assert "ra-sync-32x" in __import__("inspect").getsource(cli.main)'; then
    echo '[ERROR] Deployed backend does not yet contain the Sega 32X audit command.' >&2
    echo '[NEXT] From your checkout run: sudo bash server/deploy.sh' >&2
    echo '[INFO] Deployment restarts the RetroDB service; plan accordingly.' >&2
    return 1
  fi
  # Cache as service user, same as the existing RA sync. Does not sync PS1/PS2.
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-32x || return 1
  # The service-owned cache may be 0750 and invisible to the invoking user.
  # Use privileged existence/read checks as with the other RA catalogue audits.
  if ! sudo test -r "$catalogue"; then
    echo "[ERROR] Sega 32X RA catalogue unavailable to the audit: $catalogue" >&2
    echo '[NEXT] Inspect its location with: sudo ls -l /var/cache/retrodb/providers/retroachievements/sega-32x.json' >&2
    return 1
  fi
  mkdir -p "$HOME/retrodb-exports" || return 1
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" sega32x; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/sega32x.dat)
  fi
  ( umask 077; sudo python3 "$HERE/report_32x_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  # Stage under the service account: it cannot read $HOME directly.
  local staged="/var/lib/retrodb/reports/sega-32x-portal-sync.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  local sync_status=0
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.sega32x_sync --audit "$staged" --mount-root "$MOUNT" || sync_status=$?
  sudo rm -f "$staged"
  if [[ "$sync_status" -ne 0 ]]; then
    echo '[ERROR] Sega 32X CSV was generated, but the website database was not updated.' >&2
    echo '[INFO] The ROM collection remains unchanged.' >&2
    return "$sync_status"
  fi
  echo "[READY] $report"
  echo '[READY] Sega 32X games published at /library/sega-32x and /consoles'
  echo '[INFO] Read-only: no ZIP files renamed, replaced or edited.'
}

gameboy_audit() {
  local rename_journal="${1:-}"
  local journal_args=()
  local root="$MOUNT/roms/nintendo/gameboy"
  local catalogue="/var/cache/retrodb/providers/retroachievements/gameboy.json"
  local report="$HOME/retrodb-exports/RetroDB-Nintendo-Game Boy-Audit.csv"
  mount_ready || return 1
  echo '[CHECK] Read-only Nintendo Game Boy ROM inventory / RetroAchievements compatibility'
  if ! sudo test -d "$root"; then
    echo "[ERROR] Nintendo Game Boy folder not found: $root" >&2
    echo '[INFO] Check the RetroNAS ROM layout; no files were changed.'
    return 1
  fi
  if ! sudo test -r /etc/retrodb/retrodb.env; then
    echo '[ERROR] Missing RetroDB RetroAchievements credentials config.' >&2
    return 1
  fi
  # The service account may not traverse the invoking user's home checkout.
  # Always load the deployed backend from /opt/retrodb, as other RA actions do.
  if ! sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
      -c 'from retrodb.cli import main; import retrodb.cli as cli; assert "ra-sync-gameboy" in __import__("inspect").getsource(cli.main)'; then
    echo '[ERROR] Deployed backend does not yet contain the Nintendo Game Boy audit command.' >&2
    echo '[NEXT] From your checkout run: sudo bash server/deploy.sh' >&2
    echo '[INFO] Deployment restarts the RetroDB service; plan accordingly.' >&2
    return 1
  fi
  # Cache as service user, same as the existing RA sync. Does not sync PS1/PS2.
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-gameboy || return 1
  # The service-owned cache may be 0750 and invisible to the invoking user.
  # Use privileged existence/read checks as with the other RA catalogue audits.
  if ! sudo test -r "$catalogue"; then
    echo "[ERROR] Nintendo Game Boy RA catalogue unavailable to the audit: $catalogue" >&2
    echo '[NEXT] Inspect its location with: sudo ls -l /var/cache/retrodb/providers/retroachievements/gameboy.json' >&2
    return 1
  fi
  mkdir -p "$HOME/retrodb-exports" || return 1
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" gameboy; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/gameboy.dat)
  else
    echo "[INFO] Optional No-Intro DAT missing; RA hash audit only."
  fi
  ( umask 077; sudo python3 "$HERE/report_gameboy_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" --quiet ) || return 1
  echo "[OK] ROM hashes collected; retrieving registered release descriptions."
  # Fetch release names for exact local matches via the service-owned cache.
  local naming_stage="/var/lib/retrodb/reports/gameboy-naming.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$naming_stage" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-gameboy --audit "$naming_stage" || { sudo rm -f "$naming_stage"; return 1; }
  sudo rm -f "$naming_stage"
  ( umask 077; sudo python3 "$HERE/report_gameboy_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" --enrich-existing ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  # Stage under the service account: it cannot read $HOME directly.
  local staged="/var/lib/retrodb/reports/gameboy-portal-sync.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  local journal_stage=""
  if [[ -n "$rename_journal" ]]; then
    journal_stage="$(sudo mktemp /var/lib/retrodb/reports/rename-journal.XXXXXXXX)" || return 1
    sudo install -m 0600 -o retrodb -g retrodb "$rename_journal" "$journal_stage" || { sudo rm -f "$journal_stage"; return 1; }
    journal_args=(--journal "$journal_stage")
  fi
  local sync_status=0
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.gameboy_sync --audit "$staged" --mount-root "$MOUNT" "${journal_args[@]}" || sync_status=$?
  sudo rm -f "$staged"
  if [[ -n "$journal_stage" ]]; then sudo rm -f "$journal_stage"; fi
  if [[ "$sync_status" -ne 0 ]]; then
    echo '[ERROR] Nintendo Game Boy CSV was generated, but the website database was not updated.' >&2
    echo '[INFO] The ROM collection remains unchanged.' >&2
    return "$sync_status"
  fi
  echo "[READY] $report"
  echo '[READY] Nintendo Game Boy games published at /library/gameboy and /consoles'
  echo '[INFO] Read-only: no ROM files renamed, replaced or edited.'
}

gameboyadvance_audit() {
  local rename_journal="${1:-}"
  local journal_args=()
  local root="$MOUNT/roms/nintendo/gameboyadvance"
  local catalogue="/var/cache/retrodb/providers/retroachievements/gameboyadvance.json"
  local report="$HOME/retrodb-exports/RetroDB-Nintendo-Game Boy Advance-Audit.csv"
  mount_ready || return 1
  echo '[CHECK] Read-only Nintendo Game Boy Advance ROM inventory / RetroAchievements compatibility'
  if ! sudo test -d "$root"; then
    echo "[ERROR] Nintendo Game Boy Advance folder not found: $root" >&2
    echo '[INFO] Check the RetroNAS ROM layout; no files were changed.'
    return 1
  fi
  if ! sudo test -r /etc/retrodb/retrodb.env; then
    echo '[ERROR] Missing RetroDB RetroAchievements credentials config.' >&2
    return 1
  fi
  # The service account may not traverse the invoking user's home checkout.
  # Always load the deployed backend from /opt/retrodb, as other RA actions do.
  if ! sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
      -c 'from retrodb.cli import main; import retrodb.cli as cli; assert "ra-sync-gameboyadvance" in __import__("inspect").getsource(cli.main)'; then
    echo '[ERROR] Deployed backend does not yet contain the Nintendo Game Boy Advance audit command.' >&2
    echo '[NEXT] From your checkout run: sudo bash server/deploy.sh' >&2
    echo '[INFO] Deployment restarts the RetroDB service; plan accordingly.' >&2
    return 1
  fi
  # Cache as service user, same as the existing RA sync. Does not sync PS1/PS2.
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-gameboyadvance || return 1
  # The service-owned cache may be 0750 and invisible to the invoking user.
  # Use privileged existence/read checks as with the other RA catalogue audits.
  if ! sudo test -r "$catalogue"; then
    echo "[ERROR] Nintendo Game Boy Advance RA catalogue unavailable to the audit: $catalogue" >&2
    echo '[NEXT] Inspect its location with: sudo ls -l /var/cache/retrodb/providers/retroachievements/gameboyadvance.json' >&2
    return 1
  fi
  mkdir -p "$HOME/retrodb-exports" || return 1
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" gameboyadvance; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/gameboyadvance.dat)
  else
    echo "[INFO] Optional No-Intro DAT missing; RA hash audit only."
  fi
  ( umask 077; sudo python3 "$HERE/report_gameboyadvance_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" --quiet ) || return 1
  echo "[OK] ROM hashes collected; retrieving registered release descriptions."
  # Fetch release names for exact local matches via the service-owned cache.
  local naming_stage="/var/lib/retrodb/reports/gameboyadvance-naming.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$naming_stage" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-gameboyadvance --audit "$naming_stage" || { sudo rm -f "$naming_stage"; return 1; }
  sudo rm -f "$naming_stage"
  ( umask 077; sudo python3 "$HERE/report_gameboyadvance_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" --enrich-existing ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  # Stage under the service account: it cannot read $HOME directly.
  local staged="/var/lib/retrodb/reports/gameboyadvance-portal-sync.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  local journal_stage=""
  if [[ -n "$rename_journal" ]]; then
    journal_stage="$(sudo mktemp /var/lib/retrodb/reports/rename-journal.XXXXXXXX)" || return 1
    sudo install -m 0600 -o retrodb -g retrodb "$rename_journal" "$journal_stage" || { sudo rm -f "$journal_stage"; return 1; }
    journal_args=(--journal "$journal_stage")
  fi
  local sync_status=0
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.gameboyadvance_sync --audit "$staged" --mount-root "$MOUNT" "${journal_args[@]}" || sync_status=$?
  sudo rm -f "$staged"
  if [[ -n "$journal_stage" ]]; then sudo rm -f "$journal_stage"; fi
  if [[ "$sync_status" -ne 0 ]]; then
    echo '[ERROR] Nintendo Game Boy Advance CSV was generated, but the website database was not updated.' >&2
    echo '[INFO] The ROM collection remains unchanged.' >&2
    return "$sync_status"
  fi
  echo "[READY] $report"
  echo '[READY] Nintendo Game Boy Advance games published at /library/gameboyadvance and /consoles'
  echo '[INFO] Read-only: no ROM files renamed, replaced or edited.'
}

gameboycolor_audit() {
  local rename_journal="${1:-}"
  local journal_args=()
  local root="$MOUNT/roms/nintendo/gameboycolor"
  local catalogue="/var/cache/retrodb/providers/retroachievements/gameboycolor.json"
  local report="$HOME/retrodb-exports/RetroDB-Nintendo-Game Boy Color-Audit.csv"
  mount_ready || return 1
  echo '[CHECK] Read-only Nintendo Game Boy Color ROM inventory / RetroAchievements compatibility'
  if ! sudo test -d "$root"; then
    echo "[ERROR] Nintendo Game Boy Color folder not found: $root" >&2
    echo '[INFO] Check the RetroNAS ROM layout; no files were changed.'
    return 1
  fi
  if ! sudo test -r /etc/retrodb/retrodb.env; then
    echo '[ERROR] Missing RetroDB RetroAchievements credentials config.' >&2
    return 1
  fi
  # The service account may not traverse the invoking user's home checkout.
  # Always load the deployed backend from /opt/retrodb, as other RA actions do.
  if ! sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
      -c 'from retrodb.cli import main; import retrodb.cli as cli; assert "ra-sync-gameboycolor" in __import__("inspect").getsource(cli.main)'; then
    echo '[ERROR] Deployed backend does not yet contain the Nintendo Game Boy Color audit command.' >&2
    echo '[NEXT] From your checkout run: sudo bash server/deploy.sh' >&2
    echo '[INFO] Deployment restarts the RetroDB service; plan accordingly.' >&2
    return 1
  fi
  # Cache as service user, same as the existing RA sync. Does not sync PS1/PS2.
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-gameboycolor || return 1
  # The service-owned cache may be 0750 and invisible to the invoking user.
  # Use privileged existence/read checks as with the other RA catalogue audits.
  if ! sudo test -r "$catalogue"; then
    echo "[ERROR] Nintendo Game Boy Color RA catalogue unavailable to the audit: $catalogue" >&2
    echo '[NEXT] Inspect its location with: sudo ls -l /var/cache/retrodb/providers/retroachievements/gameboycolor.json' >&2
    return 1
  fi
  mkdir -p "$HOME/retrodb-exports" || return 1
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" gameboycolor; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/gameboycolor.dat)
  else
    echo "[INFO] Optional No-Intro DAT missing; RA hash audit only."
  fi
  ( umask 077; sudo python3 "$HERE/report_gameboycolor_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" --quiet ) || return 1
  echo "[OK] ROM hashes collected; retrieving registered release descriptions."
  # Fetch release names for exact local matches via the service-owned cache.
  local naming_stage="/var/lib/retrodb/reports/gameboycolor-naming.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$naming_stage" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-gameboycolor --audit "$naming_stage" || { sudo rm -f "$naming_stage"; return 1; }
  sudo rm -f "$naming_stage"
  ( umask 077; sudo python3 "$HERE/report_gameboycolor_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" --enrich-existing ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  # Stage under the service account: it cannot read $HOME directly.
  local staged="/var/lib/retrodb/reports/gameboycolor-portal-sync.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  local journal_stage=""
  if [[ -n "$rename_journal" ]]; then
    journal_stage="$(sudo mktemp /var/lib/retrodb/reports/rename-journal.XXXXXXXX)" || return 1
    sudo install -m 0600 -o retrodb -g retrodb "$rename_journal" "$journal_stage" || { sudo rm -f "$journal_stage"; return 1; }
    journal_args=(--journal "$journal_stage")
  fi
  local sync_status=0
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.gameboycolor_sync --audit "$staged" --mount-root "$MOUNT" "${journal_args[@]}" || sync_status=$?
  sudo rm -f "$staged"
  if [[ -n "$journal_stage" ]]; then sudo rm -f "$journal_stage"; fi
  if [[ "$sync_status" -ne 0 ]]; then
    echo '[ERROR] Nintendo Game Boy Color CSV was generated, but the website database was not updated.' >&2
    echo '[INFO] The ROM collection remains unchanged.' >&2
    return "$sync_status"
  fi
  echo "[READY] $report"
  echo '[READY] Nintendo Game Boy Color games published at /library/gameboycolor and /consoles'
  echo '[INFO] Read-only: no ROM files renamed, replaced or edited.'
}

gameboy_rename() {
  local root="$MOUNT/roms/nintendo/gameboy"
  local catalogue="/var/cache/retrodb/providers/retroachievements/gameboy.json"
  local hashes="/var/cache/retrodb/providers/retroachievements/games"
  local rwroot="$PILOT_ROOT/roms/nintendo/gameboy"
  local source answer journal result=0

  mount_ready || return 1
  sudo test -d "$root" || { echo '[STOP] Sega GAME BOY directory missing; mount RetroNAS first.'; return 1; }
  sudo test -r "$catalogue" || {
    echo '[INFO] The GAME BOY RA catalogue is missing; auditing first.'
    gameboy_audit || return 1
  }
  echo '[PREVIEW] Exact hash-backed release filenames; existing alphabetical folders preserved.'
  echo '[INFO] ROM bytes are unchanged. Unverified names are left for review.'
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" gameboy; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/gameboy.dat)
  fi
  local preview_status=0
  sudo python3 "$HERE/gameboy_rename.py" preview \
    --root "$root" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" "${dat_args[@]}" || preview_status=$?
  if [[ "$preview_status" -eq 3 ]]; then echo "[OK] No eligible renames."; return 0; fi
  (( preview_status == 0 )) || return "$preview_status"
  echo
  prompt_read 'Type RENAME GAME BOY to apply eligible ROM-only renames (Enter cancels): ' answer
  [[ "$answer" == "RENAME GAME BOY" ]] || { echo 'Cancelled; no changes made.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable RetroNAS mount already active; do not proceed.'
    return 1
  fi
  mkdir -p -m 0700 "$HOME/retrodb-exports/gameboy-rename-journals" || return 1
  journal="$HOME/retrodb-exports/gameboy-rename-journals/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  sudo python3 "$HERE/gameboy_rename.py" apply \
    --root "$rwroot" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" "${dat_args[@]}" --journal "$journal" --confirm "RENAME GAME BOY" || result=$?
  sudo umount "$PILOT_ROOT" || {
    echo '[WARNING] Temporary writable mount remains active! Unmount it before retrying.'
    return 1
  }
  (( result == 0 )) || {
    echo "[STOP] Rename failed or was interrupted. Inspect journal (if created): $journal"
    return "$result"
  }
  if sudo test -f "$journal"; then
    sudo chown "$(id -un):$(id -gn)" "$journal" || return 1
    chmod 0600 "$journal" || return 1
    echo "[READY] Rename journal: $journal"
    echo '[NEXT] Re-running GAME BOY audit to refresh web catalogue paths.'
    gameboy_audit "$journal"
  else
    echo '[OK] No eligible ROM renames; no journal was necessary.'
  fi
}

gameboyadvance_rename() {
  local root="$MOUNT/roms/nintendo/gameboyadvance"
  local catalogue="/var/cache/retrodb/providers/retroachievements/gameboyadvance.json"
  local hashes="/var/cache/retrodb/providers/retroachievements/games"
  local rwroot="$PILOT_ROOT/roms/nintendo/gameboyadvance"
  local source answer journal result=0

  mount_ready || return 1
  sudo test -d "$root" || { echo '[STOP] Nintendo GAME BOY ADVANCE directory missing; mount RetroNAS first.'; return 1; }
  sudo test -r "$catalogue" || {
    echo '[INFO] The GAME BOY ADVANCE RA catalogue is missing; auditing first.'
    gameboyadvance_audit || return 1
  }
  echo '[PREVIEW] Exact hash-backed release filenames; existing alphabetical folders preserved.'
  echo '[INFO] ROM bytes are unchanged. Unverified names are left for review.'
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" gameboyadvance; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/gameboyadvance.dat)
  fi
  local preview_status=0
  sudo python3 "$HERE/gameboyadvance_rename.py" preview \
    --root "$root" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" "${dat_args[@]}" || preview_status=$?
  if [[ "$preview_status" -eq 3 ]]; then echo "[OK] No eligible renames."; return 0; fi
  (( preview_status == 0 )) || return "$preview_status"
  echo
  prompt_read 'Type RENAME GAME BOY ADVANCE to apply eligible ROM-only renames (Enter cancels): ' answer
  [[ "$answer" == "RENAME GAME BOY ADVANCE" ]] || { echo 'Cancelled; no changes made.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable RetroNAS mount already active; do not proceed.'
    return 1
  fi
  mkdir -p -m 0700 "$HOME/retrodb-exports/gameboyadvance-rename-journals" || return 1
  journal="$HOME/retrodb-exports/gameboyadvance-rename-journals/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  sudo python3 "$HERE/gameboyadvance_rename.py" apply \
    --root "$rwroot" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" "${dat_args[@]}" --journal "$journal" --confirm "RENAME GAME BOY ADVANCE" || result=$?
  sudo umount "$PILOT_ROOT" || {
    echo '[WARNING] Temporary writable mount remains active! Unmount it before retrying.'
    return 1
  }
  (( result == 0 )) || {
    echo "[STOP] Rename failed or was interrupted. Inspect journal (if created): $journal"
    return "$result"
  }
  if sudo test -f "$journal"; then
    sudo chown "$(id -un):$(id -gn)" "$journal" || return 1
    chmod 0600 "$journal" || return 1
    echo "[READY] Rename journal: $journal"
    echo '[NEXT] Re-running GAME BOY ADVANCE audit to refresh web catalogue paths.'
    gameboyadvance_audit "$journal"
  else
    echo '[OK] No eligible ROM renames; no journal was necessary.'
  fi
}

gameboycolor_rename() {
  local root="$MOUNT/roms/nintendo/gameboycolor"
  local catalogue="/var/cache/retrodb/providers/retroachievements/gameboycolor.json"
  local hashes="/var/cache/retrodb/providers/retroachievements/games"
  local rwroot="$PILOT_ROOT/roms/nintendo/gameboycolor"
  local source answer journal result=0

  mount_ready || return 1
  sudo test -d "$root" || { echo '[STOP] Nintendo GAME BOY COLOR directory missing; mount RetroNAS first.'; return 1; }
  sudo test -r "$catalogue" || {
    echo '[INFO] The GAME BOY COLOR RA catalogue is missing; auditing first.'
    gameboycolor_audit || return 1
  }
  echo '[PREVIEW] Exact hash-backed release filenames; existing alphabetical folders preserved.'
  echo '[INFO] ROM bytes are unchanged. Unverified names are left for review.'
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" gameboycolor; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/gameboycolor.dat)
  fi
  local preview_status=0
  sudo python3 "$HERE/gameboycolor_rename.py" preview \
    --root "$root" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" "${dat_args[@]}" || preview_status=$?
  if [[ "$preview_status" -eq 3 ]]; then echo "[OK] No eligible renames."; return 0; fi
  (( preview_status == 0 )) || return "$preview_status"
  echo
  prompt_read 'Type RENAME GAME BOY COLOR to apply eligible ROM-only renames (Enter cancels): ' answer
  [[ "$answer" == "RENAME GAME BOY COLOR" ]] || { echo 'Cancelled; no changes made.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable RetroNAS mount already active; do not proceed.'
    return 1
  fi
  mkdir -p -m 0700 "$HOME/retrodb-exports/gameboycolor-rename-journals" || return 1
  journal="$HOME/retrodb-exports/gameboycolor-rename-journals/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  sudo python3 "$HERE/gameboycolor_rename.py" apply \
    --root "$rwroot" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" "${dat_args[@]}" --journal "$journal" --confirm "RENAME GAME BOY COLOR" || result=$?
  sudo umount "$PILOT_ROOT" || {
    echo '[WARNING] Temporary writable mount remains active! Unmount it before retrying.'
    return 1
  }
  (( result == 0 )) || {
    echo "[STOP] Rename failed or was interrupted. Inspect journal (if created): $journal"
    return "$result"
  }
  if sudo test -f "$journal"; then
    sudo chown "$(id -un):$(id -gn)" "$journal" || return 1
    chmod 0600 "$journal" || return 1
    echo "[READY] Rename journal: $journal"
    echo '[NEXT] Re-running GAME BOY COLOR audit to refresh web catalogue paths.'
    gameboycolor_audit "$journal"
  else
    echo '[OK] No eligible ROM renames; no journal was necessary.'
  fi
}

mastersystem_audit() {
  local rename_journal="${1:-}"
  local journal_args=()
  local root="$MOUNT/roms/sega/mastersystem"
  local catalogue="/var/cache/retrodb/providers/retroachievements/master-system.json"
  local report="$HOME/retrodb-exports/RetroDB-Sega-Master System-Audit.csv"
  mount_ready || return 1
  echo '[CHECK] Read-only Sega Master System ROM inventory / RetroAchievements compatibility'
  if ! sudo test -d "$root"; then
    echo "[ERROR] Sega Master System folder not found: $root" >&2
    echo '[INFO] Check the RetroNAS ROM layout; no files were changed.'
    return 1
  fi
  if ! sudo test -r /etc/retrodb/retrodb.env; then
    echo '[ERROR] Missing RetroDB RetroAchievements credentials config.' >&2
    return 1
  fi
  # The service account may not traverse the invoking user's home checkout.
  # Always load the deployed backend from /opt/retrodb, as other RA actions do.
  if ! sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
      -c 'from retrodb.cli import main; import retrodb.cli as cli; assert "ra-sync-mastersystem" in __import__("inspect").getsource(cli.main)'; then
    echo '[ERROR] Deployed backend does not yet contain the Sega Master System audit command.' >&2
    echo '[NEXT] From your checkout run: sudo bash server/deploy.sh' >&2
    echo '[INFO] Deployment restarts the RetroDB service; plan accordingly.' >&2
    return 1
  fi
  # Cache as service user, same as the existing RA sync. Does not sync PS1/PS2.
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-mastersystem || return 1
  # The service-owned cache may be 0750 and invisible to the invoking user.
  # Use privileged existence/read checks as with the other RA catalogue audits.
  if ! sudo test -r "$catalogue"; then
    echo "[ERROR] Sega Master System RA catalogue unavailable to the audit: $catalogue" >&2
    echo '[NEXT] Inspect its location with: sudo ls -l /var/cache/retrodb/providers/retroachievements/master-system.json' >&2
    return 1
  fi
  mkdir -p "$HOME/retrodb-exports" || return 1
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" mastersystem; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/mastersystem.dat)
  else
    echo "[INFO] Optional No-Intro DAT missing; RA hash audit only."
  fi
  ( umask 077; sudo python3 "$HERE/report_mastersystem_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" --quiet ) || return 1
  echo "[OK] ROM hashes collected; retrieving registered release descriptions."
  # Fetch release names for exact local matches via the service-owned cache.
  local naming_stage="/var/lib/retrodb/reports/mastersystem-naming.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$naming_stage" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-mastersystem --audit "$naming_stage" || { sudo rm -f "$naming_stage"; return 1; }
  sudo rm -f "$naming_stage"
  ( umask 077; sudo python3 "$HERE/report_mastersystem_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" --enrich-existing ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  # Stage under the service account: it cannot read $HOME directly.
  local staged="/var/lib/retrodb/reports/mastersystem-portal-sync.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  local journal_stage=""
  if [[ -n "$rename_journal" ]]; then
    journal_stage="$(sudo mktemp /var/lib/retrodb/reports/rename-journal.XXXXXXXX)" || return 1
    sudo install -m 0600 -o retrodb -g retrodb "$rename_journal" "$journal_stage" || { sudo rm -f "$journal_stage"; return 1; }
    journal_args=(--journal "$journal_stage")
  fi
  local sync_status=0
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.mastersystem_sync --audit "$staged" --mount-root "$MOUNT" "${journal_args[@]}" || sync_status=$?
  sudo rm -f "$staged"
  if [[ -n "$journal_stage" ]]; then sudo rm -f "$journal_stage"; fi
  if [[ "$sync_status" -ne 0 ]]; then
    echo '[ERROR] Sega Master System CSV was generated, but the website database was not updated.' >&2
    echo '[INFO] The ROM collection remains unchanged.' >&2
    return "$sync_status"
  fi
  echo "[READY] $report"
  echo '[READY] Sega Master System games published at /library/master-system and /consoles'
  echo '[INFO] Read-only: no ROM files renamed, replaced or edited.'
}

mastersystem_rename() {
  local root="$MOUNT/roms/sega/mastersystem"
  local catalogue="/var/cache/retrodb/providers/retroachievements/master-system.json"
  local hashes="/var/cache/retrodb/providers/retroachievements/games"
  local rwroot="$PILOT_ROOT/roms/sega/mastersystem"
  local source answer journal result=0

  mount_ready || return 1
  sudo test -d "$root" || { echo '[STOP] Sega MASTER SYSTEM directory missing; mount RetroNAS first.'; return 1; }
  sudo test -r "$catalogue" || {
    echo '[INFO] The MASTER SYSTEM RA catalogue is missing; auditing first.'
    mastersystem_audit || return 1
  }
  echo '[PREVIEW] Exact hash-backed release filenames; existing alphabetical folders preserved.'
  echo '[INFO] ROM bytes are unchanged. Unverified names are left for review.'
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" mastersystem; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/mastersystem.dat)
  fi
  local preview_status=0
  sudo python3 "$HERE/mastersystem_rename.py" preview \
    --root "$root" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" "${dat_args[@]}" || preview_status=$?
  if [[ "$preview_status" -eq 3 ]]; then echo "[OK] No eligible renames."; return 0; fi
  (( preview_status == 0 )) || return "$preview_status"
  echo
  prompt_read 'Type RENAME MASTER SYSTEM to apply eligible ROM-only renames (Enter cancels): ' answer
  [[ "$answer" == "RENAME MASTER SYSTEM" ]] || { echo 'Cancelled; no changes made.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable RetroNAS mount already active; do not proceed.'
    return 1
  fi
  mkdir -p -m 0700 "$HOME/retrodb-exports/mastersystem-rename-journals" || return 1
  journal="$HOME/retrodb-exports/mastersystem-rename-journals/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  sudo python3 "$HERE/mastersystem_rename.py" apply \
    --root "$rwroot" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" "${dat_args[@]}" --journal "$journal" --confirm "RENAME MASTER SYSTEM" || result=$?
  sudo umount "$PILOT_ROOT" || {
    echo '[WARNING] Temporary writable mount remains active! Unmount it before retrying.'
    return 1
  }
  (( result == 0 )) || {
    echo "[STOP] Rename failed or was interrupted. Inspect journal (if created): $journal"
    return "$result"
  }
  if sudo test -f "$journal"; then
    sudo chown "$(id -un):$(id -gn)" "$journal" || return 1
    chmod 0600 "$journal" || return 1
    echo "[READY] Rename journal: $journal"
    echo '[NEXT] Re-running MASTER SYSTEM audit to refresh web catalogue paths.'
    mastersystem_audit "$journal"
  else
    echo '[OK] No eligible ROM renames; no journal was necessary.'
  fi
}

gamegear_audit() {
  local rename_journal="${1:-}"
  local journal_args=()
  local root="$MOUNT/roms/sega/gamegear"
  local catalogue="/var/cache/retrodb/providers/retroachievements/gamegear.json"
  local report="$HOME/retrodb-exports/RetroDB-Sega-Game Gear-Audit.csv"
  mount_ready || return 1
  echo '[CHECK] Read-only Sega Game Gear ROM inventory / RetroAchievements compatibility'
  if ! sudo test -d "$root"; then
    echo "[ERROR] Sega Game Gear folder not found: $root" >&2
    echo '[INFO] Check the RetroNAS ROM layout; no files were changed.'
    return 1
  fi
  if ! sudo test -r /etc/retrodb/retrodb.env; then
    echo '[ERROR] Missing RetroDB RetroAchievements credentials config.' >&2
    return 1
  fi
  # The service account may not traverse the invoking user's home checkout.
  # Always load the deployed backend from /opt/retrodb, as other RA actions do.
  if ! sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
      -c 'from retrodb.cli import main; import retrodb.cli as cli; assert "ra-sync-gamegear" in __import__("inspect").getsource(cli.main)'; then
    echo '[ERROR] Deployed backend does not yet contain the Sega Game Gear audit command.' >&2
    echo '[NEXT] From your checkout run: sudo bash server/deploy.sh' >&2
    echo '[INFO] Deployment restarts the RetroDB service; plan accordingly.' >&2
    return 1
  fi
  # Cache as service user, same as the existing RA sync. Does not sync PS1/PS2.
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-gamegear || return 1
  # The service-owned cache may be 0750 and invisible to the invoking user.
  # Use privileged existence/read checks as with the other RA catalogue audits.
  if ! sudo test -r "$catalogue"; then
    echo "[ERROR] Sega Game Gear RA catalogue unavailable to the audit: $catalogue" >&2
    echo '[NEXT] Inspect its location with: sudo ls -l /var/cache/retrodb/providers/retroachievements/gamegear.json' >&2
    return 1
  fi
  mkdir -p "$HOME/retrodb-exports" || return 1
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" gamegear; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/gamegear.dat)
  else
    echo "[INFO] Optional No-Intro DAT missing; RA hash audit only."
  fi
  ( umask 077; sudo python3 "$HERE/report_gamegear_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" --quiet ) || return 1
  echo "[OK] ROM hashes collected; retrieving registered release descriptions."
  # Fetch release names for exact local matches via the service-owned cache.
  local naming_stage="/var/lib/retrodb/reports/gamegear-naming.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$naming_stage" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-gamegear --audit "$naming_stage" || { sudo rm -f "$naming_stage"; return 1; }
  sudo rm -f "$naming_stage"
  ( umask 077; sudo python3 "$HERE/report_gamegear_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" --enrich-existing ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  # Stage under the service account: it cannot read $HOME directly.
  local staged="/var/lib/retrodb/reports/gamegear-portal-sync.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  local journal_stage=""
  if [[ -n "$rename_journal" ]]; then
    journal_stage="$(sudo mktemp /var/lib/retrodb/reports/rename-journal.XXXXXXXX)" || return 1
    sudo install -m 0600 -o retrodb -g retrodb "$rename_journal" "$journal_stage" || { sudo rm -f "$journal_stage"; return 1; }
    journal_args=(--journal "$journal_stage")
  fi
  local sync_status=0
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.gamegear_sync --audit "$staged" --mount-root "$MOUNT" "${journal_args[@]}" || sync_status=$?
  sudo rm -f "$staged"
  if [[ -n "$journal_stage" ]]; then sudo rm -f "$journal_stage"; fi
  if [[ "$sync_status" -ne 0 ]]; then
    echo '[ERROR] Sega Game Gear CSV was generated, but the website database was not updated.' >&2
    echo '[INFO] The ROM collection remains unchanged.' >&2
    return "$sync_status"
  fi
  echo "[READY] $report"
  echo '[READY] Sega Game Gear games published at /library/gamegear and /consoles'
  echo '[INFO] Read-only: no ROM files renamed, replaced or edited.'
}

gamegear_rename() {
  local root="$MOUNT/roms/sega/gamegear"
  local catalogue="/var/cache/retrodb/providers/retroachievements/gamegear.json"
  local hashes="/var/cache/retrodb/providers/retroachievements/games"
  local rwroot="$PILOT_ROOT/roms/sega/gamegear"
  local source answer journal result=0

  mount_ready || return 1
  sudo test -d "$root" || { echo '[STOP] Sega GAME GEAR directory missing; mount RetroNAS first.'; return 1; }
  sudo test -r "$catalogue" || {
    echo '[INFO] The GAME GEAR RA catalogue is missing; auditing first.'
    gamegear_audit || return 1
  }
  echo '[PREVIEW] Exact hash-backed release filenames; existing alphabetical folders preserved.'
  echo '[INFO] ROM bytes are unchanged. Unverified names are left for review.'
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" gamegear; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/gamegear.dat)
  fi
  local preview_status=0
  sudo python3 "$HERE/gamegear_rename.py" preview \
    --root "$root" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" "${dat_args[@]}" || preview_status=$?
  if [[ "$preview_status" -eq 3 ]]; then echo "[OK] No eligible renames."; return 0; fi
  (( preview_status == 0 )) || return "$preview_status"
  echo
  prompt_read 'Type RENAME GAME GEAR to apply eligible ROM-only renames (Enter cancels): ' answer
  [[ "$answer" == "RENAME GAME GEAR" ]] || { echo 'Cancelled; no changes made.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable RetroNAS mount already active; do not proceed.'
    return 1
  fi
  mkdir -p -m 0700 "$HOME/retrodb-exports/gamegear-rename-journals" || return 1
  journal="$HOME/retrodb-exports/gamegear-rename-journals/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  sudo python3 "$HERE/gamegear_rename.py" apply \
    --root "$rwroot" --ra-catalogue "$catalogue" \
    --ra-hashes-dir "$hashes" "${dat_args[@]}" --journal "$journal" --confirm "RENAME GAME GEAR" || result=$?
  sudo umount "$PILOT_ROOT" || {
    echo '[WARNING] Temporary writable mount remains active! Unmount it before retrying.'
    return 1
  }
  (( result == 0 )) || {
    echo "[STOP] Rename failed or was interrupted. Inspect journal (if created): $journal"
    return "$result"
  }
  if sudo test -f "$journal"; then
    sudo chown "$(id -un):$(id -gn)" "$journal" || return 1
    chmod 0600 "$journal" || return 1
    echo "[READY] Rename journal: $journal"
    echo '[NEXT] Re-running GAME GEAR audit to refresh web catalogue paths.'
    gamegear_audit "$journal"
  else
    echo '[OK] No eligible ROM renames; no journal was necessary.'
  fi
}

sg1000_audit() {
  local root="$MOUNT/roms/sega/sg1000"
  local catalogue="/var/cache/retrodb/providers/retroachievements/sg1000.json"
  local report="$HOME/retrodb-exports/RetroDB-Sega-SG-1000-Audit.csv"
  echo '[CHECK] Read-only Sega SG-1000 ROM inventory / RetroAchievements compatibility'
  if ! sudo test -d "$root"; then
    echo "[ERROR] Sega SG-1000 folder not found: $root" >&2
    echo '[INFO] Check the RetroNAS ROM layout; no files were changed.'
    return 1
  fi
  if ! sudo test -r /etc/retrodb/retrodb.env; then
    echo '[ERROR] Missing RetroDB RetroAchievements credentials config.' >&2
    return 1
  fi
  # The service account may not traverse the invoking user's home checkout.
  # Always load the deployed backend from /opt/retrodb, as other RA actions do.
  if ! sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
      -c 'from retrodb.cli import main; import retrodb.cli as cli; assert "ra-sync-sg1000" in __import__("inspect").getsource(cli.main)'; then
    echo '[ERROR] Deployed backend does not yet contain the Sega SG-1000 audit command.' >&2
    echo '[NEXT] From your checkout run: sudo bash server/deploy.sh' >&2
    echo '[INFO] Deployment restarts the RetroDB service; plan accordingly.' >&2
    return 1
  fi
  # Cache as service user, same as the existing RA sync. Does not sync PS1/PS2.
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-sg1000 || return 1
  # The service-owned cache may be 0750 and invisible to the invoking user.
  # Use privileged existence/read checks as with the other RA catalogue audits.
  if ! sudo test -r "$catalogue"; then
    echo "[ERROR] Sega SG-1000 RA catalogue unavailable to the audit: $catalogue" >&2
    echo '[NEXT] Inspect its location with: sudo ls -l /var/cache/retrodb/providers/retroachievements/sg1000.json' >&2
    return 1
  fi
  mkdir -p "$HOME/retrodb-exports" || return 1
  local dat_args=()
  if sudo python3 "$HERE/nointro_cache.py" sg1000; then
    dat_args=(--no-intro /var/cache/retrodb/providers/nointro/sg1000.dat)
  else
    echo "[INFO] Optional No-Intro DAT missing; RA hash audit only."
  fi
  ( umask 077; sudo python3 "$HERE/report_sg1000_audit.py" \
      --root "$root" --ra-catalogue "$catalogue" \
      --ra-hashes-dir /var/cache/retrodb/providers/retroachievements/games \
      "${dat_args[@]}" --output "$report" ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  # Stage under the service account: it cannot read $HOME directly.
  local staged="/var/lib/retrodb/reports/sg1000-portal-sync.csv"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  local sync_status=0
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.sg1000_sync --audit "$staged" --mount-root "$MOUNT" || sync_status=$?
  sudo rm -f "$staged"
  if [[ "$sync_status" -ne 0 ]]; then
    echo '[ERROR] Sega SG-1000 CSV was generated, but the website database was not updated.' >&2
    echo '[INFO] The ROM collection remains unchanged.' >&2
    return "$sync_status"
  fi
  echo "[READY] $report"
  echo '[READY] Sega SG-1000 games published at /library/sg1000 and /consoles'
  echo '[INFO] Read-only: no ZIP files renamed, replaced or edited.'
}

wii_titles_refresh() {
  local cache="/var/cache/retrodb/providers/gametdb/wii-titles.txt"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/cache/retrodb/providers/gametdb || return 1
  if ! sudo python3 "$HERE/wii_titles_cache.py" --output "$cache"; then
    echo '[WARN] GameTDB title download unavailable. Existing local cache or safe fallback will be used.'
    return 1
  fi
  sudo chown retrodb:retrodb "$cache" || return 1
}
 
wii_rename() {
  local root="$MOUNT/roms/nintendo/wii"
  local rwroot="$PILOT_ROOT/roms/nintendo/wii"
  local metadata="/var/cache/retrodb/providers/gametdb/wii-titles.txt"
  local journal_dir="$HOME/retrodb-exports/wii-rename-journals"
  local answer source journal rc=0
  local extra=()
  mount_ready || return 1
  sudo test -d "$root" || { echo "[STOP] Wii library not mounted: $root"; return 1; }
  wii_titles_refresh || true
  if sudo test -r "$metadata"; then
    extra=(--gametdb-cache "$metadata")
    echo '[INFO] Using GameTDB English titles matched to exact Wii disc IDs.'
  elif sudo test -r /var/cache/retrodb/providers/gametdb/wii.xml; then
    extra=(--gametdb-cache /var/cache/retrodb/providers/gametdb/wii.xml)
    echo '[INFO] Using existing GameTDB XML cache.'
  else
    echo '[INFO] No GameTDB titles available; previewing conservative ALL-CAPS formatting only.'
  fi
  echo '[PREVIEW] Existing folder title fixes and loose ISO imports. Files are not rewritten.'
  sudo python3 "$HERE/wii_rename.py" preview --root "$root" "${extra[@]}" || return 1
  sudo python3 "$HERE/wii_iso_import.py" preview --root "$root" "${extra[@]}" || return 1
  echo
  prompt_read 'Type RENAME WII to apply eligible folder renames AND ISO imports (Enter cancels): ' answer
  [[ "$answer" == "RENAME WII" ]] || { echo 'Cancelled; nothing changed.'; return 0; }

  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable RetroNAS mount already active; unmount it first.'
    return 1
  fi
  mkdir -p -m 0700 "$journal_dir" || return 1
  # Refuse repeat imports after interrupted operations until the journal
  # has been inspected and recovered. Never overwrite an incomplete move.
  local prior
  for prior in "$journal_dir"/import-*.json; do
    [[ -f "$prior" ]] || continue
    if ! sudo python3 - "$prior" <<'PYWIIJ'
import json, sys
try:
    obj = json.load(open(sys.argv[1], encoding="utf-8"))
    ok = obj.get("operation") == "wii-iso-import" and all(
        op.get("state") == "done" for op in obj.get("operations", []))
except (OSError, ValueError):
    ok = False
sys.exit(0 if ok else 1)
PYWIIJ
    then
      echo "[STOP] Incomplete Wii ISO import journal: $prior"
      echo '[INFO] Inspect source and destination before trying another import.'
      return 1
    fi
  done
  journal="$journal_dir/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
  local import_journal="$journal_dir/import-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  # Import first, then rename any existing folders by GameTDB title.
  # A subsequent folder rename handles WBFS and ISO together.
  sudo python3 "$HERE/wii_iso_import.py" apply \
    --root "$rwroot" "${extra[@]}" --journal "$import_journal" --confirm "IMPORT WII" || rc=$?
  if [[ "$rc" -eq 0 ]]; then
    sudo python3 "$HERE/wii_rename.py" apply \
      --root "$rwroot" "${extra[@]}" --journal "$journal" --confirm "RENAME WII" || rc=$?
  fi
  sudo umount "$PILOT_ROOT" || {
    echo '[WARNING] Writable RetroNAS mount is still active; unmount it before retrying.'
    return 1
  }
  if [[ "$rc" -ne 0 ]]; then
    echo "[STOP] Wii ISO import / folder rename stopped. Inspect journals (if created):"
    echo "  ISO import: $import_journal"
    echo "  Folder rename: $journal"
    return "$rc"
  fi
  local changed=0
  if sudo test -f "$import_journal"; then
    sudo chown "$(id -un):$(id -gn)" "$import_journal" || return 1
    chmod 0600 "$import_journal" || return 1
    echo "[READY] Wii ISO import journal: $import_journal"
    changed=1
  fi
  if sudo test -f "$journal"; then
    sudo chown "$(id -un):$(id -gn)" "$journal" || return 1
    chmod 0600 "$journal" || return 1
    echo "[READY] Wii folder rename journal: $journal"
    changed=1
  fi
  if [[ "$changed" -eq 1 ]]; then
    echo '[NEXT] Refreshing Wii audit and the web library...'
    wii_audit || return 1
  else
    echo '[OK] No Wii folders or loose ISOs needed changing.'
  fi
}
 
wii_metadata_export() {
  local report="$HOME/retrodb-exports/RetroDB-Nintendo-Wii-Audit.csv"
  local output="$HOME/retrodb-exports/wii-gamelist-$(date -u +%Y%m%dT%H%M%SZ).xml"
  if [[ ! -r "$report" ]]; then
    echo '[STOP] Run retrodb wii-audit first.'
    return 1
  fi
  python3 "$HERE/wii_metadata_export.py" --audit "$report" --output "$output" "$@" || return 1
}

wii_art() {
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.providers.wii_art --env-file /etc/retrodb/retrodb.env
}

wii_audit() {
  local root="$MOUNT/roms/nintendo/wii"
  local catalogue="/var/cache/retrodb/providers/retroachievements/wii.json"
  local metadata="/var/cache/retrodb/providers/gametdb/wii-titles.txt"
  local report="$HOME/retrodb-exports/RetroDB-Nintendo-Wii-Audit.csv"
  local staged="/var/lib/retrodb/reports/nintendo-wii-portal-sync.csv"
  local result=0

  echo '[CHECK] Read-only Nintendo Wii WBFS inventory / RetroAchievements titles'
  sudo test -d "$root" || { echo "[ERROR] Wii directory unavailable: $root" >&2; return 1; }
  sudo test -r /etc/retrodb/retrodb.env || { echo '[ERROR] RetroAchievements configuration missing.' >&2; return 1; }
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-wii || return 1
  sudo test -r "$catalogue" || { echo '[ERROR] Wii RetroAchievements catalogue missing.' >&2; return 1; }
  mkdir -p "$HOME/retrodb-exports" || return 1
  local extra=()
  wii_titles_refresh || true
  if sudo test -r "$metadata"; then
    extra=(--gametdb-cache "$metadata")
  elif sudo test -r /var/cache/retrodb/providers/gametdb/wii.xml; then
    extra=(--gametdb-cache /var/cache/retrodb/providers/gametdb/wii.xml)
  fi
  ( umask 077; sudo python3 "$HERE/report_wii_audit.py" \
    --root "$root" --ra-catalogue "$catalogue" \
    "${extra[@]}" --output "$report" ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.wii_sync --audit "$staged" --mount-root "$MOUNT" || result=$?
  sudo rm -f "$staged"
  (( result == 0 )) || {
    echo '[ERROR] Wii audit CSV produced, but portal sync failed; ROMs untouched.' >&2
    return "$result"
  }
  echo "[READY] $report"
  wii_art || echo '[WARN] Wii artwork refresh failed; catalogue retained.'
  echo '[READY] Nintendo Wii available at /consoles/wii and /library/wii'
  echo '[INFO] Wii disc-ID matches are not RA hash verification.'
}

dreamcast_rename() {
  local root="$MOUNT/roms/sega/dreamcast"
  local rwroot="$PILOT_ROOT/roms/sega/dreamcast"
  local journal_dir="$HOME/retrodb-exports/dreamcast-rename-journals"
  local answer source journal rc=0
  mount_ready || return 1
  sudo python3 "$HERE/dreamcast_rename.py" preview --root "$root" --exit-if-no-changes || rc=$?
  if (( rc == 3 )); then
    echo '[INFO] No eligible renames; no writable mount or confirmation required.'
    return 0
  fi
  (( rc == 0 )) || return "$rc"
  prompt_read 'Type RENAME DREAMCAST to organise eligible CHD/GDI releases (no deletion or overwrite): ' answer
  [[ "$answer" == "RENAME DREAMCAST" ]] || { echo 'Cancelled; no changes made.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable mount already active.'
    return 1
  fi
  mkdir -p -m 0700 "$journal_dir" || return 1
  journal="$journal_dir/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.jsonl"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  ( umask 077; sudo python3 "$HERE/dreamcast_rename.py" apply --root "$rwroot" --journal "$journal" --confirm "RENAME DREAMCAST" ) || rc=$?
  sudo umount "$PILOT_ROOT" || { echo '[STOP] Writable mount still active.'; return 1; }
  echo "[INFO] Dreamcast rename journal: $journal"
  (( rc == 0 )) || { echo '[STOP] Inspect journal before retrying.'; return "$rc"; }
  dreamcast_audit
}

dreamcast_import() {
  local root="$MOUNT/roms/sega/dreamcast"
  local incoming="$MOUNT/roms/staging/sega/dreamcast/incoming"
  local rwroot="$PILOT_ROOT/roms/sega/dreamcast"
  local rwincoming="$PILOT_ROOT/roms/staging/sega/dreamcast/incoming"
  local journal_dir="$HOME/retrodb-exports/dreamcast-import-journals"
  local answer source journal rc=0
  mount_ready || return 1
  local metadata_dir metadata_scan
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-dreamcast || return 1
  metadata_dir="$(sudo mktemp -d /var/lib/retrodb/dreamcast-preflight.XXXXXX)" || return 1
  metadata_scan="$metadata_dir/matches.csv"
  echo '[CHECK] Identifying incoming discs before final naming...'
  if ! sudo python3 "$HERE/dreamcast_import.py" --incoming "$incoming" --active "$root" --metadata-scan "$metadata_scan"; then
    sudo rm -f "$metadata_scan"; sudo rmdir "$metadata_dir"; return 1
  fi
  sudo chown retrodb:retrodb "$metadata_dir" "$metadata_scan" || return 1
  sudo chmod 0700 "$metadata_dir" || return 1
  sudo chmod 0600 "$metadata_scan" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-dreamcast --audit "$metadata_scan" || echo '[WARN] Release metadata refresh failed; unresolved names will be reviewed.'
  sudo rm -f "$metadata_scan"
  sudo rmdir "$metadata_dir"
  sudo python3 "$HERE/dreamcast_import.py" --incoming "$incoming" --active "$root" || return 1
  prompt_read 'Type IMPORT DREAMCAST to import eligible staged CHD/GDI releases (no deletion or overwrite): ' answer
  [[ "$answer" == "IMPORT DREAMCAST" ]] || { echo 'Cancelled; no changes made.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable mount already active.'
    return 1
  fi
  mkdir -p -m 0700 "$journal_dir" || return 1
  journal="$journal_dir/import-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.jsonl"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  ( umask 077; sudo python3 "$HERE/dreamcast_import.py" --incoming "$rwincoming" --active "$rwroot" --journal "$journal" --apply ) || rc=$?
  sudo umount "$PILOT_ROOT" || { echo '[STOP] Writable mount still active.'; return 1; }
  echo "[INFO] Dreamcast import journal: $journal"
  (( rc == 0 )) || { echo '[STOP] Inspect journal before retrying.'; return "$rc"; }
  dreamcast_audit
}

dreamcast_patch_reference() {
  local root="$MOUNT/roms/downloads/dcpatched"
  local dir="$HOME/retrodb-exports" output tmp rc=0
  mount_ready || return 1
  sudo test -d "$root" || { echo "[STOP] Dreamcast reference directory unavailable: $root"; return 1; }
  mkdir -p "$dir" || return 1
  output="$dir/dreamcast-live-reference.json"
  tmp="$(mktemp "$dir/.dreamcast-live-reference.XXXXXX")" || return 1
  echo "[CHECK] Read-only Dreamcast Live checksum reference import"
  echo "[INFO] NAS ZIPs remain unchanged; temporary extraction uses /var/tmp."
  sudo python3 "$HERE/dreamcast_patch_reference.py" --root "$root" "$@" > "$tmp" || rc=$?
  if (( rc == 0 )); then
    mv -f -- "$tmp" "$output" || return 1
    echo "[READY] $output"
    echo "[INFO] Review provenance, missing archives and CHD warnings before sharing."
  elif [[ -s "$tmp" ]]; then
    local partial="$dir/dreamcast-live-reference-partial-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
    mv -- "$tmp" "$partial" || return 1
    echo "[WARN] Partial register: $partial (previous complete register retained)"
  else
    rm -f -- "$tmp"
  fi
  return "$rc"
}

dreamcast_audit() {
  local root="$MOUNT/roms/sega/dreamcast"
  local report="$HOME/retrodb-exports/RetroDB-Sega-Dreamcast.csv"
  local catalogue="/var/cache/retrodb/providers/retroachievements/dreamcast.json"
  local staged="/var/lib/retrodb/reports/dreamcast-portal-sync.csv"
  local rc=0
  mount_ready || return 1
  sudo test -d "$root" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-dreamcast || return 1
  install -d -m 0700 "$HOME/retrodb-exports" || return 1
  ( umask 077; sudo python3 "$HERE/report_dreamcast_audit.py" --root "$root" --hasher /opt/retrodb-tools/RAHasher --ra-catalogue "$catalogue" --output "$report" ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.dreamcast_sync --audit "$staged" --mount-root "$MOUNT" || rc=$?
  if (( rc == 0 )); then
    sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
      -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-dreamcast --audit "$staged" || echo '[WARN] Optional Dreamcast release metadata refresh failed.'
  fi
  sudo rm -f "$staged"
  (( rc == 0 )) || return "$rc"
  echo "[READY] $report"
  echo '[READY] Dreamcast available at /library/dreamcast'
}

vita_audit() {
  mount_ready || return 1
  local report="$HOME/retrodb-exports/RetroDB-Sony-PlayStation-Vita-Audit.csv"
  local staged="/var/lib/retrodb/reports/vita-audit.csv"
  install -d -m 0700 "$HOME/retrodb-exports" || return 1
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.vita_sync --mount-root "$MOUNT" --output "$staged" || return 1
  sudo install -m 0600 -o "$(id -un)" -g "$(id -gn)" "$staged" "$report" || return 1
  echo "[READY] $report"
  echo '[READY] PlayStation Vita available at /library/playstation-vita'
}

xbox_audit() {
  mount_ready || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.xbox_sync --mount-root "$MOUNT" || return 1
  if sudo grep -q '^RETRODB_THEGAMESDB_API_KEY=.' /etc/retrodb/retrodb.env; then
    sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
      -m retrodb.providers.thegamesdb --platform xbox --env-file /etc/retrodb/retrodb.env --limit 30 || echo '[WARN] Xbox metadata refresh failed; local catalogue retained.'
  else
    echo '[INFO] Optional TheGamesDB enrichment disabled; XDB covers are independent.'
  fi
  echo '[READY] Xbox available at /library/xbox'
}

xbox_rename() {
  local root="$MOUNT/roms/microsoft/xbox"
  local rwroot="$PILOT_ROOT/roms/microsoft/xbox"
  local source answer rc=0 journal_dir="$HOME/retrodb-exports/xbox-rename-journals"
  mount_ready || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.xbox_rename preview --root "$root" || return 1
  prompt_read 'Type RENAME XBOX to apply proposed XISO names (no overwrite): ' answer
  [[ "$answer" == "RENAME XBOX" ]] || return 0
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then echo '[STOP] Writable mount already active'; return 1; fi
  mkdir -p -m 0700 "$journal_dir" || return 1
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  ( umask 077; sudo env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.xbox_rename apply --root "$rwroot" --confirm "RENAME XBOX" --journal "$journal_dir/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.jsonl" ) || rc=$?
  sudo umount "$PILOT_ROOT" || return 1
  xbox_audit || return 1
  return "$rc"
}

xbox_import_worker() (
  local root="$MOUNT/roms/microsoft/xbox"
  local rwroot="$PILOT_ROOT/roms/microsoft/xbox"
  local journal_dir="$HOME/retrodb-exports/xbox-import-journals"
  local answer source journal rc=0 confirm="IMPORT XBOX"
  local -a flags=()
  if [[ "${2:-}" == "--folders" ]]; then flags=(--folders); confirm="IMPORT XBOX FOLDERS"; fi
  # Authenticate before starting, never prompt after the conversion.
  sudo -v || return 1
  sudo() { command sudo -n "$@"; }
  mount_ready || return 1
  sudo python3 "$HERE/xbox_import.py" preview --root "$root" "${flags[@]}" || rc=$?
  if (( rc == 3 )); then
    echo '[INFO] No eligible renames; no writable mount or confirmation required.'
    return 0
  fi
  (( rc == 0 )) || return "$rc"
  [[ "${1:-}" == "$confirm" ]] || return 2
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable mount already active.'
    return 1
  fi
  mkdir -p -m 0700 "$journal_dir" || return 1
  journal="$journal_dir/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.jsonl"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  trap 'sudo umount "$PILOT_ROOT" || echo "[STOP] Writable mount still active; authenticate and unmount manually when idle."' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  # The privileged worker owns its cleanup, even if the sudo timestamp expires.
  ( umask 077; sudo /bin/bash -c '
    trap '\''umount "$1" || { echo "[STOP] Writable mount still active." >&2; exit 1; }'\'' EXIT
    trap "exit 130" INT
    trap "exit 143" TERM
    rc=0
    python3 -u "$2" apply --root "$3" --confirm "$5" "${@:6}" || rc=$?
    # Close the writable mount before refreshing the read-only catalogue.
    umount "$1" || { echo "[STOP] Writable mount still active." >&2; exit 1; }
    trap - EXIT
    if (( rc != 0 && rc != 10 )); then exit "$rc"; fi
    echo "[RUN] Refreshing Xbox catalogue"
    if ! runuser -u retrodb -- env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python -m retrodb.xbox_sync --mount-root "$4"; then
      echo "[WARN] Catalogue refresh failed; run Xbox audit separately." >&2
      rc=10
    else
      if grep -q "^RETRODB_THEGAMESDB_API_KEY=." /etc/retrodb/retrodb.env; then
        runuser -u retrodb -- env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python -m retrodb.providers.thegamesdb --platform xbox --env-file /etc/retrodb/retrodb.env --limit 30 || { echo "[WARN] Optional Xbox metadata refresh failed."; rc=10; }
      fi
      echo "[READY] Xbox available at /library/xbox"
    fi
    exit "$rc"
  ' retrodb-xbox "$PILOT_ROOT" "$HERE/xbox_import.py" "$rwroot" "$MOUNT" "$confirm" "${flags[@]}" ) || rc=$?
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Writable mount still active; inspect before retrying.'
    return 1
  fi
  trap - EXIT
  return "$rc"
)

# The outer console is already persistent. Never nest an importer session.
xbox_import() {
  local answer confirm="IMPORT XBOX" title="Xbox / Archive conversion"
  local -a flags=()
  if [[ "${1:-}" == "--folders" ]]; then
    flags=(--folders); confirm="IMPORT XBOX FOLDERS"; title="Xbox / Extracted folder conversion"
  fi
  if command -v tmux >/dev/null && tmux has-session -t '=retrodb-xbox-import' 2>/dev/null; then
    echo '[STOP] Previous Xbox session exists. Inspect it from SSH: tmux attach -t retrodb-xbox-import'
    return 1
  fi
  mount_ready || return 1
  sudo python3 "$HERE/xbox_import.py" preview --root "$MOUNT/roms/microsoft/xbox" "${flags[@]}" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Writable mount already active. Check for existing workers.'
    return 1
  fi
  prompt_read "Type $confirm to convert eligible sources to XISO (originals retained in z-done): " answer
  [[ "$answer" == "$confirm" ]] || return 0
  operation_screen "$title"
  xbox_import_worker "$confirm" "${flags[@]}"
}

xbox_import_folders() {
  xbox_import --folders
}

gamecube_rename() {
  local root="$MOUNT/roms/nintendo/gamecube/iso"
  local rwroot="$PILOT_ROOT/roms/nintendo/gamecube/iso"
  local journal_dir="$HOME/retrodb-exports/gamecube-rename-journals"
  local answer source journal rc=0
  mount_ready || return 1
  sudo python3 "$HERE/gamecube_rename.py" preview --root "$root" --exit-if-no-changes || rc=$?
  if (( rc == 3 )); then
    echo '[INFO] No eligible renames; no writable mount or confirmation required.'
    return 0
  fi
  (( rc == 0 )) || return "$rc"
  prompt_read 'Type RENAME GAMECUBE to organise eligible ISO releases (no deletion or overwrite): ' answer
  [[ "$answer" == "RENAME GAMECUBE" ]] || { echo 'Cancelled; no changes made.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable mount already active.'
    return 1
  fi
  mkdir -p -m 0700 "$journal_dir" || return 1
  journal="$journal_dir/rename-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.jsonl"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  ( umask 077; sudo python3 "$HERE/gamecube_rename.py" apply --root "$rwroot" --journal "$journal" --confirm "RENAME GAMECUBE" ) || rc=$?
  sudo umount "$PILOT_ROOT" || { echo '[STOP] Writable mount still active.'; return 1; }
  echo "[INFO] GameCube rename journal: $journal"
  (( rc == 0 )) || { echo '[STOP] Inspect journal before retrying.'; return "$rc"; }
  gamecube_audit
}

gamecube_audit() {
  local root="$MOUNT/roms/nintendo/gamecube/iso"
  local report="$HOME/retrodb-exports/RetroDB-Nintendo-GameCube.csv"
  local catalogue="/var/cache/retrodb/providers/retroachievements/gamecube.json"
  local staged="/var/lib/retrodb/reports/gamecube-portal-sync.csv"
  local rc=0
  mount_ready || return 1
  sudo test -d "$root" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-gamecube || return 1
  install -d -m 0700 "$HOME/retrodb-exports" || return 1
  ( umask 077; sudo python3 "$HERE/report_gamecube_audit.py" --root "$root" --hasher /opt/retrodb-tools/RAHasher --ra-catalogue "$catalogue" --output "$report" ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.gamecube_release_enrich --audit "$staged" || { sudo rm -f "$staged"; return 1; }
  sudo install -m 0600 -o "$(id -un)" -g "$(id -gn)" "$staged" "$report" || { sudo rm -f "$staged"; return 1; }
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.gamecube_sync --audit "$staged" --mount-root "$MOUNT" || rc=$?
  sudo rm -f "$staged"
  (( rc == 0 )) || return "$rc"
  echo "[READY] $report"
  echo '[READY] GameCube available at /library/gamecube'
}

saturn_catalogue() {
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-saturn
}

saturn_scan() {
  local root="$1" mode="$2"; shift 2
  local dat="/var/cache/retrodb/providers/redump/saturn.dat"
  local extra=()
  if sudo test -r "$dat"; then extra=(--redump-dat "$dat"); else echo '[INFO] No Saturn Redump DAT; existing release names retained unless verified.'; fi
  sudo python3 "$HERE/saturn_organise.py" "$mode" --root "$root" \
    --ra-catalogue /var/cache/retrodb/providers/retroachievements/saturn.json "${extra[@]}" "$@"
}

staging_migrate() (
  local mode="${1:-}" source answer rc=0
  [[ -z "$mode" || "$mode" == "--apply" ]] || return 1
  mount_ready || return 1
  sudo python3 "$HERE/staging_migrate.py" --roms "$MOUNT/roms" || return 1
  [[ "$mode" == "--apply" ]] || return 0
  prompt_read 'Type MOVE STAGING to relocate marked archives: ' answer
  [[ "$answer" == "MOVE STAGING" ]] || return 0
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then echo '[STOP] Writable mount already active.'; return 1; fi
  sudo mount -t cifs "$source" "$PILOT_ROOT" -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  trap 'sudo umount "$PILOT_ROOT" || echo "[STOP] Writable mount still active."' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  ( umask 077; sudo python3 "$HERE/staging_migrate.py" --roms "$PILOT_ROOT/roms" --apply ) || rc=$?
  return "$rc"
)

arcade_completeness() {
  local system="${1:-}" dat label root candidate batch report result rc=0
  shift || return 1
  if (( $# > 1 )) || [[ $# -eq 1 && "$1" != "--force-checksums" ]]; then echo "Usage: retrodb arcade-completeness atomiswave|model2|model3 [--force-checksums]"; return 1; fi
  case "$system" in atomiswave) dat=atomiswave-next.dat; label=Atomiswave ;; model2) dat=model2.dat; label=Model-2 ;; model3) dat=supermodel.dat; label=Model-3 ;; *) echo "Usage: retrodb arcade-completeness atomiswave|model2|model3"; return 1 ;; esac
  dat="/var/cache/retrodb/providers/arcade/$dat"
  mount_ready || return 1
  sudo test -s "$dat" || { echo "[STOP] Missing target DAT: $dat"; return 1; }
  root="$MOUNT/roms/sega/$system"
  mkdir -p -m 0700 "$HOME/retrodb-exports" || return 1
  report="$HOME/retrodb-exports/RetroDB-Sega-$label-Completeness.csv"
  local -a bios_args=()
  if [[ "$system" == "atomiswave" ]]; then
    local bios="$MOUNT/recalbox/BIOS/dc/awbios.zip"
    if ! sudo test -f "$bios" && sudo test -f "$MOUNT/recalbox/bios/dc/awbios.zip"; then
      bios="$MOUNT/recalbox/bios/dc/awbios.zip"
    fi
    bios_args=(--awbios "$bios")
  fi
  ( umask 077; sudo python3 "$HERE/arcade_completeness.py" --root "$root" --dat "$dat" --output "$report" "${bios_args[@]}" "$@" ) || return 1
  for result in "$report" "${report%.csv}-Outstanding.csv" "${report%.csv}.json"; do
    sudo chown "$(id -un):$(id -gn)" "$result" || return 1
    chmod 0600 "$result" || return 1
    echo "[READY] $result"
  done
  sudo install -d -o root -g retrodb -m 0750 /var/lib/retrodb/reports/arcade || return 1
  sudo install -o root -g retrodb -m 0640 "${report%.csv}.json" "/var/lib/retrodb/reports/arcade/$system.json" || return 1
  sudo install -o root -g retrodb -m 0640 "$report" "/var/lib/retrodb/reports/arcade/$system.csv"
}

arcade_promote() (
  local system="${1:-}" mode="${2:-}" dat source answer rc=0
  case "$system" in model2) dat=model2.dat ;; model3) dat=supermodel.dat ;; *) echo "Usage: retrodb arcade-promote model2|model3 [--apply]"; return 1 ;; esac
  [[ -z "$mode" || "$mode" == "--apply" ]] || return 1
  dat="/var/cache/retrodb/providers/arcade/$dat"
  mount_ready || return 1
  sudo python3 "$HERE/arcade_promote.py" --root "$MOUNT/roms/sega/$system" --dat "$dat" --archive-legacy || return 1
  [[ "$mode" == "--apply" ]] || return 0
  prompt_read 'Type PROMOTE ARCADE to publish verified sets and archive all other root ZIPs: ' answer
  [[ "$answer" == "PROMOTE ARCADE" ]] || return 0
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then echo '[STOP] Writable mount already active.'; return 1; fi
  sudo mount -t cifs "$source" "$PILOT_ROOT" -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  trap 'sudo umount "$PILOT_ROOT" || echo "[STOP] Writable mount still active."' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  ( umask 077; sudo python3 "$HERE/arcade_promote.py" --root "$PILOT_ROOT/roms/sega/$system" --dat "$dat" --archive-legacy --apply ) || rc=$?
  return "$rc"
)

arcade_rebuild() (
  local system="${1:-}" mode="${2:-}" dat label root report source rc=0
  case "$system" in model2) label=Model-2; dat=model2.dat ;; model3) label=Model-3; dat=supermodel.dat ;; *) echo "Usage: retrodb arcade-rebuild model2|model3 [--apply]"; return 1 ;; esac
  [[ -z "$mode" || "$mode" == "--apply" ]] || return 1
  dat="/var/cache/retrodb/providers/arcade/$dat"
  mount_ready || return 1
  sudo test -s "$dat" || { echo "[STOP] Install Recalbox reference DAT: $dat"; return 1; }
  mkdir -p -m 0700 "$HOME/retrodb-exports" || return 1
  root="$MOUNT/roms/sega/$system"
  report="$HOME/retrodb-exports/RetroDB-Sega-$label-Rebuild.csv"
  local -a sources=()
  local candidate
  for candidate in "$MOUNT/roms/sega/model2" "$MOUNT/roms/sega/model3" "$MOUNT/roms/sega/atomiswave" "$root/z-incoming"; do
    if [[ "$candidate" != "$root" ]] && sudo test -d "$candidate"; then sources+=(--source "$candidate"); fi
  done
  local archive_dir batch_dir
  for archive_dir in "$root/z-originals" "$root/z-legacy"; do
    if sudo test -d "$archive_dir"; then
      while IFS= read -r -d '' batch_dir; do sources+=(--source "$batch_dir"); done < <(sudo find "$archive_dir" -mindepth 1 -maxdepth 1 -type d -name "promotion-*" -print0)
    fi
  done
  local stage_dir board
  for board in atomiswave model2 model3; do
    stage_dir="$MOUNT/roms/staging/sega/$board"
    if sudo test -d "$stage_dir"; then
      while IFS= read -r -d '' batch_dir; do sources+=(--source "$batch_dir"); done < <(sudo find "$stage_dir" -type f -iname '*.zip' -printf '%h\0' | sort -zu)
    fi
  done
  if [[ "$mode" == "--apply" ]]; then
    prompt_read "Type BUILD ARCADE to create a separate verified collection: " answer
    [[ "$answer" == "BUILD ARCADE" ]] || return 0
    source="$(retronas_cifs_source)" || return 1
    sudo install -d -m 0700 "$PILOT_ROOT" || return 1
    if mountpoint -q "$PILOT_ROOT"; then echo '[STOP] Writable mount already active.'; return 1; fi
    sudo mount -t cifs "$source" "$PILOT_ROOT" -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
    trap 'sudo umount "$PILOT_ROOT" || echo "[STOP] Writable mount still active."' EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    local output="$PILOT_ROOT/roms/sega/$system/z-recalbox"
    ( umask 077; sudo python3 "$HERE/arcade_rebuild.py" --root "$root" --dat "$dat" --report "$report" "${sources[@]}" --output "$output" --apply ) || rc=$?
  else
    ( umask 077; sudo python3 "$HERE/arcade_rebuild.py" --root "$root" --dat "$dat" --report "$report" "${sources[@]}" ) || rc=$?
  fi
  local result
  for result in "$report" "${report%.csv}-Missing-ROMs.csv" "${report%.csv}-Preservation.csv"; do
    if sudo test -f "$result"; then sudo chown "$(id -un):$(id -gn)" "$result"; chmod 0600 "$result"; echo "[READY] $result"; fi
  done
  return "$rc"
)

arcade_audit() {
  local system="$1"; shift
  local label
  case "$system" in atomiswave) label=Atomiswave ;; model2) label=Model-2 ;; model3) label=Model-3 ;; *) return 1 ;; esac
  local root="$MOUNT/roms/sega/$system"
  local ref="/var/cache/retrodb/providers/atomiswave/mame.xml"
  local report="$HOME/retrodb-exports/RetroDB-Sega-$label.csv"
  local staged="/var/lib/retrodb/reports/$system-portal-sync.csv" rc=0
  mount_ready || return 1
  if ! sudo test -s "$ref"; then
    echo "[STOP] MAME XML reference missing: $ref"
    echo "[INFO] Generate it with mame -listxml and install at that path."
    return 1
  fi
  mkdir -p -m 0700 "$HOME/retrodb-exports" || return 1
  ( umask 077; sudo python3 "$HERE/report_atomiswave_audit.py" --system "$system" --root "$root" --xml "$ref" --output "$report" "$@" ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.atomiswave_sync --system "$system" --audit "$staged" --mount-root "$MOUNT" || rc=$?
  sudo rm -f "$staged"
  (( rc == 0 )) || return "$rc"
  echo "[READY] $report"
  echo "[READY] $label available at /library/$system and /consoles/$system"
}

atomiswave_audit() { arcade_audit atomiswave "$@"; }
model2_audit() { arcade_audit model2 "$@"; }
model3_audit() { arcade_audit model3 "$@"; }

saturn_audit() {
  local root="$MOUNT/roms/sega/saturn"
  local report="$HOME/retrodb-exports/RetroDB-Sega-Saturn.csv"
  mount_ready || return 1
  saturn_catalogue || return 1
  mkdir -p -m 0700 "$HOME/retrodb-exports" || return 1
  saturn_scan "$root" audit --output "$report" "$@" || return 1
  echo "[PHASE] Preparing Saturn reports"
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report"
  local actions="$HOME/retrodb-exports/RetroDB-Sega-Saturn-Actions.csv"
  local staged="/var/lib/retrodb/reports/saturn-portal-sync.csv" rc=0
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  echo "[PHASE] Saturn release metadata"
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-saturn --audit "$staged" || echo '[WARNING] Release metadata unavailable; using cached descriptions.'
  echo "[PHASE] Saturn actions report"
  saturn_scan "$root" audit --enrich-only "$report" --output "$report" --actions "$actions" || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" "$actions" || return 1
  chmod 0600 "$report" "$actions"
  echo "[READY] $actions"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  echo "[PHASE] Saturn database synchronisation"
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.saturn_sync --audit "$staged" --mount-root "$MOUNT" || rc=$?
  sudo rm -f "$staged"
  (( rc == 0 )) || return "$rc"
  echo '[READY] Sega Saturn available at /library/saturn'
}

saturn_translation_audit() {
  local report="$HOME/retrodb-exports/RetroDB-Sega-Saturn.csv"
  local output="$HOME/retrodb-exports/RetroDB-Sega-Saturn-Translations.csv"
  mount_ready || return 1
  [[ -s "$report" ]] || { echo "[STOP] Existing Saturn audit required."; return 1; }
  sudo python3 "$HERE/saturn_translation_audit.py" --root "$MOUNT/roms/sega/saturn" --audit "$report" --output "$output" \
    --ra-catalogue /var/cache/retrodb/providers/retroachievements/saturn.json || return 1
  sudo chown "$(id -un):$(id -gn)" "$output" || return 1
  chmod 0600 "$output"
  echo "[READY] $output"
}

saturn_import() (
  local root="$MOUNT/roms/sega/saturn" rwroot="$PILOT_ROOT/roms/sega/saturn"
  local dat="/var/cache/retrodb/providers/redump/saturn.dat"
  local catalogue="/var/cache/retrodb/providers/retroachievements/saturn.json"
  local journal_dir="$HOME/retrodb-exports/saturn-import-journals" source answer journal rc=0
  mount_ready || return 1
  saturn_catalogue || return 1
  sudo test -s "$dat" || { echo "[STOP] Saturn Redump DAT required."; return 1; }
  sudo python3 "$HERE/saturn_import.py" --root "$root" --redump-dat "$dat" --ra-catalogue "$catalogue" || return 1
  prompt_read 'Type IMPORT SATURN to verify and import root ZIPs (original ZIPs retained): ' answer
  [[ "$answer" == "IMPORT SATURN" ]] || return 0
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then echo '[STOP] Writable mount already active.'; return 1; fi
  mkdir -p -m 0700 "$journal_dir" || return 1
  journal="$journal_dir/import-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.jsonl"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  trap 'sudo umount "$PILOT_ROOT" || echo "[STOP] Writable mount still active."' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  ( umask 077; sudo python3 "$HERE/saturn_import.py" --root "$rwroot" --redump-dat "$dat" --ra-catalogue "$catalogue" --journal "$journal" --apply ) || rc=$?
  echo "[INFO] Import journal: $journal"
  echo "[INFO] Run retrodb saturn-audit explicitly to refresh collection reports."
  return "$rc"
)

saturn_rename() {
  local root="$MOUNT/roms/sega/saturn" rwroot="$PILOT_ROOT/roms/sega/saturn"
  local journal_dir="$HOME/retrodb-exports/saturn-rename-journals" answer source journal plan results rc=0
  local report="$HOME/retrodb-exports/RetroDB-Sega-Saturn.csv"
  local actions="$HOME/retrodb-exports/RetroDB-Sega-Saturn-Actions.csv"
  local staged="/var/lib/retrodb/reports/saturn-portal-sync.csv"
  mount_ready || return 1
  saturn_catalogue || return 1
  plan="$(sudo mktemp /var/tmp/retrodb-saturn-plan.XXXXXXXX)" || return 1
  saturn_scan "$root" preview --plan "$plan" || { sudo rm -f "$plan"; return 1; }
  if sudo python3 -c 'import json,sys; sys.exit(0 if not json.load(open(sys.argv[1])) else 1)' "$plan"; then
    sudo rm -f "$plan"
    echo "[OK] No eligible rename candidates."
    return 0
  fi
  prompt_read 'Type RENAME SATURN to flatten and merge verified discs (originals retained): ' answer
  [[ "$answer" == "RENAME SATURN" ]] || { sudo rm -f "$plan"; return 0; }
  source="$(retronas_cifs_source)" || { sudo rm -f "$plan"; return 1; }
  sudo install -d -m 0700 "$PILOT_ROOT" || { sudo rm -f "$plan"; return 1; }
  if mountpoint -q "$PILOT_ROOT"; then echo '[STOP] Writable mount already active.'; sudo rm -f "$plan"; return 1; fi
  mkdir -p -m 0700 "$journal_dir" || { sudo rm -f "$plan"; return 1; }
  journal="$journal_dir/merge-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.jsonl"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || { sudo rm -f "$plan"; return 1; }
  results="${journal%.jsonl}-results.json"
  ( umask 077; saturn_scan "$rwroot" apply --journal "$journal" --plan "$plan" --rename-results "$results" --confirm "RENAME SATURN" ) || rc=$?
  sudo rm -f "$plan"
  sudo umount "$PILOT_ROOT" || { echo '[STOP] Writable mount still active.'; return 1; }
  echo "[INFO] Saturn journal: $journal"
  (( rc == 0 )) || return "$rc"
  if [[ ! -f "$report" ]]; then
    echo "[WARNING] No existing full audit; run retrodb saturn-audit explicitly to refresh reports."
    return 0
  fi
  saturn_scan "$root" audit --refresh-renames "$results" --output "$report" --actions "$actions" || { echo "[WARNING] Renames completed; report refresh failed. Run explicit Saturn audit."; return 1; }
  sudo chown "$(id -un):$(id -gn)" "$report" "$actions" || return 1
  chmod 0600 "$report" "$actions"
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.saturn_sync --audit "$staged" --mount-root "$MOUNT" || rc=$?
  sudo rm -f "$staged"
  (( rc == 0 )) || return "$rc"
  echo "[OK] Rename reports and portal refreshed without another ROM audit."
}

megacd_rename() {
  local root="$MOUNT/roms/sega/megacd"
  local rwroot="$PILOT_ROOT/roms/sega/megacd"
  local journal_dir="$HOME/retrodb-exports/megacd-rename-journals"
  local answer source journal rc=0
  mount_ready || return 1
  sudo python3 "$HERE/megacd_rename.py" preview --root "$root" || return 1
  prompt_read 'Type RENAME MEGACD to merge eligible discs and retain original OLD_ folders: ' answer
  [[ "$answer" == "RENAME MEGACD" ]] || { echo 'Cancelled; no changes made.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable mount already active.'
    return 1
  fi
  mkdir -p -m 0700 "$journal_dir" || return 1
  journal="$journal_dir/merge-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.jsonl"
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  ( umask 077; sudo python3 "$HERE/megacd_rename.py" apply --root "$rwroot" --journal "$journal" --confirm "RENAME MEGACD" ) || rc=$?
  sudo umount "$PILOT_ROOT" || { echo '[STOP] Writable mount still active.'; return 1; }
  echo "[INFO] Merge journal: $journal"
  (( rc == 0 )) || { echo '[STOP] Inspect journal and staging folders before retrying.'; return "$rc"; }
  megacd_audit
}

megacd_audit() {
  local root="$MOUNT/roms/sega/megacd"
  local catalogue="/var/cache/retrodb/providers/retroachievements/megacd.json"
  local report="$HOME/retrodb-exports/RetroDB-Sega-Mega-CD.csv"
  mount_ready || return 1
  sudo test -d "$root" || { echo '[STOP] Mega CD directory unavailable.'; return 1; }
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.cli --env-file /etc/retrodb/retrodb.env ra-sync-megacd || return 1
  sudo test -r "$catalogue" || return 1
  install -d -m 0700 "$HOME/retrodb-exports" || return 1
  ( umask 077; sudo python3 "$HERE/report_megacd_audit.py" --root "$root" \
    --hasher /opt/retrodb-tools/RAHasher --ra-catalogue "$catalogue" --output "$report" ) || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1
  local staged="/var/lib/retrodb/reports/megacd-portal-sync.csv"
  local rc=0
  sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || return 1
  sudo install -m 0600 -o retrodb -g retrodb "$report" "$staged" || return 1
  sudo -u retrodb env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.megacd_sync --audit "$staged" --mount-root "$MOUNT" || rc=$?
  sudo rm -f "$staged"
  (( rc == 0 )) || return "$rc"
  echo '[READY] Sega Mega CD available at /library/megacd'
}

recalbox_sync() {
  local system="${1:-}" mode="${2:---preview}" root source answer folder rc=0
  case "$system" in dreamcast|ps2) ;; *) echo 'Usage: retrodb recalbox-sync dreamcast|ps2 [--apply]'; return 1 ;; esac
  case "$mode" in --preview|--apply) ;; *) echo 'Choose --preview or --apply'; return 1 ;; esac
  mount_ready || return 1
  folder="$HOME/retrodb-exports/recalbox-sync/$system-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID"
  mkdir -p -m 0700 "$(dirname "$folder")" || return 1
  sudo env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.recalbox_sync preview --system "$system" --mount "$MOUNT" --folder "$folder" || return 1
  sudo chown -R "$(id -u):$(id -g)" "$folder" || return 1
  [[ "$mode" == "--apply" ]] || return 0
  echo 'Stop EmulationStation on Recalbox and ensure no scraper or other writer is running.'
  echo 'Only gamelist.xml will be replaced; user data, media files and ROMs remain untouched.'
  prompt_read "Type SYNC $system to confirm: " answer
  [[ "$answer" == "SYNC $system" ]] || { echo 'Cancelled.'; return 0; }
  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable mount already active.'
    return 1
  fi
  sudo mount -t cifs "$source" "$PILOT_ROOT" \
    -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  ( umask 077; sudo env PYTHONPATH=/opt/retrodb/backend /opt/retrodb/.venv/bin/python \
    -m retrodb.recalbox_sync apply --system "$system" --mount "$PILOT_ROOT" --folder "$folder" ) || rc=$?
  sudo umount "$PILOT_ROOT" || { echo '[STOP] Writable mount still active.'; return 1; }
  sudo chown -R "$(id -u):$(id -g)" "$folder" || return 1
  echo "[INFO] Preview and recovery files: $folder"
  return "$rc"
}

recalbox_menu() {
  local choice
  while true; do
    header
    echo ' RECALBOX METADATA'
    echo '----------------------------------------------------------------'
    echo '  1) Dreamcast - Preview'
    echo '  2) PlayStation 2 - Preview'
    echo '  3) Dreamcast - Synchronise'
    echo '  4) PlayStation 2 - Synchronise'
    echo '  0) Back'
    prompt_read 'Choose an option: ' choice || return 0
    case "$choice" in
      1) run recalbox_sync dreamcast; pause ;;
      2) run recalbox_sync ps2; pause ;;
      3) run recalbox_sync dreamcast --apply; pause ;;
      4) run recalbox_sync ps2 --apply; pause ;;
      0|q|Q) return 0 ;;
      *) echo 'Invalid option.'; pause ;;
    esac
  done
}

more_menu() {
  local choice
  while true; do
    header
    echo ' MORE OPTIONS'
    echo '----------------------------------------------------------------'
    echo '  1) Export reports            - Rebuild Excel from last audit'
    echo '  2) Download official patches - Refresh local patch packages'
    echo '  3) Service status            - RetroDB, xeRAbora and RetroNAS'
    echo '  4) Recover OPL renames       - Inspect or resume rename journal'
    echo '  5) View patch journal        - Inspect latest patch operation'
    echo '  6) Update RetroDB            - Redeploy backend, migrations and service'
    echo '  7) Upgrade Debian            - Preview and apply system package upgrades'
    echo '  8) RetroNAS settings         - Mount, connection and server config'
    echo '  9) Import PS2 online data    - Community CSV to offline catalogue'
    echo ' 10) Refresh XLink PS2 LAN    - Official supported-game titles'
    echo ' 11) Dreamcast Live reference - Generate patched disc checksum register'
    echo ' 12) Recalbox metadata        - Dreamcast and PlayStation 2'
    echo
    echo '  0) Back to main menu'
    echo '----------------------------------------------------------------'
    prompt_read 'Choose an option: ' choice || return 0
    case "$choice" in
      1) run export_csv; pause ;;
      2) run patch_download; pause ;;
      3) run service_details; pause ;;
      4) run opl_recover; pause ;;
      5) run patch_journal_status; pause ;;
      6) run bash "$HERE/maintenance.sh" retrodb; pause ;;
      7) run bash "$HERE/maintenance.sh" system; pause ;;
      8) retronas_menu ;;
      9) run online_import_menu; pause ;;
     10) run xlink_import_menu; pause ;;
     11) run dreamcast_patch_reference; pause ;;
     12) recalbox_menu ;;
      0|q|Q) return 0 ;;
      '') continue ;;
      *) echo 'Invalid option.'; pause ;;
    esac
  done
}
ps3_audit_rename() {
  local root="$MOUNT/roms/sony/playstation3/iso"
  local games_root="$MOUNT/roms/sony/playstation3/games"
  local cache="/var/cache/retrodb/providers/gamedb/playstation-3.json"
  local report="$HOME/retrodb-exports/RetroDB-PS3-Audit.csv"
  local journal_dir="$HOME/retrodb-exports/ps3-rename-journals"
  local answer source prior result=0 iso_count folder_count journal rwroot
  rwroot="$PILOT_ROOT/roms/sony/playstation3"
  mount_ready || return 1
  sudo test -d "$root" || { echo "[STOP] PS3 ISO directory unavailable: $root"; return 1; }
  sudo install -d -o retrodb -g retrodb -m 0750 /var/cache/retrodb/providers/gamedb || return 1
  sudo env PYTHONPATH="$HERE/../backend" /opt/retrodb/.venv/bin/python -m retrodb.providers.gamedb --platform playstation-3 || return 1
  sudo chown retrodb:retrodb "$cache" || return 1
  mkdir -p -m 0700 "$journal_dir" || return 1

  # Do not permit another run after an interrupted ISO or extracted-folder rename.
  for prior in "$journal_dir"/*.json; do
    [[ -f "$prior" ]] || continue
    if ! sudo python3 - "$prior" <<'PYPS3J'
import json, sys
try:
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    complete = data.get("version") == 2 and all(
        op.get("state") == "done" for op in data.get("operations", []))
except (OSError, ValueError, KeyError):
    complete = False
sys.exit(0 if complete else 1)
PYPS3J
    then
      echo "[STOP] Incomplete PS3 journal: $prior"
      echo "Recover the incomplete operation before retrying."
      return 1
    fi
  done

  echo '[PREVIEW] PS3 ISO/sidecars and extracted game folders'
  sudo python3 "$HERE/ps3_rename.py" preview --root "$root" --catalogue "$cache" --games-root "$games_root" --output "$report" || return 1
  sudo chown "$(id -un):$(id -gn)" "$report" || return 1
  chmod 0600 "$report" || return 1

  read -r iso_count folder_count < <(sudo python3 - "$HERE" "$root" "$games_root" "$cache" <<'PYPS3COUNT'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from ps3_rename import audit, audit_extracted, catalogue
titles = catalogue(Path(sys.argv[4]))
_, plans = audit(Path(sys.argv[2]), titles)
folders = audit_extracted(Path(sys.argv[3]), titles)
print(len(plans), sum(row["status"] == "EXTRACTED_RENAME_CANDIDATE" for row in folders))
PYPS3COUNT
) || return 1
  [[ "$iso_count" =~ ^[0-9]+$ && "$folder_count" =~ ^[0-9]+$ ]] || {
    echo '[STOP] Unable to calculate rename totals.'; return 1;
  }
  printf '\n[SUMMARY] PS3 ISO/sidecar groups: %s | extracted folders: %s\n' "$iso_count" "$folder_count"
  local dedup_answer dedup_report="$HOME/retrodb-exports/RetroDB-PS3-Dedup.csv"
  prompt_read 'Run read-only extracted-vs-ISO file/hash comparison? [y/N]: ' dedup_answer
  if [[ "$dedup_answer" =~ ^[Yy]$ ]]; then
    echo '[CHECK] Comparing internal ISO files against extracted copies; no files will be changed.'
    sudo python3 "$HERE/ps3_dedup.py" --iso-root "$root" --games-root "$games_root" --output "$dedup_report" || return 1
    sudo chown "$(id -un):$(id -gn)" "$dedup_report" "${dedup_report%.csv}-Files.csv" || return 1
    chmod 0600 "$dedup_report" "${dedup_report%.csv}-Files.csv" || return 1
    echo "PS3 dedup summary: $dedup_report"
    echo "PS3 per-file differences: ${dedup_report%.csv}-Files.csv"
    local candidate_list delete_answer
    candidate_list="$(python3 - "$dedup_report" "${dedup_report%.csv}-Files.csv" <<'PYPS3DELETE'
import csv, sys
from pathlib import Path
allowed = {"BLES00680", "BLES01179"}
with open(sys.argv[1], newline="", encoding="utf-8") as handle:
    summary = list(csv.DictReader(handle))
with open(sys.argv[2], newline="", encoding="utf-8") as handle:
    diffs = list(csv.DictReader(handle))
for row in summary:
    disc = row["disc_id"]
    if disc not in allowed or row["status"] != "DIFFERENT":
        continue
    disc_diffs = [d for d in diffs if d["disc_id"] == disc]
    if (len(disc_diffs) == 1 and disc_diffs[0]["status"] == "ISO_ONLY"
            and disc_diffs[0]["path"] == "ps3_update/ps3updat.pup"
            and int(row["matching_files"]) == int(row["extracted_files"]) > 0):
        print(Path(row["extracted"]).name)
PYPS3DELETE
)" || return 1
    if [[ -n "$candidate_list" ]]; then
      echo '[VERIFIED] Extracted folders fully matching their ISOs (except PS3UPDAT.PUP):'
      printf '%s\n' "$candidate_list"
      prompt_read 'Remove these verified redundant extracted folders? [y/N]: ' delete_answer
      if [[ "$delete_answer" =~ ^[Yy]$ ]]; then
        echo '[WARNING] This permanently removes the listed extracted folders, not their ISOs.'
        prompt_read 'Type DELETE VERIFIED to confirm permanent removal: ' delete_answer
        if [[ "$delete_answer" == "DELETE VERIFIED" ]]; then
          local delete_source delete_result=0
          delete_source="$(retronas_cifs_source)" || return 1
          sudo install -d -m 0700 "$PILOT_ROOT" || return 1
          mountpoint -q "$PILOT_ROOT" && { echo '[STOP] Writable mount already active'; return 1; }
          sudo mount -t cifs "$delete_source" "$PILOT_ROOT" -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
          sudo python3 "$HERE/ps3_dedup.py" --iso-root "$PILOT_ROOT/roms/sony/playstation3/iso" --games-root "$PILOT_ROOT/roms/sony/playstation3/games" --remove-verified --confirm "DELETE VERIFIED" || delete_result=$?
          sudo umount "$PILOT_ROOT" || { echo '[WARNING] Writable mount remains active'; return 1; }
          (( delete_result == 0 )) || return "$delete_result"
        else
          echo 'Deletion cancelled.'
        fi
      fi
    else
      echo '[OK] No extracted folders qualify for safe deduplication.'
    fi
  fi
  if (( iso_count == 0 && folder_count == 0 )); then
    echo '[OK] All eligible PS3 names are already correct.'
    return 0
  fi
  prompt_read 'Type RENAME ALL to apply both sets of eligible PS3 renames (Enter cancels): ' answer
  [[ "$answer" == "RENAME ALL" ]] || { echo 'Cancelled; preview only.'; return 0; }

  source="$(retronas_cifs_source)" || return 1
  sudo install -d -m 0700 "$PILOT_ROOT" || return 1
  if mountpoint -q "$PILOT_ROOT"; then
    echo '[STOP] Temporary writable mount already active'; return 1
  fi
  sudo mount -t cifs "$source" "$PILOT_ROOT" -o "rw,credentials=/etc/retrodb/retronas.credentials,vers=3.1.1,iocharset=utf8,uid=$(id -u),gid=$(id -g),file_mode=0600,dir_mode=0700,actimeo=0,cache=none,nosuid,nodev,noexec" || return 1
  if (( iso_count > 0 )); then
    journal="$journal_dir/ps3-iso-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
    sudo python3 "$HERE/ps3_rename.py" apply --root "$rwroot/iso" --catalogue "$cache" --journal "$journal" --confirm "RENAME ALL" || result=$?
  fi
  if (( result == 0 && folder_count > 0 )); then
    journal="$journal_dir/ps3-extracted-$(date -u +%Y%m%dT%H%M%SZ)-$BASHPID.json"
    sudo python3 "$HERE/ps3_rename.py" extracted-apply --root "$rwroot/iso" --games-root "$rwroot/games" --catalogue "$cache" --journal "$journal" --confirm "RENAME ALL" || result=$?
  fi
  sudo umount "$PILOT_ROOT" || { echo '[WARNING] Writable mount still active; inspect immediately.'; return 1; }
  (( result == 0 )) || { echo "[STOP] Rename incomplete; inspect journal: $journal"; return "$result"; }
  echo '[OK] PS3 renames completed. Re-run this menu to verify.'
}


permissions_menu() {
  local script=/opt/retrodb/server/server_permissions.py
  if [[ ! -t 0 || ! -t 1 ]]; then
    echo '[STOP] This menu needs an interactive terminal.'
    return 1
  fi
  # /opt/retrodb is root:retrodb mode 0750. The normal shell user
  # cannot traverse it, so [[ -f "$script" ]] incorrectly reports missing.
  # Check under sudo instead; do not loosen application directory access.
  echo '[INFO] Server permissions require administrator approval through sudo.'
  sudo -v || return 1
  if ! sudo -n test -f "$script"; then
    echo '[STOP] Permissions editor is missing from the deployed application.'
    echo 'Run: sudo bash server/deploy.sh'
    return 1
  fi
  sudo -n /usr/bin/python3 "$script"
}

rename_menu() {
  local platform_choice
  while true; do
    operation_screen 'Rename and import games'
    echo '  1) PlayStation 1 - Rename all eligible BIN/CUE pairs'
    echo '  2) PlayStation 2 - Existing confirmed rename workflow'
    echo '  3) PlayStation 3 - Preview ISO and extracted folders, then rename'
    echo '  4) Sega 32X - Tidy ZIP names and special-build qualifiers (preview first)'
    echo '  5) Nintendo Wii - Correct folder titles, preserving [DISC_ID]'
    echo '  6) Sega Mega CD - Merge BIN tracks and tidy CUE names (retain originals)'
    echo '  7) Sega Dreamcast - Organise CHD/GDI releases (preview first)'
    echo '  8) Nintendo GameCube - Tidy ISO filenames (preview first)'
    echo '  9) Microsoft Xbox - Import / reconnect to XISO conversion'
    echo ' 10) Microsoft Xbox - Canonical XISO names (preview first)'
    echo ' 11) Sega Saturn - Verified naming and BIN/CUE organisation (preview first)'
    echo ' 12) Sega Saturn - Import root ZIPs (verified merge; retain archives)'
    echo ' 13) Sega Dreamcast - Import staged GDI/CHD releases (preview first)'
    echo ' 14) Microsoft Xbox - Convert extracted z-files folders to XISO (temporary)'
    echo ' 15) Sega Game Gear - Exact hash-backed ROM names (preview first)'
    echo ' 16) Sega Master System - Exact hash-backed ROM names (preview first)'
    echo ' 17) Nintendo Game Boy - Exact hash-backed ROM names (preview first)'
    echo ' 18) Nintendo Game Boy Color - Exact hash-backed ROM names (preview first)'
    echo ' 19) Nintendo Game Boy Advance - Exact hash-backed ROM names (preview first)'
    echo '  0) Back to main menu'
    echo
    prompt_read 'Platform: ' platform_choice || return 0
    case "$platform_choice" in
      1) run ps1_rename_all ;;
      2) run opl_update_all ;;
      3) run ps3_audit_rename ;;
      4) run sega32x_rename ;;
      5) run wii_rename ;;
      6) run megacd_rename ;;
      7) run dreamcast_rename ;;
      8) run gamecube_rename ;;
      9) run xbox_import ;;
      10) run xbox_rename ;;
      11) run saturn_rename ;;
      12) run saturn_import ;;
      13) run dreamcast_import ;;
      14) run xbox_import_folders ;;
      15) run gamegear_rename ;;
      16) run mastersystem_rename ;;
      17) run gameboy_rename ;;
      18) run gameboycolor_rename ;;
      19) run gameboyadvance_rename ;;
      0|q|Q) return 0 ;;
      '') continue ;;
      *) echo 'Invalid option.' ;;
    esac
    pause
  done
}

menu() {
  local choice
  while true; do
    header
    echo ' Main menu'
    echo
    echo '  1) Audit games       - Check RA support and export reports'
    echo '  2) Patch PS1 / PS2   - Patch one game; deploy PS1 with OLD_ backup'
    echo '  3) Rename games      - PS1 / PS2 / PS3 / Sega 32X / Wii / Mega CD / Dreamcast / GameCube / Xbox / Saturn'
    echo
    echo '  4) More options           - Exports, downloads and diagnostics'
    echo '  5) Permissions            - Manage website server-control access'
    echo '  0) Exit'
    echo
    echo '----------------------------------------------------------------'
    echo ' Community console by The Retro Bristolian'
    echo ' Source: https://github.com/theretrobristolian/retrodb'
    echo ' Run: retrodb  |  Script updates checked on launch'
    echo '----------------------------------------------------------------'
    prompt_read 'Choose an option: ' choice || break
    case "$choice" in
      1) run audit; pause ;;
      2) run patch_apply; pause ;;
      3) rename_menu ;;
      4) more_menu ;;
      5) run permissions_menu; pause ;;
      0|q|Q) break ;;
      '') continue ;;
      *) echo 'Invalid option.'; pause ;;
    esac
  done
}
case "${1:-menu}" in
  menu) menu ;;
  audit) audit "${@:2}" ;;
  export) export_csv ;;
  patches) patch_download ;;
  patch-apply) patch_apply ;;
  status) header ;;
  recalbox-sync) recalbox_sync "${@:2}" ;;
  dreamcast-audit) dreamcast_audit ;;
  dreamcast-patch-reference) dreamcast_patch_reference "${@:2}" ;;
  dreamcast-rename) dreamcast_rename ;;
  dreamcast-import) dreamcast_import ;;
  wii-audit) wii_audit ;;
  wii-metadata-export) wii_metadata_export "${@:2}" ;;
  wii-art) wii_art ;;
  media-verify)
    mount_ready || exit 1
    mkdir -p "$HOME/retrodb-exports/media-verification" || exit 1
    sudo python3 "$HERE/media_verify.py" --mount "$MOUNT" --output "$HOME/retrodb-exports/media-verification" "${@:2}"
    result=$?
    sudo chown -R "$(id -un):$(id -gn)" "$HOME/retrodb-exports/media-verification"
    if [[ -f "$HOME/retrodb-exports/media-verification/platform-summary.json" ]]; then
      sudo install -d -o retrodb -g retrodb -m 0750 /var/lib/retrodb/reports || exit 1
      sudo install -m 0640 -o root -g retrodb "$HOME/retrodb-exports/media-verification/platform-summary.json" /var/lib/retrodb/reports/.media-verification-summary.tmp &&
        sudo mv -f /var/lib/retrodb/reports/.media-verification-summary.tmp /var/lib/retrodb/reports/media-verification-summary.json || exit 1
    fi
    exit "$result" ;;
  sg1000-audit) sg1000_audit ;;
  sega32x-audit|32x-audit) mount_ready && sega32x_audit ;;
  sega32x-rename|32x-rename) sega32x_rename ;;
  gameboycolor-audit) gameboycolor_audit ;;
  gameboycolor-rename) gameboycolor_rename ;;
  gameboyadvance-audit) gameboyadvance_audit ;;
  gameboyadvance-rename) gameboyadvance_rename ;;
  gameboy-audit) gameboy_audit ;;
  gameboy-rename) gameboy_rename ;;
  mastersystem-audit) mastersystem_audit ;;
  mastersystem-rename) mastersystem_rename ;;
  gamegear-audit) gamegear_audit ;;
  gamegear-rename) gamegear_rename ;;
  saturn-audit) saturn_audit "${@:2}" ;;
  atomiswave-audit) atomiswave_audit "${@:2}" ;;
  model2-audit) model2_audit "${@:2}" ;;
  model3-audit) model3_audit "${@:2}" ;;
  arcade-rebuild) arcade_rebuild "${@:2}" ;;
  arcade-promote) arcade_promote "${@:2}" ;;
  arcade-completeness) arcade_completeness "${@:2}" ;;
  staging-migrate) staging_migrate "${@:2}" ;;
  saturn-rename) saturn_rename ;;
  saturn-import) saturn_import ;;
  saturn-translations) saturn_translation_audit ;;
  xbox-rename) xbox_rename ;;
  xbox-import) xbox_import ;;
  xbox-import-folders) xbox_import_folders ;;
  xbox-import-worker) xbox_import_worker "${2:-}" ;;
  vita-audit) vita_audit ;;
  xbox-audit) xbox_audit ;;
  gamecube-audit) gamecube_audit ;;
  *) echo 'Usage: retrodb [menu|audit|export|patches|patch-apply|status|32x-audit|32x-rename|sg1000-audit|gameboy-audit|gamegear-audit|mastersystem-audit]' >&2; exit 2 ;;
esac
