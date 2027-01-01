# Tests for the outbound host allow-list: which names pass, and that install and uninstall are clean.
import socket

import pytest

from hipparchus import egress


# Take the allow-list off after each test so the next test starts unguarded.
@pytest.fixture(autouse=True)
def _restore():
    yield
    egress.uninstall()


def test_allowed_names_subdomains_and_loopback_only():
    h = egress.parse("IRSA.ipac.caltech.edu, cds.unistra.fr.")
    assert h == ("cds.unistra.fr", "irsa.ipac.caltech.edu")
    assert egress.allowed("irsa.ipac.caltech.edu", h) and egress.allowed("simbad.cds.unistra.fr", h)
    assert egress.allowed("127.0.0.1", h) and egress.allowed("localhost", h) and egress.allowed("::1", h)
    assert not egress.allowed("evil.example", h) and not egress.allowed("notirsa.ipac.caltech.edu.evil.example", h)
    assert not egress.allowed("xirsa.ipac.caltech.edu", h) and not egress.allowed("8.8.8.8", h)


def test_install_refuses_other_hosts_and_uninstall_restores():
    real = socket.getaddrinfo
    egress.install(egress.LIVE_HOSTS)
    with pytest.raises(egress.EgressRefused):
        socket.getaddrinfo("example.com", 443)
    assert socket.getaddrinfo("127.0.0.1", 80)
    egress.uninstall()
    assert socket.getaddrinfo is real


def test_live_hosts_are_the_archive_and_the_catalogues_only():
    assert "irsa.ipac.caltech.edu" in egress.LIVE_HOSTS and len(egress.LIVE_HOSTS) <= 8
