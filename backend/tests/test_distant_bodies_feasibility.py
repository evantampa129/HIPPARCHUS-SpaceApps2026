"""Structure checks for the distant-bodies feasibility evidence (listings and ephemerides only)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "submission" / "evidence" / "distant_bodies_feasibility.json"
BODIES = ("Makemake", "Eris", "Haumea", "Sedna")
RELEASES = ("spherex_dr1", "spherex_qr3")


# Read the stored feasibility evidence file.
def load():
    return json.loads(EVIDENCE.read_text())


def test_top_level_structure():
    d = load()
    assert d["title"]
    assert d["label"] == "EXPERIMENTAL / feasibility, listings and ephemerides only"
    for key in ("method", "bodies", "spherex_depth", "assumptions", "unverified", "verdicts", "interpretation"):
        assert d[key], key
    assert set(d["bodies"]) == set(BODIES)


def test_no_cutouts_downloaded():
    d = load()
    assert d["no_cutouts_downloaded"] is True
    assert "no spherex cutout" in d["no_cutouts_note"].lower()
    assert "downloaded or opened" in d["no_cutouts_note"]


def test_each_body_has_counts_and_verdict():
    d = load()
    for name in BODIES:
        b = d["bodies"][name]
        assert b["verdict"] in {"yes", "no", "marginal"}
        assert d["verdicts"][name] == b["verdict"]
        assert b["verdict_reason"]
        for rel in RELEASES:
            n = b["exposure_counts_per_release"][rel]["images_covering_body"]
            assert isinstance(n, int) and n >= 0
        assert b["position_summary"]["ra_deg_range"] and b["position_summary"]["dec_deg_range"]
        assert b["n_sia_queries"] > 0


def test_citations_are_non_empty():
    d = load()
    depth = d["spherex_depth"]
    assert depth["citation"].strip() and depth["url"].startswith("https://") and depth["where"].strip()
    assert depth["ab_0.75_to_3.8_um"] and depth["ab_3.8_to_5_um"]
    assert d["solar_reference"]["citation"].strip() and d["solar_reference"]["url"].startswith("https://")
    for name in BODIES:
        br = d["bodies"][name]["brightness"]
        chk = br["v_cross_check_from_published_values"]
        assert chk["source"].strip() and chk["url"].startswith("https://") and chk["how"].strip()
        assert br["v_source"].strip()
        assert br["bands"]
        for band in br["bands"].values():
            assert band["arithmetic"].strip()
            assert band["cases"]["grey_x1"]["m_ab"] is not None


def test_claim_drift_report_states_what_the_evidence_says():
    d = load()
    n_ok, n_all = len(d["plausibly_detectable_bodies"]), len(d["bodies"])
    assert sorted(d["plausibly_detectable_bodies"]) == sorted(k for k, v in d["verdicts"].items() if v == "yes")
    tex = (ROOT / "report" / "HIPPARCHUS_AETHENOVA_FINAL.tex").read_text()
    assert f"{n_ok} of {n_all} distant bodies" in tex
    assert "nothing was detected" in tex
