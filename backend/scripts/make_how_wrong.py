"""Write frontend/src/howWrong.json, the "How we can be wrong" table, with every number read from the claims registry.

    python scripts/make_how_wrong.py --write
A {claim.id} in a cell is replaced by that claim's display string; nothing else carries a number. Used by the app, Judge Mode and the report.
"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
TYPES = ("Fixed", "Improves with more data", "Limit of the instrument or data")
INTRO = "SPHEREx is the core data. Other surveys are used only to check it."
ROWS = [
    ("The error allowance rests on very few stars.", "The calibration floor uses {floor.n_control} control ratios, all from one field. A later EXPERIMENTAL run on further control stars measured {floor.control_pooled} (68% interval {floor.control_interval}), above the published central floor.", TYPES[1],
     "We show a central floor ({floor.central}) and a cautious one ({floor.conservative}). Thresholds stay frozen.", "More control stars from more SPHEREx fields.",
     "submission/evidence/floor_pair_table.json"),
    ("Our blind test (pre-registered, real data) failed.", "Only {blind.var_detected} variable had a valid pair. {blind.stable_flagged} quiet stars were flagged without a floor.", TYPES[1],
     "We published the failure as it was. Round 2 is pre-registered.", "Run round 2 on new data.", "submission/evidence/blind_test.json"),
    ("Many pairs give many chances for a false alarm.", "The false-alarm rate rises ({multi.any_pair_rate}) as pairs grow from 3 to 66.", TYPES[0],
     "Show details adds a Benjamini–Hochberg check beside the verdict. The verdict itself is unchanged.", "Use it as the main rule only if round 2 supports it.",
     "submission/evidence/multiplicity_by_pairs.json"),
    ("Bright stars saturate the detector.", "Bright red giants and Barnard's Star are too bright. {blind.var_refused} blind-test variables were refused.", TYPES[2],
     "We refuse them and say so. Refusing is the correct answer.", "Nothing to fix.", "submission/evidence/blind_test.json"),
    ("Our own control star moved.", "A comparison star in the same two RW Aur photos differs by about {rw_aur.control_deviation} ± {rw_aur.control_error}, so a calibration shift cannot be ruled out.", TYPES[1],
     "We call RW Aur \"Likely changed\", not confirmed, and say why. Thresholds stay frozen.", "More control stars from more SPHEREx fields.", "submission/evidence/rw_aur_spherex-d1.json"),
    ("A random sample mostly said we cannot tell.", "Of {random.sampled} stars drawn at random, {random.no_usable} had no usable epoch and only {random.valid_pairs} could be compared.", TYPES[1],
     "We say we cannot tell. This was a random sample, not a blind test.", "More epochs per star in the live mode.", "submission/evidence/random_search_summary.json"),
    ("Few photos of the same colour per star.", "Of {rw_aur.all_pairs} RW Aur pairs, only {rw_aur.valid_pairs} could be compared. {rw_aur.refused_pairs} were refused.", TYPES[1],
     "We keep only fair pairs and list every refusal with its reason.", "Each new SPHEREx release adds visits.", "submission/evidence/rw_aur_spherex-d1.json"),
    ("Crowded deep fields blur neighbours together.", "SPHEREx pixels are large. The floor flagged {deep.central_false} quiet stars in the deep fields.", TYPES[2],
     "We do not claim the floor holds there.", "Planned: measure with Gaia star positions.", "submission/evidence/deep_field_validation.json"),
    ("Method v2.1 did not beat the simple floor.", "It flagged {calib.v2_false} quiet stars and refused {calib.v2_refused}. A known SysRem defect also exists.", TYPES[1],
     "The simple floor stays the main answer. v2.1 is labelled experimental.", "A fix is planned. It needs a new name and a new test.", "submission/evidence/method_v2_validation.json"),
    ("WISE 0855 is very faint.", "It is detected in only {wise0855.detected_epochs} epochs, so its motion is uncertain.", TYPES[2],
     "Its motion fit is experimental and compared with the published value.", "More epochs would tighten it.", "submission/evidence/wise0855_position_check.json"),
    ("Automated checks found bugs in our app.", "Scripts click through the app in odd ways that people may not.", TYPES[0],
     "Each bug was fixed and its test kept. These runs are not user feedback.", "Real feedback once the form is live.", "docs/UI_CHECKS.md"),
    ("A quiet star was called Likely changed.", "WASP-18, a stable star, got that chip: {fainter.wasp18_flagged} of {fainter.wasp18_valid} pairs passed on photon noise, {fainter.wasp18_central} passed any floor.", TYPES[0],
     "Fixed: the chip now needs one pair to pass the central floor. WASP-18 now says No clear change. Thresholds stay frozen.", "Test the rule again in round 2.", "submission/evidence/fainter_stars.json"),
    ("The outside check of RW Aur is rough.", "ASAS-SN sees a different colour, and neighbours add {external.neighbour_percent} of the light in its aperture.", TYPES[2],
     "ASAS-SN saw RW Aur brighten the same way from September 2025 to September 2026 ({external.change_sep}); a re-run found nothing usable. Direction only.", "A colour closer to SPHEREx would help.", "submission/evidence/external_check_rw_aur.json"),
]

# Fill the "how this could be wrong" rows with the display values from the claims registry.
def build():
    reg = {c["id"]: c["display"] for c in json.loads((ROOT / "submission/FINAL_CLAIMS_AND_ASSETS.json").read_text())["claims"]}
    fill = lambda t: re.sub(r"\{([a-z0-9_.]+)\}", lambda m: str(reg[m.group(1)]), t)
    keys = ("problem", "why", "type", "now", "next", "evidence")
    rows = [dict(zip(keys, (fill(c) for c in r))) for r in ROWS]
    bh = {k: reg[f"bh.{k}"] for k in ("rw_aur", "wise0855", "barnard")}
    return {"title": "How we can be wrong, and what we did about it", "intro": INTRO, "types": list(TYPES), "rows": rows, "bh": bh}

if __name__ == "__main__":
    out = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--write" in sys.argv: (ROOT / "frontend/src/howWrong.json").write_text(out)
    else: print(out)
