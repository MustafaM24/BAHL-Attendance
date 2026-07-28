#!/usr/bin/env python3
"""A minimal authenticated CONNECT proxy restricted to the attendance host."""

from __future__ import annotations

import base64
import hmac
import os
import selectors
import socket
import socketserver
from http import HTTPStatus
from urllib.parse import urlsplit


LISTEN_HOST = os.environ.get("BAHL_PROXY_LISTEN", "0.0.0.0")
LISTEN_PORT = int(os.environ.get("BAHL_PROXY_PORT", "8888"))
TARGET_HOST = "attendance.bank.alhabib.com"
TARGET_PORT = 8080
PROXY_USER = os.environ["BAHL_PROXY_USER"]
PROXY_PASSWORD = os.environ["BAHL_PROXY_PASSWORD"]
MAX_HEADER_BYTES = 64 * 1024
BUFFER_SIZE = 64 * 1024
IDLE_TIMEOUT_SECONDS = 15 * 60


def response(status: HTTPStatus, body: str = "") -> bytes:
    encoded = body.encode("utf-8")
    extra = ""
    if status == HTTPStatus.PROXY_AUTHENTICATION_REQUIRED:
        extra = 'Proxy-Authenticate: Basic realm="BAHL attendance"\r\n'
    return (
        f"HTTP/1.1 {status.value} {status.phrase}\r\n"
        f"{extra}"
        "Connection: close\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        f"Content-Length: {len(encoded)}\r\n"
        "\r\n"
    ).encode("ascii") + encoded


def read_headers(sock: socket.socket) -> tuple[str, dict[str, str]]:
    data = bytearray()
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("client disconnected")
        data.extend(chunk)
        if len(data) > MAX_HEADER_BYTES:
            raise ValueError("request headers are too large")

    header_block = bytes(data).split(b"\r\n\r\n", 1)[0]
    lines = header_block.decode("iso-8859-1").split("\r\n")
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            name, value = line.split(":", 1)
            headers[name.strip().lower()] = value.strip()
    return lines[0], headers


def authenticated(headers: dict[str, str]) -> bool:
    value = headers.get("proxy-authorization", "")
    if not value.lower().startswith("basic "):
        return False
    try:
        supplied = base64.b64decode(value[6:].strip(), validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return False
    expected = f"{PROXY_USER}:{PROXY_PASSWORD}"
    return hmac.compare_digest(supplied, expected)


def relay(client: socket.socket, upstream: socket.socket) -> None:
    selector = selectors.DefaultSelector()
    selector.register(client, selectors.EVENT_READ, upstream)
    selector.register(upstream, selectors.EVENT_READ, client)
    try:
        while True:
            events = selector.select(timeout=IDLE_TIMEOUT_SECONDS)
            if not events:
                return
            for key, _ in events:
                source = key.fileobj
                destination = key.data
                payload = source.recv(BUFFER_SIZE)
                if not payload:
                    return
                destination.sendall(payload)
    finally:
        selector.close()


class ProxyHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        self.request.settimeout(30)
        try:
            request_line, headers = read_headers(self.request)
            parts = request_line.split()
            if len(parts) != 3:
                self.request.sendall(
                    response(HTTPStatus.BAD_REQUEST, "Invalid proxy request.\n")
                )
                return

            method, target, _ = parts
            if method.upper() == "GET" and urlsplit(target).path == "/status":
                try:
                    with socket.create_connection((TARGET_HOST, TARGET_PORT), timeout=5):
                        message = "Proxy is running and the attendance server is reachable.\n"
                except OSError:
                    message = (
                        "Proxy is running, but the attendance server is not reachable "
                        "from the laptop.\n"
                    )
                self.request.sendall(response(HTTPStatus.OK, message))
                return

            if method.upper() != "CONNECT":
                self.request.sendall(
                    response(
                        HTTPStatus.METHOD_NOT_ALLOWED,
                        "This proxy only supports HTTPS CONNECT requests.\n",
                    )
                )
                return

            if not authenticated(headers):
                self.request.sendall(
                    response(
                        HTTPStatus.PROXY_AUTHENTICATION_REQUIRED,
                        "Proxy username and password required.\n",
                    )
                )
                return

            host, separator, port_text = target.rpartition(":")
            if (
                not separator
                or host.lower().rstrip(".") != TARGET_HOST
                or not port_text.isdigit()
                or int(port_text) != TARGET_PORT
            ):
                self.request.sendall(
                    response(
                        HTTPStatus.FORBIDDEN,
                        f"Only {TARGET_HOST}:{TARGET_PORT} is allowed.\n",
                    )
                )
                return

            with socket.create_connection((TARGET_HOST, TARGET_PORT), timeout=15) as upstream:
                self.request.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                self.request.settimeout(None)
                upstream.settimeout(None)
                relay(self.request, upstream)
        except (ConnectionError, OSError, ValueError):
            try:
                self.request.sendall(
                    response(HTTPStatus.BAD_GATEWAY, "Unable to reach attendance server.\n")
                )
            except OSError:
                pass


class ThreadingProxy(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with ThreadingProxy((LISTEN_HOST, LISTEN_PORT), ProxyHandler) as server:
        server.serve_forever()
