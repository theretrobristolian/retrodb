#!/usr/bin/env bash
set -Eeuo pipefail
umask 027

# Shared by build.sh and deploy.sh. Keep provisioning separate from runtime.
# TODO(Ansible): migrate package installation and pinned source build into a role.
REVISION=3f5b62cfe68f000b0e3c8a30104973f3a297948e
URL=https://github.com/XboxDev/extract-xiso.git
INSTALL_DIR=/usr/local/bin
[[ $EUID -eq 0 ]] || { echo '[ERROR] Run as root.' >&2; exit 1; }

if [[ ${1:-} == --check ]]; then
    command -v 7zz || command -v 7z || { echo '[WARN] 7-Zip missing'; exit 1; }
    command -v extract-xiso || { echo '[WARN] extract-xiso missing'; exit 1; }
    exit 0
fi
[[ $# -eq 0 ]] || { echo 'Usage: install-xbox-tools.sh [--check]' >&2; exit 1; }

need_archive=false
need_xiso=false
if ! command -v 7zz >/dev/null && ! command -v 7z >/dev/null; then
    need_archive=true
fi
if ! command -v extract-xiso >/dev/null; then
    need_xiso=true
fi
if [[ $need_archive == false && $need_xiso == false ]]; then
    echo '[OK] Xbox tools already installed.'
    exit 0
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
if [[ $need_archive == true ]]; then
    if apt-cache show 7zip >/dev/null 2>&1; then
        apt-get install -y --no-install-recommends 7zip
    else
        apt-get install -y --no-install-recommends p7zip-full
    fi
fi
if [[ $need_xiso == true ]]; then
    apt-get install -y --no-install-recommends ca-certificates git cmake build-essential
    work=$(mktemp -d /tmp/retrodb-xiso.XXXXXX)
    trap 'rm -rf -- "$work"' EXIT
    git -C "$work" init -q
    git -C "$work" remote add origin "$URL"
    git -C "$work" fetch --depth 1 origin "$REVISION"
    git -C "$work" checkout --detach FETCH_HEAD
    [[ $(git -C "$work" rev-parse HEAD) == "$REVISION" ]]
    cmake -S "$work" -B "$work/build" -DCMAKE_BUILD_TYPE=Release
    cmake --build "$work/build" --parallel "$(nproc)"
    "$work/build/extract-xiso" -v
    install -d -m 0755 "$INSTALL_DIR"
    install -o root -g root -m 0755 "$work/build/extract-xiso" "$INSTALL_DIR/extract-xiso"
fi
command -v 7zz || command -v 7z
command -v extract-xiso
