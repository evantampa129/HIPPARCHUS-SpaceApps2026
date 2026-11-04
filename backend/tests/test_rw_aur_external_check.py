import json, pathlib
R = pathlib.Path(__file__).resolve().parents[2]

def test_external_check_is_recorded_and_the_readme_matches():
    d = json.loads((R / "submission/evidence/rw_aur_external_check.json").read_text())
    assert d["source"] and d["retrieved"] and d["query"] and d["licence"]
    assert d["result"] in {"agrees in direction", "disagrees", "no overlapping data"}
    assert d["sentence"] in (R / "README.md").read_text()
