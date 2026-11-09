// Guards the links that open a position in Aladin Lite, WiseView and SIMBAD.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
// Transpile the module under test and import it, so the test needs no build step.
const src = readFileSync(new URL("../src/openIn.ts", import.meta.url), "utf8");
const m = await import("data:text/javascript;base64," + Buffer.from(ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 } }).outputText).toString("base64"));
test("Aladin Lite link carries the position in decimal degrees and the field in degrees", () => {
  assert.equal(m.aladinUrl(279.2347, 38.7837), "https://aladin.cds.unistra.fr/AladinLite/?ra=279.2347&dec=38.7837&fov=0.05");
  assert.equal(m.aladinUrl(76.956, 30.401, 0.1), "https://aladin.cds.unistra.fr/AladinLite/?ra=76.956&dec=30.401&fov=0.1");
});
test("WiseView link carries ra, dec and the size in arcseconds in the address fragment", () => {
  assert.equal(m.wiseviewUrl(133.786245, -7.244372), "http://byw.tools/wiseview#ra=133.786245&dec=-7.244372&size=176");
});
test("a negative declination keeps its minus sign and nothing is percent-encoded or turned into a plus", () => {
  for (const u of [m.aladinUrl(10, -45.5), m.wiseviewUrl(10, -45.5)]) { assert.match(u, /dec=-45\.5/); assert.doesNotMatch(u, /%|\+/); }
});
test("RA near 0 and 360 wraps into [0, 360) and never prints 360", () => {
  assert.match(m.aladinUrl(359.9999995, 0), /ra=0&/); assert.match(m.aladinUrl(360, 0), /ra=0&/); assert.match(m.aladinUrl(-0.0001, 0), /ra=359\.9999&/);
  assert.match(m.wiseviewUrl(0.0000004, 1), /ra=0&/); assert.match(m.wiseviewUrl(359.999999, 1), /ra=359\.999999&/);
});
test("declination is clamped and six decimals are kept", () => { assert.match(m.aladinUrl(1, -90.0000001), /dec=-90&/); assert.match(m.aladinUrl(1.23456789, 2.3456789), /ra=1\.234568&dec=2\.345679/); });
test("validPosition rejects non-numbers and an impossible declination", () => { assert.ok(m.validPosition(10, 20)); assert.ok(!m.validPosition(NaN, 1)); assert.ok(!m.validPosition(1, 91)); });
test("SIMBAD coordinate query: decimal degrees, the + of Dec as %2B, the space as +, radius 1 arcmin", () => {
  assert.equal(m.simbadUrl(279.2347, 38.7837), "https://simbad.cds.unistra.fr/simbad/sim-coo?Coord=279.2347+%2B38.7837&Radius=1&Radius.unit=arcmin");
  assert.equal(m.simbadUrl(10, -45.5), "https://simbad.cds.unistra.fr/simbad/sim-coo?Coord=10+-45.5&Radius=1&Radius.unit=arcmin");
  assert.equal(m.simbadUrl(10, 0), "https://simbad.cds.unistra.fr/simbad/sim-coo?Coord=10+%2B0&Radius=1&Radius.unit=arcmin");
});
test("SIMBAD: RA near 0 and 360 wraps and never prints 360; the declination is clamped", () => {
  assert.match(m.simbadUrl(359.9999995, 5), /Coord=0\+%2B5&/); assert.match(m.simbadUrl(360, 5), /Coord=0\+%2B5&/); assert.match(m.simbadUrl(-0.0001, -5), /Coord=359\.9999\+-5&/);
  assert.match(m.simbadUrl(1, 91), /\+%2B90&/); assert.match(m.simbadUrl(1, -91), /\+-90&/);
});

test("a preset star opens in SIMBAD by its name (sim-id), a free position keeps the cone search", () => {
  assert.equal(m.simbadLink(269.45, 4.69, "NAME Barnard's star"), "https://simbad.cds.unistra.fr/simbad/sim-id?Ident=NAME%20Barnard's%20star");
  assert.equal(m.simbadLink(76.9, 30.4, "V* RW Aur"), "https://simbad.cds.unistra.fr/simbad/sim-id?Ident=V*%20RW%20Aur");
  assert.equal(m.simbadLink(279.2347, 38.7837), m.simbadUrl(279.2347, 38.7837));
  assert.equal(m.simbadLink(279.2347, 38.7837, "  "), m.simbadUrl(279.2347, 38.7837));
  assert.match(m.simbadLink(1, 2, "NAME Barnard's star"), /sim-id\?Ident=/); assert.doesNotMatch(m.simbadLink(1, 2, "NAME Barnard's star"), /sim-coo/);
});
