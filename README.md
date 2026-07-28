# BAHL attendance reminder

This small Linux systemd service wakes a supported laptop from suspend and
keeps it awake while the screen remains locked during two daily access
windows:

- **08:30–09:30**
- **18:00–19:00**

It also opens the BAHL intranet attendance page in the logged-in desktop
session at **08:40** and displays a reminder:

<https://attendance.bank.alhabib.com:8080/attendance/>

It deliberately does not store a User ID or password and does not press
**Time In** or **Time Out**. The user remains responsible for unlocking the
laptop and confirming attendance.

## Requirements

- A Linux distribution using systemd
- `xdg-open` (normally provided by `xdg-utils`)
- An RTC/firmware combination that supports wake alarms
- The laptop connected to power and the bank network at the scheduled time
- A desktop browser configured as the default URL handler

The ten-minute head start lets the WLAN reconnect before the page is opened.
The timers work while the screen is locked. `WakeSystem=true` asks the
firmware to wake from supported suspend modes. They cannot start a laptop
that is fully powered off, and hibernation wake support varies by hardware.
Missed runs are not replayed later, so starting the laptop at noon will not
open a page that was scheduled for 08:40.

The network proxy or VPN service runs continuously. Outside the scheduled
windows it remains usable whenever the laptop happens to be awake; the
timers do not force the laptop to sleep when a window ends.

## Install

Download or copy this directory to the office laptop, open a terminal in it,
and run:

```bash
chmod +x install.sh uninstall.sh bin/bahl-attendance-open
./install.sh
```

The installer will ask for `sudo` because a system-level timer is needed to
wake a suspended machine.

## Verify

See the next scheduled run:

```bash
systemctl list-timers "bahl-attendance*@$USER.timer"
```

Test opening the page immediately:

```bash
sudo systemctl start "bahl-attendance@$USER.service"
```

Inspect logs:

```bash
journalctl -u "bahl-attendance@$USER.service"
```

For a realistic suspend test, first make sure unsaved work is closed:

```bash
sudo rtcwake -m mem -s 120
```

The laptop should wake again after two minutes. This verifies that the
hardware supports RTC wake before relying on the daily timer.

## Browser credentials

If company policy permits it, let the browser's built-in password manager
remember the User ID and password. This project never reads or stores them.
The final attendance action remains manual.

## Open the attendance site from a phone

The optional phone proxy lets a phone on the office network reach the
attendance server through the laptop. It is not an open Internet proxy:

- a separate, randomly generated proxy password is required;
- only `attendance.bank.alhabib.com:8080` is allowed;
- the attendance connection remains HTTPS-encrypted between the phone and
  the bank server;
- the bank User ID and password are never stored by the proxy.

This proxy is only the same-office-network alternative. Do not install it
when using the laptop as a Tailscale subnet router; the VPN route replaces
the proxy and can operate across other Wi-Fi networks or mobile data.

Install it on the laptop:

```bash
chmod +x install-phone-proxy.sh uninstall-phone-proxy.sh
./install-phone-proxy.sh
```

The installer prints the laptop IP address, proxy port, proxy username, and a
random proxy password. Save the password when it is displayed.

On the phone, edit the connected office Wi-Fi network and set its HTTP proxy
to **Manual**:

- Hostname: the laptop IP printed by the installer
- Port: `8888`

First open `http://LAPTOP_IP:8888/status` on the phone. It reports whether
the proxy is running and whether the laptop can reach the attendance server.
This status response contains no account information.

Then open:

<https://attendance.bank.alhabib.com:8080/attendance/>

The browser should ask for proxy credentials. Use the proxy username and
random password printed by the installer, then sign in to the actual
attendance page normally. Remove the manual Wi-Fi proxy setting when
finished, because this restricted proxy intentionally blocks every other
website.

Authenticated-proxy support differs between phone operating systems and
browsers. If the phone never asks for the proxy credentials, do not remove
authentication from the laptop proxy. Use a browser that supports
authenticated HTTP proxies or adapt the setup to an IT-approved VPN.

If the page does not connect, the office Wi-Fi may isolate devices or put
floors on separate VLANs. From another computer on the same phone Wi-Fi,
test:

```bash
nc -vz LAPTOP_IP 8888
```

Also check the laptop firewall. Do not expose port `8888` to the public
Internet.

Check proxy status and logs:

```bash
systemctl status bahl-attendance-proxy.service
journalctl -u bahl-attendance-proxy.service
```

Remove the proxy:

```bash
./uninstall-phone-proxy.sh
```

## Uninstall

From this directory, run:

```bash
./uninstall.sh
```
