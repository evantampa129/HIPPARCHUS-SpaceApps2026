"""Write the API section of docs/details.html: the API of the app with example calls and REAL responses from this server's stored data.

Only read-only stored routes are called (the target list, the stored result of one star, how to reproduce it). Nothing here starts a live run or asks the archive.
Long lists are cut to their first two items and say how many were left out; the two fields that change on every call are replaced by a note.
    cd backend && python scripts/make_api_page.py
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

# Repository root and the page this script writes into (between its two markers).
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "details.html"
START, END = "<!-- doc:api -->", "<!-- /doc:api -->"
# Fields that change on every call, replaced by a note so the page stays the same between runs.
VOLATILE = {"repo_commit": "<the commit this server was built from, or null>", "analysis_id": "<a new id on every call>", "generated_at": "<the time of the call>"}


# Cut long lists to their first items and swap the volatile fields for their note.
def shorten(x, keep: int = 2):
    if isinstance(x, dict):
        return {k: (VOLATILE[k] if k in VOLATILE else shorten(v, keep)) for k, v in x.items()}
    if isinstance(x, list):
        out = [shorten(v, keep) for v in x[:keep]]
        if len(x) > keep:
            out.append(f"... {len(x) - keep} more items not shown")
        return out
    return x


# Wrap an object as a formatted JSON code block.
def block(obj) -> str:
    return "```json\n" + json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n```\n"


# Call the stored read-only routes and return the whole section as Markdown.
def build() -> str:
    from fastapi.testclient import TestClient

    from hipparchus.serve import app
    c = TestClient(app)
    targets = c.get("/api/targets")
    stored = c.get("/api/explore/stored_preset/barnard/analysis")
    repro = c.get("/api/explore/stored_preset/barnard/reproduce")
    if not (targets.status_code == stored.status_code == repro.status_code == 200):
        raise SystemExit("the stored data of this machine is not complete, so the examples cannot be written")
    t = targets.json()
    return f"""The app is a plain web API. The interactive reference (every route, its parameters and its answer) is served by the app itself at `/api/docs`
(OpenAPI document: `/api/openapi.json`). On the public demonstration that is [https://evantampa129-hipparchus.hf.space/api/docs](https://evantampa129-hipparchus.hf.space/api/docs).

The three examples below call only **read-only stored routes**: they read files this server already holds and never start a live run or ask the archive.
The responses are real; long lists are cut to their first two items (the text says how many were left out), and the two fields that change on every call are replaced by a note.
Nothing here is a claim about a star: the verdict of each result is the one the app shows.

Base address: the address of the app (for example `https://evantampa129-hipparchus.hf.space`, or `http://localhost:8000` when you run it yourself).

### 1. The targets

```bash
curl "$BASE/api/targets"
```

The list has {len(t)} entries; the first one:

{block(shorten(t[0]))}
### 2. The stored result of one star (Barnard's Star)

```bash
curl "$BASE/api/explore/stored_preset/barnard/analysis"
```

Built only from this server's stored listing and stored cutouts. `stored_result` marks it as stored; `comparisons` holds every compared pair.

{block(shorten(stored.json()))}
### 3. How to reproduce that result

```bash
curl "$BASE/api/explore/stored_preset/barnard/reproduce"
```

The method version, the repository commit (`null` when the server does not know it) and the SHA-256 of every stored input file, with the commands of the README.

{block(shorten(repro.json()))}""".strip("\n") + "\n"


# The section as HTML. It uses only headings, paragraphs, fenced code, inline code, links and bold text.
def to_html(text: str) -> str:
    def esc(s):
        return html.escape(s, quote=False).replace('"', "&quot;")

    def inline(s):
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(s))
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', s)

    out = []
    for i, part in enumerate(re.split(r"^```", text, flags=re.M)):
        if i % 2:
            lang, _, code = part.partition("\n")
            out.append(f'<pre><code class="language-{lang}">{esc(code)}</code></pre>')
            continue
        for block_ in filter(None, (b.strip() for b in part.split("\n\n"))):
            if block_.startswith("### "):
                title = block_[4:]
                slug = re.sub(r"[^\w\- ]", "", title.lower()).strip().replace(" ", "-")
                out.append(f'<h3 id="{slug}">{inline(title)}</h3>')
            else:
                out.append(f"<p>{inline(block_)}</p>")
    return "\n".join(out) + "\n"


# Write the section into the page and print its path.
def main() -> int:
    sys.path.insert(0, str(ROOT / "backend"))
    page = OUT.read_text(encoding="utf-8")
    head, rest = page.split(START, 1)
    OUT.write_text(f"{head}{START}<!--/raw-->\n{to_html(build())}<!--raw-->{END}{rest.split(END, 1)[1]}", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
