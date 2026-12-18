#!/usr/bin/env bash
echo "NO-GO: isolated QA branch. Deployment disabled." >&2
exit 78
# Administrator runs this from an extracted and verified public server package.
set -Eeuo pipefail
umask 027
cd -- "$(dirname -- "$0")"
[[ $(id -u) = 0 ]] || { echo "Run this script as root." >&2; exit 1; }
base=/opt/bedside-trial
etc=/etc/bedside-trial
service=bedside-trial.service
py=${PYTHON:-python3}
check() {
    for i in {1..32}; do
        if curl -fsS --max-time 2 http://127.0.0.1:18842/bedside-api/status 2>/dev/null | grep -q '"mode":"online"'; then
            systemctl is-active --quiet "$service" && return 0
        fi
        sleep 1
    done
    return 1
}
link_release() {
    [[ -d "$1" && "$1" == "$base"/releases/* ]] || return 1
    ln -s "$1" "$base/link-$$"
    mv -Tf "$base/link-$$" "$base/current"
}
if [[ ${1:-} == rollback ]]; then
    prev=$(readlink -e "$base/previous") || { echo "No previous installation"; exit 1; }
    link_release "$prev"
    systemctl restart "$service"
    check
    exit
fi
for cmd in systemctl sha256sum curl "$py" runuser; do command -v "$cmd" >/dev/null; done
"$py" -c 'import sys; assert (3,11)<=sys.version_info[:2]<(3,15), "Python 3.11-3.14 required"'
sha256sum -c SHA256SUMS >/dev/null
if [[ -e /etc/systemd/system/$service ]] && ! cmp -s bedside-trial.service /etc/systemd/system/$service; then
    echo "Existing service differs. Back up and review it first." >&2; exit 1
fi
if [[ ! -L "$base/current" ]]; then
    "$py" -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",18842)); s.close()'
fi
if ! id bedside-trial >/dev/null 2>&1; then
    useradd --system --user-group --no-create-home --shell /usr/sbin/nologin bedside-trial
fi
install -d -m 0750 -o root -g bedside-trial "$base" "$base/releases" "$etc" "$etc/private"
install -d -m 0750 -o root -g bedside-trial "$etc/speech"
if [[ ! -e "$etc/server.env" ]]; then
    install -o root -g root -m 0600 server.env.example "$etc/server.env"
fi
if [[ ${1:-} == prepare ]]; then
    printf '%s\n' "Ready for local private files and server.env. No service has been started."
    exit
fi
chown root:root "$etc/server.env"
chmod 0600 "$etc/server.env"
for file in ke-rules.json ke-prompts.json ke-display.json; do
    path="$etc/private/$file"
    [[ -f "$path" && ! -L "$path" ]] || { echo "Missing private configuration: $file" >&2; exit 1; }
    chown root:bedside-trial "$path"
    chmod 0640 "$path"
done
if grep -q '^BEDSIDE_AI=1$' "$etc/server.env"; then
    grep -Eq '^DEEPSEEK_API_KEY=.{10}' "$etc/server.env" || { echo "Set provider key privately." >&2; exit 1; }
fi
if grep -q '^BEDSIDE_ASR=1$' "$etc/server.env"; then
    (cd "$etc/speech"; sha256sum -c - <<'HASHES'
3ef6c19369b912f7caf3cef8e545c5ccd1a33d9d7ec792a46668dc41c4b229ec  model.int8.onnx
4b2d964e18b9cf139b473003b6698fb2ed9a2a5ec55b93daa677b28f578897aa  tokens.txt
HASHES
    )
    chown root:bedside-trial "$etc/speech"/{model.int8.onnx,tokens.txt}
    chmod 0640 "$etc/speech"/{model.int8.onnx,tokens.txt}
fi
release=$(mktemp -d "$base/releases/v1.1.0-XXXXXXXX")
chown root:bedside-trial "$release"
chmod 0750 "$release"
cp -R runtime/. "$release/"
chown -R root:bedside-trial "$release"
chmod -R u=rwX,g=rX,o= "$release"
install -d -o root -g bedside-trial -m 0750 "$release/backend/.data"
ln -s "$etc/speech" "$release/backend/.data/sherpa-onnx-paraformer-zh-small-2024-03-09"
# Only public dependencies. No keys are loaded during pip installation.
umask 022
"$py" -m venv "$release/.venv"
"$release/.venv/bin/python" -m pip install --disable-pip-version-check --only-binary=:all: -r runtime/requirements.txt
umask 027
(cd "$release"; runuser -u bedside-trial -- env BEDSIDE_RULES="$etc/private/ke-rules.json" \
  "$release/.venv/bin/python" -B -c 'from backend import actions; from backend.public_api import app; assert len(actions.PRIVATE)==25 and len(app.routes)==4')
previous=$(readlink -e "$base/current" || true)
install -m 0644 bedside-trial.service "/etc/systemd/system/$service"
systemctl daemon-reload
link_release "$release"
if ! systemctl restart "$service" || ! check; then
    if [[ -n "$previous" ]]; then
        link_release "$previous"
        systemctl restart "$service"
    else
        systemctl stop "$service"
    fi
    echo "Startup failed. Previous application restored if available." >&2
    exit 1
fi
if [[ -n "$previous" ]]; then
    ln -s "$previous" "$base/previous-$$"
    mv -Tf "$base/previous-$$" "$base/previous"
fi
systemctl enable "$service"
curl -fsS http://127.0.0.1:18842/bedside-api/status
printf '\n%s\n' "Loopback OK. Review TLS and Nginx separately. No public web configuration has been changed."
