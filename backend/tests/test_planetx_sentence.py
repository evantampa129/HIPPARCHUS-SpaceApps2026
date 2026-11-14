"""The one quantitative Planet X sentence: numbers recomputed here from the SIMULATED evidence, always labelled SIMULATED, never a real-sky limit."""
import json
import re
from pathlib import Path

from public_docs import readme_and_details

ROOT = Path(__file__).resolve().parents[2]
D = json.loads((ROOT / "submission" / "evidence" / "planetx_sensitivity_map.json").read_text())


# Flux levels of the stored sets, collected into half and full lists.
def _levels():
    half, full = [], []
    for st in ("U1", "U2"):
        fl = D["sets"][st]["flux_levels"]
        for sp in ("0.6", "1.0", "1.4"):
            g = D["sets"][st]["recovered_fraction_by_speed"][sp]
            half.append(min(f for f, x in zip(fl, g) if x >= 0.5))
            full.append(min(f for i, f in enumerate(fl) if all(x == 1.0 for x in g[i:])))
    return (min(half), max(half)), (min(full), max(full))


# The one-sentence paragraph of the text.
def _para(text):
    i = text.index("In one sentence (SIMULATED, one field).")
    return text[i:text.index("\n", i)]


def test_numbers_match_the_evidence_independently():
    (h0, h1), (f0, f1) = _levels()
    for path in ("README.md", "docs/index.html"):
        p = _para(readme_and_details() if path == "README.md" else (ROOT / path).read_text())
        assert f"from {h0:g} to {h1:g} times the single-frame flux error" in p, path
        assert f"from {f0:g} to {f1:g} times" in p, path
        lo, hi = D["motion_range"]["px_per_day"]
        assert f"at {lo:g} to {hi:g} pixels per day" in p, path


def test_always_labelled_simulated_and_never_a_sky_limit():
    for path in ("README.md", "docs/index.html"):
        p = _para(readme_and_details() if path == "README.md" else (ROOT / path).read_text())
        assert p.count("SIMULATED") >= 1 and "not a limit on the real sky" in p
        assert not re.search(r"\b(mag|magnitude limit|detection limit|detected a|found Planet)\b", p.replace("no magnitude", ""), flags=re.I), p
