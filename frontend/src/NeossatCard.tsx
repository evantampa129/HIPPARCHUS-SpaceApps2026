// HIPPARCHUS: other archives, NEOSSat (CADC). Pipeline stage: Explain. Inputs: GET /explore/neossat (metadata only). Fetched only when the button is pressed.
import { useEffect, useState } from "react";
import { observe } from "./api";
import { NeossatAnswer, NeossatObs, neossatErrorText, neossatPath, neossatSummary, safePreview, shownObservations, validNeossat } from "./neossat";

// One preview, loaded by the browser from CADC itself. When there is none, or it fails to load, the cell says "unavailable" in words.
function Preview({ o }: { o: NeossatObs }) {
  const [failed, setFailed] = useState(false);
  const src = safePreview(o.preview_url);
  if (!src || failed) return <span data-testid="neossat-preview-unavailable">preview unavailable</span>;
  return <img src={src} alt={`NEOSSat preview of ${o.observation_id}, from CADC`} width={96} height={96} loading="lazy" referrerPolicy="no-referrer" style={{ objectFit: "cover" }} onError={() => setFailed(true)} data-testid="neossat-preview" />;
}

export default function NeossatCard({ ra, dec }: { ra: number; dec: number }) {
  const [ask, setAsk] = useState(false);
  const [a, setA] = useState<NeossatAnswer | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setAsk(false); setA(null); setErr(null); }, [ra, dec]);
  useEffect(() => {
    if (!ask) return;
    setA(null); setErr(null);
    return observe<NeossatAnswer>(neossatPath(ra, dec), (v) => (validNeossat(v) ? setA(v) : setErr("The answer was not understood.")), (m) => setErr(m));
  }, [ask, ra, dec]);
  return (
    <section className="card" aria-label="Other archives" data-testid="neossat-card">
      <h2>Other archives: NEOSSat (CADC)</h2>
      <p className="hint">NEOSSat is a small Canadian space telescope that watches for moving objects. This lists its looks at this spot. Only the list is fetched by HIPPARCHUS; a small preview, when CADC has one, is loaded by your browser from CADC itself and is never stored here.</p>
      {!ask && <button type="button" className="btn" onClick={() => setAsk(true)} data-testid="neossat-ask">List NEOSSat observations</button>}
      {ask && !a && !err && <p className="hint" role="status">Asking the CADC archive… this can take up to a minute.</p>}
      {err && <p className="warn" role="status" data-testid="neossat-error">NEOSSat observations could not be listed: {neossatErrorText(err)}</p>}
      {a && <>
        <p className="hint" role="status" data-testid="neossat-summary">{neossatSummary(a)}</p>
        {a.observations.length > 0 && (() => { const { shown, more } = shownObservations(a); return (<>
          <table data-testid="neossat-table"><thead><tr><th>Date (UTC)</th><th>Exposure (s)</th><th>Preview (from CADC)</th><th>CADC page</th></tr></thead>
            <tbody>{shown.map((o) => (
              <tr key={o.observation_id}><td>{o.date ?? "unknown"}</td><td>{o.exposure_s ?? "unknown"}</td><td><Preview o={o} /></td>
                <td><a href={o.url} target="_blank" rel="noreferrer">{o.observation_id}</a></td></tr>))}</tbody></table>
          {more && <p className="hint" data-testid="neossat-more">{more}</p>}</>); })()}
        <p className="hint">{a.note} {a.credit}</p>
      </>}
    </section>
  );
}
