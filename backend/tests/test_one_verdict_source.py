"""Items 1.1, 1.2, 1.3, 1.4 of the strict live check: every written output takes the verdict word and sentence from the one display rule of the app chip."""
import html as _html
import json
import re
from pathlib import Path

import pytest

from hipparchus import bundle, display_verdict as D, minireport, minireport_tex

ROOT = Path(__file__).resolve().parents[2]
FX = json.loads((ROOT / "frontend" / "tests" / "fixtures" / "verdict_rule_cases.json").read_text())
CASES = {"rw_aur": "rw_aur_spherex-d1.json", "barnard": "barnard_spherex-d6.json", "wise0855": "wise0855_spherex-d6.json"}


# The evidence of a stored case without its target block, the schema of a live result.
def _ev(case):
    return json.loads((bundle.EVIDENCE / CASES[case]).read_text())


# One pair that passes 5 sigma on photon noise and with the central floor, but not with the cautious floor, and has no comparison star.
def _central_only():
    ev = _ev("rw_aur")
    ev.pop("target")
    ev["ra"], ev["dec"] = 76.956, 30.401
    c = ev["comparisons"][0]
    c.update({"flux_ratio": 1.3, "delta_flux": 30.0, "delta_flux_err": 2.0, "significance": 15.0, "changed": True,
              "flux_a": {"flux": 100.0, "flux_err": 1.0}, "flux_b": {"flux": 130.0, "flux_err": 1.0}})
    c.pop("control_star", None)
    ev["comparisons"] = [c]
    return ev


def _flat(tex):
    return " ".join(re.sub(r"\\[a-zA-Z]+\*?|[{}$]", " ", tex).split())


def _chip_texts():
    src = (ROOT / "frontend" / "src" / "Chip.tsx").read_text()
    chips = dict(re.findall(r'(\w+): \{ text: "([^"]+)"', src))
    return chips, re.search(r'CAUTIOUS_CHIP = \{ text: "([^"]+)"', src).group(1)


def test_the_python_words_equal_the_chip_of_the_app():
    chips, cautious = _chip_texts()
    assert D.CHIP_WORDS == chips and D.CAUTIOUS_WORD == cautious == "Not confirmed"


def test_epsilon_indi_b_numbers_read_not_confirmed_in_every_output_word():
    pairs = FX["cases"][0]["pairs"]
    assert D.chip_word(pairs) == "Not confirmed" and D.report_word(pairs) == "Not confirmed"
    assert "not confirmed" in D.verdict_sentence(pairs)


@pytest.mark.parametrize("case", list(CASES))
def test_stored_cases_latex_and_html_carry_the_chip_word_and_sentence(case):
    pairs = minireport.annotated_pairs(_ev(case)["comparisons"])
    word, sentence = D.chip_word(pairs), D.verdict_sentence(pairs)
    tex, html = minireport_tex.render_tex(case), minireport.render_html(case)
    assert word in _flat(tex) and _html.escape(word) in html
    assert D.report_word(pairs) in _flat(tex)
    # the sentence is the same text in the HTML report (the LaTeX one sets the sigma in math mode)
    assert _html.escape(sentence) in html
    assert _flat(minireport_tex.esc(sentence)).replace(" ", "") in _flat(tex).replace(" ", "")


def test_central_floor_only_case_is_not_confirmed_in_latex_html_and_the_rule():
    ev = _central_only()
    pairs = minireport.annotated_pairs(ev["comparisons"])
    assert D.run_verdict(pairs) == "likely" and D.chip_word(pairs) == "Not confirmed"
    tex = minireport_tex.render_tex_live(ev)
    assert "Not confirmed" in tex and "Likely changed" not in tex
    assert "but none does with the cautious" in _flat(tex)


def test_live_report_says_not_a_published_result_and_how_many_exposures_the_archive_returned():
    ev = _central_only()
    ev["epoch_cap"] = {"used": 8, "available": 124}
    tex = minireport_tex.render_tex_live(ev)
    assert "The archive returned 124 exposures; this live quick look uses 8, the app's limit." in _flat(tex)
    assert "not a published result" in tex and "stored result" not in tex.lower()


