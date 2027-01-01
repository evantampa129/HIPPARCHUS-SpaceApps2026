# Written by an AI coding assistant (Anthropic Claude).
"""The text of docs/details.html as the markdown it was written from, so that the checks on what the project says can keep reading it.

The five documents (the full text, the experiments, the replication guide, the sky film and the submission page) are sections of that one page.
Only the few tags the page uses are read back; links between the sections are given as links between the former files again. Standard library only.

    python3 backend/tests/details_md.py docs/DETAILS.md      # prints that section
"""
import html
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

class Back(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out = []; self.stack = []; self.lists = []; self.raw = False; self.pre = False; self.row = None; self.cell = None; self.href = []; self.quote = []
    def w(self, s):
        (self.cell if self.cell is not None else self.out).append(s)
    def block(self):
        t = "".join(self.out)
        if t and not t.endswith("\n\n"):
            self.out.append("\n" if t.endswith("\n") else "\n\n")
    def handle_comment(self, d):
        if d == "raw":
            if not self.stack or self.stack[-1] == "blockquote": self.block()
            self.raw = True
        elif d == "/raw": self.raw = False
        elif self.raw: self.w(f"<!--{d}-->")
    def handle_entityref(self, n): self.text(f"&{n};")
    def handle_charref(self, n): self.text(f"&#{n};")
    def text(self, s):
        self.w(s if self.raw else html.unescape(s))
    def handle_data(self, d):
        if self.raw or self.pre: return self.w(d)
        if d.strip() == "" and "\n" in d and (not self.stack or self.stack[-1] in ("ul", "ol", "table", "thead", "tbody", "tr", "blockquote")): return
        if self.stack and self.stack[-1] == "li" and d.startswith("\n") and self.loose_break(): d = d[1:]
        if self.lists and self.stack and self.stack[-1] in ("li", "p", "em", "strong", "a", "code"):
            d = d.replace("\n", "\n" + "".join("  " if k == "ul" else "   " for k, _ in self.lists))
        self.w(d)
    def loose_break(self): return "".join(self.out).endswith(("- ", ". "))
    def handle_startendtag(self, tag, attrs):
        if self.raw: return self.w(self.get_starttag_text())
        self.handle_starttag(tag, attrs)
    def handle_starttag(self, tag, attrs):
        if self.raw: return self.w(self.get_starttag_text())
        a = dict(attrs)
        if re.fullmatch("h[1-6]", tag): self.block(); self.w("#" * int(tag[1]) + " ")
        elif tag == "p":
            if not (self.stack and self.stack[-1] == "li"): self.block()
            elif not "".join(self.out).endswith(("- ", ". ")): self.block(); self.w("  " * len(self.lists))
        elif tag in ("ul", "ol"):
            if not self.lists: self.block()
            elif not "".join(self.out).endswith("\n"): self.w("\n")
            while self.out and self.out[-1].endswith(" ") and not self.out[-1].strip(): self.out.pop()
            self.lists.append([tag, int(a.get("start", 1))])
        elif tag == "li":
            if not "".join(self.out).endswith("\n"): self.w("\n")
            kind, n = self.lists[-1]
            self.w("   " * (len(self.lists) - 1) + ("- " if kind == "ul" else f"{n}. ")); self.lists[-1][1] += 1
        elif tag == "strong": self.w("**")
        elif tag == "em": self.w("*")
        elif tag == "code":
            if not self.pre: self.w("`")
            elif a.get("class", "").startswith("language-"): self.w(a["class"][9:] + "\n")
            else: self.w("\n")
        elif tag == "pre": self.block(); self.pre = True; self.w("```")
        elif tag == "a": self.href.append((a.get("href", ""), "data-auto" in a)); self.w("[")
        elif tag == "img": self.w(f"![{a.get('alt','')}]({a.get('src','')})")
        elif tag == "br": self.w("\\")
        elif tag == "table": self.block(); self.rows = 0
        elif tag == "tr": self.row = []
        elif tag in ("td", "th"): self.cell = []
        elif tag == "blockquote": self.block(); self.quote.append(len(self.out))
        if tag not in ("img", "br"): self.stack.append(tag)
    def handle_endtag(self, tag):
        if self.raw: return self.w(f"</{tag}>")
        if self.stack and self.stack[-1] == tag: self.stack.pop()
        if re.fullmatch("h[1-6]", tag) or tag == "p": self.w("\n")
        elif tag in ("ul", "ol"): self.lists.pop()
        elif tag == "strong": self.w("**")
        elif tag == "em": self.w("*")
        elif tag == "code" and not self.pre: self.w("`")
        elif tag == "pre": self.pre = False; self.w("```\n")
        elif tag == "a":
            u, auto = self.href.pop(); buf = self.cell if self.cell is not None else self.out
            joined = "".join(buf); i = joined.rfind("[")
            if auto: buf[:] = [joined[:i] + f"<{u}>"]
            else: self.w(f"]({u})")
        elif tag in ("td", "th"):
            self.row.append("".join(self.cell).replace("|", "\\|")); self.cell = None
        elif tag == "tr":
            self.out.append("| " + " | ".join(self.row) + " |\n")
            if self.rows == 0: self.out.append("|" + "---|" * len(self.row) + "\n")
            self.rows += 1
        elif tag == "blockquote":
            i = self.quote.pop(); body = "".join(self.out[i:]).strip("\n"); del self.out[i:]
            self.out.append("".join(("> " + l).rstrip() + "\n" for l in re.sub("\n\n+", "\n\n", body).split("\n")))

def to_markdown(h):
    p = Back(); p.feed(h); p.close()
    return re.sub(r"[ \t]+(?=\n)", "", "".join(p.out)).strip("\n") + "\n"


PAGE = Path(__file__).resolve().parents[2] / "docs" / "details.html"


def section(doc: str) -> str:
    """The section that was the file `doc` (for example "docs/DETAILS.md"), as markdown; "" when the page has no such section."""
    page = PAGE.read_text(encoding="utf-8") if PAGE.exists() else ""
    parts = dict(re.findall(r'<section id="[^"]*" data-doc="([^"]*)">\n(.*?)</section>', page, re.S))
    if doc not in parts:
        return ""
    owner = {i: name for name, body in parts.items() for i in re.findall(r'\b(?:id|name)="([^"]+)"', body)}
    owner.update({i: name for i, name in ((m.group(1), m.group(2)) for m in re.finditer(r'<section id="([^"]*)" data-doc="([^"]*)">', page))})

    def relink(m):
        u = m.group(1)
        if re.match(r"(https?:|mailto:)", u):
            return m.group(0)
        if u.startswith("#"):
            other = owner.get(u[1:])
            if other is None or other == doc:
                return m.group(0)
            name = other.split("/")[-1] if other.startswith("docs/") else other
            if doc == "SUBMISSION.md":
                name = other
            elif not other.startswith("docs/"):
                name = "../" + other
            return "](" + name + ("" if u.startswith("#doc-") else u) + ")"
        if doc == "SUBMISSION.md":
            u = u[3:] if u.startswith("../") else "docs/" + u
        return "](" + u + ")"

    text = re.sub(r"(<!-- [\w-]+:start -->)\n+", r"\1\n", to_markdown(parts[doc]))   # a generated block sits tight inside its markers
    text = re.sub(r"\n+(<!-- [\w-]+:end -->)", r"\n\1", text)
    return re.sub(r"\]\(([^)\s]+)\)", relink, text)


if __name__ == "__main__":
    sys.stdout.write(section(sys.argv[1]))
