#!/usr/bin/env bash
# Explicit maintenance operations; never invoked by automatic menu refresh.
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
ACTION="${1:-}"
if [[ "$ACTION" == system-worker ]]; then
  [[ "$EUID" -eq 0 && -n "${SUDO_USER:-}" ]] || { echo '[ERROR] Run through the maintenance menu.' >&2; exit 1; }
else
  [[ "$EUID" -ne 0 ]] || { echo '[ERROR] Launch as your normal user, not root.' >&2; exit 1; }
fi
command -v sudo >/dev/null || { echo '[ERROR] sudo is required.' >&2; exit 1; }
case "$ACTION" in retrodb|system|system-worker) ;; *) echo 'Usage: maintenance.sh [retrodb|system]' >&2; exit 2 ;; esac

safe_git_update() {
  [[ -d "$ROOT/.git" ]] || { echo '[ERROR] No Git checkout.' >&2; return 1; }
  [[ "$(git -C "$ROOT" branch --show-current)" == main ]] || {
    echo '[ERROR] Checkout is not on main.' >&2; return 1;
  }
  local remote
  remote="$(git -C "$ROOT" remote get-url origin)"
  case "$remote" in
    https://github.com/theretrobristolian/retrodb|https://github.com/theretrobristolian/retrodb.git|git@github.com:theretrobristolian/retrodb.git) ;;
    *) echo '[ERROR] Unexpected origin URL.' >&2; return 1 ;;
  esac
  [[ -z "$(git -C "$ROOT" status --porcelain --untracked-files=no)" ]] || {
    echo '[ERROR] Local tracked changes detected. Update aborted.' >&2; return 1;
  }
  echo '[INFO] Checking current RetroDB release...'
  git -C "$ROOT" -c credential.interactive=never fetch origin main || return 1
  local head upstream
  head="$(git -C "$ROOT" rev-parse HEAD)"
  upstream="$(git -C "$ROOT" rev-parse FETCH_HEAD)"
  git -C "$ROOT" merge-base --is-ancestor "$head" "$upstream" || {
    echo '[ERROR] Local branch diverges from origin/main.' >&2; return 1;
  }
  if [[ "$head" != "$upstream" ]]; then
    echo "[INFO] Updating from ${head:0:10} to ${upstream:0:10}"
    git -C "$ROOT" merge --ff-only "$upstream" || return 1
  else
    echo '[OK] Source already current.'
  fi
}

update_retrodb() {
  safe_git_update || return 1
  echo
  echo 'This will check host prerequisites, redeploy the RetroDB backend,'
  echo 'apply database migrations, restart retrodb.service and check health.'
  echo 'Your RetroNAS read-only mount and xeRAbora installation are NOT changed.'
  echo 'It may briefly interrupt the RetroDB API.'
  read -rp 'Type UPDATE RETRODB to continue: ' confirm
  [[ "$confirm" == 'UPDATE RETRODB' ]] || { echo 'Cancelled.'; return 0; }
  sudo bash "$ROOT/server/build.sh" --check || {
    echo '[INFO] Prerequisites need repair. Running idempotent host build.'
    sudo bash "$ROOT/server/build.sh" || return 1
  }
  sudo bash "$ROOT/server/deploy.sh" || return 1
  systemctl is-active --quiet retrodb.service || return 1
  # Session-protected endpoints intentionally return 401 without credentials.
  # Validate that the login page is live and the private health API fails closed.
  local login_status health_status
  login_status="$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 10 http://127.0.0.1:8000/login)" || return 1
  health_status="$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 10 http://127.0.0.1:8000/health)" || return 1
  if [[ "$login_status" != 200 || "$health_status" != 401 ]]; then
    printf '[ERROR] Unexpected API check: login=%s (expected 200), unauthenticated health=%s (expected 401).\n' "$login_status" "$health_status" >&2
    return 1
  fi
  echo '[OK] Local login responds (200); protected health endpoint correctly requires authentication (401).'
  echo
  echo '[OK] RetroDB deployed, service healthy, database migrations applied.'
  echo '[INFO] Restart the menu to load any new menu layout.'
}

