"""The Python-level outbound guard of the browser (E2E) suites (tests/e2e_guard/sitecustomize.py): it must REFUSE a deliberate outbound connection.

Every scenario is a child interpreter; the connection targets are reserved documentation addresses (RFC 5737), and the guard raises before any
socket call, so nothing leaves the machine. The one scenario WITHOUT the guard never connects: it only checks that the module did not load."""

import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
GUARD_DIR = BACKEND / "tests" / "e2e_guard"

CONNECT = r'''
import socket, sys, json
out = {}
for name, fn in {
    "create_connection": lambda: socket.create_connection(("192.0.2.1", 80), 1),
    "connect": lambda: socket.socket().connect(("198.51.100.7", 443)),
    "connect_ex": lambda: socket.socket().connect_ex(("203.0.113.9", 53)),
    "getaddrinfo": lambda: socket.getaddrinfo("example.org", 443),
    "ipv6": lambda: socket.socket(socket.AF_INET6).connect(("2001:db8::1", 443)),
}.items():
    try:
        fn(); out[name] = "CONNECTED"
    except OSError as e:
        out[name] = type(e).__name__
try:
    socket.create_connection(("127.0.0.1", 9), 1)
except ConnectionRefusedError:
    out["loopback"] = "allowed"                      # refused by the kernel (nothing listens), not by the guard
except OSError as e:
    out["loopback"] = type(e).__name__
print("RESULT" + json.dumps(out))
'''


# Run code in a child interpreter that has the network guard on its path, and return the finished process.
def run(code, extra_env, site_flag=False, log=None):
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    env = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{GUARD_DIR}:{site}", "PYTHONDONTWRITEBYTECODE": "1", **extra_env}
    if log:
        env["NETWORK_GUARD_LOG"] = str(log)
    # -S would skip sitecustomize; the child imports it explicitly (the same file the harness puts on PYTHONPATH) so this works under the -S test helper too
    args = [sys.executable] + ([] if site_flag else ["-S"]) + ["-c", ("import sitecustomize\n" if not site_flag else "") + code]
    return subprocess.run(args, capture_output=True, text=True, env=env, cwd=str(BACKEND), timeout=60)


def test_every_outbound_path_is_refused_and_logged_and_loopback_still_works(tmp_path):
    log = tmp_path / "g.log"
    r = run(CONNECT, {"HIPPARCHUS_E2E_NET_GUARD": "1"}, log=log)
    assert r.returncode == 0, r.stderr[-600:]
    import json
    out = json.loads(next(l for l in r.stdout.splitlines() if l.startswith("RESULT"))[6:])
    assert out == {"create_connection": "NetworkBlocked", "connect": "NetworkBlocked", "connect_ex": "NetworkBlocked", "getaddrinfo": "NetworkBlocked",
                   "ipv6": "NetworkBlocked", "loopback": "allowed"}
    logged = log.read_text().splitlines()
    assert any("192.0.2.1" in x for x in logged) and any("198.51.100.7" in x for x in logged) and any("example.org" in x for x in logged) and len(logged) == 5


def test_the_guard_loads_automatically_at_interpreter_start_when_site_is_enabled(tmp_path):
    if sys.flags.no_site:
        import pytest
        pytest.skip("this interpreter runs with -S; the automatic load is exercised by the E2E harness probe (netguard.e2e.mjs)")
    r = run("import sys; print('network_guard' in sys.modules)", {"HIPPARCHUS_E2E_NET_GUARD": "1"}, site_flag=True)
    assert r.stdout.strip() == "True", r.stderr[-400:]


def test_without_the_variable_the_module_does_nothing_and_nothing_connects():
    r = run("import sys; print('network_guard' in sys.modules)", {})
    assert r.stdout.strip() == "False"


def test_a_guard_that_cannot_install_fails_the_interpreter_start(tmp_path):
    # a stand-in network_guard that does not install: sitecustomize must refuse to continue (fail closed)
    fake = tmp_path / "fake"
    (fake / "tests").mkdir(parents=True)
    (fake / "tests" / "e2e_guard").mkdir()
    (fake / "tests" / "network_guard.py").write_text("_ORIG = {}\ndef install():\n    pass\n")
    (fake / "tests" / "e2e_guard" / "sitecustomize.py").write_text((GUARD_DIR / "sitecustomize.py").read_text())
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    env = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{fake / 'tests' / 'e2e_guard'}:{site}", "HIPPARCHUS_E2E_NET_GUARD": "1"}
    r = subprocess.run([sys.executable, "-S", "-c", "import sitecustomize"], capture_output=True, text=True, env=env, timeout=60)
    assert r.returncode != 0 and "did not install" in (r.stderr + r.stdout)
