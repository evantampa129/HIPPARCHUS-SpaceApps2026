// HIPPARCHUS: trust map, a grid of epoch pairs coloured by comparison / null test / refused, with the reason on hover. Pipeline stage: Verify.
// Inputs: GET /explore/trust_map/{aid} (the production compatibility rule applied to every pair). Display only.
import { useEffect, useState } from "react";
import { observe } from "./api";
import { KINDS, ResultMessage, TrustMapData, cellTitle, countsSentence } from "./trustMap";

export default function TrustMap({ aid, message, onHover }: { aid: string; message: ResultMessage | null; onHover?: (obsIds: string[]) => void }) {
  const [d, setD] = useState<TrustMapData | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    setD(null); setErr("");
    return observe<TrustMapData>(`/explore/trust_map/${aid}`, setD, setErr);
  }, [aid]);
  return (
    <section className="card" aria-labelledby="trust-h" data-testid="trust-map">
      <h2 id="trust-h">Trust map</h2>
      {message && <p className={message.tone === "empty" ? "hint" : "refuse"} role="status" data-testid="result-message"><b>{message.title}</b> {message.body}</p>}
      {err && <p className="hint" role="status">The trust map could not be loaded: {err}</p>}
      {d && d.n_epochs > 1 && (
        <>
          <p className="hint">Every pair of exposures, earlier on the left to later at the bottom. Hover a square for the reason; the two exposures of that pair are then marked in the timeline and the charts below. {countsSentence(d)}</p>
          <svg className="tm" viewBox={`0 0 ${d.n_epochs} ${d.n_epochs}`} role="img" aria-label={`Trust map. ${countsSentence(d)}`} data-testid="trust-map-svg"
            preserveAspectRatio="xMidYMid meet" shapeRendering="crispEdges">
            {d.cells.map((c) => (
              <rect key={`${c.i}-${c.j}`} className={`tm-${c.kind}`} x={c.i} y={c.j} width={0.94} height={0.94} data-testid="tm-cell"
              onMouseEnter={() => onHover?.([d.epochs[c.i].obs_id, d.epochs[c.j].obs_id])} onMouseLeave={() => onHover?.([])}><title>{cellTitle(d, c)}</title></rect>
            ))}
          </svg>
          <ul className="tm-legend" aria-label="Trust map legend">
            {KINDS.map((k) => (
              <li key={k.kind}><span className={`tm-sw tm-${k.kind}`} aria-hidden="true" /><b>{k.label}</b> ({(d.counts[k.kind] ?? 0).toLocaleString("en-US")}): {k.meaning}</li>
            ))}
          </ul>
        </>
      )}
      {d && d.n_epochs <= 1 && !message && <p className="hint" role="status">Fewer than two epochs, so there are no pairs to map.</p>}
    </section>
  );
}