# All APT commands run inside one authenticated root worker. Keep complete
# diagnostics off the screen, and never prompt from within a hidden log.
system_stage() {
  local label="$1"; shift
  local started=$SECONDS rc=0 renderer="" stage_log
  stage_log="$(mktemp "$log_dir/stage.XXXXXXXX")" || return 1
  printf '\n===== %s =====\n' "$label" >>"$log"
  if [[ -t 1 ]]; then
    printf '  %-38s Running' "$label"
    (
      while true; do
        sleep 1
        printf '\r\033[2K  %-38s Running | %ss' "$label" "$((SECONDS-started))"
      done
    ) &
    renderer=$!
  else
    printf '  [RUN] %s\n' "$label"
  fi
  "$@" </dev/null >"$stage_log" 2>&1 || rc=$?
  if [[ -n "$renderer" ]]; then
    kill "$renderer" 2>/dev/null || true
    wait "$renderer" 2>/dev/null || true
    printf '\r\033[2K'
  fi
  cat "$stage_log" >>"$log"
  LAST_STAGE_LOG="$stage_log"
  if (( rc != 0 )); then
    printf '  %-38s FAILED | %ss\n' "$label" "$((SECONDS-started))" >&2
    tail -n 15 "$stage_log" >&2
    rm -f "$stage_log"
    printf '  Full log: sudo less %s\n' "$log" >&2
    return "$rc"
  fi
  printf '  %-38s OK | %ss\n' "$label" "$((SECONDS-started))"
}

check_removals() {
  local plan="$1" pkg running
  running="$(uname -r)"
  while read -r pkg; do
    pkg="${pkg%%:*}"
    case "$pkg" in
      "linux-image-$running"|"linux-image-$running-unsigned"|"linux-modules-$running"|"linux-modules-extra-$running"|openssh-server|systemd|systemd-sysv|apt|dpkg)
        echo "[STOP] APT proposes removing protected package: $pkg"
        return 1 ;;
    esac
  done < <(awk '/^Remv |^Purg / {print $2}' "$plan")
  grep -E '^[0-9]+ upgraded, [0-9]+ newly installed, [0-9]+ to remove' "$plan" || true
}

