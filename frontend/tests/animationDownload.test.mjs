// Guards the animation download URL (format, speed, flagged frames) and its plain error messages.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/animationDownload.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("the URL carries the format, the speed and whether flagged frames are in", () => {
  assert.equal(m.animationUrl("/api", "abc", "gif", 2, true), "/api/analysis/abc/animation.gif?speed=2&flagged=true");
  assert.equal(m.animationUrl("", "abc", "mp4", 0.5, false), "/analysis/abc/animation.mp4?speed=0.5&flagged=false");
});
test("the errors say why, in plain words", () => {
  assert.match(m.animationError("mp4", 501), /ffmpeg/);
  assert.match(m.animationError("gif", 409), /two frames/);
  assert.match(m.animationError("gif", 500), /GIF could not be made/);
});
