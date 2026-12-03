#!/usr/bin/env bash
set -euo pipefail

readonly SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly INSTALL_ROOT="/opt/bahl-lan-alarm/dashboard"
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

for command in python3 node npm systemctl tailscale; do
  if ! command -v "$command" >/dev/null 2>&1; then
    printf 'Required command is missing: %s\n' "$command" >&2
    exit 1
  fi
done

node_major="$(node -p 'Number(process.versions.node.split(".")[0])')"
node_minor="$(node -p 'Number(process.versions.node.split(".")[1])')"
if (( node_major < 16 || (node_major == 16 && node_minor < 13) )); then
  printf 'Node.js 16.13 or newer is required; found %s.\n' "$(node --version)" >&2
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
control_token="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
temporary_alarm_env="$(mktemp)"
temporary_dashboard_env="$(mktemp)"
trap 'rm -f -- "$temporary_alarm_env" "$temporary_dashboard_env"' EXIT
chmod 0600 "$temporary_alarm_env" "$temporary_dashboard_env"

printf 'ALARM_INTERFACE=%s\n' "$INTERFACE" >"$temporary_alarm_env"
printf 'ALARM_CONTROL_TOKEN=%s\n' "$control_token" >>"$temporary_alarm_env"
printf 'ALARM_USER=%s\n' "$target_user" >>"$temporary_alarm_env"
printf 'ALARM_USER_UID=%s\n' "$target_uid" >>"$temporary_alarm_env"
printf 'ALARM_WARNING_SECONDS=15\n' >>"$temporary_alarm_env"

printf 'ALARM_DAEMON_URL=http://127.0.0.1:8788\n' >"$temporary_dashboard_env"
printf 'ALARM_CONTROL_TOKEN=%s\n' "$control_token" >>"$temporary_dashboard_env"
printf 'ALLOWED_TAILSCALE_USER=%s\n' "$allowed_login" >>"$temporary_dashboard_env"

printf 'Installing dashboard source...\n'
sudo install -d -o "$target_user" -g "$target_group" -m 0755 "$INSTALL_ROOT"
sudo rm -rf "$INSTALL_ROOT/app" "$INSTALL_ROOT/components" "$INSTALL_ROOT/pages" "$INSTALL_ROOT/lib" "$INSTALL_ROOT/.next" "$INSTALL_ROOT/node_modules"
sudo cp -R "$SCRIPT_DIR/app" "$SCRIPT_DIR/components" "$SCRIPT_DIR/pages" "$SCRIPT_DIR/lib" "$INSTALL_ROOT/"
sudo install -o "$target_user" -g "$target_group" -m 0644 \
  "$SCRIPT_DIR/package.json" \
  "$SCRIPT_DIR/next.config.js" \
  "$SCRIPT_DIR/.babelrc" \
  "$SCRIPT_DIR/next-env.d.ts" \
  "$SCRIPT_DIR/tsconfig.json" \
  "$INSTALL_ROOT/"
sudo chown -R "$target_user:$target_group" "$INSTALL_ROOT"

printf 'Installing dashboard dependencies...\n'
sudo -u "$target_user" npm install --prefix "$INSTALL_ROOT" --no-fund
printf 'Building dashboard...\n'
sudo -u "$target_user" npm run build --prefix "$INSTALL_ROOT"

printf 'Installing alarm daemon and services...\n'
sudo install -d -m 0755 /usr/local/libexec /etc/bahl-lan-alarm /var/lib/bahl-lan-alarm
sudo install -m 0755 "$SCRIPT_DIR/daemon/alarm_daemon.py" /usr/local/libexec/bahl-lan-alarm-daemon
sudo install -o root -g "$target_group" -m 0640 "$temporary_alarm_env" /etc/bahl-lan-alarm/alarm.env
sudo install -o root -g "$target_group" -m 0640 "$temporary_dashboard_env" /etc/bahl-lan-alarm/dashboard.env
sudo install -m 0644 "$SCRIPT_DIR/systemd/bahl-lan-alarm-daemon.service" /etc/systemd/system/bahl-lan-alarm-daemon.service
sudo install -m 0644 "$SCRIPT_DIR/systemd/bahl-lan-alarm-dashboard@.service" /etc/systemd/system/bahl-lan-alarm-dashboard@.service
sudo systemctl daemon-reload
sudo systemctl enable --now bahl-lan-alarm-daemon.service "bahl-lan-alarm-dashboard@$target_user.service"

printf '\nLAN Guard installed.\n'
printf 'Dashboard is listening only on http://127.0.0.1:8787.\n'
printf 'To expose it privately through Tailscale, run:\n'
printf '  sudo tailscale serve --bg --https=443 http://127.0.0.1:8787\n'
printf 'Then run `tailscale serve status` to see the private HTTPS URL.\n'
