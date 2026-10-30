import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";
// Why a "likely" chip is not "changed": the same fixture as backend/tests/test_display_verdict_because.py. likelyBecause comes from verdict.ts without its import line.
const verdictSrc = (await readFile(new URL("../src/verdict.ts", import.meta.url), "utf8")).replace(/^import \{ withinAllowance \} from "\.\/plain";\nexport \{ withinAllowance \};\n/m, "");
const { outputText } = ts.transpileModule(verdictSrc, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } });
const V = await import(`data:text/javascript,${encodeURIComponent(outputText)}`);
const rule = JSON.parse(await readFile(new URL("./fixtures/verdict_rule_cases.json", import.meta.url), "utf8"));
const likely = rule.cases.filter((c) => c.chip === "likely");
test("the fixture has the cautious case and a control case", () => assert.deepEqual([...new Set(likely.map((c) => c.because))].sort(), ["cautious", "control"]));
for (const c of likely) test(`same numbers, same reason: ${c.name.slice(0, 60)}`, () => assert.equal(V.likelyBecause({ comparisons: c.pairs }), c.because));
