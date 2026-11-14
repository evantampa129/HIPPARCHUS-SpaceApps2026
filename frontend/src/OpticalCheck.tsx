// HIPPARCHUS: R Draconis against ASAS-SN. Pipeline stage: Explain.
// Inputs: GET /optical_check/{id} (stored ASAS-SN g-band daily medians on SPHEREx dates). Draws nothing when none exists. Context only, never a confirmation.
import { useEffect, useState } from "react";
import { observe } from "./api";
import { typo } from "./typography";
import { OPTICAL_VS_INFRARED_NOTE } from "./magnitude";
import { OpticalCheck as Optical, opticalPoints, opticalSentence, validOptical } from "./opticalCheck";

// Loads and shows the stored comparison with the outside ASAS-SN light curve.
export default function OpticalCheck({ id }: { id: string }) {
  const [o, setO] = useState<Optical | null>(null);
  useEffect(() => {
    setO(null);
    return observe<Optical>(`/optical_check/${id}`, (v) => setO(validOptical(v) ? v : null), () => setO(null));
  }, [id]);
  if (!o) return null;
  const W = 560, H = 120, pts = opticalPoints(o.days, W, H);
  const gs = o.days.map((d) => d.g), brightest = Math.min(...gs), faintest = Math.max(...gs);
  return (
    <section className="card" aria-label="Optical check" data-testid="optical-check">
      <h2>{o.name} against ASAS-SN optical data {o.label && <span className="chip">{o.label}</span>}</h2>
      <p className="big" data-testid="optical-sentence">{typo(opticalSentence(o))}</p>
      <svg viewBox={`-52 -8 ${W + 64} ${H + 40}`} role="img" aria-label={`ASAS-SN g magnitude of ${o.name} on ${o.n_clean_dates} dates, from ${o.first.date} to ${o.last.date}; brighter is higher`} style={{ width: "100%", maxHeight: 200 }} data-testid="optical-chart">
        <polyline fill="none" stroke="currentColor" strokeWidth="1.2" points={pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ")} />
        {pts.map((p) => <circle key={p.date} cx={p.x} cy={p.y} r="3"><title>{`${p.date}: g ${p.g.toFixed(2)}`}</title></circle>)}
        <g fontSize="12" fill="currentColor" data-testid="optical-axes">
          <text x="-6" y="4" textAnchor="end">g {brightest.toFixed(1)}</text>
          <text x="-6" y={H + 4} textAnchor="end">g {faintest.toFixed(1)}</text>
          <text x="-46" y={H / 2} textAnchor="start">brighter ↑</text>
          <text x="0" y={H + 18} textAnchor="start">{o.first.date}</text>
          <text x={W} y={H + 18} textAnchor="end">{o.last.date}</text>
          <text x={W / 2} y={H + 32} textAnchor="middle">date (g magnitude, brighter is up)</text>
        </g>
      </svg>
      <p className="hint" data-testid="optical-dates-note">R Draconis numbers: 4 stored cutouts, none usable because every epoch is saturated or flagged; 81 SPHEREx dates in the stored archive listing, 21 of them with clean optical data (see docs/VALIDATION.md). A live quick look of a new target uses at most 8 epochs, the app's limit.</p>
      <p className="hint" data-testid="optical-context">Context, not a confirmation: SPHEREx gave no measurement of this star, so this optical curve is not checked against one. It comes from a stored evidence file (nothing was fetched for this page).</p>
      <p className="hint">{o.n_clean_dates} dates with clean optical data ({o.n_clean_measurements} measurements). Source: {typo(o.source)}. The raw ASAS-SN table is not in the repository; this card shows the stored daily medians. {typo(o.caveat)}</p>
      <p className="hint" data-testid="optical-vs-infrared-note">{OPTICAL_VS_INFRARED_NOTE}</p>
      {o.acknowledgement && <p className="hint" data-testid="optical-ack">{o.acknowledgement}</p>}
    </section>
  );
}
