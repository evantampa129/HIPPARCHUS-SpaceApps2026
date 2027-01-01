// The feedback links: prefill parameters, encoding, the 300-character limit, and no link at all while the form address is empty.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { clip, feedbackEnabled, feedbackUrl, MAX_ANSWER_CHARS } from "../src/feedback.ts";

const cfg = { FEEDBACK_FORM_URL: "https://docs.google.com/forms/d/e/FORMID/viewform", entry_star: "111", entry_answer: "222", entry_clear: "333" };

test("with an empty address there is no link at all", () => {
  for (const c of [{ FEEDBACK_FORM_URL: "" }, { FEEDBACK_FORM_URL: "   " }, { FEEDBACK_FORM_URL: "javascript:alert(1)" }, { FEEDBACK_FORM_URL: "http://insecure.example/form" }]) {
    assert.equal(feedbackEnabled(c), false);
    assert.equal(feedbackUrl(c, "RW Aurigae", "It got brighter."), null);
  }
});

test("the star and the answer are URL-encoded under their entry ids", () => {
  const u = feedbackUrl(cfg, "RW Aurigae", "RW Aurigae got 2.56 times brighter in 371 days. We looked at 3 pairs of photos & more?");
  assert.ok(u.startsWith("https://docs.google.com/forms/d/e/FORMID/viewform?"));
  const q = new URL(u).searchParams;
  assert.equal(q.get("entry.111"), "RW Aurigae");
  assert.equal(q.get("entry.222"), "RW Aurigae got 2.56 times brighter in 371 days. We looked at 3 pairs of photos & more?");
  assert.ok(u.includes("entry.111=RW%20Aurigae"), "spaces are %20");
  assert.ok(u.includes("%26") && u.includes("%3F") && !u.includes(" "), "reserved characters are escaped");
  assert.equal(q.get("entry.333"), null, "no Yes/No unless asked");
});

test("Yes and No fill the optional third entry", () => {
  assert.equal(new URL(feedbackUrl(cfg, "S", "A", "Yes")).searchParams.get("entry.333"), "Yes");
  assert.equal(new URL(feedbackUrl(cfg, "S", "A", "No")).searchParams.get("entry.333"), "No");
  assert.equal(new URL(feedbackUrl({ ...cfg, entry_clear: "" }, "S", "A", "No")).searchParams.get("entry.333"), null);
});

test("the answer is at most 300 characters, cut at a word, and never longer once decoded", () => {
  const long = "word ".repeat(200);
  const u = feedbackUrl(cfg, "S", long);
  const a = new URL(u).searchParams.get("entry.222");
  assert.ok(a.length <= MAX_ANSWER_CHARS, `${a.length}`);
  assert.ok(a.endsWith("…"));
  assert.equal(clip("short"), "short");
  assert.equal(clip("x".repeat(300)).length, 300);
  assert.equal(clip("x".repeat(301)).length, 300);
});

test("what the owner pasted is kept (usp=pp_url), their own entry values are replaced, a fragment is dropped", () => {
  const c = { ...cfg, FEEDBACK_FORM_URL: "https://docs.google.com/forms/d/e/FORMID/viewform?usp=pp_url&entry.111=PLACEHOLDER#x" };
  const q = new URL(feedbackUrl(c, "Barnard's Star", "A")).searchParams;
  assert.equal(q.get("usp"), "pp_url");
  assert.equal(q.get("entry.111"), "Barnard's Star");
  assert.equal(q.getAll("entry.111").length, 1);
});

test("entry ids may be pasted with the entry. prefix; with no ids the plain form address is returned", () => {
  assert.ok(feedbackUrl({ ...cfg, entry_star: "entry.111" }, "S", "A").includes("entry.111=S"));
  assert.equal(feedbackUrl({ FEEDBACK_FORM_URL: cfg.FEEDBACK_FORM_URL }, "S", "A"), cfg.FEEDBACK_FORM_URL);
});

test("the shipped config and the components: links open in a new tab with noopener, and are rendered only through feedbackUrl", async () => {
  const conf = JSON.parse(await readFile(new URL("../src/feedbackConfig.json", import.meta.url), "utf8"));
  assert.ok("FEEDBACK_FORM_URL" in conf && "entry_star" in conf && "entry_answer" in conf);
  const src = await readFile(new URL("../src/Feedback.tsx", import.meta.url), "utf8");
  assert.equal((src.match(/target="_blank"/g) ?? []).length, (src.match(/rel="noopener noreferrer"/g) ?? []).length);
  assert.match(src, /if \(!href\) return null/);
  assert.match(src, /if \(!yes \|\| !no\) return null/);
  assert.match(src, /Opens a Google Form\. Optional; no data is stored by this app\./);
});
