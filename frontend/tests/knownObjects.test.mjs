// Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
import test from "node:test";
import assert from "node:assert/strict";
import { knownOnFrame, knownWords } from "../src/skyFilm.ts";

const film = { ra: 201.4, dec: -8.212, fov_arcmin: 6, size_px: 117, pixel_arcsec: 3.075 };
const object = { name: "216 Kleopatra", ra: 201.4, dec: -8.212, v: 12.8, rate_arcsec_h: 62 };
const answer = (status) => ({ status, objects: [], limit_mag: 19, source: "" });

test("a predicted object is placed on the picture and one outside is left out", () => {
  const got = knownOnFrame(film, [object, { ...object, name: "far", ra: 202 }]);
  assert.equal(got.length, 1);
  assert.ok(Math.abs(got[0].left - 50) < 1 && Math.abs(got[0].top - 50) < 1);
});

test("an unavailable or busy lookup never reads as an empty field", () => {
  for (const s of ["unavailable", "busy", "working"]) assert.doesNotMatch(knownWords(answer(s), 0), /predicts no/);
  assert.match(knownWords(answer("ok"), 0), /predicts no/);
  assert.match(knownWords(answer("ok"), 1), /not a detection/);
});
