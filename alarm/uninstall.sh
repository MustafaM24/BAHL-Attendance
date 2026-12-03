#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -eq 0 ]]; then
  target_user="${SUDO_USER:-}"
else
  target_user="$USER"
fi

if [[ -z "$target_user" || "$target_user" == "root" ]]; then
  printf 'Run this uninstaller from the desktop user account, using sudo when prompted.\n' >&2
  exit 1
fi

sudo systemctl disable --now \
  "bahl-lan-alarm-dashboard@$target_user.service" \
  bahl-lan-alarm-daemon.service 2>/dev/null || true
sudo rm -f \
  /etc/systemd/system/bahl-lan-alarm-dashboard@.service \
  /etc/systemd/system/bahl-lan-alarm-daemon.service \
  /usr/local/libexec/bahl-lan-alarm-daemon \
  /etc/bahl-lan-alarm/alarm.env \
  /etc/bahl-lan-alarm/dashboard.env
sudo rm -rf /opt/bahl-lan-alarm/dashboard
sudo rm -rf /usr/local/share/bahl-lan-alarm
sudo systemctl daemon-reload
sudo systemctl reset-failed

if [[ "${PURGE_ALARM_LOGS:-0}" == "1" ]]; then
  sudo rm -rf /var/lib/bahl-lan-alarm
  printf 'Alarm logs were removed.\n'
else
  printf 'Alarm logs were preserved in /var/lib/bahl-lan-alarm.\n'
fi

printf 'LAN Guard removed. Tailscale Serve was not changed.\n'
