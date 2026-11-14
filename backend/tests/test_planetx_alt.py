"""The alternative text of the sensitivity map is the one built from the map's own numbers."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_planetx_map as mpm

MAP = json.loads((ROOT / "submission/evidence/planetx_sensitivity_map.json").read_text())


def test_alt_text_comes_from_the_map_and_is_what_the_app_shows():
    assert MAP["alt_text"] == mpm.alt_text(MAP)
    assert f'alt="{MAP["alt_text"]}"' in (ROOT / "frontend/src/App.tsx").read_text()
    assert "95 to 100% at 6" in MAP["alt_text"] and "21 to 48" not in MAP["alt_text"]
