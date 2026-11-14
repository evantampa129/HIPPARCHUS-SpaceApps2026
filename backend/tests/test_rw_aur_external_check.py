"""The two RW Aur external-check files and every text that quotes them say the same thing (owner 2026-12-15, item 6)."""
import json, pathlib

from public_docs import readme_and_details
R = pathlib.Path(__file__).resolve().parents[2]
OLD = json.loads((R / "submission/evidence/external_check_rw_aur.json").read_text())      # ASAS-SN Sky Patrol V3
NEW = json.loads((R / "submission/evidence/rw_aur_external_check.json").read_text())      # combined statement
SENT = "An ASAS-SN check on 2026-12-07 found the same direction in the g band (about ×1.98 from September 2025 to September 2026, the dates of the largest SPHEREx pair, and about ×1.34 from September 2025 to March 2026); a re-run on 2026-12-15 found no usable rows (ZTF saturates on this star and the ASAS-SN catalogue list came back empty)."
# RULE CHANGE: the texts of the README, the app table and Judge Mode no longer carry the dates of the check (development dates are not published there);
# the frozen evidence file keeps its dated sentence, and the public texts say the same thing without the two dates.
PUBLIC = SENT.replace(" on 2026-12-07", "").replace(" on 2026-12-15", "")
# RULE CHANGE: the public texts say what each run actually was. The ASAS-SN Sky Patrol V3 check is the result; the later ZTF query and the older
# ASAS-SN client are attempts that found no usable rows, recorded as attempts and not as results (the frozen evidence file keeps its dated sentence, checked above).
PUBLIC = (PUBLIC.split("; a re-run found")[0]
          + "; two other attempts found no usable rows and are recorded only as attempts, not as results (a ZTF query, because RW Aur saturates ZTF, and the older ASAS-SN client, whose catalogue list came back empty).")


def test_the_two_files_agree_and_the_new_one_is_dated_and_sourced():
    assert NEW["source"] and NEW["retrieved"] and NEW["query"] if "query" in NEW else NEW["ztf_attempt"]["query"]
    assert OLD["primary"]["verdict"] == "consistent"
    assert NEW["result"] == "agrees in direction" and NEW["sentence"].startswith(SENT)
    assert "2026-12-15" in NEW["dated_note"] and "no overlapping data" in NEW["dated_note"]    # the first wording is explained, not erased
    assert NEW["ztf_attempt"]["rows_near_first_date"] == 0 and NEW["ztf_attempt"]["rows_near_second_date"] == 0
    assert {p["ground_direction"] for p in OLD["primary"]["pairs"].values()} == {"brighter"}


def test_every_text_says_the_same_and_none_says_nothing_was_found():
    for rel in ("README.md", "frontend/src/challenge.ts", "docs/index.html"):
        assert PUBLIC in (readme_and_details() if rel == "README.md" else (R / rel).read_text()), rel
    hw = json.loads((R / "frontend/src/howWrong.json").read_text())["rows"][-1]
    assert "same way" in hw["now"] and hw["evidence"] == "submission/evidence/external_check_rw_aur.json"
    for rel in ("README.md", "docs/index.html", "frontend/src/howWrong.json", "frontend/src/challenge.ts", "report/HIPPARCHUS_AETHENOVA_FINAL.tex", "docs/RESOURCES_AND_ATTRIBUTIONS.md"):
        text = (readme_and_details() if rel == "README.md" else (R / rel).read_text())
        assert "found no data for RW Aur" not in text and "no overlapping data" not in text.replace("'no overlapping data'", ""), rel
