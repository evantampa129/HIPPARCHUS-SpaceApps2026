import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// urlstate.ts has no imports, so we transpile and load it on its own.
const source = await readFile(new URL("../src/urlstate.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const U = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const cases = JSON.parse(await readFile(new URL("../../backend/tests/fixtures/fov_cases.json", import.meta.url), "utf8")).cases;

const share = (o = {}) => ({ ra: "", dec: "", epoch: "", pmRa: "", pmDec: "", detector: "SPHEREx-D1", fov: "3", view: "analysis", embed: false, autorun: true, ...o });

test("the field-of-view rules give the verdict and the words the server gives (shared cases of backend/tests/fixtures/fov_cases.json)", () => {
  assert.ok(cases.length >= 25);
  for (const c of cases) {
    const r = U.checkFov(c.input);
    assert.equal(r.ok, c.ok, `verdict for ${JSON.stringify(c.input)}`);
    if (c.ok) assert.equal(r.arcmin, c.arcmin, c.input);
    else assert.equal(r.message, c.message, c.input);
  }
});

test("the default field adds nothing to a request; any other valid field adds fov_arcmin; an invalid one adds nothing", () => {
  assert.deepEqual(U.fovQuery("3"), {});
  assert.deepEqual(U.fovQuery("3.0"), {});
  assert.deepEqual(U.fovQuery("6"), { fov_arcmin: "6" });
  assert.deepEqual(U.fovQuery("6,5"), { fov_arcmin: "6.5" });
  assert.deepEqual(U.fovQuery("abc"), {});
  assert.deepEqual(U.fovQuery("99"), {});
});

test("the sentence under the control: default, live, stored-only (unavailable), error", () => {
  assert.equal(U.fovNotice("3", true).kind, "default");
  assert.match(U.fovNotice("3", true).text, /3 arcmin is the default and the size of every stored cutout/);
  const stored = U.fovNotice("6", true);
  assert.equal(stored.kind, "stored-only");
  assert.match(stored.text, /needs a live archive request/);
  assert.match(stored.text, /4 times the pixels of the default/);
  assert.match(stored.text, /unavailable/);
  assert.match(stored.text, /nothing is downloaded/);
  const live = U.fovNotice("6", false);
  assert.equal(live.kind, "live");
  assert.match(live.text, /more data to transfer/);
  assert.equal(U.fovNotice("1", false).kind, "error");
  assert.match(U.fovNotice("1", false).text, /outside the accepted range 2 to 12/);
});

test("decimal and sexagesimal positions are put in the form unchanged (the server's parser reads them, as for typing)", () => {
  const a = U.parseUrl("?ra=133.76&dec=-7.2424&detector=SPHEREx-D6&fov=6.5&view=spectral");
  assert.deepEqual(a.issues, []);
  assert.equal(a.hasPosition, true);
  assert.deepEqual([a.state.ra, a.state.dec, a.state.detector, a.state.fov, a.state.view], ["133.76", "-7.2424", "SPHEREx-D6", "6.5", "spectral"]);
  const b = U.parseUrl("?ra=08h55m10.831s&dec=-7d14m42.53s&epoch=2010.5&pm_ra=-8123.7&pm_dec=673.2");
  assert.deepEqual([b.state.ra, b.state.dec, b.state.epoch, b.state.pmRa, b.state.pmDec], ["08h55m10.831s", "-7d14m42.53s", "2010.5", "-8123.7", "673.2"]);
  const c = U.parseUrl("?ra=08%3A55%3A10.831&dec=-07%3A14%3A42.53");
  assert.deepEqual([c.state.ra, c.state.dec], ["08:55:10.831", "-07:14:42.53"]);
  const d = U.parseUrl("?ra=08+55+10.831&dec=-07+14+42.53");
  assert.deepEqual([d.state.ra, d.state.dec], ["08 55 10.831", "-07 14 42.53"]);
});

test("an empty or unrelated address changes nothing; unknown keys are ignored without a word", () => {
  for (const s of ["", "?", "?utm_source=x&foo=bar&cq=8df9&cs=a"]) {
    const r = U.parseUrl(s);
    assert.deepEqual(r.issues, [], s);
    assert.deepEqual(r.state, U.EMPTY_URL_STATE, s);
    assert.equal(r.hasPosition, false);
  }
});

test("the hash view wins over the view parameter, and every existing hash view still works", () => {
  for (const v of ["analysis", "sky", "spectral", "candidates"]) assert.equal(U.parseUrl("", `#${v}`).state.view, v);
  assert.equal(U.parseUrl("?view=sky", "#spectral").state.view, "spectral");
  assert.equal(U.parseUrl("?view=sky", "#unknown").state.view, "sky");
  assert.equal(U.parseUrl("?view=sky", "").state.view, "sky");
});

test("embed: 1 and true switch it on; 0 and false are off; anything else is off and said", () => {
  for (const v of ["1", "true", "TRUE"]) assert.equal(U.parseUrl(`?embed=${v}`).state.embed, true, v);
  for (const v of ["0", "false", ""]) { const r = U.parseUrl(`?embed=${v}`); assert.equal(r.state.embed, false); assert.deepEqual(r.issues, [], v); }
  const r = U.parseUrl("?embed=yes");
  assert.equal(r.state.embed, false);
  assert.match(r.issues[0].message, /embed “yes” is not 1/);
});

test("autorun=0 (or false) is the only way to switch it off", () => {
  assert.equal(U.parseUrl("?autorun=0").state.autorun, false);
  assert.equal(U.parseUrl("?autorun=false").state.autorun, false);
  assert.equal(U.parseUrl("?autorun=1").state.autorun, true);
  assert.equal(U.parseUrl("?autorun=maybe").state.autorun, true);
});

test("invalid values are refused with a precise message and never throw", () => {
  const r = U.parseUrl("?ra=1&dec=2&detector=D9&fov=99&view=nope");
  assert.deepEqual(r.issues.map((i) => i.key).sort(), ["detector", "fov", "view"]);
  assert.equal(r.state.detector, null);
  assert.equal(r.state.fov, null);
  assert.equal(r.state.view, null);
  assert.match(r.issues.find((i) => i.key === "fov").message, /^fov_arcmin 99 is outside the accepted range 2 to 12 arcmin\. The default 3 arcmin was kept\.$/);
  assert.match(r.issues.find((i) => i.key === "detector").message, /not one of SPHEREx-D1 \.\.\. SPHEREx-D6/);
  assert.match(U.parseUrl("?fov=6.05").issues[0].message, /multiple of 0\.1 arcmin/);
  assert.match(U.parseUrl("?fov=abc").issues[0].message, /not a number of arcminutes/);
  assert.match(U.parseUrl("?ra=1").issues[0].message, /ra but no dec/);
  assert.match(U.parseUrl("?dec=1").issues[0].message, /dec but no ra/);
});

test("very long values, control characters, repeated keys and a huge query are rejected", () => {
  const long = "1".repeat(U.MAX_VALUE + 1);
  const a = U.parseUrl(`?ra=${long}&dec=2`);
  assert.equal(a.state.ra, null);
  assert.match(a.issues[0].message, /longer than 64 characters/);
  assert.equal(U.parseUrl(`?ra=${"1".repeat(U.MAX_VALUE)}&dec=2`).state.ra.length, U.MAX_VALUE);
  const b = U.parseUrl("?ra=1%00&dec=2");
  assert.equal(b.state.ra, null);
  assert.match(b.issues[0].message, /control characters/);
  const c = U.parseUrl("?ra=1&ra=2&dec=3");
  assert.equal(c.state.ra, "1");
  assert.match(c.issues[0].message, /ra 2 times; the first value was used/);
  const d = U.parseUrl("?" + "a=1&".repeat(600));
  assert.deepEqual(d.state, U.EMPTY_URL_STATE);
  assert.match(d.issues[0].message, /all of it was ignored/);
  assert.equal(U.parseUrl(`?fov=${"9".repeat(40)}`).state.fov, null);
});

test("no input makes the parser throw", () => {
  const nasty = ["?%", "?%E0%A4%A", "?=&=&&", "?ra", "?ra=&dec=", "?\u0000", "?ra=\ud800", "?__proto__=1&constructor=2", "?ra[]=1", "#", "?view=__proto__", "?fov=%", "?" + "%41".repeat(900)];
  for (const s of nasty) for (const h of ["", "#sky", "#%", "#__proto__"]) assert.doesNotThrow(() => U.parseUrl(s, h), `${s} ${h}`);
  let seed = 7;
  // Small seeded random generator, so the fuzz cases are repeatable.
  const rnd = () => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;
  const alphabet = "?&=%#abcrdeclfovwi0123456789.:+-_ é\u0000";
  for (let i = 0; i < 400; i++) {
    let s = "?";
    for (let k = 0, n = Math.floor(rnd() * 60); k < n; k++) s += alphabet[Math.floor(rnd() * alphabet.length)];
    assert.doesNotThrow(() => U.parseUrl(s, ""), s);
  }
});

test("a link round-trips: the state we write is the state we read", () => {
  const s = share({ ra: "08h55m10.831s", dec: "-7d14m42.53s", epoch: "2010.5", pmRa: "-8123.7", pmDec: "673.2", detector: "SPHEREx-D6", fov: "6.5", view: "spectral", embed: true, autorun: false });
  const link = U.shareLink("http://127.0.0.1:1/", s);
  const r = U.parseUrl(link.slice(link.indexOf("?")));
  assert.deepEqual(r.issues, []);
  assert.deepEqual(r.state, { ra: s.ra, dec: s.dec, epoch: s.epoch, pmRa: s.pmRa, pmDec: s.pmDec, detector: s.detector, fov: "6.5", view: "spectral", embed: true, autorun: false, star: null });
  const plain = share({ ra: "76.956", dec: "30.401" });
  assert.equal(U.shareLink("http://h/", plain), "http://h/?ra=76.956&dec=30.401&detector=SPHEREx-D1");
  // sexagesimal with colons and spaces survives the encoding
  for (const [ra, dec] of [["08:55:10.831", "-07:14:42.53"], ["08 55 10.831", "-07 14 42.53"], ["133.7951", "-7.2451"]]) {
    const q = U.shareLink("http://h/", share({ ra, dec })).split("?")[1];
    const back = U.parseUrl("?" + q).state;
    assert.deepEqual([back.ra, back.dec], [ra, dec]);
  }
});

test("the default field and the analysis view are not written; an empty form writes nothing", () => {
  assert.equal(U.shareLink("http://h/", share()), "http://h/");
  assert.ok(!U.buildSearch("", share({ ra: "1", dec: "2", fov: "3" }), { view: true }).includes("fov"));
  assert.ok(!U.buildSearch("", share({ ra: "1", dec: "2", view: "analysis" }), { view: true }).includes("view"));
  assert.ok(U.buildSearch("", share({ ra: "1", dec: "2", view: "sky" }), { view: true }).includes("view=sky"));
  assert.ok(!U.buildSearch("", share({ ra: "1", dec: "2", view: "sky" }), { view: false }).includes("view"), "the page's own address keeps the view in the hash");
  assert.ok(!U.buildSearch("", share({ ra: "1", dec: "2", fov: "abc" }), { view: true }).includes("fov"), "an unusable field is never written");
  assert.ok(!U.buildSearch("", share({ ra: "1".repeat(65), dec: "2" }), { view: true }).includes("ra="), "a value over the limit is never written");
});

test("rewriting the page's address keeps unknown keys and removes the keys we own when they are empty", () => {
  const cur = "?utm_source=x&ra=1&dec=2&fov=6&cq=8df9&embed=1";
  const next = U.buildSearch(cur, share({ ra: "3", dec: "4", embed: true }), { view: false });
  const p = new URLSearchParams(next);
  assert.equal(p.get("utm_source"), "x");
  assert.equal(p.get("cq"), "8df9");
  assert.equal(p.get("ra"), "3");
  assert.equal(p.get("fov"), null, "the field went back to the default");
  assert.equal(p.get("embed"), "1");
  assert.equal(U.buildSearch("?ra=1&dec=2", share(), { view: false }), "");
});

const presets = [{ id: "rw_aur", ra: 76.956, dec: 30.401, detector: "SPHEREx-D1" }, { id: "wise0855", ra: 133.76, dec: -7.2424, detector: "SPHEREx-D6" }, { id: "barnard", ra: 269.4463, dec: 4.7667, detector: "SPHEREx-D6" }];
const ctx = (o = {}) => ({ hasUrlPosition: true, autorun: true, view: "analysis", storedOnly: true, ra: "76.956", dec: "30.401", detector: "SPHEREx-D1", fov: "3", presets, ...o });

test("auto-run rule: a page without a position in its link starts nothing", () => {
  assert.equal(U.autorunPlan(ctx({ hasUrlPosition: false })).run, "none");
});

// RULE CHANGE (owner): a position within the preset radius opens the stored result of that preset directly ("preset"), on any server; it no
// longer waits for a click on a live server and no longer needs the exact coordinates.
test("auto-run rule: a stored preset at the default field opens its stored result, on a stored-only server and on a live one", () => {
  for (const storedOnly of [true, false]) {
    const p = U.autorunPlan(ctx({ storedOnly }));
    assert.equal(p.run, "preset"); assert.equal(p.presetId, "rw_aur");
    assert.match(p.reason, /stored result was opened. Nothing was requested from the archive/);
    assert.equal(U.autorunPlan(ctx({ storedOnly, ra: "133.76", dec: "-7.2424", detector: "SPHEREx-D6" })).presetId, "wise0855");
  }
});
test("item 13: the shared Barnard link opens Barnard's stored result; a link without a detector still finds it; a different detector does not", () => {
  const link = U.parseUrl("?ra=269.4463&dec=4.7667&detector=SPHEREx-D6");
  assert.equal(link.hasPosition, true);
  const at = (o = {}) => U.autorunPlan(ctx({ storedOnly: false, ra: "269.4463", dec: "4.7667", detector: "SPHEREx-D6", ...o }));
  assert.equal(at().presetId, "barnard");
  assert.equal(at({ detector: "SPHEREx-D1", linkDetector: null }).presetId, "barnard", "no detector in the link: the preset's own");
  assert.equal(at({ detector: "SPHEREx-D2" }).run, "search", "another detector is not the stored result");
  assert.equal(at({ ra: "269.4503" }).presetId, "barnard", "within the radius");
  assert.equal(at({ ra: "269.5" }).run, "search", "outside the radius");
  assert.equal(U.parseUrl("?star=barnard").state.star, "barnard");
  assert.match(U.parseUrl("?star=a b!").issues[0].message, /not a star id/);
  assert.equal(U.starLink("http://h/", "rw_aur"), "http://h/?star=rw_aur");
  assert.equal(U.positionLink("http://h/", 1.5, -2, "SPHEREx-D3"), "http://h/?ra=1.5&dec=-2&detector=SPHEREx-D3");
});

test("auto-run rule: stored-only server, preset position at another detector or field -> only the search; not a preset -> nothing", () => {
  assert.equal(U.autorunPlan(ctx({ detector: "SPHEREx-D2" })).run, "search");
  const bigger = U.autorunPlan(ctx({ fov: "6" }));
  assert.equal(bigger.run, "search");
  assert.match(bigger.reason, /needs a live archive request/);
  const other = U.autorunPlan(ctx({ ra: "08h55m10.831s", dec: "-7d14m42.53s" }));
  assert.equal(other.run, "none");
  assert.match(other.reason, /stored-only and the position is not a stored preset/);
  assert.equal(U.autorunPlan(ctx({ ra: "10", dec: "10" })).run, "none");
  assert.equal(U.autorunPlan(ctx({ ra: "76.9560001", dec: "30.401" })).run, "preset", "item 13: a preset by its position within the radius, not only by the exact coordinates");
});

test("auto-run rule: a live server never starts an analysis by itself, only the search", () => {
  for (const o of [{ fov: "6" }, { ra: "10", dec: "10" }, { ra: "08h55m10.831s", dec: "-7d14m42.53s" }]) {
    const p = U.autorunPlan(ctx({ storedOnly: false, ...o }));
    assert.equal(p.run, "search", JSON.stringify(o));
    assert.match(p.reason, /starts only when you click/);
  }
});

test("auto-run rule: autorun=0, another view and an unusable field start nothing, whatever the server", () => {
  for (const storedOnly of [true, false]) {
    assert.equal(U.autorunPlan(ctx({ storedOnly, autorun: false })).run, "none");
    assert.equal(U.autorunPlan(ctx({ storedOnly, view: "sky" })).run, "none");
    assert.equal(U.autorunPlan(ctx({ storedOnly, fov: "abc" })).run, "none");
  }
});

test("A8 item 9: the stored example is named by ?example=moving alone, never with star, ra, dec or detector, and any other result drops it", () => {
  const base = share({ ra: "150.5", dec: "2.5", star: "rw_aur" });
  const ex = U.buildSearch("?star=rw_aur&ra=1&dec=2&detector=SPHEREx-D1", { ...base, example: true }, { view: false });
  assert.equal(new URLSearchParams(ex).get("example"), "moving");
  for (const k of ["star", "ra", "dec", "detector"]) assert.equal(new URLSearchParams(ex).has(k), false, k);
  const next = U.buildSearch("?example=moving", { ...base, example: false }, { view: false });
  assert.equal(new URLSearchParams(next).has("example"), false);
  assert.equal(new URLSearchParams(next).get("star"), "rw_aur");
  const pos = U.buildSearch("?example=moving", share({ ra: "10", dec: "20" }), { view: false });
  assert.equal(new URLSearchParams(pos).has("example"), false);
});
