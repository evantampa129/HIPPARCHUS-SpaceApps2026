// HIPPARCHUS: golden text files. The visible text of a page, one line per text node, compared with tests/golden/<name>.txt.
// Only truly volatile values are normalised, each by a NAMED rule below; nothing else is masked. Set HIPPARCHUS_GOLDEN_WRITE=1 to (re)record; the files are
// then changed only in a commit whose message contains "RULE CHANGE: golden <file> — <why>".
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
// Folder of the golden files; HIPPARCHUS_GOLDEN_DIR can point elsewhere.
export const GOLDEN_DIR = process.env.HIPPARCHUS_GOLDEN_DIR || join(dirname(fileURLToPath(import.meta.url)), "..", "..", "tests", "golden");
export const RULES = [
  // [name, pattern, replacement]
  // The run tag of a result names the run by a random 8-character id and by the day it was made; both change on every run.
  ["RUN_ID", /^Run [0-9a-f]{8}(?= \()/, "Run <ID>"],
  ["RUN_DATE", /^(Run <ID> \([a-z ]+), \d{4}-\d{2}-\d{2},/, "$1, <DATE>,"],
];
// Apply every normalising rule to one line of text.
export const normalise = (line) => RULES.reduce((t, [, re, to]) => t.replace(re, to), line);
// The first differing lines of two texts, in words.
export function diff(a, b) {
  const out = [];
  const n = Math.max(a.length, b.length);
  for (let i = 0, j = 0; i < n && out.length < 40; i++) if (a[i] !== b[i]) out.push(`line ${i + 1}:\n  golden: ${a[i] ?? "(none)"}\n  now:    ${b[i] ?? "(none)"}`);
  return out.join("\n");
}
// Compare the lines of a page with the golden file; null when equal, otherwise the reason.
export function checkGolden(name, lines) {
  const file = join(GOLDEN_DIR, `${name}.txt`);
  const now = lines.map(normalise);
  if (process.env.HIPPARCHUS_GOLDEN_WRITE === "1") { mkdirSync(GOLDEN_DIR, { recursive: true }); writeFileSync(file, now.join("\n") + "\n"); return null; }
  if (!existsSync(file)) return `golden file ${name}.txt is missing`;
  const want = readFileSync(file, "utf8").replace(/\n$/, "").split("\n");
  return want.length === now.length && want.every((l, i) => l === now[i]) ? null : `${name}.txt differs:\n${diff(want, now)}`;
}
