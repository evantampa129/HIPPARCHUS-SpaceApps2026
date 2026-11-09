"""Offline checks for the independent validation experiments."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

from hipparchus import motion

# Folder with the scripts under test.
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


# Import a script from the scripts folder by name.
def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_floor_matches_target_width_and_holds_out_entire_exposures():
    calibration = load("run_calibration_followup")
    fields = {f"target-{i}": [("a", "b", .1, .01, 1.)] * 3 for i in range(5)}
    floor = calibration.fit_floor(fields)
    assert abs(calibration.significance(fields["target-0"][0], floor) - calibration.NORMAL_MEDIAN_ABS) < 1e-9

    pair = {"a": "a", "b": "b", "flux_a": {"flux": 1.0, "flux_err": .01},
            "flux_b": {"flux": 1.1, "flux_err": .01}, "delta_flux": .1, "delta_flux_err": .015}
    manifest = {"scope": "synthetic inputs for split validation", "objects": [
        {"id": f"{split}-{i}", "split": split} for split in ("fit", "holdout") for i in range(5)
    ]}
    measurements = {
        o["id"]: {"archive_status": "live", "failed_downloads": [], "comparisons": [pair] * 3}
        for o in manifest["objects"]
    }
    result = calibration.report(manifest, measurements)
    assert result["status"] == "insufficient_independent_data"
    assert result["floor"] is None and result["shared_fit_holdout_exposures"] == ["a", "b"]


def test_track_false_alarm_uses_one_maximum_per_field():
    def track(visits, epochs, rms):
        return SimpleNamespace(n_visits=visits, n_epochs=epochs, fit=SimpleNamespace(rms_arcsec=rms))

    candidate = track(5, 10, .9)
    weak = track(4, 40, .1)
    strong = track(5, 10, .8)
    rank = motion.track_false_alarm([candidate], [[weak], [], [strong, strong]])[0]
    assert rank["control_exceedances"] == 1
    assert rank["p_field"] == .5
    assert not len(motion.visits([]))


def test_native_injection_pilot_runs_production_comparison_on_real_fixtures():
    pilot = load("reproduce_native_injections").reproduce()
    by_snr = {row["snr_injected"]: row for row in pilot["recovery"]}
    assert by_snr[5]["n"] > 0
    assert by_snr[12]["recovered_fraction"] > by_snr[3]["recovered_fraction"]


def test_stable_diagnostics_spectral_fit_recovers_a_power_law():
    import importlib.util

    import numpy as np
    path = Path(__file__).resolve().parents[1] / "scripts" / "diagnose_stable_false_alarms.py"
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("diag", path)
    diag = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(diag)
    lam = np.linspace(0.75, 1.1, 40)
    coef = diag.sed_fit(lam, 3.0 * lam ** -1.7)
    assert abs(coef[1] + 1.7) < 1e-9 and abs(coef[2]) < 1e-9
    assert np.allclose(diag.sed(coef, lam), 3.0 * lam ** -1.7)
    assert abs(diag.robust_sd(np.random.default_rng(1).normal(0, 0.02, 20000)) - 0.02) < 0.001


def test_wilson_interval_matches_reference_values():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from run_injection_completeness import wilson
    lo, hi = wilson(1, 633)
    assert abs(lo - 0.000279) < 1e-5 and abs(hi - 0.008894) < 1e-5
    assert wilson(0, 10)[0] == 0.0 and abs(wilson(10, 10)[1] - 1.0) < 1e-12


def _gate_rows(zs, err=1.0, scale=100.0):
    # We build rows whose formal significance equals each requested z.
    return [("a", "b", z * err, err, scale) for z in zs]


def test_coverage_gate_pass_and_failures():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from run_calibration_followup import coverage_gate
    good = [0.1, 0.4, 0.67, 0.9, 1.5, -0.3, -0.7, -1.2, 0.05, 2.0]
    ok = coverage_gate({f"s{i}": _gate_rows(good) for i in range(5)}, 0.0)
    assert ok["passed"] and abs(ok["median_abs_z"] - 0.685) < 1e-9
    low = coverage_gate({f"s{i}": _gate_rows([v / 3 for v in good]) for i in range(5)}, 0.0)
    assert not low["passed"] and low["median_abs_z"] < 0.55
    high = coverage_gate({f"s{i}": _gate_rows([v * 3 for v in good]) for i in range(5)}, 0.0)
    assert not high["passed"] and high["median_abs_z"] > 0.80
    tail = coverage_gate({f"s{i}": _gate_rows(good[:-1] + [6.0]) for i in range(5)}, 0.0)
    assert not tail["passed"] and tail["tail_rate"] == 0.1 and 0.55 <= tail["median_abs_z"] <= 0.80


def test_floor_scaling_matches_between_followup_and_benchmark():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from benchmark_stats import floor_sig_mean
    from run_calibration_followup import significance
    fa, fb, err, floor = 100.0, 103.0, 1.2, 0.02
    pair = {"delta_flux": fb - fa, "delta_flux_err": err, "flux_ratio": fb / fa, "significance": (fb - fa) / err}
    assert abs(floor_sig_mean(pair, floor) - significance(("a", "b", fb - fa, err, (fa + fb) / 2), floor)) < 1e-12
