// HIPPARCHUS: R Draconis against ASAS-SN. Pipeline stage: Explain.
// Inputs: GET /optical_check/{id} (stored ASAS-SN g-band daily medians on SPHEREx dates). Draws nothing when none exists. Context only, never a confirmation.
import { useEffect, useState } from "react";
import { observe } from "./api";
import { OpticalCheck as Optical, opticalPoints, opticalSentence, validOptical } from "./opticalCheck";

export default function OpticalCheck({ id }: { id: string }) {
  const [o, setO] = useState<Optical | null>(null);
  useEffect(() => {
    setO(null);
    return observe<Optical>(`/optical_check/${id}`, (v) => setO(validOptical(v) ? v : null), () => setO(null));
  }, [id]);
  if (!o) return null;
  const W = 560, H = 120, pts = opticalPoints(o.days, W, H);
  return (
    <section className="card" aria-label="Optical check" data-testid="optical-check">
      <h2>{o.name} against ASAS-SN optical data</h2>
      <p className="big" data-testid="optical-sentence">{opticalSentence(o)}</p>
      <svg viewBox={`-6 -6 ${W + 12} ${H + 12}`} role="img" aria-label={`ASAS-SN g magnitude of ${o.name} on ${o.n_clean_dates} dates; brighter is higher`} style={{ width: "100%", maxHeight: 160 }}>
        <polyline fill="none" stroke="currentColor" strokeWidth="1.2" points={pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ")} />
        {pts.map((p) => <circle key={p.date} cx={p.x} cy={p.y} r="3"><title>{`${p.date}: g ${p.g.toFixed(2)}`}</title></circle>)}
      </svg>
      <p className="hint" data-testid="optical-dates-note">R Draconis numbers: 4 stored cutouts (all fail the quality loader); 81 SPHEREx dates in the stored archive listing, 21 of them with clean optical data; 8 epochs in our last live run, because the archive returns only the epochs of the chosen field and detector.</p>
      <p className="hint" data-testid="optical-context">Context, not a confirmation: SPHEREx gave no measurement of this star, so this optical curve is not checked against one. It comes from a stored evidence file (nothing was fetched for this page).</p>
      <p className="hint">{o.n_clean_dates} dates with clean optical data ({o.n_clean_measurements} measurements). Source: {o.source}. {o.caveat}</p>
    </section>
  );
}
