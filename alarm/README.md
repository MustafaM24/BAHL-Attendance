# LAN Guard

LAN Guard is a private Next.js dashboard and Linux service for monitoring the
wired Ethernet carrier on `enp4s0`.

When an armed system loses Ethernet after previously seeing a valid link, it:

1. records the disconnection;
2. plays a warning tone and optional spoken warning;
3. starts a 15-second countdown;
4. blocks sleep and lid-triggered suspend for the incident;
5. raises desktop audio to 100% when the alarm begins; and
6. repeats the alarm until Ethernet reconnects, or the incident is silenced
   or disarmed from the dashboard.

On reconnection it stops the sound immediately, removes the sleep inhibitor,
restores the previous volume, and records the recovery.

The dashboard supports arm, disarm, silence, manual alarm testing, live link
status, and an event log. Browser notifications are optional and work while
the dashboard remains open.

## Privacy and control boundaries

LAN Guard does not access the camera, take photographs, suppress hardware
indicators, disable hardware buttons, or execute arbitrary shell commands.
The dashboard is restricted to a configured Tailscale login, and the control
daemon listens only on localhost using a random bearer token.

## Requirements

- Linux with systemd
- Node.js 16.13.2 or newer and npm
- Internet access during installation so npm can download the pinned dashboard dependencies
- Python 3
- Tailscale connected to the same tailnet as the controlling phone
- `wpctl` for temporary volume adjustment
- `paplay` or `aplay` for audio
- Optional `spd-say` for the spoken warning

The dashboard is pinned to the last Next.js 12 maintenance line so it can run
on Node.js 16.13.2. Both Node.js 16 and Next.js 12 are end-of-life, so keep
this dashboard private behind Tailscale Serve and never expose it with Funnel
or directly to the internet.

On Ubuntu, the audio helpers are commonly provided by:

```bash
sudo apt install pipewire-bin pulseaudio-utils speech-dispatcher
```

## Install

From this directory:

```bash
chmod +x install.sh uninstall.sh
./install.sh
```

The installer asks for the Tailscale login allowed to control the dashboard.
Override the Ethernet interface when necessary:

```bash
ALARM_INTERFACE=enp4s0 ./install.sh
```

Expose the localhost dashboard privately through Tailscale:

```bash
sudo tailscale serve --bg --https=443 http://127.0.0.1:8787
tailscale serve status
```

Open the displayed `https://*.ts.net` URL on a phone connected to the same
tailnet. Do not use Tailscale Funnel; Funnel would make the dashboard public.

## Service checks

```bash
systemctl status bahl-lan-alarm-daemon.service
systemctl status "bahl-lan-alarm-dashboard@$USER.service"
journalctl -u bahl-lan-alarm-daemon.service
```

## Uninstall

```bash
./uninstall.sh
```

Logs are preserved by default. To delete them too:

```bash
PURGE_ALARM_LOGS=1 ./uninstall.sh
```

The uninstaller does not reset Tailscale Serve because other private services
may share its configuration. Review it separately with:

```bash
tailscale serve status
```
