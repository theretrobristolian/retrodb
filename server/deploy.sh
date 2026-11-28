#!/usr/bin/env bash
set -Eeuo pipefail
umask 027

APP_USER=retrodb
APP_GROUP=retrodb
APP_ROOT=/opt/retrodb
CONFIG_FILE=/etc/retrodb/retrodb.env
SERVICE_FILE=/etc/systemd/system/retrodb.service
SOURCE_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
VERBOSE=false

log()  { printf '[+] %s\n' "$*"; }
die()  { printf '[ERROR] %s\n' "$*" >&2; exit 1; }
trap 'die "Unexpected deployment failure at line $LINENO."' ERR

run_step() {
    local description=$1
    shift
    printf '[RUN] %s...\n' "$description"
    if [[ $VERBOSE == true ]]; then
        if "$@"; then printf '[OK]  %s\n' "$description"; return 0; fi
    else
        local output_file
        output_file=$(mktemp /tmp/retrodb-deploy.XXXXXX)
        if "$@" >"$output_file" 2>&1; then
            rm -f "$output_file"
            printf '[OK]  %s\n' "$description"
            return 0
        fi
        printf '[FAILED] %s\n\n' "$description" >&2
        cat "$output_file" >&2
        rm -f "$output_file"
    fi
    trap - ERR
    exit 1
}

