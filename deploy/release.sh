#!/usr/bin/env bash
echo "NO-GO: isolated QA branch. Deployment disabled." >&2
exit 78
# Install a verified build behind a TLS proxy. No firewall or web server edits.
set -euo pipefail
umask 027
base=/opt/one-thing
conf=/etc/one-thing/partner.env
unit=/etc/systemd/system/one-thing.service
src=$(cd -- "$(dirname -- "$0")" && pwd -P)
fail() { printf '%s\n' "$1" >&2; exit 1; }
[[ $EUID == 0 && -d /run/systemd/system ]] || fail "Linux with root and systemd required."
[[ -f "$conf" && ! -L "$conf" && $(stat -c %u:%a "$conf") == 0:600 ]] || fail "Supply a root-only 0600 $conf first."
origin=$(sed -n 's/^PARTNER_ORIGIN=//p' "$conf")
[[ "$origin" =~ ^https://[a-zA-Z0-9.-]+(:[0-9]+)?$ ]] || fail "Invalid PARTNER_ORIGIN."
grep -Eq '^PARTNER_CODE_SHA256=[0-9a-f]{64}$' "$conf" || fail "Missing access code digest."
grep -Eq '^DEEPSEEK_API_KEY=.+$' "$conf" || fail "Missing model configuration."
for tool in curl flock sha256sum systemctl tar; do command -v "$tool" >/dev/null || fail "$tool required"; done
exec 9>/run/one-thing-release.lock
flock -n 9 || fail "Another release is in progress."

switch_link() {
    local src_path=$1 link=$2
    [[ -d "$src_path" && "$src_path" == "$base"/releases/* ]] || fail "Missing release."
    ln -s "$src_path" "$link.tmp.$$"
    mv -Tf "$link.tmp.$$" "$link"
}

healthy() {
    local attempt
    for attempt in {1..25}; do
        if curl --noproxy '*' --max-time 2 -fs 'http://127.0.0.1:18786/' \
            -H "Host: ${origin#https://}" -H 'X-Forwarded-Proto: https' | grep -q 'id="code"'; then
            return 0
        fi
        sleep 1
    done
    return 1
}

previous=$(readlink -e "$base/current" || true)
case "${1:-}" in
  install)
    python_bin=${PYTHON:-python3}
    "$python_bin" -c 'import sys; assert sys.version_info >= (3,11)' || fail "Provide PYTHON pointing to Python 3.11+."
    cd "$src"
    for file in app.tar.gz voice.tar.gz; do
        expected=$(awk 'NR==1 {print $1}' "$file.sha256")
        [[ $expected =~ ^[0-9a-f]{64}$ ]] || fail "Bad package digest."
        printf '%s  %s\n' "$expected" "$file" | sha256sum --check --strict -
    done
    if [[ -z $previous ]]; then
        [[ ! -e $unit && ! -e /var/lib/one-thing ]] || fail "Existing installation needs review."
        [[ ! -e $base || -f $base/.one-thing ]] || fail "Directory already in use."
        ! id one-thing &>/dev/null || fail "Existing user needs review."
        "$python_bin" -c "import socket; s=socket.socket(); s.bind(('127.0.0.1', 18786)); s.close()"
    else
        [[ $previous == "$base"/releases/* && -L "$base/current" ]] || fail "Unrecognized installation."
        cmp -s "$src/one-thing.service" "$unit" || fail "Existing unit differs. Review before updating."
    fi
    install -d -m 0755 "$base" "$base/releases"
    touch "$base/.one-thing"
    next=$(mktemp -d "$base/releases/$(date -u +%Y%m%dT%H%M%SZ).XXXXXXXX")
    chmod 0755 "$next"
    umask 022
    for file in app.tar.gz voice.tar.gz; do
        tar -xzf "$file" -C "$next" --no-same-owner --no-same-permissions
    done
    "$python_bin" -m venv "$next/.venv"
    "$next/.venv/bin/python" -m pip install --disable-pip-version-check --no-cache-dir \
        --only-binary=:all: -r "$next/requirements.txt"
    "$next/.venv/bin/python" -m pip check
    (cd "$next" && "$next/.venv/bin/python" -B -c 'from 三引擎.app import voice, RULES; assert len(RULES)==10 and voice.installed(); voice.recognizer()')
    if [[ -z $previous ]]; then
        useradd --system --user-group --home-dir /var/lib/one-thing --shell /usr/sbin/nologin one-thing
        install -m 0644 "$src/one-thing.service" "$unit"
        systemctl daemon-reload
    fi
    ;;
  rollback)
    [[ -n $previous && -L "$base/previous" ]] || fail "No previous release."
    next=$(readlink -e "$base/previous")
    ;;
  *) fail "Use release.sh install or release.sh rollback." ;;
esac

switch_link "$next" "$base/current"
if systemctl restart one-thing.service && healthy; then
    if [[ -n "$previous" ]]; then switch_link "$previous" "$base/previous"; fi
    systemctl enable one-thing.service
    printf 'Release %s passed its loopback check. Verify HTTPS separately.\n' "$(basename "$next")"
else
    if [[ -n $previous ]]; then
        switch_link "$previous" "$base/current"
        systemctl restart one-thing.service && healthy || fail "Failed to restore the previous service."
        fail "New service failed. Previous code restored."
    fi
    systemctl stop one-thing.service
    fail "Initial service check failed. Inspect journalctl -u one-thing."
fi
