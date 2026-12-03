#!/usr/bin/env bash
set -euo pipefail

readonly ADVERTISED_ROUTES="10.230.12.89/32,10.200.29.5/32,10.230.61.6/32,10.200.61.8/32,10.230.61.7/32,10.200.61.6/32,10.200.61.10/32,10.230.61.9/32,10.200.61.14/32,10.206.177.42/32,10.205.4.80/32,10.206.177.81/32,192.168.236.73/32"

if ! command -v systemctl >/dev/null 2>&1; then
  printf 'This installer requires a Linux distribution using systemd.\n' >&2
  exit 1
fi

if ! command -v tailscale >/dev/null 2>&1; then
  printf 'Tailscale is not installed. Install and authenticate it first.\n' >&2
  exit 1
fi

printf 'Enabling the Tailscale service...\n'
sudo systemctl enable --now tailscaled

if ! sudo tailscale status >/dev/null 2>&1; then
  printf 'Tailscale is not authenticated. Log in, then run this installer again.\n' >&2
  printf 'Interactive login: sudo tailscale up\n' >&2
  exit 1
fi

temporary_sysctl="$(mktemp)"
trap 'rm -f -- "$temporary_sysctl"' EXIT
printf 'net.ipv4.ip_forward = 1\n' >"$temporary_sysctl"

printf 'Enabling persistent IPv4 forwarding...\n'
sudo install -m 0644 "$temporary_sysctl" /etc/sysctl.d/99-bahl-tailscale.conf
sudo sysctl -p /etc/sysctl.d/99-bahl-tailscale.conf >/dev/null

printf 'Advertising the approved internal routes...\n'
sudo tailscale set --advertise-routes="$ADVERTISED_ROUTES"

printf '\nTailscale subnet-router configuration applied.\n'
printf 'No wake, sleep-inhibitor, browser, or notification services were installed.\n'
printf '\nApprove these routes for this device in the Tailscale Machines page:\n'
printf '%s\n' "$ADVERTISED_ROUTES" | tr ',' '\n'
