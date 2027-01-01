"""Summarise the tester form (Google Forms CSV) into docs/FEEDBACK.md.

    python backend/scripts/summarise_feedback.py PATH/TO/responses.csv [--out docs/FEEDBACK.md]

The CSV path is given by the owner and is never committed. The summary has counts, per-question
medians with n, themes from the open answers (criticism counted with the same weight as praise),
and quotes only from respondents who allowed it in question 10, in the form they chose. No e-mail
addresses or other personal data are written. Rows marked SYNTHETIC (test fixtures) are refused
for the public file docs/FEEDBACK.md.
"""
from __future__ import annotations

import argparse
import csv
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_OUT = ROOT / "docs" / "FEEDBACK.md"

SCALES = {
    "3": "Could tell without help whether RW Aurigae changed",
    "4": "Could tell why Barnard's Star was refused",
    "5": "How clear was the trust map",
    "6": "How easy to use on the device",
    "7": "Trust in what the app says about its own limits",
}
OPEN = {"2": "What they thought it does", "8": "Not understood or stronger than the evidence", "9": "What to change first", "opt": "Anything broken"}
# Themes: criticism and praise are counted alike; every theme is listed with its count.
THEMES = {
    "unclear wording or jargon": ["unclear", "confus", "jargon", "did not understand", "didn't understand", "hard to understand", "technical", "sigma", "σ"],
    "refusal reasons": ["refus", "why not", "reason"],
    "trust map": ["trust map", "grid", "heatmap"],
    "mobile or layout": ["phone", "mobile", "small screen", "scroll", "layout", "cut off"],
    "too strong a claim": ["too strong", "overclaim", "stronger than", "overstat", "exaggerat"],
    "speed or loading": ["slow", "loading", "wait", "asleep", "timeout"],
    "bug or wrong number": ["bug", "broken", "error", "wrong number", "crash"],
    "clear or helpful": ["clear", "helpful", "easy", "good", "nice", "useful", "honest"],
}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _col(headers: list[str], key: str) -> int | None:
    """Column whose title starts with the question number ('3.', '10.', '6b.') or 'Optional'."""
    for i, h in enumerate(headers):
        h = h.strip()
        if key == "opt" and h.lower().startswith("optional"):
            return i
        if key != "opt" and re.match(rf"^{re.escape(key)}[.)]\s", h):
            return i
    return None


# Read a rating answer as a whole number from 1 to 5, or None.
def _scale(v: str) -> int | None:
    v = v.strip()
    return int(v) if v in {"1", "2", "3", "4", "5"} else None


# Count the answers and write the summary text.
def summarise(rows: list[dict[str, str]], headers: list[str]) -> str:
    c = {k: _col(headers, k) for k in [*SCALES, "1", "6b", "10", *OPEN]}
    get = lambda r, k: (r[headers[c[k]]] if c.get(k) is not None else "").strip()  # noqa: E731
    n = len(rows)
    out = ["# Tester feedback", "", f"Answers received: **{n}**. Criticism is reported with the same weight as praise; nothing is selected.", ""]
    out += ["## Who answered", ""]
    who = Counter(get(r, "1") or "(no answer)" for r in rows)
    out += [f"- {k}: {v}" for k, v in who.most_common()] + [""]
    dev = Counter(get(r, "6b") for r in rows if get(r, "6b"))
    if dev:
        out += ["Devices: " + ", ".join(f"{k} {v}" for k, v in dev.most_common()), ""]
    out += ["## Scale questions (1-5)", "", "| Question | n | median | 1 | 2 | 3 | 4 | 5 |", "|---|---|---|---|---|---|---|---|"]
    for k, label in SCALES.items():
        vals = [s for s in (_scale(get(r, k)) for r in rows) if s is not None]
        cnt = Counter(vals)
        med = f"{statistics.median(vals):g}" if vals else "-"
        out.append(f"| Q{k}. {label} | {len(vals)} | {med} | " + " | ".join(str(cnt.get(i, 0)) for i in range(1, 6)) + " |")
    out += ["", "A median is shown only with its number of answers (n)."]
    out += ["", "## Themes in the open answers", "", "Each answer can count for several themes. Counts are answers, not respondents.", ""]
    theme_count: Counter[str] = Counter()
    n_open = 0
    for r in rows:
        for k in OPEN:
            text = get(r, k).lower()
            if not text:
                continue
            n_open += 1
            for theme, words in THEMES.items():
                if any(w in text for w in words):
                    theme_count[theme] += 1
    out.append(f"Open answers read: {n_open}.")
    out += [""] + [f"- {t}: {theme_count.get(t, 0)}" for t in THEMES]
    out += ["", "## Quotes (only where question 10 allows it)", ""]
    quotes = 0
    for r in rows:
        consent = get(r, "10")
        if not consent or consent.lower().startswith("no"):
            continue
        name = None
        if "with this name" in consent.lower() or consent.lower().startswith("yes, with"):
            name = consent.split(":", 1)[1].strip() if ":" in consent else None
        if name is None:
            role = get(r, "1").lower()
            name = f"a {role.split(' or ')[0]}" if role else "a tester"
        for k in ("8", "9"):
            text = get(r, k)
            if text and not EMAIL.search(text) and len(text) <= 300:
                out.append(f"> {text}\n> — {name}")
                out.append("")
                quotes += 1
    if not quotes:
        out.append("No quotes were allowed or available.")
    out.append("")
    return "\n".join(out)


# Command-line entry: read the feedback CSV and write the summary.
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("csv", type=Path)
    ap.add_argument("--out", type=Path, default=PUBLIC_OUT)
    a = ap.parse_args(argv)
    with a.csv.open(newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        headers = list(rd.fieldnames or [])
        rows = list(rd)
    synthetic = any("SYNTHETIC" in " ".join(r.values()) for r in rows)
    if synthetic and a.out.resolve() == PUBLIC_OUT.resolve():
        print("refusing: the input contains SYNTHETIC rows; give --out elsewhere", file=sys.stderr)
        return 2
    text = summarise(rows, headers)
    if synthetic:
        text = "**SYNTHETIC TEST DATA. NOT REAL FEEDBACK. NEVER PUBLISH.**\n\n" + text
    a.out.write_text(text, encoding="utf-8")
    print(f"wrote {a.out} from {len(rows)} answers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
