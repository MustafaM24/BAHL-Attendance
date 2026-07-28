#!/usr/bin/env bash
set -euo pipefail

readonly SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly PROXY_SOURCE="$SCRIPT_DIR/proxy/attendance_proxy.py"
readonly SERVICE_SOURCE="$SCRIPT_DIR/systemd/bahl-attendance-proxy.service"
readonly PROXY_PORT="8888"

if ! command -v python3 >/dev/null 2>&1; then
  printf 'Python 3 is required but is not installed.\n' >&2
  exit 1
fi

for source_file in "$PROXY_SOURCE" "$SERVICE_SOURCE"; do
  if [[ ! -f "$source_file" ]]; then
    printf 'Required file is missing: %s\n' "$source_file" >&2
    exit 1
  fi
done

proxy_password="$(
  python3 -c 'import secrets; print(secrets.token_urlsafe(18))'
)"
temporary_config="$(mktemp)"
trap 'rm -f -- "$temporary_config"' EXIT
chmod 0600 "$temporary_config"
printf 'BAHL_PROXY_USER=attendance\nBAHL_PROXY_PASSWORD=%s\nBAHL_PROXY_PORT=%s\n' \
  "$proxy_password" "$PROXY_PORT" >"$temporary_config"

sudo install -d -m 0755 /usr/local/libexec
sudo install -d -m 0755 /etc/bahl-attendance
sudo install -m 0755 "$PROXY_SOURCE" /usr/local/libexec/bahl-attendance-proxy
sudo install -m 0600 "$temporary_config" /etc/bahl-attendance/proxy.env
sudo install -m 0644 "$SERVICE_SOURCE" /etc/systemd/system/bahl-attendance-proxy.service
sudo systemctl daemon-reload
sudo systemctl enable --now bahl-attendance-proxy.service

laptop_addresses="$(hostname -I 2>/dev/null | xargs || true)"

printf '\nPhone proxy installed and running.\n'
printf 'Laptop IP address(es): %s\n' "${laptop_addresses:-check with: hostname -I}"
printf 'Proxy port: %s\n' "$PROXY_PORT"
printf 'Proxy username: attendance\n'
printf 'Proxy password: %s\n' "$proxy_password"
printf '\nSave that proxy password now; it is intentionally shown only once.\n'
printf 'Then follow the phone setup in README.md.\n'

