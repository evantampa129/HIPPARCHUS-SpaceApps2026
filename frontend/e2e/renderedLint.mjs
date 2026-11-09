// HIPPARCHUS: the visible text of a page, with every fold and tab opened, and the typography rules it must obey.
export const RULES = [
  [/(^|[\s(])x\d/, "x1.5 instead of ×1.5"], [/>=/, ">= instead of ≥"], [/<=/, "<= instead of ≤"], [/\+\/-/, "+/- instead of ±"],
  [/\bum\b/, "um instead of µm"], [/micron/i, "micron instead of µm"], [/\bnan\b/, "lowercase nan"], [/\bsigma\b/i, "the word sigma instead of σ"],
  [/undefined/, "undefined"], [/\bepsilon Indi\b/, "epsilon Indi instead of ε Indi"], [/\bnan pixels\b/, "nan pixels instead of pixels with no data (NaN)"],
];
// Visible labels that an EXISTING test pins word for word (the tests are not edited): reported to the owner as a question, not changed.
export const PINNED = [];
// Named exceptions (reported to the owner as questions): the glossary entry that names the symbol, and the run tag of a live or cached run, which carries the day it was made.
export const ALLOWED = [["GLOSSARY_SYMBOL_NAME", /^σ \(sigma\)$/], ["RUN_TAG_DATE", /^Run [0-9a-f]{8} \(/]];
/** Opens every <details> and every collapsed disclosure button (aria-expanded="false") inside the page body, never the top navigation, and returns when nothing new opens. */
// Open every fold and tab of the page, so that all its text becomes visible.
export async function openEverything(pg) {
  for (let round = 0; round < 4; round++) {
    const opened = await pg.evaluate(() => {
      let n = 0;
      document.querySelectorAll("details:not([open])").forEach((d) => { d.open = true; n++; });
      document.querySelectorAll("main [aria-expanded=false]:not(summary), #main [aria-expanded=false]:not(summary)").forEach((b) => { if (b.tagName === "BUTTON" && !b.closest("nav,[role=tablist]")) { b.click(); n++; } });
      return n;
    });
    await pg.waitForTimeout(250);
    if (!opened) break;
  }
}
// The visible text of the page, one line per text node.
export async function visibleText(pg) {
  return pg.evaluate(() => {
    const out = [];
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      const el = n.parentElement; if (!el || el.closest("script,style,noscript,code,pre,a[href^='http']")) continue;
      const cs = getComputedStyle(el); if (cs.display === "none" || cs.visibility === "hidden") continue;
      const t = n.textContent.replace(/\s+/g, " ").trim(); if (t) out.push(t);
    }
    return out;
  });
}
// Return the lines that break a typography rule, each with the rule it breaks.
export function lint(lines) {
  const bad = [];
  lines.forEach((l, i) => { if (/^How sure are we\??$/.test(l) && /^How sure are we/i.test(lines[i + 1] ?? "")) bad.push(`duplicated How sure are we: ${lines[i + 1].slice(0, 100)}`); });
  for (const l of lines) {
    if (ALLOWED.some(([, re]) => re.test(l))) continue;
    for (const [re, why] of RULES) if (re.test(l) && !(re.source.includes("sigma") && PINNED.some((p) => p.test(l)))) bad.push(`${why}: ${l.slice(0, 140)}`);
    if (/hipparchus/.test(l) && !/hipparchus[-/_.]|\.hipparchus|\/hipparchus/i.test(l)) bad.push(`lowercase hipparchus: ${l.slice(0, 140)}`);
    if (/\bNaN\b/.test(l) && !/\(NaN\)/.test(l)) bad.push(`NaN: ${l.slice(0, 140)}`);
    if (/\b(?:download|downloaded|run|ran|checked|tested)\b[^.]{0,40}\b20\d\d\b|\b20\d\d\b[^.]{0,40}\b(?:download|downloaded|run on|checked|tested)\b/i.test(l)) bad.push(`year in a run/check context: ${l.slice(0, 140)}`);
  }
  return bad;
}