system_worker() {
  [[ -r /etc/os-release ]] || return 1
  . /etc/os-release
  case "$ID" in debian|ubuntu) ;; *) echo '[ERROR] Unsupported OS.' >&2; return 1 ;; esac
  export LC_ALL=C DEBIAN_FRONTEND=noninteractive
  # Preserve locally customised configuration files; APT still upgrades binaries.
  local -a apt=(apt-get -q -o Dpkg::Use-Pty=0 -o DPkg::Lock::Timeout=120
    -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
  local log_dir=/var/log/retrodb-maintenance log LAST_STAGE_LOG=""
  local work_start=$SECONDS before_kernel after_kernel plan held audit_result
  umask 077
  install -d -m 0700 "$log_dir" || return 1
  log="$(mktemp "$log_dir/host-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX.log")" || return 1
  before_kernel="$(uname -r)"
  echo "Debian host maintenance"
  printf '  Host: %s | %s\n' "$(hostname)" "$PRETTY_NAME"
  printf '  Running kernel: %s\n  Full log: %s\n\n' "$before_kernel" "$log"
  # A failed repository refresh must not silently upgrade from stale indexes.
  system_stage "Refresh all configured repositories" "${apt[@]}" -o APT::Update::Error-Mode=any update || return 1
  rm -f "$LAST_STAGE_LOG"
  system_stage "Check package database" dpkg --audit || return 1
  if [[ -s "$LAST_STAGE_LOG" ]]; then
    echo '[STOP] Unfinished package configuration detected; inspect the log before retrying.'
    cat "$LAST_STAGE_LOG"
    return 1
  fi
  rm -f "$LAST_STAGE_LOG"
  system_stage "Resolve full upgrade" "${apt[@]}" -s full-upgrade || return 1
  check_removals "$LAST_STAGE_LOG" || return 1
  rm -f "$LAST_STAGE_LOG"
  system_stage "Upgrade packages and kernel" "${apt[@]}" -y full-upgrade || return 1
  grep -E '^[0-9]+ upgraded, [0-9]+ newly installed, [0-9]+ to remove' "$LAST_STAGE_LOG" || true
  rm -f "$LAST_STAGE_LOG"
  system_stage "Resolve obsolete dependencies" "${apt[@]}" -s --purge autoremove || return 1
  check_removals "$LAST_STAGE_LOG" || return 1
  rm -f "$LAST_STAGE_LOG"
  system_stage "Remove superseded packages" "${apt[@]}" -y --purge autoremove || return 1
  grep -E '^[0-9]+ upgraded, [0-9]+ newly installed, [0-9]+ to remove' "$LAST_STAGE_LOG" || true
  rm -f "$LAST_STAGE_LOG"
  system_stage "Clean downloaded package cache" "${apt[@]}" clean || return 1
  rm -f "$LAST_STAGE_LOG"
  system_stage "Verify package dependencies" "${apt[@]}" check || return 1
  rm -f "$LAST_STAGE_LOG"
  system_stage "Verify package configuration" dpkg --audit || return 1
  if [[ -s "$LAST_STAGE_LOG" ]]; then
    echo '[WARN] Package audit reported outstanding issues:'
    cat "$LAST_STAGE_LOG"
    return 1
  fi
  rm -f "$LAST_STAGE_LOG"
  held="$(apt-mark showhold)"
  after_kernel="$(find /boot -maxdepth 1 -type f -name 'vmlinuz-*' -printf '%f\n' | sed 's/^vmlinuz-//' | sort -V | tail -n 1)"
  echo
  echo 'Maintenance summary'
  printf '  Running kernel:   %s\n' "$before_kernel"
  printf '  Newest installed: %s\n' "${after_kernel:-unknown}"
  if [[ -e /run/reboot-required || ( -n "$after_kernel" && "$after_kernel" != "$before_kernel" ) ]]; then
    echo '  [WARN] Reboot recommended to activate updates.'
  else
    echo '  No kernel change or reboot-required marker detected.'
  fi
  if [[ -n "$held" ]]; then
    printf '  [INFO] Held packages retained:\n%s\n' "$held"
  fi
  printf '  Remaining available upgrades:\n'
  apt list --upgradable 2>>"$log" | sed '1d' | tee -a "$log"
  for service in ssh.service retrodb.service xerabora.service; do
    if [[ "$(systemctl show "$service" -p LoadState --value)" == loaded ]]; then
      printf '  %-20s %s\n' "$service" "$(systemctl is-active "$service" || true)"
    fi
  done
  df -h / | tail -n 1
  printf '  Elapsed: %ss\n  Full log: sudo less %s\n' "$((SECONDS-work_start))" "$log"
  echo '[OK] Host maintenance complete. No automatic reboot.'
}

update_system() (
  local confirm saved=""
  echo 'Full host maintenance: refresh all enabled APT repositories, full-upgrade,'
  echo 'install available kernel updates, purge obsolete automatic dependencies,'
  echo 'clean package downloads and verify package integrity.'
  echo 'Services may restart. Existing APT holds and local configuration are retained.'
  echo 'No distribution release change or automatic reboot. Finish active imports first.'
  read -rp 'Type UPGRADE SYSTEM to continue: ' confirm
  [[ "$confirm" == 'UPGRADE SYSTEM' ]] || { echo 'Cancelled.'; return 0; }
  sudo -v || return 1
  if [[ -t 0 ]]; then
    saved="$(stty -g </dev/tty)" || return 1
    stty -echo -echonl </dev/tty || return 1
  fi
  trap 'if [[ -n "$saved" ]]; then stty "$saved" </dev/tty 2>/dev/null || true; python3 -c "import termios; termios.tcflush(0, termios.TCIFLUSH)" </dev/tty 2>/dev/null || true; fi' EXIT
  sudo -n bash "$ROOT/server/maintenance.sh" system-worker </dev/null
)

case "$ACTION" in
  retrodb) update_retrodb ;;
  system) update_system ;;
  system-worker) system_worker ;;
esac
