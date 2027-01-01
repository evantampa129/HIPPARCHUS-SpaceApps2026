"""Every link to the public repository points at a file that exists, and follows the one rule of hipparchus/repo_links.py:
the long documents are read on the page docs/details.html, the others in NOTICE or at the archive commit, everything else on main."""
import json
import re
from pathlib import Path

from hipparchus.repo_links import ARCHIVE_COMMIT, MOVED, ON_MAIN, PAGE, blob

from removed_docs import COMMIT, RECORD

ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r"github\.com/evantampa129/HIPPARCHUS-SpaceApps2026/(blob|tree|raw)/([0-9a-f]{40}|[\w-]+)/([^\s\"'`)<>{}\\$#?]+)")
PAGES = ["README.md", "docs/index.html", "frontend/src/challenge.ts", "frontend/src/App.tsx", "frontend/src/homeCases.json",
         "frontend/src/howWrong.json", "frontend/src/methodPage.json", "backend/hipparchus/api.py", "deploy/space_README.txt", "deploy/space_README_live.txt"]

# Documents written after the record of removed documents was made; the archive commit has them.
ARCHIVE_ONLY = [
    "docs/BLIND_TEST_STATUS.md",
    "submission/experiments/mover_injection/AMENDMENT.md",
    "submission/experiments/mover_injection/PLAN.md",
    "submission/experiments/mover_injection/RESULT.md",
    "submission/experiments/mover_v2/CRITERIA.md",
    "submission/experiments/mover_v2/FAILURE_CAUSES.md",
    "submission/experiments/mover_v2/KNOWN_ASTEROID_TEST_PLAN.md",
    "submission/experiments/mover_v2/PREREGISTRATION.md",
    "submission/experiments/mover_v2/RESULT.md",
    "submission/experiments/mover_v2/SAMPLE_RULE.md",
    "submission/experiments/mover_v2/known_asteroids/ADDENDUM.md",
    "submission/experiments/mover_v2/known_asteroids/RESULT.md",
    "submission/experiments/neowise_positions/PREREGISTRATION.md",
    "submission/experiments/neowise_positions/RESULT.md",
    "submission/experiments/skymovers/PLAN.md",
    "submission/experiments/symmetric_score/RESULT.md",
    "submission/experiments/symmetric_score/RULE.md",
    "submission/experiments/wise_blind/RESULT.md",
    "submission/experiments/wise_blind/RULE.md",
]


def _bad(where: str, kind: str, ref: str, path: str) -> str | None:
    path = path.rstrip("/.,;:")
    if ref == "main":
        return None if (ROOT / path).exists() else f"{where}: {path} does not exist"
    if ref == ARCHIVE_COMMIT:   # CI has a shallow clone, so the list of that commit is the record of removed documents
        return None if path.endswith(".md") and path not in ON_MAIN and path in RECORD["documents"] + ARCHIVE_ONLY else f"{where}: {path} is not a document of the archive"
    if ref == COMMIT and path in RECORD["documents"] and not (ROOT / path).exists():
        return None
    return f"{where}: {path} is linked at {ref[:12]}"


# RULE CHANGE (owner, final order 12 and 16): the five documents are now docs/details.html, and only the owner edits README.md.
# Until that edit, the README may still name exactly these four files. Delete this list when it no longer does.
PENDING_IN_README = {f"README.md: {p} does not exist" for p in ("SUBMISSION.md", "docs/DETAILS.md", "docs/REPLICATE.md", "docs/SKY_FILM.md")}


def test_python_and_typescript_have_the_same_rule():
    ts = (ROOT / "frontend" / "src" / "repoLinks.ts").read_text()
    assert f'"{ARCHIVE_COMMIT}"' in ts
    assert all(f'"{k}": "{v}"' in ts for k, v in MOVED.items()) and all(f'"{x}"' in ts for x in ON_MAIN)


