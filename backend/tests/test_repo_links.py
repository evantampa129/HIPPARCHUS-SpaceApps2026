"""Every link to the public repository points at a file that exists, and follows the one rule of hipparchus/repo_links.py:
a document (.md) is read at the recorded commit, everything else on main."""
import json
import re
from pathlib import Path

from hipparchus.repo_links import DOCS_COMMIT, blob

from removed_docs import COMMIT, RECORD

ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r"github\.com/evantampa129/HIPPARCHUS-SpaceApps2026/(blob|tree|raw)/([0-9a-f]{40}|[\w-]+)/([^\s\"'`)<>{}\\$#?]+)")
PAGES = ["README.md", "docs/index.html", "frontend/src/challenge.ts", "frontend/src/App.tsx", "frontend/src/homeCases.json",
         "frontend/src/howWrong.json", "frontend/src/methodPage.json", "backend/hipparchus/api.py", "deploy/space_README.md", "deploy/space_README_live.md"]


def _bad(where: str, kind: str, ref: str, path: str) -> str | None:
    path = path.rstrip("/.,;:")
    if path.endswith(".md") and not (ROOT / path).exists():
        return None if ref == COMMIT and path in RECORD["documents"] else f"{where}: {path} is a removed document and must be read at {COMMIT[:7]}"
    if ref != "main":
        return f"{where}: {path} is linked at {ref[:12]}, only removed documents are"
    return None if (ROOT / path).exists() else f"{where}: {path} does not exist"


def test_the_commit_is_the_same_in_python_typescript_and_the_record():
    ts = (ROOT / "frontend" / "src" / "repoLinks.ts").read_text()
    assert DOCS_COMMIT == COMMIT and f'"{COMMIT}"' in ts


def test_the_rule():
    assert blob("docs/API.md").endswith(f"/blob/{COMMIT}/docs/API.md")
    assert blob("docs/DETAILS.md#results").endswith(f"/blob/{COMMIT}/docs/DETAILS.md#results")
    assert blob("submission/evidence/blind_test.json").endswith("/blob/main/submission/evidence/blind_test.json")


def test_every_written_out_link_resolves():
    bad, seen = [], 0
    for page in PAGES:
        for kind, ref, path in LINK.findall((ROOT / page).read_text()):
            seen += 1
            bad.append(_bad(page, kind, ref, path))
    assert seen > 40
    assert not [b for b in bad if b], sorted({b for b in bad if b})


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
