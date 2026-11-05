"""Round A8, guard G4: scripts/live_smoke.py is read-only (GET only), has --help, and its verdict rule is the repository's own display rule. It is never run against the live Space by a test."""
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("live_smoke", ROOT / "backend" / "scripts" / "live_smoke.py")
live = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(live)


def test_help_works_without_network():
    out = subprocess.run([sys.executable, str(ROOT / "backend" / "scripts" / "live_smoke.py"), "--help"], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0 and "GET requests only" in out.stdout


def test_only_get_requests_are_made():
    src = (ROOT / "backend" / "scripts" / "live_smoke.py").read_text(encoding="utf-8")
    assert 'method="GET"' in src
    for bad in ('"POST"', '"PUT"', '"DELETE"', '"PATCH"', "data="):
        assert bad not in src


def test_verdict_rule_equals_the_display_rule():
    from hipparchus import display_verdict as dv

    pairs = [
        [],
        [{"changed": False}],
        [{"changed": True, "significance": 9, "significance_with_floor": 6, "significance_with_floor_conservative": 6, "control_check": "within_floor"}],
        [{"changed": True, "significance": 9, "significance_with_floor": 6, "significance_with_floor_conservative": 6, "control_check": "outside_floor"}],
        [{"changed": True, "significance": 9, "significance_with_floor": 6, "significance_with_floor_conservative": 2, "control_check": "within_floor"}],
    ]
    for p in pairs:
        assert live.run_verdict(p) == dv.run_verdict(p)
        if dv.run_verdict(p) == "likely":
            assert live.cautious(p) == (dv.likely_because(p) == "cautious")


def test_chip_and_word_agree_for_every_kind():
    for p in ([], [{"changed": False}], [{"changed": True, "significance": 9, "significance_with_floor": 6, "significance_with_floor_conservative": 6, "control_check": "outside_floor"}],
              [{"changed": True, "significance": 9, "significance_with_floor": 6, "significance_with_floor_conservative": 2, "control_check": "within_floor"}]):
        chip, word = live.chip_and_word(p)
        assert chip.rstrip(" ▲≈") == word
