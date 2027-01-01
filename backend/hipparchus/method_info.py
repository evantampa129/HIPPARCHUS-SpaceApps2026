"""The name and version of the PRIMARY method, the one whose results every published verdict uses (read-only constants; nothing is computed here).

The primary method is pair photometry: compare.py (compatibility gate, differential aperture photometry, DETECTION_SIGMA = 5), quality.py and pair_check.py (the pair rules),
pipeline.py (the run) and the calibration floors with the one display rule (calibration_floor.py, display_verdict.py). Until this constant it had no name of its own: the only
name in the code was ensemble_v2.METHOD_VERSION ("ensemble-v2.1"), which is the EXPERIMENTAL verdict and is never the primary one (docs/METHOD_V2.md).
"""

PRIMARY_METHOD_VERSION = "the frozen pair check"  # no version number: no name or version of the primary method exists in the evidence, the README or docs/METHOD*.md
EXPERIMENTAL_METHOD_VERSION = "ensemble-v2.1"  # shown only where an experimental v2.1 result is shown, always labelled EXPERIMENTAL