def test_the_rule():
    assert blob("docs/UI_CHECKS.md").endswith(f"/blob/{ARCHIVE_COMMIT}/docs/UI_CHECKS.md")
    # RULE CHANGE (owner, final order 12): the five documents are one page, docs/details.html, read rendered on GitHub Pages.
    assert blob("docs/API.md") == f"{PAGE}#api-example-calls"
    assert blob("docs/DETAILS.md#results") == f"{PAGE}#results"
    assert blob("SUBMISSION.md") == f"{PAGE}#doc-submission"
    assert blob("submission/evidence/blind_test.json").endswith("/blob/main/submission/evidence/blind_test.json")


def test_moved_documents_point_at_a_heading_that_exists():
    ids = set(re.findall(r'\bid="([^"]+)"', (ROOT / "docs" / "details.html").read_text()))
    for target in MOVED.values():
        path, _, frag = target.partition("#")
        assert (ROOT / "docs" / "details.html").exists() if path == "details.html" else (ROOT / path).exists(), target
        assert not frag or frag in ids, target


def test_every_link_to_the_page_has_its_anchor():
    ids = set(re.findall(r'\bid="([^"]+)"', (ROOT / "docs" / "details.html").read_text()))
    bad = [f"{p}: #{a}" for p in PAGES for a in re.findall(re.escape(PAGE) + r"#([\w-]+)", (ROOT / p).read_text()) if a not in ids]
    assert not bad, bad


def test_every_written_out_link_resolves():
    bad, seen = [], 0
    for page in PAGES:
        for kind, ref, path in LINK.findall((ROOT / page).read_text()):
            seen += 1
            bad.append(_bad(page, kind, ref, path))
    assert seen > 40
    bad = sorted({b for b in bad if b} - PENDING_IN_README)
    assert not bad, bad


def test_every_path_given_to_the_rule_exists():
    """The links built from a path: blob("...") in the app, _blob('...') in the generator, and the paths kept in the data files."""
    paths = []
    for f in [*(ROOT / "frontend" / "src").glob("*.ts*"), ROOT / "backend" / "scripts" / "make_judge_site.py", ROOT / "backend" / "hipparchus" / "api.py"]:
        paths += re.findall(r"""\b_?blob\((?:\\?["'])([\w./-]+)""", f.read_text())
    data = lambda n: json.loads((ROOT / "frontend" / "src" / n).read_text())
    paths += [r["evidence"] for r in data("howWrong.json")["rows"]]
    paths += [p for _, p in data("methodPage.json")["evidence"]]
    assert len(paths) > 15
    missing = sorted({p for p in paths if not ((ROOT / p).exists() or p in RECORD["documents"])})
    assert not missing, missing


def test_relative_links_of_the_readme_resolve():
    text = re.sub(r"```.*?```", "", (ROOT / "README.md").read_text(), flags=re.S)
    links = [u.split("#")[0].split("?")[0] for u in re.findall(r"\]\(([^)\s]+)\)", text) if not u.startswith(("http", "#", "mailto:"))]
    assert links and not [u for u in links if not (ROOT / u).exists()]
    assert not re.search(r"\.md\b", "".join(links)), "the README names no other document"


def test_the_app_serves_the_full_text_itself_with_its_pictures_and_links():
    from fastapi.testclient import TestClient

    from hipparchus.serve import app, details_page

    page = details_page('<a class="x" href="../NOTICE">n</a> <a href="NUMBERS.txt#a">m</a> <a href="#known-limits">k</a> <img src="img/pipeline.png">', "abc")
    assert f'href="https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/abc/NOTICE"' in page and "/blob/abc/docs/NUMBERS.txt#a" in page
    assert '<a href="#known-limits">' in page and '<img src="img/pipeline.png">' in page
    client = TestClient(app)
    answer = client.get("/details.html")
    assert answer.status_code == 200 and 'id="known-limits"' in answer.text
    pictures = re.findall(r'<img\b[^>]*?\ssrc="([^"]+)"', answer.text)
    assert len(pictures) > 30
    assert not [p for p in pictures if client.get("/" + p.replace("../", "")).status_code != 200]
