"""Compare a reproduction run with the published outputs.

Tolerances (fixed before the first clean run):
* deterministic offline statistics (same inputs, same seeds): relative 1e-9,
  absolute 1e-12, so only floating-point noise across library builds is allowed;
* integer counts: exact.
A mismatch prints FAIL with the key path; the exit code is the number of failures.
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Folder of the reproduction run, given as the first argument; each published file is paired with its rerun copy.
work = Path(sys.argv[1])
NAMES = ["stats.json", "release_mixing.json", "aperture_error_blank_sky.json", "pixel_area_native.json",
         "field_source_diagnosis.json", "cadence_audit.json", "reprojection_bias.json", "native_photometry_v2.json",
         "field_recentred.json", "field_star_gaia_dataset.json"]
PAIRS = [(ROOT / "submission" / "benchmark" / n, work / n) for n in NAMES]
fails = 0
checked = 0


# Walk two JSON values together and count mismatches; floats use the tolerances above, everything else must match exactly.
def cmp(a, b, path):
    global fails, checked
    if isinstance(a, dict):
        for k in a:
            if k in ("generated_at", "runtime_s"):
                continue
            if k not in b:
                print("FAIL missing", path + "." + k); fails += 1; continue
            cmp(a[k], b[k], path + "." + k)
    elif isinstance(a, list):
        if len(a) != len(b):
            print("FAIL length", path); fails += 1; return
        for i, (x, y) in enumerate(zip(a, b)):
            cmp(x, y, f"{path}[{i}]")
    elif isinstance(a, float) or isinstance(b, float):
        checked += 1
        if not (a == b or (math.isnan(a) and math.isnan(b)) or math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)):
            print("FAIL value", path, a, b); fails += 1
    else:
        checked += 1
        if a != b:
            print("FAIL value", path, a, b); fails += 1


# Compare each published output with its rerun copy.
for pub, new in PAIRS:
    if not new.exists():
        # A missing output is a failure: a check that did not run must not look like a pass.
        print("FAIL not produced", new.name); fails += 1
        continue
    cmp(json.loads(pub.read_text()), json.loads(new.read_text()), pub.name)
print(f"checked {checked} values, {fails} mismatches")
sys.exit(min(fails, 100))
