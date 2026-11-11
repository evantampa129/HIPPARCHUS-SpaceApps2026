"""Fail-closed network guard for tests and probes.

install() replaces socket connection and name resolution so that ONLY loopback addresses can be reached. Every other attempt is recorded in
ATTEMPTS and refused with NetworkBlocked, an OSError, so application code treats it as "unreachable" instead of crashing. It performs no I/O itself."""

from __future__ import annotations

import ipaddress
import os
import socket

ATTEMPTS: list[str] = []
_ORIG = {}


class NetworkBlocked(OSError):
    pass


def _host(addr) -> str:
    return str(addr[0]) if isinstance(addr, (tuple, list)) and addr else str(addr)


def is_loopback(host: str) -> bool:
    if host in ("localhost", "localhost.localdomain", ""):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def install() -> None:
    if _ORIG:
        return
    _ORIG.update(connect=socket.socket.connect, connect_ex=socket.socket.connect_ex, create_connection=socket.create_connection, getaddrinfo=socket.getaddrinfo)

    def guard(host: str, what: str) -> None:
        if not is_loopback(host):
            ATTEMPTS.append(f"{what}:{host}")
            path = os.environ.get("NETWORK_GUARD_LOG")                    # optional: one line per refused attempt, written immediately
            if path:
                with open(path, "a") as f:
                    f.write(f"{what}:{host}\n")
            raise NetworkBlocked(f"external network access refused ({what} {host})")

    def connect(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            guard(_host(address), "connect")
        return _ORIG["connect"](self, address)

    def connect_ex(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            guard(_host(address), "connect_ex")
        return _ORIG["connect_ex"](self, address)

    def create_connection(address, *a, **k):
        guard(_host(address), "create_connection")
        return _ORIG["create_connection"](address, *a, **k)

    def getaddrinfo(host, *a, **k):
        guard(str(host), "getaddrinfo")
        return _ORIG["getaddrinfo"](host, *a, **k)

    socket.socket.connect, socket.socket.connect_ex = connect, connect_ex
    socket.create_connection, socket.getaddrinfo = create_connection, getaddrinfo


def uninstall() -> None:
    if not _ORIG:
        return
    socket.socket.connect, socket.socket.connect_ex = _ORIG["connect"], _ORIG["connect_ex"]
    socket.create_connection, socket.getaddrinfo = _ORIG["create_connection"], _ORIG["getaddrinfo"]
    _ORIG.clear()
