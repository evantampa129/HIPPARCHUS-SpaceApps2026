"""CLAIMS.md is the generated table of public numbers, and a headline number of the README without a row fails the build."""
import re
import sys
from pathlib import Path

from hipparchus import claims

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_claims_md  # noqa: E402

from public_docs import readme_and_details

README = readme_and_details()

# Numbers in the headline text that are not results: counts of stored items named in the same sentence, or the 5 sigma rule itself.
# Each entry says why; a new unexplained number is a failure, not an addition to this list.
NOT_A_RESULT = {
    "5": "the 5 sigma rule (a frozen threshold)",
    "3": "three targets / three results (a count of the targets)",
    "2025": "a year: the date of the SPHEREx epoch group, not a result",
    "2026": "a year: the date of the SPHEREx epoch group, not a result",
}


def _numbers(text):
    """Result-like numbers: x.xx times, sigma values, percentages, and integers of two or more digits (commas allowed)."""
    out = set()
    for m in re.finditer(r"×\s?(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s?σ|(\d+(?:\.\d+)?)\s?%|(?<![\w.])(\d{1,3}(?:,\d{3})+|\d{2,})(?![\w.%σ])", text):
        out.add(next(g for g in m.groups() if g).replace(",", ""))
    return out


# Collect the numbers quoted in the README proof and results sections, leaving out names that only contain digits.
def _headline():
    proof = README.split("## Proof")[1].split("## Try it")[0]
    results = README.split("## Results")[1].split("results_at_a_glance")[0]
    text = proof + "\n" + results
    text = re.sub(r"WISE 0855(-0714)?", "WISE", text)               # a name, not a number
    return re.sub(r"\((\d+)\) (Kleopatra|Tamriko|Eros)|\((\d+)\)", " asteroid ", text)  # asteroid designations, e.g. (216) Kleopatra


# Numbers that the claims registry has registered for display.
def _registered():
    return set().union(*[_numbers(c["display"] + " ") | {n for n in re.findall(r"\d+(?:\.\d+)?", c["display"].replace(",", ""))} for c in claims.build()["claims"]])


def test_claims_md_is_the_generated_file():
    assert (ROOT / "CLAIMS.md").read_text() == make_claims_md.render()


def test_every_claim_says_which_field_it_is_read_from():
    ids = {c["id"] for c in claims.build()["claims"]}
    assert ids == set(claims.FIELDS), ids ^ set(claims.FIELDS)


def test_every_headline_number_of_the_readme_has_a_row():
    known = _registered() | {n for n in NOT_A_RESULT}
    missing = sorted(n for n in _numbers(_headline()) if n not in known)
    assert not missing, f"README headline numbers with no row in the claims registry (add a claim to hipparchus/claims.py): {missing}"


def test_the_check_would_catch_a_new_number():
    assert "777" in _numbers("a new result of 777 pairs") and "777" not in _registered()
    assert "12.3" in _numbers("up to 12.3σ") and "12.3" not in _registered()
