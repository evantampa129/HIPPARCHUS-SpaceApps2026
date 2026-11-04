// HIPPARCHUS (round A8, guard G1): the visible text of a page, with every fold and tab opened, and the typography rules it must obey.
export const RULES = [
  [/(^|[\s(])x\d/, "x1.5 instead of ×1.5"], [/>=/, ">= instead of ≥"], [/<=/, "<= instead of ≤"], [/\+\/-/, "+/- instead of ±"],
  [/\bum\b/, "um instead of µm"], [/micron/i, "micron instead of µm"], [/\bnan\b/, "lowercase nan"], [/\bsigma\b/i, "the word sigma instead of σ"],
  [/undefined/, "undefined"],
];
// Visible labels that an EXISTING test pins word for word (the tests are not edited): reported to the owner as a question, not changed.
export const PINNED = [/1-sigma/, /largest difference on one axis [+\u2212-]?[\d.]+ sigma/];
/** Opens every <details>, clicks every tab and returns the visible text of the page, split into lines. */
export async function openEverything(pg) {
  for (let round = 0; round < 3; round++) {
    await pg.evaluate(() => document.querySelectorAll("details:not([open])").forEach((d) => { d.open = true; }));
    const tabs = pg.locator("[role=tab]");
    const n = await tabs.count();
    for (let i = 0; i < n; i++) { await tabs.nth(i).click({ timeout: 3000 }).catch(() => {}); await pg.waitForTimeout(120); await pg.evaluate(() => document.querySelectorAll("details:not([open])").forEach((d) => { d.open = true; })); }
  }
}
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
export function lint(lines) {
  const bad = [];
  lines.forEach((l, i) => { if (/^How sure are we\??$/.test(l) && /^How sure are we/i.test(lines[i + 1] ?? "")) bad.push(`duplicated How sure are we: ${lines[i + 1].slice(0, 100)}`); });
  for (const l of lines) {
    for (const [re, why] of RULES) if (re.test(l) && !(re.source.includes("sigma") && PINNED.some((p) => p.test(l)))) bad.push(`${why}: ${l.slice(0, 140)}`);
    if (/hipparchus/.test(l) && !/hipparchus[-/_.]|\.hipparchus|\/hipparchus/i.test(l)) bad.push(`lowercase hipparchus: ${l.slice(0, 140)}`);
    if (/\bNaN\b/.test(l) && !/\(NaN\)/.test(l)) bad.push(`NaN: ${l.slice(0, 140)}`);
    if (/\b(?:download|downloaded|run|ran|checked|tested)\b[^.]{0,40}\b20\d\d\b|\b20\d\d\b[^.]{0,40}\b(?:download|downloaded|run on|checked|tested)\b/i.test(l)) bad.push(`year in a run/check context: ${l.slice(0, 140)}`);
  }
  return bad;
}
