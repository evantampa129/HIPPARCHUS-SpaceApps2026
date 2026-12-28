// HIPPARCHUS: Lists candidates and their details with filters; shows what the pipeline stored.
// Pipeline stage: Challenge. Inputs: /candidates and /candidates/<id>. Outputs: candidate list and detail view.
import { useEffect, useMemo, useState } from "react";
import { get } from "./api";
import CandidateCharts from "./CandidateCharts";
import CutoutInspector from "./CutoutInspector";
import CandidateEvidence from "./CandidateEvidence";
import { DEFAULT_VIEW, SortKey, ViewState, fromQuery, visibleRows, withQuery } from "./candidateView";
import { checksOf, nextStep, whyListed } from "./candidateChecks";

// Candidate Explorer: a read-only view of the stored candidate evidence. Nothing is
// computed here. A candidate is not a discovery, and the "nominal significance" is an
// uncalibrated score: we show it as that, never as a probability or a p-value.

// The scientific status names the server may give a candidate.
type ScientificStatus = "UNCALIBRATED" | "INCONCLUSIVE" | "REQUIRES_REVIEW" | "SUPPORTED_CANDIDATE" | "REJECTED";
// Status block of a candidate: its scientific status and why.
interface Status { scientific_status: ScientificStatus; is_discovery: boolean; statistical_validity: string; status_reasons: string[]; note: string | null }
// Path, hash and size of a stored file the list was built from.
interface Provenance { path: string; sha256: string; size_bytes: number }
// One row of the candidate list.
interface Summary {
  candidate_id: string; ra: number | null; dec: number | null; field: string | null; state: string | null;
  status: Status; n_measurements: number; max_abs_nominal_significance: number | null; headline_limitation: string | null;
}
// The answer of the candidate list route.
interface CandidateList { notice: string; candidates: Summary[]; provenance: Provenance[] }
// One stored measurement of a candidate.
interface Measurement {
  pair_kind: string | null; obs_a: string | null; obs_b: string | null; mjd_a: number | null; mjd_b: number | null;
  wavelength_a_um: number | null; wavelength_b_um: number | null;
  flux_a: number | null; flux_b: number | null; uncertainty_a: number | null; uncertainty_b: number | null;
  delta_flux: number | null; delta_flux_uncertainty: number | null; nominal_significance: number | null;
  quality_note: string | null;
}
// One note from the investigation log of a candidate.
interface InvestigationEntry { source: string; label: string | null; text: string | null }
// The answer of the candidate detail route.
interface Detail extends Summary {
  notice: string; measurements: Measurement[]; limitations: string[]; statistic: Record<string, unknown>;
  investigation: InvestigationEntry[]; provenance: Provenance[];
}

// What the checks block reads from a candidate's detail.
const checkInput = (d: Detail) => ({ reasons: d.status.status_reasons, threshold: typeof d.statistic.threshold === "number" ? d.statistic.threshold : null,
  max: d.measurements.reduce<number | null>((m, x) => x.nominal_significance === null ? m : Math.max(m ?? 0, Math.abs(x.nominal_significance)), null), flagged: d.measurements.filter((m) => m.quality_note).length, measurements: d.measurements.length });

// Colour is never the only signal: every badge has a symbol and the status name.
const BADGE: Record<ScientificStatus, { symbol: string; color: string }> = {
  UNCALIBRATED: { symbol: "?", color: "var(--warn)" },
  INCONCLUSIVE: { symbol: "~", color: "var(--muted)" },
  REQUIRES_REVIEW: { symbol: "!", color: "var(--warn)" },
  SUPPORTED_CANDIDATE: { symbol: "+", color: "var(--ok)" },
  REJECTED: { symbol: "x", color: "var(--bad)" },
};

// Coloured label for a scientific status.
function Badge({ status }: { status: ScientificStatus }) {
  const b = BADGE[status] ?? BADGE.INCONCLUSIVE;
  return (
    <span style={{ border: `1px solid ${b.color}`, color: b.color, borderRadius: 6, padding: "1px 7px", whiteSpace: "nowrap", fontSize: "0.85em" }}>
      <span aria-hidden="true">{b.symbol} </span>{status}
    </span>
  );
}

// Formats a number to fixed decimals, or "n/a" when it is missing.
const fmt = (x: number | null | undefined, d = 3) => (x == null || !isFinite(x) ? "n/a" : x.toFixed(d));

// Shows the statistical-validity statement of a candidate.
function Validity({ text }: { text: string }) {
  return <p role="note" style={{ fontWeight: 600, borderLeft: "3px solid var(--warn)", paddingLeft: 10 }}>Statistical validity: {text}</p>;
}

