#!/usr/bin/env bash
set -euo pipefail

readonly SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly INTERFACE="${ALARM_INTERFACE:-enp4s0}"

if [[ "${EUID}" -eq 0 ]]; then
  target_user="${SUDO_USER:-}"
else
  target_user="$USER"
fi

if [[ -z "$target_user" || "$target_user" == "root" ]]; then
  printf 'Run this installer from the desktop user account, using sudo when prompted.\n' >&2
  exit 1
fi

for command in python3 systemctl tailscale; do
  if ! command -v "$command" >/dev/null 2>&1; then
    printf 'Required command is missing: %s\n' "$command" >&2
    exit 1
  fi
done

if ! python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 10))'; then
  printf 'Python 3.10 or newer is required; found %s.\n' "$(python3 --version)" >&2
  exit 1
fi

if [[ ! -e "/sys/class/net/$INTERFACE" ]]; then
  printf 'Network interface does not exist: %s\n' "$INTERFACE" >&2
  printf 'Available interfaces:\n' >&2
  find /sys/class/net -mindepth 1 -maxdepth 1 -printf '  %f\n' >&2
  exit 1
fi

if ! sudo tailscale status >/dev/null 2>&1; then
  printf 'Tailscale must be connected before installing the dashboard.\n' >&2
  exit 1
fi

allowed_login="${ALLOWED_TAILSCALE_USER:-}"
if [[ -z "$allowed_login" ]]; then
  read -r -p 'Tailscale login allowed to control the dashboard (email): ' allowed_login
fi
if [[ ! "$allowed_login" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$ ]]; then
  printf 'Enter a valid Tailscale login email with no spaces.\n' >&2
  exit 1
fi

target_uid="$(id -u "$target_user")"
target_group="$(id -gn "$target_user")"
temporary_alarm_env="$(mktemp)"
trap 'rm -f -- "$temporary_alarm_env"' EXIT
chmod 0600 "$temporary_alarm_env"

printf 'ALARM_INTERFACE=%s\n' "$INTERFACE" >"$temporary_alarm_env"
printf 'ALARM_USER=%s\n' "$target_user" >>"$temporary_alarm_env"
printf 'ALARM_USER_UID=%s\n' "$target_uid" >>"$temporary_alarm_env"
printf 'ALARM_WARNING_SECONDS=15\n' >>"$temporary_alarm_env"
printf 'ALLOWED_TAILSCALE_USER=%s\n' "$allowed_login" >>"$temporary_alarm_env"

printf 'Installing alarm daemon and dashboard...\n'
sudo systemctl disable --now "bahl-lan-alarm-dashboard@$target_user.service" 2>/dev/null || true
sudo rm -f /etc/systemd/system/bahl-lan-alarm-dashboard@.service /etc/bahl-lan-alarm/dashboard.env
sudo rm -rf /opt/bahl-lan-alarm/dashboard
sudo install -d -m 0755 /usr/local/libexec /usr/local/share/bahl-lan-alarm/dashboard /etc/bahl-lan-alarm /var/lib/bahl-lan-alarm
sudo install -m 0755 "$SCRIPT_DIR/daemon/alarm_daemon.py" /usr/local/libexec/bahl-lan-alarm-daemon
sudo install -m 0644 "$SCRIPT_DIR/dashboard/index.html" "$SCRIPT_DIR/dashboard/styles.css" "$SCRIPT_DIR/dashboard/app.js" /usr/local/share/bahl-lan-alarm/dashboard/
sudo install -o root -g "$target_group" -m 0640 "$temporary_alarm_env" /etc/bahl-lan-alarm/alarm.env
sudo install -m 0644 "$SCRIPT_DIR/systemd/bahl-lan-alarm-daemon.service" /etc/systemd/system/bahl-lan-alarm-daemon.service
sudo systemctl daemon-reload
sudo systemctl enable bahl-lan-alarm-daemon.service
sudo systemctl restart bahl-lan-alarm-daemon.service

printf '\nLAN Guard installed.\n'
printf 'Dashboard is listening only on http://127.0.0.1:8787.\n'
printf 'To expose it privately through Tailscale, run:\n'
printf '  sudo tailscale serve --bg --https=443 http://127.0.0.1:8787\n'
printf 'Then run `tailscale serve status` to see the private HTTPS URL.\n'
