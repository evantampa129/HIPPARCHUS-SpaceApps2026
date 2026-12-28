// HIPPARCHUS: how many pairs reach the rule, apart from the result view so that the first screen does not load that view to count them.
// Pipeline stage: Explain. Inputs: a result's comparisons. Outputs: counts.
import type { Analysis } from "./api";
import { FLOOR_INFO } from "./Home";

/** How many valid pairs reach the 5σ rule under each error model (statistical only, central floor, conservative floor); the floors count only pairs that carry one. */
export function ruleCounts(r: Pick<Analysis, "comparisons">): { n: number; stat: number; central: number | null; conservative: number | null } {
  const rule = FLOOR_INFO.rule_sigma, c = r.comparisons;
  const ge = (v: number | null | undefined) => v != null && Math.abs(v) >= rule;
  const has = (k: "significance_with_floor" | "significance_with_floor_conservative") => c.length > 0 && c.every((p) => p[k] != null);
  return {
    n: c.length, stat: c.filter((p) => ge(p.significance)).length,
    central: has("significance_with_floor") ? c.filter((p) => ge(p.significance_with_floor)).length : null,
    conservative: has("significance_with_floor_conservative") ? c.filter((p) => ge(p.significance_with_floor_conservative)).length : null,
  };
}
