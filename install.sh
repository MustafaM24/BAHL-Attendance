#!/usr/bin/env bash
set -euo pipefail

readonly SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly SERVICE_SOURCE="$SCRIPT_DIR/systemd/bahl-attendance@.service"
readonly TIMER_SOURCE="$SCRIPT_DIR/systemd/bahl-attendance@.timer"
readonly WAKE_SERVICE_SOURCE="$SCRIPT_DIR/systemd/bahl-attendance-wake@.service"
readonly WAKE_TIMER_SOURCE="$SCRIPT_DIR/systemd/bahl-attendance-wake@.timer"
readonly LAUNCHER_SOURCE="$SCRIPT_DIR/bin/bahl-attendance-open"

if [[ "${EUID}" -eq 0 ]]; then
  target_user="${SUDO_USER:-}"
else
  target_user="$USER"
fi

if [[ -z "$target_user" || "$target_user" == "root" ]]; then
  printf 'Run this installer from the desktop user account, using sudo when prompted.\n' >&2
  exit 1
fi

for source_file in \
  "$SERVICE_SOURCE" \
  "$TIMER_SOURCE" \
  "$WAKE_SERVICE_SOURCE" \
  "$WAKE_TIMER_SOURCE" \
  "$LAUNCHER_SOURCE"; do
  if [[ ! -f "$source_file" ]]; then
    printf 'Required file is missing: %s\n' "$source_file" >&2
    exit 1
  fi
done

if ! command -v systemctl >/dev/null 2>&1; then
  printf 'This installer requires a Linux distribution using systemd.\n' >&2
  exit 1
fi

printf 'Installing the attendance reminder for user %s...\n' "$target_user"
sudo install -m 0755 "$LAUNCHER_SOURCE" /usr/local/bin/bahl-attendance-open
sudo install -m 0644 "$SERVICE_SOURCE" /etc/systemd/system/bahl-attendance@.service
sudo install -m 0644 "$TIMER_SOURCE" /etc/systemd/system/bahl-attendance@.timer
sudo install -m 0644 "$WAKE_SERVICE_SOURCE" /etc/systemd/system/bahl-attendance-wake@.service
sudo install -m 0644 "$WAKE_TIMER_SOURCE" /etc/systemd/system/bahl-attendance-wake@.timer
sudo systemctl daemon-reload
sudo systemctl enable --now \
  "bahl-attendance-wake@$target_user.timer" \
  "bahl-attendance@$target_user.timer"

printf '\nInstalled successfully.\n'
printf 'The laptop will stay awake 08:30-09:30 and 18:00-19:00 daily.\n'
printf 'The attendance page will open on the laptop at 08:40.\n'
printf 'Check the schedule with:\n'
printf '  systemctl list-timers "bahl-attendance*@%s.timer"\n' "$target_user"
printf 'Test it now with:\n'
printf '  sudo systemctl start "bahl-attendance@%s.service"\n' "$target_user"
