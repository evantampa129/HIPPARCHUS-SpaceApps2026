// Guards the co-added image paths, labels and captions per detector.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";
const source = await readFile(new URL("../src/detectorCoadd.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const D = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
test("paths", () => { assert.equal(D.coaddListPath("abc"), "/combine/abc/detector_coadds"); assert.equal(D.coaddImagePath("abc", 3), "/combine/abc/detector_coadd.png?detector=3"); });
test("label says median of N epochs and the detector", () => assert.equal(D.coaddLabel({ detector: 6, n_epochs: 12 }), "Median of 12 epochs, detector D6"));
test("valid", () => { assert.ok(D.validCoadds({ detectors: [], note: "n" })); assert.ok(!D.validCoadds({ detectors: 1 })); });

test("a detector without an image gets a caption with the reason", () => assert.equal(D.coaddOtherLabel({ detector: 2, n_epochs: 0, reason: "only one usable epoch" }), "Detector D2: no co-added image, only one usable epoch."));
