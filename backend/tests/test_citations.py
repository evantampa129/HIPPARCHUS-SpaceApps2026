"""Corrections from the citation audit stay in place."""
import json
import re
from pathlib import Path

from public_docs import readme_and_details

ROOT = Path(__file__).resolve().parents[2]
read = lambda p: (ROOT / p).read_text()
REPORTS = ("report/HIPPARCHUS_AETHENOVA_FINAL.tex", "report/hipparchus_scientific_report.tex")


def test_the_dr4_release_paper_is_cited_by_its_arxiv_number():
    for p in ("report/references.bib",):
        assert "2612.06191" in read(p) and "in preparation" not in read(p) and '"in prep."' not in read(p)


def test_the_reports_cite_the_mission_paper_and_do_not_overstate_hipparchus():
    for p in REPORTS:
        t = read(p)
        assert r"SPHEREx \parencite{bock2026} observes" in t and "stars change and move" not in t


def test_cut_author_lists_say_and_others():
    for p in ("report/references.bib", "report/HIPPARCHUS_AETHENOVA_REFERENCES.bib"):
        t = read(p)
        for key in ("kerekes2010", "moeyens2021", "whidden2019"):
            assert re.search(r"author\s*=[^\n]*and others", t[t.index("{" + key + ","):]), (p, key)


def test_the_register_names_the_catalogues_and_both_nsf_awards():
    res = json.dumps(json.loads(read("submission/resources.json")))
    for doi in ("10.3847/1538-4365/abd805", "10.3847/1538-4365/abd107", "10.3847/1538-3881/ac66d2"):
        assert doi in res
    assert "NEOSSat" in res and "Acknowledgement (NEOSSat, CADC)" in readme_and_details()
    for p in ("README.md", "report/hipparchus_scientific_report.tex", "backend/scripts/make_external_check.py"):
        assert "AST-2407206" in (readme_and_details() if p == "README.md" else read(p)), p


def test_the_year_of_the_new_star_has_a_source():
    assert "mathshistory.st-andrews.ac.uk/BEA/hipparchus_bea.pdf" in read("frontend/src/story.ts")
