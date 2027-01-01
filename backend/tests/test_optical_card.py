"""The R Draconis optical card: labelled EXPERIMENTAL, with the ASAS-SN acknowledgement of the RW Aurigae card, and the stored evidence file stays as it is."""
import json

from fastapi.testclient import TestClient

from hipparchus import api

client = TestClient(api.app)


def test_the_optical_card_is_experimental_and_carries_the_asassn_acknowledgement():
    j = client.get("/optical_check/r_dra").json()
    assert j["label"] == "EXPERIMENTAL"
    rw = json.loads(api.RW_AUR_EXTERNAL.read_text())["acknowledgement"]
    assert j["acknowledgement"] == rw and "ASAS-SN" in rw and "Shappee" in rw
    assert "17295172" in j["source"] and "g band" in j["source"], "the card states its source: ASAS-SN Sky Patrol V3, the star id and the band"
    assert j["n_clean_dates"] == 21 and j["n_clean_measurements"] == 93


def test_the_stored_evidence_file_itself_has_no_added_fields():
    stored = json.loads(api.RDRA_OPTICAL.read_text())
    assert "label" not in stored and "acknowledgement" not in stored, "the frozen file is not edited; the labels are added when it is served"
