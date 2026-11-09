// A searched star that has a stored analysis: its stored answer first, the live run only as a labelled "Quick look".
import { floorsInMag } from "./magnitude";
import { Chip } from "./Chip";
import type { StoredAnalysis } from "./storedMatch";

// Card for a stored result with a quick-open button.
export function StoredCard({ s, onQuick, busy }: { s: StoredAnalysis; onQuick: () => void; busy: boolean }) {
  const pct = (x: number) => `${+(x * 100).toFixed(1)}%`;
  return (
    <section className="card stored-card" aria-labelledby="stored-h" data-testid="stored-card">
      <p className="eyebrow">{s.name.toUpperCase()} · SPHEREx {s.detector.replace("SPHEREx-", "")} · STORED ANALYSIS</p>
      <h2 id="stored-h">{s.name}: {s.chip.toLowerCase()} <Chip kind={s.kind} /></h2>
      <p data-testid="stored-summary">
        We measured every epoch of this star once and stored the result: {s.valid_pairs} valid pairs from {s.n_usable} usable photos (of {s.n_epochs}).
        {" "}Changes of 5σ or more: {s.flagged_no_floor} by photon noise alone, {s.flagged_central_floor} with the {floorsInMag(pct(s.floor_central), [s.floor_central])} calibration floor, {s.flagged_conservative_floor} with the cautious {floorsInMag(pct(s.floor_conservative), [s.floor_conservative])} floor.
      </p>
      <p className="astro-buttons">
        <button type="button" className="btn" onClick={onQuick} disabled={busy} data-testid="quick-look">Quick look</button>
        <span className="hint"> A live check of a limited number of epochs; the answer says how many it used. Its verdict may differ from the stored one above.</span>
      </p>
    </section>
  );
}
