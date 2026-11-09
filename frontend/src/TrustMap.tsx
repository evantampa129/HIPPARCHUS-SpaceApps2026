// HIPPARCHUS: trust map, a grid of epoch pairs coloured by comparison / null test / refused, with the reason on hover. Pipeline stage: Verify.
// Inputs: GET /explore/trust_map/{aid} (the production compatibility rule applied to every pair). Display only.
import { useEffect, useState } from "react";
import { observe } from "./api";
import Term from "./Term";
import WhyNot from "./WhyNot";
import { typo } from "./typography";
import { KINDS, ResultMessage, TrustMapData, cellTitle, countsSentence } from "./trustMap";
import { refusedPicker } from "./whyNot";

// Grid of epoch pairs coloured by whether they were compared, tested as null or refused.
export default function TrustMap({ aid, message, onHover }: { aid: string; message: ResultMessage | null; onHover?: (obsIds: string[]) => void }) {
  const [d, setD] = useState<TrustMapData | null>(null);
  const [err, setErr] = useState("");
  const [sel, setSel] = useState<string>("");
  const [why, setWhy] = useState<string>("");   // the reason the picker is narrowed to ("" = all)
  useEffect(() => {
    setD(null); setErr(""); setSel(""); setWhy("");
    return observe<TrustMapData>(`/explore/trust_map/${aid}`, setD, setErr);
  }, [aid]);
  const picker = d ? refusedPicker(d, why) : { pairs: [], total: 0, reasons: [] };
  const pairs = picker.pairs;
  const chosen = d ? d.cells.find((c) => c.kind === "refused" && sel === `${c.i}-${c.j}`) : undefined;
  return (
    <section className="card" aria-labelledby="trust-h" data-testid="trust-map">
      <h2 id="trust-h">Trust map</h2>
      {message && <p className={message.tone === "empty" ? "hint" : "refuse"} role="status" data-testid="result-message"><b>{message.title}</b> {message.body}</p>}
      {err && <p className="hint" role="status">The trust map could not be loaded: {err}</p>}
      {d && d.n_epochs > 1 && (
        <>
          <p className="hint">Every pair of exposures, earlier on the left to later at the bottom. Hover a square for the reason (a <Term k="refused">refused pair</Term> is one the tool will not compare); the two exposures of that pair are then marked in the timeline and the charts below. {countsSentence(d)}</p>
          <svg className="tm" viewBox={`0 0 ${d.n_epochs} ${d.n_epochs}`} role="img" aria-label={`Trust map. ${countsSentence(d)}`} data-testid="trust-map-svg"
            preserveAspectRatio="xMidYMid meet" shapeRendering="crispEdges">
            {d.cells.map((c) => (
              <rect key={`${c.i}-${c.j}`} className={`tm-${c.kind}${c.kind === "refused" ? " tm-pick" : ""}${sel === `${c.i}-${c.j}` ? " tm-sel" : ""}`} x={c.i} y={c.j} width={0.94} height={0.94} data-testid="tm-cell"
              onClick={c.kind === "refused" ? () => setSel(`${c.i}-${c.j}`) : undefined}
              onMouseEnter={() => onHover?.([d.epochs[c.i].obs_id, d.epochs[c.j].obs_id])} onMouseLeave={() => onHover?.([])}><title>{typo(cellTitle(d, c))}</title></rect>
            ))}
          </svg>
          {picker.reasons.length > 0 && (
            <div className="why-pick">
              <label htmlFor="why-select"><b>Why not?</b> Pick a refused pair (or click a refused square) to see why it was refused.</label>
              {picker.reasons.length > 1 && (
                <select id="why-reason" data-testid="why-reason" aria-label="Narrow the list to one reason" value={why} onChange={(e) => { setWhy(e.target.value); setSel(""); }}>
                  <option value="">All reasons ({picker.reasons.reduce((n, r) => n + r.count, 0).toLocaleString("en-US")} pairs)</option>
                  {picker.reasons.map((r) => <option key={r.reason} value={r.reason}>{typo(r.reason)} ({r.count.toLocaleString("en-US")})</option>)}
                </select>
              )}
              <select id="why-select" data-testid="why-select" value={sel} onChange={(e) => setSel(e.target.value)}>
                <option value="">Choose a refused pair…</option>
                {pairs.map((p) => <option key={p.key} value={p.key}>{typo(p.label)}</option>)}
              </select>
              {picker.total > pairs.length && <p className="hint" data-testid="why-cap">Showing the first {pairs.length.toLocaleString("en-US")} of {picker.total.toLocaleString("en-US")} refused pairs{why ? "" : "; narrow the list to one reason, or click a refused square"}.</p>}
            </div>
          )}
          {chosen && <WhyNot aid={aid} a={d.epochs[chosen.i]} b={d.epochs[chosen.j]} cell={chosen} />}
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
