// HIPPARCHUS: other archives, NEOSSat (CADC). Pipeline stage: Explain. Inputs: GET /explore/neossat (metadata only). Fetched only when the button is pressed.
import { useEffect, useState } from "react";
import { observe } from "./api";
import { NeossatAnswer, neossatErrorText, neossatPath, neossatSummary, validNeossat } from "./neossat";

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
      <p className="hint">NEOSSat is a Canadian Space Agency satellite that watches for near-Earth and moving objects. This lists its observations of this position from the Canadian Astronomy Data Centre; only the list is fetched, never an image.</p>
      {!ask && <button type="button" className="btn" onClick={() => setAsk(true)} data-testid="neossat-ask">List NEOSSat observations</button>}
      {ask && !a && !err && <p className="hint" role="status">Asking the CADC archive… this can take up to a minute.</p>}
      {err && <p className="warn" role="status" data-testid="neossat-error">NEOSSat observations could not be listed: {neossatErrorText(err)}</p>}
      {a && <>
        <p className="hint" role="status" data-testid="neossat-summary">{neossatSummary(a)}</p>
        {a.observations.length > 0 && (
          <table data-testid="neossat-table"><thead><tr><th>Date (UTC)</th><th>Exposure (s)</th><th>CADC page</th></tr></thead>
            <tbody>{a.observations.map((o) => (
              <tr key={o.observation_id}><td>{o.date ?? "unknown"}</td><td>{o.exposure_s ?? "unknown"}</td>
                <td><a href={o.url} target="_blank" rel="noreferrer">{o.observation_id}</a></td></tr>))}</tbody></table>)}
        <p className="hint">{a.note} {a.credit}</p>
      </>}
    </section>
  );
}
