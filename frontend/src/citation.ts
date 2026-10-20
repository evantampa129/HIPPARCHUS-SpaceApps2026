// HIPPARCHUS: the text of the "Copy citation" button: the data DOIs of the result shown. Pure helper, no runtime imports (tests/citation.test.mjs transpiles it alone).
// It lists only what the result itself carries (the release and the DOI of every epoch's observation); it invents no reference.
export interface CitationEpoch { provenance: { obs: { doi: string; release: string } } }

export const CITATION_LABEL = "Copy citation";
/** Shown when the browser refuses the clipboard: the citation text itself is then shown, selectable, under this line. */
export const CITATION_FAILED = "Could not copy, select the text below";

/** One entry per distinct (release, DOI) of the epochs, in order of appearance. */
export function dataDois(epochs: CitationEpoch[]): { release: string; doi: string }[] {
  const seen = new Set<string>(), out: { release: string; doi: string }[] = [];
  for (const e of epochs) {
    const o = e.provenance?.obs;
    if (!o?.doi) continue;
    const key = `${o.release}|${o.doi}`;
    if (!seen.has(key)) { seen.add(key); out.push({ release: o.release, doi: o.doi }); }
  }
  return out;
}

/** The citation text, or null when the result carries no DOI (the button is then not shown). */
export function citationText(epochs: CitationEpoch[], position?: { ra: number; dec: number }): string | null {
  const ds = dataDois(epochs);
  if (!ds.length) return null;
  const data = ds.map((d) => `SPHEREx ${d.release} (https://doi.org/${d.doi})`).join("; ");
  const where = position ? ` at RA ${position.ra.toFixed(4)}°, Dec ${position.dec.toFixed(4)}°` : "";
  return `Data: ${data}, from the NASA/IPAC Infrared Science Archive (IRSA)${where}. Analysed with HIPPARCHUS, a student project of team AETHENOVA, not a NASA product.`;
}
