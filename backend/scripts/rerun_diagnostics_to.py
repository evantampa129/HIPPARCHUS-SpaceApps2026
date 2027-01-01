"""Rerun the cache-based diagnostics into WORKDIR, so they can be compared with the published files."""
import json
import sys
from pathlib import Path

import audit_cadence
import audit_release_mixing
import diagnose_aperture_errors
import diagnose_field_sources
import diagnose_pixel_area

work = Path(sys.argv[1])
# We point each script's output at the work directory and run it the way its __main__ does.
for mod in (audit_cadence, diagnose_aperture_errors, diagnose_pixel_area):
    mod.OUT = work / mod.OUT.name
    mod.main()
audit_release_mixing.OUT = work / audit_release_mixing.OUT.name
audit_release_mixing.main()
res = json.loads(audit_release_mixing.OUT.read_text())
res["within_star_test"] = audit_release_mixing.stratified(n_perm=2000)
audit_release_mixing.OUT.write_text(json.dumps(res, indent=1) + "\n")
diagnose_field_sources.OUT = work / diagnose_field_sources.OUT.name
diagnose_field_sources.main()
diagnose_field_sources.add_h3()

# Outputs of the 24 Nov follow-ups. reprojection_bias.json runs compare() on every stable-star pair, so it
# exercises the stacked reprojection in the clean environment. The Gaia dataset is rebuilt from the retained
# raw catalogue answers (data/cache/gaia_fields), not from the network.
import subprocess

for script, args in (("diagnose_reprojection_bias.py", ["--output", str(work / "reprojection_bias.json")]),
                     ("build_gaia_field_star_dataset.py", ["--output", str(work / "field_star_gaia_dataset.json")])):
    subprocess.run([sys.executable, script, *args], check=True, cwd=Path(__file__).parent)
import diagnose_field_recentred
import diagnose_native_v2

diagnose_native_v2.OUT = work / diagnose_native_v2.OUT.name
diagnose_native_v2.main()
diagnose_field_recentred.OUT = work / diagnose_field_recentred.OUT.name
diagnose_field_recentred.main()
