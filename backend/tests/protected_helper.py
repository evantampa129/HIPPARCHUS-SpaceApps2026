"""Real protected names for tests, read only from a local ignored file (never staged); tests skip when it is absent."""
from pathlib import Path

import pytest

_F = Path(__file__).with_name("protected_names.local.txt")
NAMES = [x.strip() for x in _F.read_text().split() if x.strip()] if _F.exists() else []
HAVE = len(NAMES) == 5
need_names = pytest.mark.skipif(not HAVE, reason="tests/protected_names.local.txt is not available")
# Placeholders keep parametrisation importable when the file is missing; the tests are then skipped.
PA, PB, PC, PD, PE = NAMES if HAVE else ["x1", "x2", "x3", "x4", "x5"]
