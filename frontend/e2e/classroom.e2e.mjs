// Written mostly by an AI coding assistant (Anthropic Claude).
// Classroom mode: a teacher's code, a pupil's three votes with the reason shown, percentages only from ten answers, axe on a phone and a wide screen.
import assert from "node:assert/strict";
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { startSuite } from "./harness.mjs";

const axeSource = readFileSync(createRequire(import.meta.url).resolve("axe-core"), "utf8");
const shots = process.env.CLASS_SHOTS;

describe("classroom mode (offline)", () => {
  let suite;
  before(async () => { suite = await startSuite({ probePath: "/api/targets", env: { HIPPARCHUS_CLASSROOM: "1" } }); });
  after(async () => { await suite?.stop(); });

  const open = async (theme, width, height) => {
    const page = await suite.newPage({ width, height }, { mode: "explore", folds: "open" });
    await page.addInitScript((t) => window.localStorage.setItem("hipparchus.theme", t), theme);
    await page.goto(suite.base + "/?autorun=0#classroom");
    await page.getByTestId("classroom").waitFor();
    return page;
  };
  const sound = async (page, name) => {
    await page.addScriptTag({ content: axeSource });
    const bad = await page.evaluate(async () => (await window.axe.run(".classroom")).violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`));
    assert.deepEqual(bad, [], name);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `no sideways scroll: ${name}`);
    if (shots) { mkdirSync(shots, { recursive: true }); await page.getByTestId("classroom").screenshot({ path: join(shots, `${name}.png`) }); }
  };

  for (const theme of ["light", "dark"]) for (const [width, height] of [[390, 844], [1300, 900]]) {
    test(`a teacher starts a class and a pupil votes, sees the reason and answers again (${theme}, ${width} px)`, async () => {
      const tag = `${theme}-${width}`;
      const teacher = await open(theme, width, height);
      await sound(teacher, `${tag}-1-choose`);
      await teacher.getByTestId("class-start").click();
      const code = await teacher.getByTestId("class-code").innerText();
      assert.match(code, /^[A-HJ-NP-Z2-9]{6}$/);

      const pupil = await open(theme, width, height);
      await pupil.getByTestId("class-code-input").fill(code.toLowerCase());
      await pupil.getByTestId("class-join").click();
      await pupil.getByTestId("class-choice-0").waitFor();
      await pupil.getByTestId("class-choice-0").click();                 // before
      await pupil.locator(".classroom img").first().waitFor();
      await sound(pupil, `${tag}-2-case`);
      await pupil.getByTestId("class-choice-2").click();                 // the case
      assert.match(await pupil.getByTestId("class-reason").innerText(), /different wavelengths[\s\S]*does not show that the star stayed the same/);
      await sound(pupil, `${tag}-3-reason`);
      await pupil.getByTestId("class-next").click();
      await pupil.getByTestId("class-choice-1").click();                 // after
      await pupil.getByTestId("class-done").waitFor();
      await pupil.reload();                                              // a reload does not offer the votes again
      await pupil.getByTestId("class-code-input").fill(code);
      await pupil.getByTestId("class-join").click();
      await pupil.getByTestId("class-done").waitFor();

      const table = () => teacher.getByTestId("class-table-before").innerText();
      await teacher.waitForFunction(() => /\(1 answer\)/.test(document.querySelector('[data-testid="class-table-before"]')?.textContent ?? ""), null, { timeout: 15000 });
      assert.ok(!(await table()).includes("%"), "no percentage from one answer");
      for (let i = 0; i < 9; i++) await teacher.evaluate((c) => fetch(`/api/class/${c}/answer?q=before&choice=1`, { method: "POST" }), code);
      await teacher.waitForFunction(() => /10 answers/.test(document.querySelector('[data-testid="class-table-before"]')?.textContent ?? ""), null, { timeout: 15000 });
      assert.match(await table(), /9 \(90%\)/);
      assert.ok(!(await teacher.getByTestId("class-table-after").innerText()).includes("%"));
      await sound(teacher, `${tag}-4-teacher`);
      await pupil.close();
      await teacher.close();
    });
  }

  test("a code nobody started is refused in words", async () => {
    const page = await open("light", 390, 844);
    await page.getByTestId("class-code-input").fill("ZZZZZZ");
    await page.getByTestId("class-join").click();
    assert.match(await page.getByTestId("class-error").innerText(), /no class with this code/);
    await page.close();
  });
});

describe("classroom mode is off by default (offline)", () => {
  let suite;
  before(async () => { suite = await startSuite({ probePath: "/api/targets" }); });
  after(async () => { await suite?.stop(); });

  test("no footer link, no buttons, and the write routes answer 404", async () => {
    const page = await suite.newPage({ width: 390, height: 844 }, { mode: "explore", folds: "open" });
    await page.goto(suite.base + "/?autorun=0");
    await page.getByTestId("foot-classroom").waitFor();
    await page.waitForLoadState("networkidle");
    assert.equal(await page.getByTestId("foot-class").count(), 0);
    await page.goto(suite.base + "/?autorun=0#classroom");
    await page.getByTestId("class-off").waitFor();
    for (const id of ["class-start", "class-join", "class-code-input"]) assert.equal(await page.getByTestId(id).count(), 0, id);
    const codes = await page.evaluate(async () => [(await fetch("/api/class", { method: "POST" })).status,
      (await fetch("/api/class/ABC234/answer?q=before&choice=0", { method: "POST" })).status]);
    assert.deepEqual(codes, [404, 404]);
    await page.close();
  });
});
