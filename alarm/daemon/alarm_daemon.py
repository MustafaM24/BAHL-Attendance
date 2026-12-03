#!/usr/bin/env python3
"""LAN carrier monitor and narrowly scoped local alarm control API."""

from __future__ import annotations

import json
import math
import os
import shutil
import signal
import sqlite3
import struct
import subprocess
import threading
import time
import wave
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


INTERFACE = os.environ.get("ALARM_INTERFACE", "enp4s0")
ALLOWED_LOGIN = os.environ.get("ALLOWED_TAILSCALE_USER", "").strip().lower()
TARGET_USER = os.environ.get("ALARM_USER", "")
TARGET_UID = int(os.environ.get("ALARM_USER_UID", "1000"))
STATE_DIR = Path(os.environ.get("ALARM_STATE_DIR", "/var/lib/bahl-lan-alarm"))
DASHBOARD_DIR = Path(os.environ.get("ALARM_DASHBOARD_DIR", "/usr/local/share/bahl-lan-alarm/dashboard"))
WARNING_SECONDS = max(5, int(os.environ.get("ALARM_WARNING_SECONDS", "15")))
POLL_SECONDS = 0.5
FAILURE_POLLS = 4
RECOVERY_POLLS = 2


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AlarmController:
    def __init__(self) -> None:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        self.database_path = STATE_DIR / "events.db"
        self.warning_sound = STATE_DIR / "warning.wav"
        self.alarm_sound = STATE_DIR / "alarm.wav"
        self._generate_sounds()
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.audio_stop = threading.Event()
        self.audio_thread: threading.Thread | None = None
        self.audio_process: subprocess.Popen[bytes] | None = None
        self.inhibitor: subprocess.Popen[bytes] | None = None
        self.saved_volume: float | None = None
        self.saved_muted = False
        self.armed = True
        self.carrier = False
        self.seen_connected = False
        self.phase = "waiting"
        self.warning_deadline: float | None = None
        self.incident_started_at: str | None = None
        self.last_changed_at = utc_now()
        self.message = "Waiting for the first valid Ethernet connection."
        self.manual_test = False
        self.silenced = False
        self.failure_count = 0
        self.recovery_count = 0
        self._initialize_database()
        self.log_event("monitor_started", f"Monitoring {INTERFACE}")

    def _connect_db(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize_database(self) -> None:
        with self._connect_db() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    details TEXT NOT NULL
                )
                """
            )

    def log_event(self, event_type: str, details: str) -> None:
        with self._connect_db() as connection:
            connection.execute(
                "INSERT INTO events (timestamp, event_type, details) VALUES (?, ?, ?)",
                (utc_now(), event_type, details),
            )

    def recent_events(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect_db() as connection:
            rows = connection.execute(
                "SELECT id, timestamp, event_type, details FROM events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _carrier_present(self) -> bool:
        try:
            return Path(f"/sys/class/net/{INTERFACE}/carrier").read_text().strip() == "1"
        except OSError:
            return False

    def _set_phase(self, phase: str, message: str) -> None:
        if self.phase != phase or self.message != message:
            self.phase = phase
            self.message = message
            self.last_changed_at = utc_now()

    def _start_incident(self, manual: bool = False) -> None:
        if self.warning_deadline is not None or self.phase == "alarming":
            return
        self.manual_test = manual
        self.silenced = False
        self.incident_started_at = utc_now()
        self.warning_deadline = time.monotonic() + WARNING_SECONDS
        self._set_phase(
            "warning",
            f"{'Manual test' if manual else 'Ethernet disconnected'}. Alarm begins in {WARNING_SECONDS} seconds.",
        )
        self.log_event("manual_test_started" if manual else "lan_disconnected", self.message)
        self._start_inhibitor()
        self._play_warning()

    def _end_incident(self, reason: str) -> None:
        had_incident = self.warning_deadline is not None or self.phase in {"warning", "alarming", "silenced"}
        self.warning_deadline = None
        self.manual_test = False
        self.silenced = False
        self.incident_started_at = None
        self._stop_audio()
        self._stop_inhibitor()
        self._restore_volume()
        if had_incident:
            self.log_event(reason, f"Incident ended: {reason.replace('_', ' ')}")
        if not self.armed:
            self._set_phase("disarmed", "Monitoring is disarmed from the dashboard.")
        elif self.carrier:
            self._set_phase("connected", "Ethernet is connected and monitoring is armed.")
        else:
            self._set_phase("waiting", "Ethernet is offline; waiting for a valid connection before rearming detection.")

    def _begin_alarm(self) -> None:
        self.warning_deadline = None
        self._set_phase("alarming", "LAN alarm is sounding. Reconnect Ethernet or silence the incident.")
        self.log_event("alarm_started", self.message)
        self._set_volume_max()
        self._start_alarm_audio()

    def arm(self) -> None:
        with self.lock:
            self.armed = True
            self.log_event("system_armed", "Monitoring armed from dashboard")
            if self.carrier:
                self.seen_connected = True
                self._set_phase("connected", "Ethernet is connected and monitoring is armed.")
            elif self.seen_connected:
                self._start_incident()
            else:
                self._set_phase("waiting", "Armed; waiting for the first valid Ethernet connection.")

    def disarm(self) -> None:
        with self.lock:
            self.armed = False
            self.log_event("system_disarmed", "Monitoring disarmed from dashboard")
            self._end_incident("incident_disarmed")

    def silence(self) -> None:
        with self.lock:
            if self.phase not in {"warning", "alarming", "silenced"}:
                return
            self.silenced = True
            self.warning_deadline = None
            self._stop_audio()
            self._restore_volume()
            self._set_phase("silenced", "The current incident is silenced; sleep inhibition remains active.")
            self.log_event("incident_silenced", "Alarm silenced from dashboard")

    def trigger(self) -> None:
        with self.lock:
            if self.phase in {"warning", "alarming", "silenced"}:
                self._end_incident("test_restarted")
            self._start_incident(manual=True)

    def status(self) -> dict[str, Any]:
        with self.lock:
            countdown = 0
            if self.warning_deadline is not None:
                countdown = max(0, math.ceil(self.warning_deadline - time.monotonic()))
            return {
                "armed": self.armed,
                "carrier": self.carrier,
                "interface": INTERFACE,
                "phase": self.phase,
                "countdown": countdown,
                "incident_started_at": self.incident_started_at,
                "last_changed_at": self.last_changed_at,
                "message": self.message,
                "events": self.recent_events(),
            }

    def monitor(self) -> None:
        while not self.stop_event.wait(POLL_SECONDS):
            raw_carrier = self._carrier_present()
            with self.lock:
                if raw_carrier:
                    self.recovery_count += 1
                    self.failure_count = 0
                else:
                    self.failure_count += 1
                    self.recovery_count = 0

                stable_carrier = self.carrier
                if self.recovery_count >= RECOVERY_POLLS:
                    stable_carrier = True
                elif self.failure_count >= FAILURE_POLLS:
                    stable_carrier = False

                if stable_carrier != self.carrier:
                    self.carrier = stable_carrier
                    if stable_carrier:
                        self.seen_connected = True
                        self.log_event("lan_reconnected", f"Carrier restored on {INTERFACE}")
                        if not self.manual_test:
                            self._end_incident("lan_reconnected")
                        elif self.phase not in {"warning", "alarming", "silenced"}:
                            self._set_phase("connected", "Ethernet is connected and monitoring is armed.")
                    else:
                        if self.armed and self.seen_connected and not self.manual_test:
                            self._start_incident()
                        elif self.armed and not self.seen_connected:
                            self._set_phase("waiting", "Ethernet is offline; waiting for the first valid connection.")

                if self.warning_deadline is not None and time.monotonic() >= self.warning_deadline:
                    self._begin_alarm()

    def shutdown(self) -> None:
        with self.lock:
            self.stop_event.set()
            self._stop_audio()
            self._stop_inhibitor()
            self._restore_volume()
            self.log_event("monitor_stopped", "Alarm monitor stopped")

    def _run_user_command(self, args: list[str], *, capture: bool = False) -> subprocess.CompletedProcess[str]:
        if not TARGET_USER:
            raise RuntimeError("ALARM_USER is not configured")
        command = [
            "runuser", "-u", TARGET_USER, "--", "env",
            f"XDG_RUNTIME_DIR=/run/user/{TARGET_UID}",
            f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{TARGET_UID}/bus",
            *args,
        ]
        return subprocess.run(command, check=False, text=True, capture_output=capture, timeout=10)

    def _audio_player(self) -> str | None:
        if shutil.which("paplay"):
            return "paplay"
        if shutil.which("aplay"):
            return "aplay"
        return None

    def _play_file(self, path: Path) -> None:
        player = self._audio_player()
        if not player:
            self.log_event("audio_unavailable", "Install paplay or aplay to enable audible alerts")
            return
        command = [
            "runuser", "-u", TARGET_USER, "--", "env",
            f"XDG_RUNTIME_DIR=/run/user/{TARGET_UID}",
            f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{TARGET_UID}/bus",
            player, str(path),
        ]
        try:
            self.audio_process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.audio_process.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            if self.audio_process:
                self.audio_process.terminate()
        finally:
            self.audio_process = None

    def _play_warning(self) -> None:
        self._stop_audio()
        self.audio_stop.clear()

        def warning_worker() -> None:
            if shutil.which("spd-say"):
                self._run_user_command(["spd-say", "Warning. Ethernet disconnected. Alarm in fifteen seconds."])
            self._play_file(self.warning_sound)

        self.audio_thread = threading.Thread(target=warning_worker, daemon=True)
        self.audio_thread.start()

    def _start_alarm_audio(self) -> None:
        self._stop_audio()
        self.audio_stop.clear()

        def alarm_worker() -> None:
            while not self.audio_stop.is_set():
                self._play_file(self.alarm_sound)
                self.audio_stop.wait(0.25)

        self.audio_thread = threading.Thread(target=alarm_worker, daemon=True)
        self.audio_thread.start()

    def _stop_audio(self) -> None:
        self.audio_stop.set()
        if self.audio_process and self.audio_process.poll() is None:
            self.audio_process.terminate()
        if self.audio_thread and self.audio_thread.is_alive() and self.audio_thread is not threading.current_thread():
            self.audio_thread.join(timeout=2)
        self.audio_thread = None
        self.audio_process = None

    def _capture_volume(self) -> None:
        if self.saved_volume is not None or not shutil.which("wpctl"):
            return
        result = self._run_user_command(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], capture=True)
        parts = result.stdout.strip().split()
        try:
            self.saved_volume = float(parts[1])
            self.saved_muted = "[MUTED]" in result.stdout
        except (IndexError, ValueError):
            self.saved_volume = None

    def _set_volume_max(self) -> None:
        if not shutil.which("wpctl"):
            return
        self._capture_volume()
        self._run_user_command(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"])
        self._run_user_command(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "1.0"])

    def _restore_volume(self) -> None:
        if self.saved_volume is None or not shutil.which("wpctl"):
            return
        self._run_user_command(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", str(self.saved_volume)])
        self._run_user_command(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if self.saved_muted else "0"])
        self.saved_volume = None
        self.saved_muted = False

    def _start_inhibitor(self) -> None:
        if self.inhibitor and self.inhibitor.poll() is None:
            return
        try:
            self.inhibitor = subprocess.Popen(
                [
                    "systemd-inhibit",
                    "--what=sleep:handle-lid-switch",
                    "--who=BAHL-LAN-alarm",
                    "--why=Ethernet-disconnected",
                    "--mode=block",
                    "sleep", "infinity",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            self.log_event("inhibitor_failed", "Could not start systemd sleep inhibitor")

    def _stop_inhibitor(self) -> None:
        if self.inhibitor and self.inhibitor.poll() is None:
            self.inhibitor.terminate()
            try:
                self.inhibitor.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.inhibitor.kill()
        self.inhibitor = None

    def _generate_sounds(self) -> None:
        self._write_tone_file(self.warning_sound, [(880, 0.25), (0, 0.2), (880, 0.25), (0, 0.2), (660, 0.45)])
        self._write_tone_file(self.alarm_sound, [(950, 0.7), (650, 0.7), (1050, 0.7), (650, 0.7)])

    @staticmethod
    def _write_tone_file(path: Path, tones: list[tuple[int, float]]) -> None:
        sample_rate = 22050
        amplitude = 15000
        with wave.open(str(path), "w") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            for frequency, duration in tones:
                frames = int(sample_rate * duration)
                for index in range(frames):
                    value = 0 if frequency == 0 else int(amplitude * math.sin(2 * math.pi * frequency * index / sample_rate))
                    wav.writeframesraw(struct.pack("<h", value))


controller = AlarmController()


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "BAHLLANAlarm/1.0"

    def _authorized(self) -> bool:
        if not ALLOWED_LOGIN:
            return True
        return self.headers.get("Tailscale-User-Login", "").strip().lower() == ALLOWED_LOGIN

    def _security_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")

    def _json_response(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status.value)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _file_response(self, path: Path, content_type: str, *, head_only: bool = False) -> None:
        try:
            body = path.read_bytes()
        except OSError:
            self._json_response(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        self.send_response(HTTPStatus.OK.value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def _serve_get(self, *, head_only: bool = False) -> None:
        if not self._authorized():
            self._json_response(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
            return
        path = urlsplit(self.path).path
        if path == "/api/status":
            if head_only:
                self.send_response(HTTPStatus.METHOD_NOT_ALLOWED.value)
                self._security_headers()
                self.end_headers()
            else:
                self._json_response(HTTPStatus.OK, controller.status())
            return
        files = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/index.html": ("index.html", "text/html; charset=utf-8"),
            "/styles.css": ("styles.css", "text/css; charset=utf-8"),
            "/app.js": ("app.js", "text/javascript; charset=utf-8"),
        }
        asset = files.get(path)
        if asset:
            self._file_response(DASHBOARD_DIR / asset[0], asset[1], head_only=head_only)
            return
        self._json_response(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_GET(self) -> None:
        self._serve_get()

    def do_HEAD(self) -> None:
        self._serve_get(head_only=True)

    def do_POST(self) -> None:
        if not self._authorized():
            self._json_response(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
            return
        if urlsplit(self.path).path != "/api/control":
            self._json_response(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        if self.headers.get_content_type() != "application/json":
            self._json_response(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "JSON required"})
            return
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 4096)
            payload = json.loads(self.rfile.read(length) or b"{}")
            action = payload.get("action")
        except (ValueError, json.JSONDecodeError):
            self._json_response(HTTPStatus.BAD_REQUEST, {"error": "invalid JSON"})
            return
        actions = {
            "arm": controller.arm,
            "disarm": controller.disarm,
            "silence": controller.silence,
            "trigger": controller.trigger,
        }
        if action not in actions:
            self._json_response(HTTPStatus.BAD_REQUEST, {"error": "invalid action"})
            return
        actions[action]()
        self._json_response(HTTPStatus.OK, controller.status())

    def log_message(self, message: str, *args: object) -> None:
        print(f"{self.address_string()} - {message % args}", flush=True)


def main() -> None:
    monitor_thread = threading.Thread(target=controller.monitor, daemon=True)
    monitor_thread.start()
    server = ThreadingHTTPServer(("127.0.0.1", 8787), RequestHandler)

    def stop_handler(_signum: int, _frame: object) -> None:
        controller.shutdown()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)
    try:
        server.serve_forever()
    finally:
        controller.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
