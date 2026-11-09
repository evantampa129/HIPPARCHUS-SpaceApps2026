# Checks of the stored summary of the gallery runs: the byte cap and the verdict of each target.
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import summarise_gallery_targets as sg
R = pathlib.Path(__file__).resolve().parents[2]
S = json.loads((R / "submission/experiments/gallery_targets/summary.json").read_text())


def test_gallery_runs_are_recorded_within_the_cap_and_the_verdicts_follow_the_pipeline_numbers():
    assert 7 <= len(S["targets"]) <= 9 and S["total_bytes"] <= S["cap_bytes"] == 10 ** 9
    assert S["total_bytes"] == sum(t["bytes"] for t in S["targets"]) and "DR4" in S["note"]
    for t in S["targets"]:
        want = "We can't tell" if t["usable_epochs"] == 0 or t["comparable_pairs"] == 0 else ("Changed" if t["pairs_flagged_changed"] else "No clear change")
        assert t["verdict_class"] == want, t["id"]
        assert t["epoch_limit"] == 24 and t["cutouts"] <= 24