[[ ${1:-} == --verbose ]] && VERBOSE=true
[[ $# -le 1 ]] || die 'Usage: sudo bash server/deploy.sh [--verbose]'
[[ $EUID -eq 0 ]] || die 'Run this script with sudo or as root.'
command -v rsync >/dev/null || die 'rsync is missing; run sudo bash server/build.sh first.'
command -v psql >/dev/null || die 'PostgreSQL is missing; run sudo bash server/build.sh first.'
getent passwd "$APP_USER" >/dev/null || die 'RetroDB service account is missing.'

# Refuse to change installed files or restart services if checked-out Python is invalid.
validate_python_syntax() {
    python3 - "$SOURCE_ROOT" <<'PYCHECK'
import pathlib
import sys
root = pathlib.Path(sys.argv[1])
for dirname in ("backend", "server"):
    for path in (root / dirname).rglob("*.py"):
        try:
            compile(path.read_bytes(), str(path), "exec")
        except (SyntaxError, ValueError) as exc:
            print(f"[ERROR] Invalid Python: {path}: {exc}", file=sys.stderr)
            sys.exit(1)
print("[OK] Python source syntax validated before deployment")
PYCHECK
}
run_step 'Validating Python syntax before deployment' validate_python_syntax
run_step 'Checking Xbox conversion dependencies' bash "$SOURCE_ROOT/server/install-xbox-tools.sh"

if ! grep -q '^RETRODB_DATABASE_URL=' "$CONFIG_FILE" 2>/dev/null; then
    DB_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
    DATABASE_URL="postgresql+psycopg://retrodb:$DB_PASSWORD@/retrodb?host=/var/run/postgresql"
    printf 'RETRODB_DATABASE_URL=%s\n' "$DATABASE_URL" >> "$CONFIG_FILE"
    chown root:"$APP_GROUP" "$CONFIG_FILE"
    chmod 0640 "$CONFIG_FILE"
    NEW_DATABASE_PASSWORD=true
else
    DATABASE_URL=$(sed -n 's/^RETRODB_DATABASE_URL=//p' "$CONFIG_FILE" | tail -n 1)
    DB_PASSWORD=
    NEW_DATABASE_PASSWORD=false
fi

ensure_retroachievements_config() {
    if ! grep -q '^RETRODB_RA_USERNAME=' "$CONFIG_FILE"; then
        cat >> "$CONFIG_FILE" <<'EOF'

# RetroAchievements Web API
# Guide: https://github.com/theretrobristolian/retrodb/blob/main/docs/retroachievements-setup.md
# Use the Web API key from the Keys section of your RetroAchievements control panel.
# Do not enter your account password or Connect API token.
RETRODB_RA_USERNAME=
RETRODB_RA_API_KEY=
EOF
    elif ! grep -q '^RETRODB_RA_API_KEY=' "$CONFIG_FILE"; then
        printf 'RETRODB_RA_API_KEY=\n' >> "$CONFIG_FILE"
    fi

    chown root:"$APP_GROUP" "$CONFIG_FILE"
    chmod 0640 "$CONFIG_FILE"
}

provision_database() {
    if [[ $NEW_DATABASE_PASSWORD == true ]]; then
        runuser -u postgres -- psql --set=ON_ERROR_STOP=1 --set=role_password="$DB_PASSWORD" postgres <<'SQL'
SELECT format('CREATE ROLE retrodb LOGIN PASSWORD %L', :'role_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'retrodb') \gexec
SELECT format('ALTER ROLE retrodb LOGIN PASSWORD %L', :'role_password') \gexec
SQL
    elif ! runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='retrodb'" | grep -q 1; then
        printf 'Database role is missing but no new password was generated.\n' >&2
        return 1
    fi

    runuser -u postgres -- psql --set=ON_ERROR_STOP=1 postgres <<'SQL'
SELECT 'CREATE DATABASE retrodb OWNER retrodb'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'retrodb') \gexec
SQL
}

sync_application() {
    rsync -a --delete \
        --exclude='.git/' \
        --exclude='.venv/' \
        --exclude='__pycache__/' \
        --exclude='.pytest_cache/' \
        "$SOURCE_ROOT/" "$APP_ROOT/"
    chown -R root:"$APP_GROUP" "$APP_ROOT"
    chmod 0750 "$APP_ROOT"
}

wait_for_health() {
    local attempt
    for attempt in $(seq 1 30); do
        if curl --fail --silent http://127.0.0.1:8000/login >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done

    printf 'RetroDB login endpoint did not become available within 30 seconds.\n' >&2
    curl --silent --show-error http://127.0.0.1:8000/health >&2 || true
    printf '\n\nService status:\n' >&2
    systemctl status --no-pager --full retrodb.service >&2 || true
    printf '\nRecent service log:\n' >&2
    journalctl --unit=retrodb.service --lines=50 --no-pager >&2 || true
    return 1
}

ensure_web_session_secret() {
    # Repair a literal backslash-n appended by the previous broken version.
    sed -i '/^RETRODB_SESSION_SECRET=/s/\\n$//' "$CONFIG_FILE"
    if ! grep -q '^RETRODB_SESSION_SECRET=' "$CONFIG_FILE"; then
        local secret
        secret=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')
        printf 'RETRODB_SESSION_SECRET=%s\n' "$secret" >> "$CONFIG_FILE"
    fi
    chown root:"$APP_GROUP" "$CONFIG_FILE"
    chmod 0640 "$CONFIG_FILE"
    # Install password hashes, not plaintext credentials, for the retrodb service.
    if [[ -s /etc/retrodb/web-users.htpasswd ]]; then
        install -o root -g "$APP_GROUP" -m 0640 /etc/retrodb/web-users.htpasswd /etc/retrodb/web-users-app.htpasswd
    else
        echo '[ERROR] Existing Nginx user password file missing; refusing session deployment.' >&2
        return 1
    fi
}

run_step 'Preparing integration configuration' ensure_retroachievements_config
ensure_web_user_access() {
    # Nginx owns the directory group, but RetroDB needs traverse-only access
    # to read its separate root:retrodb 0640 password hash file.
    # Keep directory listing private and individual files separately protected.
    chown root:www-data /etc/retrodb
    chmod 0751 /etc/retrodb
    if ! runuser -u "$APP_USER" -- test -r /etc/retrodb/web-users-app.htpasswd; then
        echo '[ERROR] RetroDB service user cannot read app password hashes.' >&2
        return 1
    fi
}

run_step 'Preparing persistent session signing key and user hashes' ensure_web_session_secret
run_step 'Verifying app password file access' ensure_web_user_access
# Server control permissions are explicit: no RetroDB account is a host
# administrator by default. Preserve configured approvals across deployments.
ensure_server_admins() {
    local file=/etc/retrodb/server-admins.json
    if [[ ! -e "$file" ]]; then
        echo '{"admins":[]}' > "$file"
    fi
    python3 - "$file" <<'PYADMINS'
import json, sys
from pathlib import Path
data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if (not isinstance(data, dict) or not isinstance(data.get("admins"), list)
        or any(not isinstance(name, str) or not name or len(name) > 48
               or not name.replace("-", "").replace("_", "").isalnum()
               for name in data["admins"])):
    raise SystemExit("Invalid server-admins.json: expected an admins list of usernames")
PYADMINS
    chown root:"$APP_GROUP" "$file"
    chmod 0640 "$file"
}
run_step 'Preparing explicit server administrator allowlist' ensure_server_admins
run_step 'Provisioning PostgreSQL database and role' provision_database
run_step 'Synchronising application files' sync_application
run_step 'Creating Python virtual environment' python3 -m venv "$APP_ROOT/.venv"
run_step 'Installing Python dependencies' "$APP_ROOT/.venv/bin/pip" install --disable-pip-version-check --requirement "$APP_ROOT/requirements.txt"
run_step 'Applying Python environment ownership' chown -R root:"$APP_GROUP" "$APP_ROOT/.venv"
run_step 'Applying Python environment permissions' chmod -R g+rX "$APP_ROOT/.venv"
# Alembic 1.17+ probes pyproject.toml relative to its current directory.
# The deploy caller may be in a private HOME (700) that retrodb cannot read.
# Always launch migrations with a service-account-accessible working directory.
run_migrations() (
    cd "$APP_ROOT" || return 1
    runuser -u "$APP_USER" -- env RETRODB_DATABASE_URL="$DATABASE_URL" \
        "$APP_ROOT/.venv/bin/alembic" -c "$APP_ROOT/alembic.ini" upgrade head
)
run_step 'Applying database migrations' run_migrations
run_step 'Installing systemd service' install -o root -g root -m 0644 "$APP_ROOT/server/retrodb.service" "$SERVICE_FILE"
run_step 'Installing restricted xeRAbora management socket' install -o root -g root -m 0644 "$APP_ROOT/server/retrodb-xerabora-switch.socket" /etc/systemd/system/retrodb-xerabora-switch.socket
run_step 'Installing restricted xeRAbora management helper' install -o root -g root -m 0644 "$APP_ROOT/server/retrodb-xerabora-switch.service" /etc/systemd/system/retrodb-xerabora-switch.service
run_step 'Reloading systemd' systemctl daemon-reload
run_step 'Enabling restricted management socket' systemctl enable --now retrodb-xerabora-switch.socket
run_step 'Reloading running management helper' systemctl try-restart retrodb-xerabora-switch.service
run_step 'Enabling RetroDB at boot' systemctl enable retrodb.service
run_step 'Restarting RetroDB' systemctl restart retrodb.service
run_step 'Checking RetroDB service' systemctl is-active --quiet retrodb.service
run_step 'Waiting for application health' wait_for_health
run_step 'Installing retrodb terminal command' bash "$SOURCE_ROOT/server/install-launchers.sh" retrodb

printf '\n'
log 'RetroDB application deployment is healthy.'
printf '  Local health endpoint: http://127.0.0.1:8000/health\n'
printf '  Service status       : systemctl status retrodb\n'
printf '  Service logs         : journalctl -u retrodb\n'

printf '  Open management menu : retrodb\n'