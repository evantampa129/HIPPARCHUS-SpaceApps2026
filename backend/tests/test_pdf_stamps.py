"""Presentation-only PDFs carry no build timestamp."""
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAMP = re.compile(rb"/(?:CreationDate|ModDate)\s*\(D:")


def test_presentation_pdfs_have_no_build_timestamp():
    pdfs = {p: (ROOT / p).read_bytes() for p in ("docs/classroom.pdf", "docs/slides.pdf", "presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf")}
    with zipfile.ZipFile(ROOT / "docs" / "hipparchus_everything.zip") as z:
        pdfs.update({n: z.read(n) for n in z.namelist() if n.startswith("cases/") and n.endswith(".pdf")})
    assert len(pdfs) > 3
    assert [n for n, b in pdfs.items() if STAMP.search(b)] == []
