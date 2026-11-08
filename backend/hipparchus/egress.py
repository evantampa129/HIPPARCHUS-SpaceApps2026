"""Outbound host allowlist for a live public deployment (defence in depth, application level).

Pipeline stage: EXPLAIN (protection of the public demo).
Inputs : HIPPARCHUS_EGRESS_ALLOW, a comma-separated list of host names (a name also allows its sub-domains).
Outputs: socket.getaddrinfo refuses every other host name with EgressRefused (a subclass of OSError), so a bug or a crafted
         request cannot make the server talk to anything but the archive and the catalogue services.

This is a guard inside the Python process, not a firewall: it does not stop code that connects to a bare IP address, or a
second process. Where the platform offers an egress firewall, use that too. Loopback is always allowed (the health check,
the proxy). Off unless HIPPARCHUS_EGRESS_ALLOW is set.
"""
from __future__ import annotations

import ipaddress
import socket

# What a live analysis reads: the IRSA archive (SPHEREx cutouts and listings) and the CDS/IDIA/CfA catalogue mirrors.
LIVE_HOSTS = ("irsa.ipac.caltech.edu", "vizier.cfa.harvard.edu", "vizier.idia.ac.za", "cds.unistra.fr", "simbad.cds.unistra.fr",
              "simbad.cfa.harvard.edu", "simbad.idia.ac.za", "ws.cadc-ccda.hia-iha.nrc-cnrc.gc.ca")

_original = None


# Raised when a program tries to open a connection to a host that is not allowed.
class EgressRefused(OSError):
    pass


# Turns a comma-separated host list into a sorted tuple of lower-case names.
def parse(spec: str) -> tuple[str, ...]:
    return tuple(sorted({h.strip().lower().rstrip(".") for h in spec.split(",") if h.strip()}))


# True if the host is on the allowed list; a missing host is let through.
def allowed(host, hosts) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "ignore")
    h = str(host).strip().lower().rstrip(".")
    if h in ("", "localhost"):
        return True
    try:
        return ipaddress.ip_address(h.strip("[]")).is_loopback
    except ValueError:
        pass
    return any(h == a or h.endswith("." + a) for a in hosts)


def install(hosts) -> None:
    """Wrap socket.getaddrinfo once; calling it again replaces the allowlist."""
    global _original
    hosts = tuple(hosts)
    if _original is None:
        _original = socket.getaddrinfo

    # Replacement for the name lookup that refuses hosts outside the list.
    def guarded(host, *a, **k):
        if not allowed(host, hosts):
            raise EgressRefused(f"outbound connection to {host!r} refused: not in HIPPARCHUS_EGRESS_ALLOW")
        return _original(host, *a, **k)

    socket.getaddrinfo = guarded


# Puts the original name lookup back.
def uninstall() -> None:
    global _original
    if _original is not None:
        socket.getaddrinfo = _original
        _original = None
