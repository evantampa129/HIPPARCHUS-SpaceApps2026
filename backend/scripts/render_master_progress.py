"""Render docs/research/HIPPARCHUS_MASTER_PROGRESS.md from the JSON source of truth (and validate the JSON).

    python backend/scripts/render_master_progress.py            # rewrite the Markdown
    python backend/scripts/render_master_progress.py --check    # exit 1 if the Markdown is stale or the JSON is invalid
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "docs" / "research" / "HIPPARCHUS_MASTER_PROGRESS.json"
OUT = ROOT / "docs" / "research" / "HIPPARCHUS_MASTER_PROGRESS.md"
STATUSES = ("DONE", "IN_PROGRESS", "PENDING", "BLOCKED", "UNVERIFIED")
FIELDS = ("id", "title", "owner", "depends_on", "status", "acceptance", "evidence", "last_verified", "next_action")


# Check the progress file and return a list of problems, empty when it is valid.
def validate(doc: dict) -> list[str]:
    errs, ids = [], {t.get("id") for t in doc.get("tasks", [])}
    for t in doc.get("tasks", []):
        for f in FIELDS:
            if f not in t:
                errs.append(f"{t.get('id')}: missing {f}")
        if t.get("status") not in STATUSES:
            errs.append(f"{t.get('id')}: status {t.get('status')!r} is not one of {STATUSES}")
        for d in t.get("depends_on", []):
            if d not in ids:
                errs.append(f"{t.get('id')}: unknown dependency {d}")
        if t.get("status") == "DONE" and not t.get("evidence"):
            errs.append(f"{t.get('id')}: DONE without an evidence path")
    if len(ids) != len(doc.get("tasks", [])):
        errs.append("duplicate task ids")
    return errs


# Render the progress file as markdown.
def render(doc: dict) -> str:
    L = ["# HIPPARCHUS master progress", "", f"Updated: {doc['updated']}. Source of truth: `HIPPARCHUS_MASTER_PROGRESS.json` (this file is rendered from it).",
         "Statuses: " + ", ".join(STATUSES) + ". No completion percentages and no time estimates are given on purpose.", "",
         f"**Levels (never conflate):** {doc['levels']}", "", "| ID | Task | Owner | Status | Depends on | Last verified | Next action |", "|---|---|---|---|---|---|---|"]
    for t in doc["tasks"]:
        L.append(f"| {t['id']} | {t['title']} | {t['owner']} | {t['status']} | {', '.join(t['depends_on']) or '-'} | {t['last_verified']} | {t['next_action']} |")
    L += ["", "## Acceptance criteria and evidence", ""]
    for t in doc["tasks"]:
        L += [f"### {t['id']} {t['title']} ({t['status']})", f"- Acceptance: {t['acceptance']}", f"- Evidence: {t['evidence'] or 'none yet'}", ""]
    L += ["## Open blockers and decisions", ""] + [f"- {b}" for b in doc["blockers"]]
    return "\n".join(L) + "\n"


# Read the value after a command-line option, or return the default.
def _option(name: str, default: Path) -> Path:
    # We take "--src PATH" and "--out PATH" so the logic can be exercised on a public fixture; the defaults are the internal tracker files.
    return Path(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


# Validate the progress file and write the rendered markdown.
def main() -> int:
    src, out = _option("--src", SRC), _option("--out", OUT)
    doc = json.loads(src.read_text())
    errs = validate(doc)
    if errs:
        print("\n".join(errs))
        return 1
    text = render(doc)
    if "--check" in sys.argv:
        return 0 if out.is_file() and out.read_text() == text else 1
    out.write_text(text)
    shown = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    print(f"wrote {shown} ({len(doc['tasks'])} tasks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
