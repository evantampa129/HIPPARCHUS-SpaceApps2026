// HIPPARCHUS: other archives, NEOSSat (CADC). Pipeline stage: Explain. Inputs: GET /explore/neossat (metadata only). Fetched only when the button is pressed.
import { useEffect, useState } from "react";
import MoreFold from "./MoreFold";
import { observe } from "./api";
import { NeossatAnswer, NeossatObs, exposureText, neossatErrorText, neossatPath, neossatSummary, safePreview, shownObservations, validNeossat } from "./neossat";

// One preview, loaded by the browser from CADC itself. When there is none, or it fails to load, the cell says "unavailable" in words.
function Preview({ o }: { o: NeossatObs }) {
  const [failed, setFailed] = useState(false);
  const src = safePreview(o.preview_url);
  if (!src || failed) return <span data-testid="neossat-preview-unavailable">preview unavailable</span>;
  return (
    <figure className="neossat-fig">
      <a href={src} target="_blank" rel="noreferrer" aria-label={`Open the full-size CADC preview of NEOSSat observation ${o.observation_id} at CADC`} data-testid="neossat-preview-full">
      <img src={src} alt={`Raw CADC preview (unprocessed) of NEOSSat observation ${o.observation_id}`} width={96} height={96} loading="lazy" referrerPolicy="no-referrer" style={{ objectFit: "cover" }} onError={() => setFailed(true)} data-testid="neossat-preview" /></a>
      <figcaption className="hint" data-testid="neossat-preview-label">raw CADC preview (unprocessed)</figcaption>
    </figure>);
}

// Looks up NEOSSat observations for a position, only when the button is pressed.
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
      <MoreFold testid="neossat-more" text="NEOSSat is a small Canadian space telescope that watches for moving objects. This lists its looks at this spot. Only the list is fetched by HIPPARCHUS; a small preview, when CADC has one, is loaded by your browser from CADC itself and is never stored here." />
      {!ask && <button type="button" className="btn" onClick={() => setAsk(true)} data-testid="neossat-ask">List NEOSSat observations</button>}
      {ask && !a && !err && <p className="hint" role="status">Asking the CADC archive… this can take a minute or two.</p>}
      {err && <p className="warn" role="status" data-testid="neossat-error">NEOSSat observations could not be listed: {neossatErrorText(err)}</p>}
      {a && <>
        <p className="hint" role="status" data-testid="neossat-summary">{neossatSummary(a)}</p>
        {a.observations.length > 0 && (() => { const { shown, more } = shownObservations(a); return (<>
          <div className="neossat-scroll"><table className="neossat-table" data-testid="neossat-table"><thead><tr><th scope="col">Date (UTC)</th><th scope="col">Exposure</th><th scope="col">Preview</th><th scope="col">CADC page</th></tr></thead>
            <tbody>{shown.map((o) => (
              <tr key={o.observation_id}><td data-label="Date (UTC)">{o.date ?? "unknown"}</td><td data-label="Exposure">{exposureText(o.exposure_s)}</td><td data-label="Preview"><Preview o={o} /></td>
                <td data-label="CADC page"><a href={o.url} target="_blank" rel="noreferrer">{o.observation_id}</a></td></tr>))}</tbody></table></div>
          {more && <p className="hint" data-testid="neossat-more">{more}</p>}</>); })()}
        <p className="hint">{a.note} {a.credit}</p>
        {a.acknowledgement && <p className="hint" data-testid="neossat-acknowledgement">{a.acknowledgement}</p>}
      </>}
    </section>
  );
}
