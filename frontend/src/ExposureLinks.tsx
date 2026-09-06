// HIPPARCHUS: Links an observation ID to its stored exposure records.
// Pipeline stage: Verify. Inputs: obsId; /evidence/exposures/<id>. Outputs: list of links.
import { useEffect, useState } from "react";
import { get } from "./api";
import { ExposureRelations, candidateLink, isObsId, parseExposureRelations } from "./evidence";

// Which stored candidates name this exposure among their own measurements. The relation is an identifier match, never a
// coordinate guess; an exposure with no such relation says so explicitly.
export default function ExposureLinks({ obsId }: { obsId: string | null }) {
  const [r, setR] = useState<ExposureRelations | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setR(null); setError(null);
    if (!obsId || !isObsId(obsId)) return;
    const ctl = new AbortController();
    get<unknown>(`/evidence/exposures/${encodeURIComponent(obsId)}`, {}, ctl.signal).then((x) => setR(parseExposureRelations(x)))
      .catch((e) => { if (!ctl.signal.aborted) setError(String(e.message ?? e)); });
    return () => ctl.abort();
  }, [obsId]);
  if (!obsId) return null;
  return (
    <section className="card" aria-label={`Candidate relationships of exposure ${obsId}`} data-testid="exposure-links">
      <h3>Candidates that name exposure {obsId}</h3>
      {error && <p className="err-inline" role="alert">Could not load the relationship: {error}</p>}
      {!r && !error && <p role="status">Looking up stored candidates...</p>}
      {r && r.candidates.length > 0 && (
        <ul className="cx-wrap">{r.candidates.map((c) => (
          <li key={c.candidate_id}>
            <a href={candidateLink(c.candidate_id)}>{c.candidate_id}</a> ({c.scientific_status}; {c.roles.join("; ")}).
            {c.cutout_available ? " Its stored cutout is available." : " Its stored cutout is not available in this run."}
          </li>))}
        </ul>
      )}
      {r && r.candidates.length === 0 && <p role="status" className="cx-wrap"><b>{r.unavailable?.reason}</b></p>}
      {r && <p className="sub cx-wrap">{r.basis} Not a discovery, not validated.</p>}
    </section>
  );
}
