"""The one sentence that states the zero point run, built from submission/evidence/zero_point_run.json (EXPERIMENTAL). README, Judge Mode and the claims page use this text."""
import json
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parents[2] / "submission" / "evidence" / "zero_point_run.json"
FILES = EVIDENCE.with_name("zero_point_run_files.json")


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def sentence() -> str:
    d = json.loads(EVIDENCE.read_text())
    sel = json.loads(FILES.read_text())["selection"]["gaia"]
    g, m = d["bands"]["gaia"], d["bands"]["2mass"]
    det = m["detectors"]
    per = "; ".join(
        f"detector {k}: {v['n']:,} star-exposures, median ratio {v['median_ratio']:.3f}, scatter {_pct(v['relative_scatter'])}, "
        f"checks failed: {', '.join(c.split('_')[0] for c, ok in v['criteria'].items() if not ok) or 'none'}" for k, v in sorted(det.items()))
    verdicts = sorted({v["verdict"] for v in det.values()})
    return (f"Zero point, third attempt, pre-registered with larger cutouts (EXPERIMENTAL, [evidence](submission/evidence/zero_point_run.json)): "
            f"the Gaia band (0.75 to 0.90 µm) is {g['status']} because no sky region held 40 isolated reference stars (3 regions were needed; "
            f"{sel['candidate_regions_read']:,} candidate regions were read and the most stars in one was {sel['most_reference_stars_in_one_region']}); the 2MASS band (1.15 to 2.30 µm) was tested on {m['qualifying_regions']} fields "
            f"({m['n_star_exposures_snr10']:,} star-exposures at S/N 10 or more) and its verdict is {' and '.join(verdicts)}: {per}. "
            f"A1, A2 and A4 passed on both detectors; the pre-registered check A3 (the short and the long half of the wavelength range agree) failed on both, "
            f"so no zero point is established and no limiting magnitude is given.")
