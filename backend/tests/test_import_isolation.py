# Tests that the contract package imports no engine, harness or network modules, by source audit and by a clean child process.
import os
import subprocess
import sys

from m3_contracts import common, scorer

SRC = sorted(common.PKG_DIR.glob("*.py"))
CODE = ("import sys, m3_contracts, m3_contracts.common, m3_contracts.constants, m3_contracts.generator, "
        "m3_contracts.adapter, m3_contracts.scorer, m3_contracts.telemetry, m3_contracts.gates, "
        "m3_contracts.contracts, m3_contracts.minischema\n"
        "bad = sorted(m for m in sys.modules if m.split('.')[0] in %r or m in %r)\n"
        "print('BAD=' + ','.join(bad))\n")


def test_contract_package_does_not_import_engine_harness_or_network_modules():
    forbidden = (common.ENGINE_PRIMITIVES | common.ENGINE_ENTRY_POINTS)
    assert len(SRC) == 10
    for path in SRC:
        findings = common.audit_source(path.read_text(encoding="utf-8"), forbidden_names=forbidden)
        # constants.py/common.py hold the forbidden NAMES as string data, never as identifiers or imports
        assert findings == [], (path.name, findings)


def test_runtime_import_graph_has_no_network_engine_or_harness_modules():
    # urllib.parse is pulled in by pathlib (string parsing only); the network halves of urllib are what is banned
    banned = sorted(common.NETWORK_MODULES - {"asyncio", "selectors", "urllib"}) + sorted(common.ENGINE_MODULE_LEAVES)
    exact = ("urllib.request", "urllib.error", "urllib.response", "urllib.robotparser")
    # We start the child inside backend/ (the directory that holds m3_contracts) because -S ignores site-packages and
    # the editable install, so the current directory is the only way the child can find the package.
    out = subprocess.run([sys.executable, "-S", "-c", CODE % (tuple(banned), exact)], capture_output=True, text=True,
                         env=dict(os.environ), cwd=str(common.PKG_DIR.parent), timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "BAD=", out.stdout


def test_scorer_interface_is_isolated_from_engine_and_harness():
    src = (common.PKG_DIR / "scorer.py").read_text(encoding="utf-8")
    assert common.audit_source(src, forbidden_names=scorer.SCORER_FORBIDDEN_NAMES) == []


def test_audit_catches_engine_and_network_imports_in_negative_controls():
    samples = ["import socket", "from urllib.request import urlopen", "import requests", "from harness import score_field",
              "import motion.linking", "from x import two_body_track", "y = synthetic_field", "import ssl, math",
              "__import__('socket')"]
    for s in samples:
        assert common.audit_source(s), s
    assert common.audit_source("import json\nfrom fractions import Fraction\n") == []


def test_no_adapter_generator_or_scorer_implementation_is_shipped():
    names = {p.name for p in common.PKG_DIR.rglob("*.py")}
    assert names == {"__init__.py", "adapter.py", "common.py", "constants.py", "contracts.py", "gates.py",
                     "generator.py", "minischema.py", "scorer.py", "telemetry.py"}
    # the stub adapter lives with the tests only
    assert not list(common.PKG_DIR.rglob("*stub*"))
