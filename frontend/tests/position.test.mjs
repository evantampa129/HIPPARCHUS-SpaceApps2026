import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

// position.ts has no runtime imports (only types), so we can transpile and load it on its own.
const source = await readFile(new URL("../src/position.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const P = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);

const inputs = (o = {}) => ({ ra: "", dec: "", epoch: "", pmRa: "", pmDec: "", ...o });
const result = (o = {}) => ({
  ra: 133.7951291667, dec: -7.2451472222, ra_sexagesimal: "08h55m10.831s", dec_sexagesimal: "-07d14m42.53s", ra_read_as: "hours", dec_read_as: "sexagesimal degrees",
  input: { ra: 133.7951291667, dec: -7.2451472222, epoch: null, pm_ra_masyr: null, pm_dec_masyr: null },
  propagation: { applied: false, from_epoch: null, to_epoch: 2026, shift_arcsec: 0, east_arcsec: 0, north_arcsec: 0, note: "No epoch and proper motion given." },
  cutout: { size_arcsec: 180, half_width_arcsec: 90 }, nearest_target: null, preset_suggestion: null, warnings: [], stored_only: true, ...o });

test("a plain RA/Dec request carries no optional parameter (the request it always was)", () => {
  assert.deepEqual(P.positionParams(inputs({ ra: " 76.956 ", dec: "30.401" })), { ra: "76.956", dec: "30.401" });
  assert.deepEqual(P.positionParams(inputs({ ra: "08h55m10.831s", dec: "-7d14m42.53s", epoch: "2010.5", pmRa: "-8123.7", pmDec: "673.2" })),
    { ra: "08h55m10.831s", dec: "-7d14m42.53s", epoch: "2010.5", pm_ra: "-8123.7", pm_dec: "673.2" });
});

test("plain decimals go to the archive exactly as typed; anything else goes out as the resolved degrees at 2026.0", () => {
  const preset = result({ ra: 133.76, dec: -7.2424 });
  assert.deepEqual(P.archiveCoords(inputs({ ra: "133.7600", dec: "-7.2424" }), preset), { ra: "133.7600", dec: "-7.2424" });
  assert.deepEqual(P.archiveCoords(inputs({ ra: "08h55m10.831s", dec: "-7d14m42.53s" }), result()), { ra: "133.795129", dec: "-7.245147" });
  assert.deepEqual(P.archiveCoords(inputs({ ra: "133.76", dec: "-7.2424", epoch: "2010.5", pmRa: "1", pmDec: "1" }), result({ ra: 133.759, dec: -7.2423 })), { ra: "133.759", dec: "-7.2423" });
  // "360" is wrapped to 0 by the server, so we must not send the typed 360 (the API refuses it)
  assert.deepEqual(P.archiveCoords(inputs({ ra: "360", dec: "0" }), result({ ra: 0, dec: 0 })), { ra: "0", dec: "0" });
});

test("only a warning (target outside the cutout) holds the request; cautions and notes never do", () => {
  const w = (severity) => ({ code: "X", severity, message: "m", target_id: null });
  assert.equal(P.blockingWarnings(result({ warnings: [w("caution"), w("info")] })).length, 0);
  assert.equal(P.blockingWarnings(result({ warnings: [w("caution"), w("warning")] })).length, 1);
  assert.equal(P.blockingWarnings(null).length, 0);
});

test("the live-region sentences show the parsed decimals of the official WISE 0855 coordinates and the propagation", () => {
  const lines = P.noticeLines(result());
  assert.match(lines[0], /RA 133\.7951292° \(hours\)/);
  assert.match(lines[0], /Dec −7\.2451472° \(sexagesimal degrees\)/);
  assert.match(lines[0], /08h55m10\.831s, -07d14m42\.53s/);
  assert.match(lines[0], /epoch 2026 \(none given, so taken as 2026\)/, "the epoch of the typed position is named");
  assert.equal(lines.length, 2);
  const moved = P.noticeLines(result({ ra: 133.7598708, dec: -7.2422474, propagation: { applied: true, from_epoch: 2010.5, to_epoch: 2026, shift_arcsec: 126.3, east_arcsec: -125.9, north_arcsec: 10.4, note: "Moved from epoch 2010.5 to 2026." } }));
  assert.equal(moved.length, 3);
  assert.match(moved[2], /RA 133\.7598708°, Dec −7\.2422474° \(epoch 2026\)/);
  assert.doesNotMatch(moved[0], /08h55m/, "the typed degrees are not shown beside the sexagesimal text of the moved position");
  assert.match(moved[2], /08h55m10\.831s, -07d14m42\.53s at epoch 2026\./, "the sexagesimal text carries its epoch");
  assert.match(moved[0], /epoch 2010\.5 \(as given\)/);
});

test("the official-coordinates action fills every field as text", () => {
  const v = P.officialInputs({ ra_text: "08h55m10.831s", dec_text: "-7d14m42.53s", epoch: 2010.5, pm_ra_masyr: -8123.7, pm_dec_masyr: 673.2 });
  assert.deepEqual(v, { ra: "08h55m10.831s", dec: "-7d14m42.53s", epoch: "2010.5", pmRa: "-8123.7", pmDec: "673.2" });
});

test("inputs keys ignore surrounding blanks and tell different inputs apart", () => {
  assert.equal(P.inputsKey(inputs({ ra: " 1 ", dec: "2" })), P.inputsKey(inputs({ ra: "1", dec: "2 " })));
  assert.notEqual(P.inputsKey(inputs({ ra: "1", dec: "2" })), P.inputsKey(inputs({ ra: "1", dec: "2", epoch: "2000" })));
  assert.ok(P.isPlainDecimal("-7.25") && P.isPlainDecimal("+3") && P.isPlainDecimal(".5") && !P.isPlainDecimal("08:55:10") && !P.isPlainDecimal("1e3") && !P.isPlainDecimal(""));
});
