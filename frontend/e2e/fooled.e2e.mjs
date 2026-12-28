// Written mostly by an AI coding assistant (Anthropic Claude).
// "Make a false discovery": four steps on the stored pairs, in under a minute of clicks, on a phone and a wide screen, in both themes.
import assert from "node:assert/strict";
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { root, startSuite } from "./harness.mjs";

const axeSource = readFileSync(createRequire(import.meta.url).resolve("axe-core"), "utf8");
const data = JSON.parse(readFileSync(join(root, "frontend", "public", "fooled", "data.json"), "utf8"));
const shots = process.env.FOOLED_SHOTS;

describe("make a false discovery (offline, stored pairs)", () => {
  let suite;
  before(async () => { suite = await startSuite({ probePath: "/api/targets" }); });
  after(async () => { await suite?.stop(); });

  for (const theme of ["light", "dark"]) for (const [width, height] of [[390, 844], [1300, 900]]) {
    test(`four steps: refusal with its reason, then a pair that passes (${theme}, ${width} px)`, async () => {
      const page = await suite.newPage({ width, height }, { mode: "explore" });
      await page.addInitScript((t) => window.localStorage.setItem("hipparchus.theme", t), theme);
      await page.goto(suite.base + "/?autorun=0");
      await page.getByTestId("fooled-open").click();
      await page.getByTestId("fooled-text").waitFor();
      const text = () => page.getByTestId("fooled-text").innerText();
      const expected = [
        [/minutes apart\. Did the star change\?/],
        [new RegExp(`differs by ${data.refused.percent}%`)],
        [/refuses this pair/, /different wavelengths/, /143 of 153 clean pairs/, /does not mean the star stayed the same/],
        [/Likely changed, not confirmed/, new RegExp(`×${data.passing.ratio}`), /calibration shift remains possible/],
      ];
      for (let step = 0; step < 4; step++) {
        assert.match(await page.getByTestId("fooled-step").innerText(), new RegExp(`Step ${step + 1} of 4`));
        for (const re of expected[step]) assert.match(await text(), re);
        await page.waitForFunction(() => [...document.querySelectorAll(".fooled img")].every((i) => i.complete && i.naturalWidth > 0));
        assert.equal(await page.locator(".fooled img").count(), step === 1 || step === 2 ? 3 : 2);   // the subtraction is shown while the change is being judged
        await page.addScriptTag({ content: axeSource });
        const bad = await page.evaluate(async () => (await window.axe.run(".fooled")).violations.map((v) => `${v.id}: ${v.nodes[0]?.target}`));
        assert.deepEqual(bad, []);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "no sideways scroll");
        const box = await page.getByTestId("fooled-next").boundingBox();
        assert.ok(box.height >= 44, `the button is ${box.height} px tall`);
        if (shots) { mkdirSync(shots, { recursive: true }); await page.getByTestId("fooled").screenshot({ path: join(shots, `${theme}-${width}-${step + 1}.png`) }); }
        await page.getByTestId("fooled-next").focus();
        await page.keyboard.press("Enter");
        assert.equal(await page.evaluate(() => document.activeElement?.tagName), "H3", "the new step is announced from its heading");
      }
      assert.match(await page.getByTestId("fooled-step").innerText(), /Step 1 of 4/);
      await page.getByTestId("fooled-back").click();
      await page.getByTestId("fooled-open").waitFor();
      await page.close();
    });
  }
});
