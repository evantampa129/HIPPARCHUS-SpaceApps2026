"""Judge Mode "Download everything (zip)" (owner 2026-12-15, Group 3): the zip holds the report, the slides, the film, a one-page PDF for each of the three cases and the evidence
files; its README.txt lists every file with its sha256 and each checksum matches; the Judge Mode page links it and shows its size."""
import hashlib
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ZIP = ROOT / "docs" / "hipparchus_everything.zip"


def test_zip_contents_and_checksums():
    assert ZIP.exists(), "run backend/scripts/make_judge_site.py (it builds the zip)"
    with zipfile.ZipFile(ZIP) as z:
        names = set(z.namelist())
        for need in ("README.txt", "report.pdf", "slides.pdf", "film/hipparchus_aethenova_29s.mp4",
                     "cases/rw_aur_one_page.pdf", "cases/wise0855_one_page.pdf", "cases/barnard_one_page.pdf",
                     "evidence/rw_aur_spherex-d1.json", "evidence/barnard_spherex-d6.json", "evidence/wise0855_spherex-d6.json", "evidence/blind_test.json"):
            assert need in names, need
        listed = dict((m.group(2), m.group(1)) for m in re.finditer(r"^([0-9a-f]{64})  (\S+)$", z.read("README.txt").decode(), re.M))
        assert set(listed) == names - {"README.txt"}, "the README lists exactly the other files"
        for n, h in listed.items():
            assert hashlib.sha256(z.read(n)).hexdigest() == h, f"checksum differs: {n}"
        assert z.read("report.pdf") == (ROOT / "report" / "HIPPARCHUS_AETHENOVA_FINAL.pdf").read_bytes(), "the report in the zip is the committed one"
        assert z.read("slides.pdf") == (ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pdf").read_bytes()
        for n in names:
            if n.startswith("cases/"):
                assert z.read(n)[:5] == b"%PDF-" and len(re.findall(rb"/Type\s*/Page[^s]", z.read(n))) == 1, f"{n} is one page"


def test_judge_page_links_the_zip_with_its_size():
    page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    m = re.search(r"id='download-all' href='hipparchus_everything.zip'[^>]*>⬇ Download everything \(zip, ([0-9.]+) MB\)", page)
    assert m, "the Judge Mode page links the zip and shows its size"
    assert abs(float(m.group(1)) - ZIP.stat().st_size / 1e6) < 0.6
