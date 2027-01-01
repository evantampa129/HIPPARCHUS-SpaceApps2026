"""Every scene carries its label badges and a source line on every frame, and shows its key numbers."""

import importlib

import pytest
from manim import tempconfig

from hviz.style import LABELS, all_texts
from registry import SCENES

# Text that must be on screen at the end of each scene (spaces are dropped by Manim's Text).
MUST_SHOW = {
    "M01AncientSky": ["HISTORICAL ILLUSTRATION", "RA 76.956°"],
    "M02Filters": ["MODEL (top-hat / Gaussian surrogate)", "COMPATIBLE: compared", "INCOMPATIBLE: refused", "55.6%"],
    "M03Aperture": ["80.33 ± 0.40", "aperture r = 2 px", "4–7 px"],
    "M04EPSF": ["χ²_red = 12.9", "8/8 within 2%"],
    "M05Fingerprint": ["25/25", "19/25", "36/36", "rule-based labels, not probabilities"],
    "M06Kleopatra": ["residuals ×60 for display", "observed", "predicted", "fitted"],
    "M07ShiftStack": ["SIMULATED", "HIPPARCHUS has not found Planet X."],
    "M08Falsification": ["COMPARISON REFUSED", "LIKELY CHANGE", "NOT CONFIRMED", "0/58", "×2.56", "25.7σ with 2.3% floor", "6.1σ with 10.0% floor"],
    "M09CompatGraph": ["8 edges of 1540 pairs", "27 edges of 990 pairs"],
    "M10SpectralTime": ["never a coadd"],
    "M11ChangeReal": ["IS THIS CHANGE REAL?", "difference: later − earlier", "ratio ×2.56", "83.22 → 212.93",
                      "flagged pixels: INVALID"],
    "M12WCS": ["RA 76.956°, Dec +30.401°", "RA---TAN-SIP", "(x, y) → (RA, Dec)", "RA (°, east ←)"],
    "M13Uncertainty": ["6.1σ", "floor 10.0%", "statistical σ = √(0.47² + 0.58²) = 0.74", "175σ statistical"],
    "M14BarnardRefusal": ["COMPARISON REFUSED", "usable: 0/58", "OVERFLOW", "56/58", "INVALID", "saturates"],
    "M16EpsIndBayes": ["EXPERIMENTAL", "ln B = 56.7", "ln B = 41.7", "ln B = 15.0"],
    "M17InjectionRecovery": ["SIMULATED", "S/N 1", "S/N 20", "14%", "100%"],
    "M18ForcedPhotometry": ["EXPERIMENTAL", "45/52", "15/55", "33/44", "R Draconis"],
    "M19RegistrationDiagnostic": ["EXPERIMENTAL", "0.07", "0.08", "0.22", "0.07–0.22 px", "9 stars", "46 stars"],
    "M20ProperMotion": ["EXPERIMENTAL", "10.29 ± 0.26", "Gaia DR3: 10.39", "-0.4σ", "46 of 58"],
    "M15Identity": ["HIPPARCHUS", "THE UNIVERSE IS NEVER STILL.", "AETHENOVA", "OBSERVE", "VERIFY", "CHALLENGE",
                    "EXPLAIN"],
}


def squash(s):
    return "".join(s.split())


@pytest.mark.parametrize("mod,cls", SCENES)
def test_scene_labels_and_numbers(mod, cls):
    with tempconfig({"dry_run": True, "quality": "low_quality", "disable_caching": True, "verbosity": "ERROR"}):
        Scene = getattr(importlib.import_module(mod), cls)
        s = Scene()
        s.render()
    assert Scene.LABELS and all(l in LABELS for l in Scene.LABELS)
    # The chrome is a foreground mobject added in setup(), so it is on every frame.
    assert s.chrome in s.foreground_mobjects
    chrome_text = [squash(t) for t in all_texts([s.chrome])]
    for l in Scene.LABELS:
        assert squash(l) in chrome_text
    assert squash(Scene.SOURCE) in chrome_text and "HIPPARCHUS" in Scene.SOURCE
    shown = "\n".join(all_texts(s.mobjects + s.foreground_mobjects))
    for want in MUST_SHOW[cls]:
        assert squash(want) in shown, f"{cls}: {want!r} not on screen"
