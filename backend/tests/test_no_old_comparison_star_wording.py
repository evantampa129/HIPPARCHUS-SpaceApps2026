"""Audit 2026-12-16: no public file may say the comparison (control) star "also changed" or "also moved". The registry wording is: the comparison star differs by
about 14% ± 9%, so a calibration shift cannot be ruled out (claim rw_aur.control_deviation)."""
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = re.compile(r"(comparison|control)\s+star[^.]{0,80}?\balso\s+(changed|moved)\b", re.I | re.S)
TEXT = {".md", ".tex", ".html", ".tsx", ".ts", ".py", ".json", ".mjs", ".txt", ".bib"}
SELF = {"backend/tests/test_no_old_comparison_star_wording.py"}


# Names of all files tracked by git.
def _tracked() -> list[str]:
    return subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")


def test_no_tracked_text_file_says_the_comparison_star_also_changed():
    hits = []
    for rel in _tracked():
        p = ROOT / rel
        if not rel or rel in SELF or p.suffix.lower() not in TEXT or not p.is_file():
            continue
        text = p.read_text(errors="ignore")
        # The tests that assert the old wording is gone quote it inside a comment: those lines carry RULE CHANGE.
        for m in OLD.finditer(text):
            line = text[: m.start()].count("\n")
            if "RULE CHANGE" not in text.splitlines()[line]:
                hits.append(f"{rel}:{line + 1}")
    assert hits == [], hits


def test_no_tracked_pdf_says_it_either():
    exe = shutil.which("pdftotext")
    assert exe, "pdftotext is needed to read the PDFs (poppler-utils)"
    hits = []
    for rel in _tracked():
        if rel.lower().endswith(".pdf") and (ROOT / rel).is_file():
            out = subprocess.run([exe, str(ROOT / rel), "-"], capture_output=True, text=True).stdout
            if OLD.search(" ".join(out.split())):
                hits.append(rel)
    assert hits == [], hits
