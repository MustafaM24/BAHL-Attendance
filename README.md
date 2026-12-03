# BAHL network access helpers

This repository contains an optional restricted HTTP CONNECT proxy for
reaching the BAHL attendance site through a Linux laptop on the office
network.

It does **not**:

- wake the laptop;
- prevent the laptop from sleeping;
- open a browser or attendance page;
- display notifications;
- store attendance credentials; or
- press **Time In** or **Time Out**.

The laptop must already be powered on, awake, and connected to the required
networks. Tailscale subnet-router configuration is managed by Tailscale and
the operating system. This repository can apply the required forwarding and
route advertisements after Tailscale has been installed and authenticated.

## Configure a Tailscale subnet router

Install Tailscale and join the laptop to the intended tailnet first. Then run:

```bash
chmod +x install.sh
./install.sh
```

The installer:

- enables the `tailscaled` system service;
- enables persistent IPv4 forwarding; and
- advertises the approved internal `/32` routes.

It does not install wake, keep-awake, browser-opening, or notification
automation. After it finishes, approve the advertised routes for the laptop
in the Tailscale Machines page.

The service formerly available at `192.168.236.5:8040` is now routed through:

```text
10.205.4.80:8040
```

## Remove automation installed by an older version

If an earlier version was installed on a laptop, remove its wake timers,
sleep inhibitor, automatic page launcher, and notifications once:

```bash
chmod +x remove-legacy-automation.sh
./remove-legacy-automation.sh
```

Verify that the old units are gone:

```bash
systemctl list-unit-files 'bahl-attendance*'
systemd-inhibit --list --no-pager | grep BAHL-attendance || true
```

The cleanup intentionally leaves Tailscale and the optional phone proxy
unchanged.

## Optional LAN disconnect alarm

The [`alarm`](./alarm) directory contains LAN Guard: a private zero-dependency
Python dashboard and Linux service that monitors the Ethernet carrier, gives a
15-second warning, sounds an alarm, records disconnect/reconnect events, and
temporarily blocks sleep during an incident. It can be controlled from a phone
through private Tailscale Serve access.

LAN Guard does not access the camera, suppress camera indicators, or
permanently disable hardware controls. See [`alarm/README.md`](./alarm/README.md)
for its requirements, installation commands, privacy boundaries, and service
checks.

## Optional same-network phone proxy

The proxy is only for a phone that can directly reach the laptop over the
office network. Do not install it when Tailscale subnet routing already
provides the required access.

The proxy:

- requires a separate, randomly generated proxy password;
- permits only `attendance.bank.alhabib.com:8080`;
- leaves the attendance connection HTTPS-encrypted between the phone and
  the bank server; and
- never reads or stores the bank User ID or password.

Install it with:

```bash
chmod +x install-phone-proxy.sh uninstall-phone-proxy.sh
./install-phone-proxy.sh
```

The installer prints the laptop IP address, proxy port, proxy username, and
a random proxy password. Save the password when it is displayed.

Configure the connected office Wi-Fi network on the phone with a manual HTTP
proxy:

- Hostname: the laptop IP printed by the installer
- Port: `8888`

Check proxy and attendance-server reachability at:

```text
http://LAPTOP_IP:8888/status
```

Then open:

<https://attendance.bank.alhabib.com:8080/attendance/>

Remove the manual proxy setting after use because this restricted proxy
blocks every other destination.

Check service status and logs:

```bash
systemctl status bahl-attendance-proxy.service
journalctl -u bahl-attendance-proxy.service
```

Uninstall the proxy with:

```bash
./uninstall-phone-proxy.sh
```
