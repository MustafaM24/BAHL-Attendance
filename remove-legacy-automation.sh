#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -eq 0 ]]; then
  target_user="${SUDO_USER:-}"
else
  target_user="$USER"
fi

if [[ -z "$target_user" || "$target_user" == "root" ]]; then
  printf 'Run this cleanup from the desktop user account, using sudo when prompted.\n' >&2
  exit 1
fi

printf 'Removing legacy wake, keep-awake, page-launch, and notification automation...\n'

sudo systemctl disable --now \
  "bahl-attendance@$target_user.timer" \
  "bahl-attendance-wake@$target_user.timer" \
  bahl-attendance-always-awake.service 2>/dev/null || true

sudo rm -f \
  /etc/systemd/system/bahl-attendance@.service \
  /etc/systemd/system/bahl-attendance@.timer \
  /etc/systemd/system/bahl-attendance-always-awake.service \
  /etc/systemd/system/bahl-attendance-wake@.service \
  /etc/systemd/system/bahl-attendance-wake@.timer \
  /usr/local/bin/bahl-attendance-open

sudo systemctl daemon-reload
sudo systemctl reset-failed

printf 'Legacy attendance automation removed.\n'
printf 'Tailscale and the optional phone proxy were not changed.\n'
