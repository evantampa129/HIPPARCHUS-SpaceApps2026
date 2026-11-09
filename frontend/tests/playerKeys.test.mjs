// Guards the keyboard shortcuts of the frame player.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/playerKeys.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
const on = (tagName, attrs = {}, extra = {}) => ({ tagName, isContentEditable: false, getAttribute: (n) => attrs[n] ?? null, ...extra });
const press = (key, target = on("BODY"), more = {}) => m.playerKey({ key, target, ...more });

test("the four shortcuts on the page", () => {
  assert.equal(press(" "), "toggle"); assert.equal(press("ArrowLeft"), "back"); assert.equal(press("ArrowRight"), "forward");
  assert.equal(press("l"), "loop"); assert.equal(press("L"), "loop");
});
test("never while typing in a form field", () => {
  for (const t of [on("INPUT", { type: "text" }), on("TEXTAREA"), on("SELECT"), on("DIV", { role: "textbox" }), on("DIV", {}, { isContentEditable: true })])
    for (const k of [" ", "ArrowLeft", "ArrowRight", "l", "L"]) assert.equal(press(k, t), null, `${t.tagName} ${k}`);
});
test("Space is left to a focused button or link, the arrows and L still work there", () => {
  assert.equal(press(" ", on("BUTTON")), null); assert.equal(press(" ", on("A")), null);
  assert.equal(press("ArrowRight", on("BUTTON")), "forward"); assert.equal(press("l", on("BUTTON")), "loop");
});
test("a control that owns the arrows (a slider, a tab) keeps them", () => {
  assert.equal(press("ArrowLeft", on("DIV", { role: "slider" })), null); assert.equal(press("ArrowRight", on("BUTTON", { role: "tab" })), null);
});
test("browser and system shortcuts are not taken, and other keys are ignored", () => {
  assert.equal(press("l", on("BODY"), { ctrlKey: true }), null); assert.equal(press("ArrowLeft", on("BODY"), { altKey: true }), null);
  assert.equal(press("ArrowLeft", on("BODY"), { metaKey: true }), null); assert.equal(press("x"), null);
  assert.equal(press(" ", on("BODY"), { defaultPrevented: true }), null);
});
