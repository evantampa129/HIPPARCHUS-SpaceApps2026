// HIPPARCHUS: pure helpers for a stored candidate: why it is listed, which checks passed or not, and the next step. No runtime imports.
export interface CheckInput { reasons: string[]; threshold: number | null; max: number | null; flagged: number; measurements: number }
export interface Check { name: string; result: "passed" | "not passed" | "not run" }

// One sentence: why this candidate is in the list at all.
export const whyListed = (c: CheckInput): string =>
  c.threshold !== null && c.max !== null
    ? `Listed because a difference reached ${c.max.toFixed(1)} on the uncalibrated score, above the stored threshold of ${c.threshold}.`
    : "Listed because a stored difference was flagged.";

// The server's own reasons decide every row except the flags, which the measurements carry. Nothing is computed about the sky here.
export function checksOf(c: CheckInput): Check[] {
  const has = (text: string) => c.reasons.some((r) => r.includes(text));
  return [
    { name: "No pipeline quality note on the stored measurements", result: c.flagged === 0 && c.measurements > 0 ? "passed" : "not passed" },
    { name: "At least two independent flagged measurements", result: has("fewer than two independent") ? "not passed" : "passed" },
    { name: "Enough independent controls to judge the family of tests", result: has("control sample cannot resolve") ? "not passed" : "passed" },
    { name: "Negative controls against a rule fixed in advance", result: has("negative controls were not run") ? "not run" : has("negative control failed") ? "not passed" : "passed" },
  ];
}

const STEPS: [string, string][] = [
  ["artifact indicator", "None: an artifact indicator explains it."],
  ["negative control failed", "None: the same signal appears where nothing should."],
  ["no empirical null", "Measure stars that should not change, of the same kind, before reading the score."],
  ["fewer than two independent", "Get a second, independent pair of observations of the same place."],
  ["negative controls were not run", "Write a pass rule first, then run the negative controls."],
  ["control sample cannot resolve", "Add independent control positions."],
  ["catalogue status", "Run the catalogue query to completion."],
];

// The first step that the server's reasons call for.
export const nextStep = (c: CheckInput): string =>
  STEPS.find(([key]) => c.reasons.some((r) => r.includes(key)))?.[1] ?? "A person reads the images and the measurements.";
