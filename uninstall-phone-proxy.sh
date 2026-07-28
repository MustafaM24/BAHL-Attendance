#!/usr/bin/env bash
set -euo pipefail

sudo systemctl disable --now bahl-attendance-proxy.service 2>/dev/null || true
sudo rm -f \
  /etc/systemd/system/bahl-attendance-proxy.service \
  /usr/local/libexec/bahl-attendance-proxy \
  /etc/bahl-attendance/proxy.env
sudo systemctl daemon-reload

printf 'Removed the BAHL phone proxy and its proxy password.\n'

