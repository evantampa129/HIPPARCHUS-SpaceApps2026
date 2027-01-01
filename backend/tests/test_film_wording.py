"""The film scenes say what the evidence says: the M13 formula uses the operand it computes with, M08 does not claim support,
and no caption stays up over another target."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCENES = ROOT / "visualizations" / "manim" / "scenes"


def test_m13_formula_shows_the_floor_on_the_later_flux():
    s = (SCENES / "m13_uncertainty.py").read_text()
    assert '{floor * n["fb"]:.2f}²) = {s_tot:.2f}' in s and 'floor * n["fa"]' not in s


def test_m08_calls_the_change_likely_and_not_confirmed():
    s = (SCENES / "m08_falsification.py").read_text()
    assert "LIKELY CHANGE,\\nNOT CONFIRMED" in s and "SUPPORTED CHANGE" not in s


def test_the_rw_aur_caption_ends_before_the_barnard_shot():
    captions = (ROOT / "video" / "remotion" / "src" / "captions.ts").read_text()
    end = int(re.search(r"endMs: (\d+), text: \"RW Aurigae: only 8 of 1,540", captions).group(1))
    film = (ROOT / "video" / "remotion" / "src" / "hipparchus.tsx").read_text()
    app = int(re.search(r"app: (\d+)", film).group(1))
    lens = [int(x) for x in re.search(r"<SceneAction lens=\{\[([\d, ]+)\]\}", film).group(1).split(",")]
    assert end <= (app + sum(lens[:3])) / 30 * 1000
