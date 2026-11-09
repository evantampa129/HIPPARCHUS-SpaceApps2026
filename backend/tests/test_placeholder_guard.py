"""No placeholder in a public file outside an allow-list, and no report number used by two documents.

Public files: the README, REPRODUCE, CHANGELOG, citation files, docs, the reports and their bibliographies, the deployment files and the portal texts.
OWNER-TO-FILL is allowed only where the owner still has to decide a value (release date, publication); every other marker is refused everywhere."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ("README.md", "REPRODUCE.md", "CHANGELOG.md", "CITATION.cff", ".zenodo.json", "docs/", "report/", "deploy/", "submission/portal_texts.md", "space/")
TEXT = (".md", ".tex", ".bib", ".cff", ".json", ".html", ".txt", ".yml", ".yaml", ".sh", "Dockerfile.live", ".example")
SKIP_PARTS = ("report/LIVE_QA_RAW_",)   # the raw observation log is kept exactly as recorded
OWNER_ALLOWED = {".zenodo.json", "CITATION.cff", "CHANGELOG.md"}
ALWAYS = ("SPACE-REVISION", "TODO")
UNVERIFIED_WHERE = (".tex", ".bib", "README.md", "REPRODUCE.md")   # a status word elsewhere (a data field, a test) is a different thing


# Tracked public text files that the placeholder check covers.
def _files():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    for f in out:
        if f and f.startswith(PUBLIC) and f.endswith(TEXT) and not f.startswith(SKIP_PARTS) and (ROOT / f).exists():
            yield f, (ROOT / f).read_text(errors="replace")


def test_no_placeholder_outside_the_allow_list():
    bad = []
    for f, t in _files():
        for m in ALWAYS:
            if re.search(rf"\b{m}\b", t):
                bad.append((f, m))
        if "OWNER-TO-FILL" in t and f not in OWNER_ALLOWED:
            bad.append((f, "OWNER-TO-FILL"))
        if f.endswith(UNVERIFIED_WHERE) and re.search(r"\bUNVERIFIED\b", t):
            bad.append((f, "UNVERIFIED"))
    assert not bad, bad


def test_the_registry_lists_every_report_number_once():
    used = {}
    for f in sorted(p for p in (ROOT / "report").glob("*.tex")):
        m = re.search(r"Technical Report (AETHENOVA-TR-\d{4}-\d{2})", f.read_text())
        if m:
            used.setdefault(m.group(1), []).append(f.name)
    assert all(len(v) == 1 for v in used.values()), used
    reg = (ROOT / "docs/REPORT_REGISTRY.md").read_text()
    for number, files in used.items():
        assert number in reg and files[0] in reg, (number, files)
