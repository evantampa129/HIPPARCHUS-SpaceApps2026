// HIPPARCHUS: Shows the stored evidence record of one candidate.
// Pipeline stage: Verify. Inputs: candidateId; /evidence/candidates/<id>. Outputs: read-only evidence table.
import { useEffect, useState } from "react";
import { get } from "./api";
import M1CompletenessPanel from "./M1Completeness";
import {
  CandidateEvidence as Evidence, ModelComparison, STATE_TEXT, logXPoints, parseCandidateEvidence, scoreRange, sensitivityRows, show,
} from "./evidence";

// Scientific Evidence panel of the Candidate Explorer. Read-only: it shows the stored M4 model comparison and the stored
// M1 record of this candidate, with their prior sensitivity, limits and provenance. It computes nothing. A log Bayes
// factor is a model-comparison score, never a probability that the event is real. Missing evidence is shown as
// unavailable with its reason, never as zero.

const HYPOTHESES: [string, string][] = [
  ["H0", "H0, constant flux"], ["H1", "H1, a flux-proportional floor"], ["H2", "H2, one exposure deviates"],
  ["H3", "H3, per-epoch offsets"], ["HT", "HT, a heavy-tail point"],
];

// Table of the prior sensitivity of the stored model comparison.
function Sensitivity({ mc }: { mc: ModelComparison }) {
  const rows = sensitivityRows(mc.sensitivity, "event_scale");
  if (rows.length < 2) return <p role="status">Prior sensitivity: unavailable in the stored evidence.</p>;
  const W = 520, H = 190;
  const pts = logXPoints(rows, "log_bf_H2", W, H);
  const range = scoreRange(rows, "log_bf_H2");
  return (
    <div>
      <p className="sub">
        Sensitivity to the prior on the size of the event (event scale, in units of the reference error). With H2, the stored log Bayes factor
        runs from {show(range?.[0])} to {show(range?.[1])} over the scales below, so the number is largely set by that assumption.
      </p>
      <svg role="img" viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto" }}
        aria-label={`Log Bayes factor of H2 against H0 for event scales ${rows[0].value} to ${rows[rows.length - 1].value}: from ${show(range?.[0])} to ${show(range?.[1])}.`}>
        <rect x="0" y="0" width={W} height={H} fill="none" stroke="var(--line)" />
        <polyline points={pts.join(" ")} fill="none" stroke="var(--accent)" strokeWidth="2" />
        {pts.map((p, i) => <circle key={i} cx={p.split(",")[0]} cy={p.split(",")[1]} r="3.5" fill="var(--accent)" />)}
        <text x="8" y="14" fill="var(--muted)" fontSize="11">log BF (H2 vs H0)</text>
        <text x={W - 8} y={H - 6} textAnchor="end" fill="var(--muted)" fontSize="11">event scale (log axis)</text>
      </svg>
      <div className="cx-scroll" role="region" aria-label="Prior sensitivity table, scrolls sideways" tabIndex={0}>
        <table className="cx-table">
          <thead><tr><th>Event scale</th><th>log BF H2</th><th>log BF H3</th><th>log BF HT</th><th>Top-scoring</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.value}><td>{r.value}</td><td>{show(r.log_bf_H2, 3)}</td><td>{show(r.log_bf_H3, 3)}</td><td>{show(r.log_bf_HT, 3)}</td><td>{r.top_scoring}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// Shows the stored model comparison of one candidate, with its limits.
function ModelPanel({ mc }: { mc: ModelComparison }) {
  return (
    <section aria-labelledby="ev-mc-h">
      <h4 id="ev-mc-h">Model comparison (M4, {mc.scientific_status})</h4>
      <p role="note" className="cx-wrap" style={{ borderLeft: "3px solid var(--warn)", paddingLeft: 10, fontWeight: 600 }}>{mc.reading}</p>
      <p className="sub cx-wrap">{mc.caveat} Field: {mc.field_label}. Stored ranking column: {mc.ranking_column}
        {mc.rank_among_stored_candidates != null ? `, position ${mc.rank_among_stored_candidates}` : ""}.</p>
      <div className="cx-scroll" role="region" aria-label="Model comparison table, scrolls sideways" tabIndex={0}>
        <table className="cx-table">
          <thead><tr><th>Hypothesis</th><th>log Bayes factor vs H0</th></tr></thead>
          <tbody>
            {HYPOTHESES.map(([k, label]) => (
              <tr key={k}><td>{label}</td><td>{show(mc.log_bf_vs_H0[k], 3)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Top-scoring label: <strong>{mc.top_scoring_hypothesis}</strong>
        {!mc.h1_h3_distinguishable && " (H1 and H3 are not distinguishable with these data, so the label can merge them)"}.
        {" "}{mc.n_exposures} exposures, {mc.n_pairs} pairs; max nominal |z| {show(mc.max_abs_nominal_z, 2)}.
      </p>
      {mc.single_exposure_reading && (
        <p className="cx-wrap">
          One exposure ({mc.single_exposure_reading.exposure}) carries the whole deviation: {show(mc.single_exposure_reading.event_z_in_own_error, 2)} sigma
          in its own error. chi2 under H0 is {show(mc.single_exposure_reading.chi2_H0, 1)} and {show(mc.single_exposure_reading.chi2_after_one_free_delta, 2)} after one free offset.{" "}
          {mc.single_exposure_note}
        </p>
      )}
      <Sensitivity mc={mc} />
      {mc.project_record ? (
        <div role="note" className="cx-wrap" style={{ borderLeft: "3px solid var(--accent)", paddingLeft: 10, marginTop: 8 }}>
          <strong>Project record for the same candidate:</strong> {mc.project_record.reliability_category}; {mc.project_record.n_independent_flagged} independent of
          {" "}{mc.project_record.n_flagged} flagged; empirical p {show(mc.project_record.empirical_p_numeric, 3)}, Bonferroni-adjusted
          {" "}{show(mc.project_record.empirical_p_bonferroni_adjusted, 2)}. {mc.m2_note}
        </div>
      ) : <p role="status">Project record: unavailable in the stored evidence.</p>}
    </section>
  );
}

// Loads and shows the stored evidence for one candidate id.
export default function CandidateEvidence({ candidateId }: { candidateId: string }) {
  const [ev, setEv] = useState<Evidence | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const ctl = new AbortController();
    setEv(null); setError(null);
    get<unknown>(`/evidence/candidates/${encodeURIComponent(candidateId)}`, {}, ctl.signal)
      .then((x) => setEv(parseCandidateEvidence(x)))
      .catch((e) => { if (!ctl.signal.aborted) setError(String(e.message ?? e)); });
    return () => ctl.abort();
  }, [candidateId]);

  return (
    <section className="ev-panel" aria-labelledby="ev-h" aria-live="polite" data-testid="evidence-panel">
      <h3 id="ev-h">Scientific evidence (experimental)</h3>
      {error && <p className="err-inline" role="alert">Could not load the stored evidence: {error}</p>}
      {!ev && !error && <p role="status">Loading stored evidence...</p>}
      {ev && (
        <>
          <p role="note" className="cx-wrap"><strong>{ev.notice}</strong></p>
          <p>
            Status: <strong>{ev.scientific_status}</strong>. Not a discovery, not validated. {ev.statistical_validity}
          </p>
          {ev.model_comparison && <ModelPanel mc={ev.model_comparison} />}
          {ev.detectability ? (
            <section aria-labelledby="ev-dt-h">
              <h4 id="ev-dt-h">Detectability (M1, {ev.detectability.scientific_status})</h4>
              <ul className="cx-wrap">{ev.detectability.reading.map((r, i) => <li key={i}>{r}</li>)}</ul>
              <p className="sub cx-wrap">This is the reproduction of this one event. It is not a completeness claim: {ev.detectability.benchmark_label}</p>
            </section>
          ) : null}
          <M1CompletenessPanel />
          {ev.unavailable.length > 0 && (
            <section aria-labelledby="ev-un-h">
              <h4 id="ev-un-h">Evidence not available</h4>
              <ul className="cx-wrap">{ev.unavailable.map((u, i) => <li key={i}><strong>{u.module}, {u.kind}:</strong> {u.reason}</li>)}</ul>
            </section>
          )}
          <section aria-labelledby="ev-mod-h" data-testid="module-limits">
            <h4 id="ev-mod-h">What each module may claim</h4>
            <p className="sub cx-wrap">Experimental is not validated. Nothing below is a calibrated significance, a discovery or a detection probability.</p>
            <ul className="cx-wrap">{ev.modules.map((m) => {
              const stale = m.artifacts.find((a) => a.artifact_status === "stale");
              return (
                <li key={m.module}>
                  <b>{m.module} {m.name}:</b> {m.scientific_status}. {STATE_TEXT[m.evidence_state]}. Independent review: {m.review.verdict ?? "none yet"}.
                  {stale && <> <b>STALE benchmark:</b> {stale.stale_reason}. It is not shown as current evidence.</>}
                  <ul>{m.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
                </li>);
            })}</ul>
          </section>
          <section aria-labelledby="ev-lim-h">
            <h4 id="ev-lim-h">Known limitations</h4>
            <ul className="cx-wrap">{ev.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
          </section>
          <details className="cx-details">
            <summary>Modules and stored artifacts</summary>
            <div className="cx-scroll" role="region" aria-label="Module status table, scrolls sideways" tabIndex={0}>
              <table className="cx-table">
                <thead><tr><th>Module</th><th>Status</th><th>Stored evidence</th><th>Independent review</th></tr></thead>
                <tbody>{ev.modules.map((m) => (
                  <tr key={m.module}><td>{m.module}</td><td>{m.scientific_status}</td><td>{STATE_TEXT[m.evidence_state]}</td>
                    <td>{m.review.verdict ?? "none yet"}</td></tr>))}</tbody>
              </table>
            </div>
            <h4>Provenance</h4>
            <ul className="cx-wrap">{ev.provenance.map((p) => (
              <li key={p.id}><code className="cx-wrap">{p.path}</code> sha256 <code className="cx-wrap">{p.sha256 ?? "unavailable"}</code> ({p.check}
                {p.artifact_status !== "current" ? `, ${p.artifact_status}` : ""})</li>))}</ul>
          </details>
        </>
      )}
    </section>
  );
}
