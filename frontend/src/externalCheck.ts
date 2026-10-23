// HIPPARCHUS: pure helpers for the independent ASAS-SN check of RW Aurigae (stored evidence, display only). No runtime imports.
export interface ExternalPair { from: string; to: string; delta_mag: number; ground_direction: string; spherex_direction: string; outcome: string }
export interface ExternalCheck {
  name: string; label: string; service: string; verdict: string; pairs: ExternalPair[]; caveats: string[]; acknowledgement: string;
}

export function validExternal(v: unknown): v is ExternalCheck {
  const o = v as ExternalCheck | null;
  return !!o && Array.isArray(o.pairs) && o.pairs.length > 0 && Array.isArray(o.caveats) && typeof o.verdict === "string" && o.pairs.every((p) => typeof p.delta_mag === "number");
}

/** One pair as a sentence: the ground-based change and whether its direction agrees with the SPHEREx one. */
export function externalPairSentence(p: ExternalPair): string {
  const mag = Math.abs(p.delta_mag).toFixed(2);
  const agree = p.outcome === "consistent" ? "the direction agrees with SPHEREx" : `the outcome is "${p.outcome}"`;
  return `From ${p.from} to ${p.to} the ground-based g-band light was ${p.ground_direction}, by ${mag} mag; ${agree} (${p.spherex_direction}).`;
}