def test_stored_report_says_it_is_the_stored_result_of_the_star_never_live():
    ev = _ev("rw_aur")
    ev.pop("target")
    ev["ra"], ev["dec"] = 76.956, 30.401
    ev["target_evidence"] = {"id": "r_dra", "name": "R Draconis"}
    tex = minireport_tex.render_tex_live(ev)
    assert "stored result of R Draconis" in tex
    assert "not a published result" not in tex and "live analysis" not in tex.lower() and "live quick look" not in tex


def test_an_uncapped_live_run_says_it_used_every_exposure_it_got():
    ev = _central_only()
    assert "uses all of them" in minireport_tex.exposure_provenance(ev)


def test_no_backend_output_calls_rw_aur_a_real_brightness_change():
    assert "real brightness change" not in bundle.CASES["rw_aur"]["title"]
    assert "real brightness change" not in minireport.render_html("rw_aur")
    assert "likely changed, not confirmed" in bundle.CASES["rw_aur"]["title"]


def test_wise_0855_reason_is_the_photon_noise_with_its_magnitude():
    pairs = minireport.annotated_pairs(_ev("wise0855")["comparisons"])
    s = D.verdict_sentence(pairs)
    assert "the difference is within the photon noise (±0.54 mag)" in s
    assert "calibration allow" not in s


@pytest.mark.parametrize("case", list(CASES))
def test_no_target_blames_the_calibration_when_photon_noise_alone_is_below_the_rule(case):
    pairs = minireport.annotated_pairs(_ev(case)["comparisons"])
    if D.run_verdict(pairs) == "notsig" and not any(p.get("changed") for p in pairs):
        assert "calibration" not in D.verdict_sentence(pairs)


def test_a_pair_that_reaches_the_rule_only_on_photon_noise_is_within_the_allowance():
    pairs = [{"changed": True, "significance": 9, "significance_with_floor": 3.0, "significance_with_floor_conservative": 1.0, "calibration_floor": 0.0234}]
    assert D.run_verdict(pairs) == "notsig"
    assert "within the calibration allowance" in D.verdict_sentence(pairs)


def test_evidence_json_download_carries_no_run_date(monkeypatch):
    from fastapi.testclient import TestClient
    from hipparchus import api
    ev = json.loads((bundle.EVIDENCE / CASES["rw_aur"]).read_text())
    ev["generated_at"] = "2020-01-01T00:00:00+00:00"
    monkeypatch.setattr(api, "_RESULTS", {"abc123": {"request": None, "full": ev, "public": ev, "expires_at": 1e18}})
    c = TestClient(api.app)
    assert "generated_at" not in c.get("/analysis/abc123/evidence.json").json()
    import io
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(c.get("/analysis/abc123/report.tex.zip").content))
    assert "generated_at" not in json.loads(z.read("evidence.json"))


def test_pdf_figure_axes_use_micro_sign_and_real_minus_and_displayed_numbers_use_the_minus_sign(monkeypatch):
    labels = []

    def grab(fig):
        labels.extend(a.get_ylabel() for a in fig.axes)
        import matplotlib.pyplot as plt
        plt.close(fig)
        return b"\x89PNG"
    monkeypatch.setattr(minireport, "_png", grab)
    minireport.figures("rw_aur")
    assert any("(µm)" in t for t in labels) and not any(" um)" in t for t in labels)
    assert minireport._f(-1.5) == "\u22121.50" and minireport._f(-3) == "\u22123"
    assert minireport_tex.num(-1.5) == "$-$1.50" and minireport_tex.num(-2.5e-7) .startswith("$-$")


@pytest.mark.parametrize("case", list(bundle.CASES))
def test_a_stored_report_never_says_live_even_when_its_evidence_records_the_live_run(case):
    from hipparchus.minireport_tex import render_tex
    tex = _flat(render_tex(case)).lower()
    html = minireport.render_html(case).lower()
    for t in (tex, html):
        assert "this live analysis" not in t and "live quick look" not in t and "this is a live result" not in t, case
    if bundle.CASES[case]["kind"] == "change":
        assert "stored result" in tex
