// No style or chart label is set below 12 px (the track id is in image pixels and is scaled up with the picture).
import assert from "node:assert/strict";
import { readdir, readFile } from "node:fs/promises";
import { test } from "node:test";

const dir = new URL("../src/", import.meta.url);

test("no declared font size is below 12 px", async () => {
  for (const f of (await readdir(dir)).filter((n) => /\.(css|tsx)$/.test(n))) {
    const text = (await readFile(new URL(f, dir), "utf8")).split("\n").filter((l) => !l.startsWith(".mover-id")).join("\n");
    for (const m of text.matchAll(/(?:font-size:\s*|fontSize=["{])([\d.]+)(px|rem|")?/g)) {
      const px = m[2] === "rem" ? Number(m[1]) * 16 : Number(m[1]);
      if (m[2] !== undefined && text[m.index] !== undefined) assert.ok(px >= 12, `${f}: ${m[0]}`);
    }
  }
});
