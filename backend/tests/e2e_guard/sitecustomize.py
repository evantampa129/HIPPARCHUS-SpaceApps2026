"""Python-level outbound guard for the browser (E2E) suites: imported automatically at interpreter start when this directory is on PYTHONPATH.

With HIPPARCHUS_E2E_NET_GUARD=1 every connection attempt to a non-loopback address (and every name resolution of a non-loopback host) raises
NetworkBlocked and is appended to the file named by NETWORK_GUARD_LOG, so that a suite can prove afterwards that it made 0 outbound attempts.
Without the variable this module does nothing. If the guard cannot be installed the interpreter fails to start (fail closed)."""
import os
import sys

if os.environ.get("HIPPARCHUS_E2E_NET_GUARD") == "1":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # backend/tests, where network_guard.py lives
    import network_guard
    network_guard.install()
    if not network_guard._ORIG:
        raise SystemExit("E2E network guard did not install")
