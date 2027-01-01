"""The "How we can be wrong" table: numbers come from the claims registry, evidence links resolve, the BH line matches a recomputation."""
import json, math, pathlib, re, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import make_how_wrong as mhw
from hipparchus import calibration_floor, claims
from removed_docs import existed  # noqa: E402

R = pathlib.Path(__file__).resolve().parents[2]
DATA = json.loads((R / "frontend/src/howWrong.json").read_text())
REG = json.loads((R / "submission/FINAL_CLAIMS_AND_ASSETS.json").read_text())


def test_json_is_the_registry_rendering_and_every_number_is_a_claim():
    assert DATA == mhw.build(), "run backend/scripts/make_how_wrong.py --write"
    displays = {c["display"] for c in REG["claims"]}
    registry_text = json.dumps(REG)
    for r in DATA["rows"]:
        assert r["type"] in mhw.TYPES
        for k in ("problem", "why", "now", "next"):
            assert len(r[k].split()) <= 25, r[k]
            rest = r[k]
            for d in sorted(displays, key=len, reverse=True):
                rest = rest.replace(d, " ")
            for n in re.findall(r"\d+(?:\.\d+)?", rest):
                assert n in registry_text, f"number {n} in '{r[k]}' is not in the claims registry"


def test_evidence_links_resolve_and_the_text_is_easy_to_read():
    for r in DATA["rows"]:
        assert existed(r["evidence"]), r["evidence"]
    txt = " ".join(" ".join(v for k, v in r.items() if k != "evidence") for r in DATA["rows"]) + " " + DATA["intro"]
    words = re.findall(r"[A-Za-z0-9’']+", txt)
    sents = max(1, len(re.findall(r"[.!?]", txt)))
    syl = sum(max(1, len(re.findall(r"[aeiouy]+", w.lower()))) for w in words)
    assert 206.835 - 1.015 * len(words) / sents - 84.6 * syl / len(words) >= 60
    assert "SPHEREx is the core data" in DATA["intro"]


def test_bh_line_matches_a_recomputation_from_the_stored_pair_tables():
    fl = calibration_floor.load()
    for key, ev in (("rw_aur", "rw_aur_spherex-d1"), ("wise0855", "wise0855_spherex-d6"), ("barnard", "barnard_spherex-d6")):
        e = json.loads((R / f"submission/evidence/{ev}.json").read_text())
        sig = []
        for c in e.get("comparisons") or []:
            c = dict(c); calibration_floor.annotate(c, fl)
            if c.get("significance_with_floor") is not None:
                sig.append(c["significance_with_floor"])
        ps = sorted(math.erfc(abs(x) / math.sqrt(2)) for x in sig)
        flag = any(p * len(ps) <= 0.05 * (i + 1) * (1 + 1e-12) for i, p in enumerate(ps))
        want = "no pair to test" if not ps else f"{len(ps)} pairs: {'change flagged' if flag else 'no change flagged'}"
        assert DATA["bh"][key] == want
        # the same decision from the application code (frontend/src/bh.ts, run by node)
        out = subprocess.run(["node", "-e", f"import('{R}/frontend/src/bh.ts').then(m=>console.log(m.bhFlags({json.dumps(sig)})))"], capture_output=True, text=True, check=True).stdout.strip()
        assert (out == "true") == (flag and bool(ps)), key


def test_judge_mode_carries_the_section_and_the_secondary_check():
    site = (R / "docs/index.html").read_text()
    assert "id='wrong'" in site
    for v in DATA["bh"].values():
        assert v in site