// Candidate list with filter and sort, and the detail view of the chosen one.
export default function CandidateExplorer() {
  const [list, setList] = useState<CandidateList | null>(null);
  const [error, setError] = useState<string | null>(null);
  // The view (filters, sort, selected candidate) lives in the URL query, so it can be linked.
  // The hash stays with the page, which keeps its tab there.
  const [view, setViewState] = useState<ViewState>(() => fromQuery(window.location.search));
  const setView = (patch: Partial<ViewState>) => setViewState((v) => {
    const next = { ...v, ...patch };
    history.replaceState(null, "", withQuery(window.location.href, next));
    return next;
  });
  const sel = view.sel || null;
  const setSel = (id: string | null) => setView({ sel: id ?? "" });
  const [detail, setDetail] = useState<Detail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  useEffect(() => {
    const c = new AbortController();
    get<CandidateList>("/candidates", {}, c.signal).then(setList).catch((e) => { if (!c.signal.aborted) setError(String(e.message)); });
    return () => c.abort();
  }, []);

  useEffect(() => {
    if (!sel) { setDetail(null); return; }
    const c = new AbortController();
    setLoadingDetail(true); setDetailError(null); setDetail(null);
    get<Detail>(`/candidates/${sel}`, {}, c.signal)
      .then((d) => { if (!c.signal.aborted) setDetail(d); })
      .catch((e) => { if (!c.signal.aborted) setDetailError(String(e.message)); })
      .finally(() => { if (!c.signal.aborted) setLoadingDetail(false); });
    return () => c.abort();
  }, [sel]);

  const rows = useMemo(() => (list ? visibleRows(list.candidates, view) : []), [list, view]);
  const fields = useMemo(() => [...new Set((list?.candidates ?? []).map((c) => c.field).filter((f): f is string => !!f))].sort(), [list]);
  const statuses = useMemo(() => [...new Set((list?.candidates ?? []).map((c) => c.status.scientific_status))].sort(), [list]);
  const sortBy = (k: SortKey) => setView(view.sort === k ? { dir: view.dir === "asc" ? "desc" : "asc" } : { sort: k, dir: k === "id" ? "asc" : "desc" });
  const ariaSort = (k: SortKey) => (view.sort === k ? (view.dir === "asc" ? "ascending" : "descending") : "none");
  const SortBtn = ({ k, children }: { k: SortKey; children: React.ReactNode }) => (
    <button type="button" onClick={() => sortBy(k)} style={{ padding: "2px 6px", background: "transparent", border: "none", color: "inherit", font: "inherit", cursor: "pointer" }}>
      {children}<span aria-hidden="true">{view.sort === k ? (view.dir === "asc" ? " ▲" : " ▼") : ""}</span>
    </button>
  );

  return (
    <>
      <section className="card" aria-labelledby="cand-h">
        <h2 id="cand-h">Candidate Explorer</h2>
        <p role="note" data-testid="cand-label"><strong>Candidates, not discoveries</strong></p>
        <p className="hint" data-testid="planetx-line">How this relates to the Planet X search: that search looks for a very faint source that moves slowly across the sky. These candidates are stars and sources we measured in stored SPHEREx cutouts to test our method. We have not found Planet X, and our test with simulated movers was mostly negative.</p>

        {error && <p className="err-inline" role="alert">Could not load candidates: {error}</p>}
        {!list && !error && <p role="status">Loading candidates...</p>}
        {list && list.candidates.length === 0 && <p role="status">No candidates in the stored evidence.</p>}
        {list && list.candidates.length > 0 && (
          <div className="row" role="search" aria-label="Filter candidates" style={{ margin: "8px 0" }}>
            <label>Status
              <select value={view.status} onChange={(e) => setView({ status: e.target.value })} aria-label="Status filter">
                <option value="">all</option>{statuses.map((x) => <option key={x} value={x}>{x}</option>)}
              </select>
            </label>
            <label>Field
              <select value={view.field} onChange={(e) => setView({ field: e.target.value })} aria-label="Field filter" style={{ width: "auto" }}>
                <option value="">all</option>{fields.map((x) => <option key={x} value={x}>{x}</option>)}
              </select>
            </label>
            <label>Min. measurements
              <input type="number" min={0} step={1} value={view.minMeasurements} aria-label="Minimum number of measurements"
                onChange={(e) => setView({ minMeasurements: Math.max(0, Math.floor(Number(e.target.value)) || 0) })} style={{ width: 90 }} />
            </label>
            <label>Search id
              <input type="search" value={view.q} placeholder="hc-..." aria-label="Search candidate id" onChange={(e) => setView({ q: e.target.value })} />
            </label>
            <button type="button" onClick={() => setView({ ...DEFAULT_VIEW, sel: view.sel })}>Reset</button>
            <span role="status" className="sub" data-testid="count">{rows.length} of {list.candidates.length} candidates shown</span>
          </div>
        )}
        {list && list.candidates.length > 0 && rows.length === 0 && <p role="status">No candidate matches these filters.</p>}
        {list && rows.length > 0 && (
          <div className="cx-scroll" role="region" aria-label="Candidates table, scrolls sideways" tabIndex={0}>
            <table className="pairs cx-table cx-cards" data-testid="candidate-table">
              <caption className="sub" style={{ textAlign: "left" }}>Select a row to open its evidence.</caption>
              <thead><tr><th aria-sort={ariaSort("id")}><SortBtn k="id">Candidate</SortBtn></th><th>Status</th><th>RA (deg)</th><th>Dec (deg)</th><th>Field</th><th aria-sort={ariaSort("measurements")}><SortBtn k="measurements">Measurements</SortBtn></th><th aria-sort={ariaSort("significance")}><SortBtn k="significance">Max |nominal significance| (uncalibrated)</SortBtn></th><th>Main limitation</th></tr></thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.candidate_id} aria-selected={sel === c.candidate_id} style={sel === c.candidate_id ? { background: "var(--line)" } : undefined}>
                    <td>
                      <button type="button" aria-pressed={sel === c.candidate_id} onClick={() => setSel(c.candidate_id)}>{c.candidate_id}</button>
                    </td>
                    <td data-label="Status"><Badge status={c.status.scientific_status} /></td>
                    <td data-label="RA (deg)">{fmt(c.ra, 5)}</td><td data-label="Dec (deg)">{fmt(c.dec, 5)}</td>
                    <td data-label="Field">{c.field ?? "n/a"}</td>
                    <td data-label="Measurements">{c.n_measurements}</td>
                    <td data-label="Max |nominal significance| (uncalibrated)">{fmt(c.max_abs_nominal_significance, 2)}</td>
                    <td className="cx-limit" data-label="Main limitation">{c.headline_limitation ?? "n/a"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {sel && (
        <section className="card" aria-labelledby="cand-detail-h" aria-live="polite">
          <h2 id="cand-detail-h">Evidence for {sel}</h2>
          {loadingDetail && <p role="status">Loading evidence...</p>}
          {detailError && <p className="err-inline" role="alert">Could not load this candidate: {detailError}</p>}
          {detail && (
            <>
              <p><Badge status={detail.status.scientific_status} /> <span>Not a discovery (is_discovery = {String(detail.status.is_discovery)}).</span></p>
              <Validity text={detail.status.statistical_validity} />
              {detail.status.status_reasons.length > 0 && (
                <>
                  <h3>Why this status</h3>
                  <ul>{detail.status.status_reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
                </>
              )}
              {detail.status.note && <p className="sub">{detail.status.note}</p>}

              <h3>Why it is listed, what was checked, what comes next</h3>
              <p data-testid="cand-why">{whyListed(checkInput(detail))}</p>
              <ul data-testid="cand-checks">{checksOf(checkInput(detail)).map((c) => <li key={c.name}>{c.name}: <b>{c.result}</b></li>)}</ul>
              <p data-testid="cand-next"><b>Next step:</b> {nextStep(checkInput(detail))}</p>

              <h3>Measurements ({detail.measurements.length})</h3>
              <div className="cx-scroll" role="region" aria-label="Measurements table, scrolls sideways" tabIndex={0}>
                <table className="pairs cx-table">
                  <thead><tr><th>Obs A</th><th>Obs B</th><th>λ A (µm)</th><th>λ B (µm)</th><th>Flux A</th><th>Flux B</th><th>Unc. A</th><th>Unc. B</th><th>Δ flux</th><th>Nominal significance (uncalibrated)</th><th>Quality flag</th></tr></thead>
                  <tbody>
                    {detail.measurements.map((m, i) => (
                      <tr key={i}>
                        <td>{m.obs_a ?? "n/a"}</td><td>{m.obs_b ?? "n/a"}</td>
                        <td>{fmt(m.wavelength_a_um)}</td><td>{fmt(m.wavelength_b_um)}</td>
                        <td>{fmt(m.flux_a)}</td><td>{fmt(m.flux_b)}</td>
                        <td>{fmt(m.uncertainty_a)}</td><td>{fmt(m.uncertainty_b)}</td>
                        <td>{fmt(m.delta_flux)}</td><td>{fmt(m.nominal_significance, 2)}</td>
                        <td>{m.quality_note ?? "none stored"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <h3>Charts</h3>
              <CandidateCharts measurements={detail.measurements}
                threshold={typeof detail.statistic.threshold === "number" ? detail.statistic.threshold : null} />

              <CutoutInspector key={detail.candidate_id} candidateId={detail.candidate_id} />

              <CandidateEvidence key={`ev-${detail.candidate_id}`} candidateId={detail.candidate_id} />

              <h3>Limitations</h3>
              {detail.limitations.length ? <ul>{detail.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul> : <p>None stored.</p>}

              {detail.investigation.length > 0 && (
                <>
                  <h3>Stored investigation</h3>
                  {detail.investigation.map((e, i) => (
                    <div key={i}>
                      <p className="cx-wrap"><strong>{e.label ?? e.source}</strong> <span className="sub cx-wrap">({e.source})</span></p>
                      {e.text && <p>{e.text}</p>}
                    </div>
                  ))}
                </>
              )}

              <h3>Provenance</h3>
              <ul className="cx-wrap">{detail.provenance.map((p) => <li key={p.path}><code className="cx-wrap">{p.path}</code> sha256 <code className="cx-wrap">{p.sha256}</code></li>)}</ul>
            </>
          )}
        </section>
      )}
    </>
  );
}
