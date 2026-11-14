// HIPPARCHUS: Shows the stored evidence for Epsilon Indi B and R Draconis, with flagged epochs.
// Pipeline stage: Verify. Inputs: Analysis result and flag glossary. Outputs: evidence table.
import { formMotionQuery, type FormMotion } from "./formMotion";
import { useEffect, useState } from "react";
import { API, Analysis, Epoch, FlagGlossary, observe } from "./api";
import { Motion, observeUrl } from "./combine";
import { FLAGGED_BANNER, REJECTED_BANNER, flagLines, isFlagged } from "./targetEvidence";

// Views of the stored target evidence (Epsilon Indi B, R Draconis; backend/hipparchus/target_evidence.py). They state what the series is, what is disabled and why,
// and what the identification of the source rests on. Nothing here measures anything.

// The plain-language flag meanings, fetched once and only when some epoch is rejected (the same words for every analysis).
export function useFlagGlossary(needed: boolean): Record<string, string> {
  const [g, setG] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!needed) return;
    return observe<FlagGlossary>("/target-evidence/flag-glossary", (v) => setG({ ...v.glossary, NAN: v.nan_text }), () => setG({}));
  }, [needed]);
  return g;
}

// Predicted positions (stored SIMBAD proper motion) at each epoch, on the grid of the shown epoch. null for an analysis that carries no stored record.
export function useMotion(r: Analysis, ref: string | undefined, formPm?: FormMotion | null): Motion | null {
  const [m, setM] = useState<Motion | null>(null);
  const stored = r.target_evidence !== undefined;
  // A live analysis has no stored record: its target's path comes from the proper motion given with the position, when there is one.
  const query = stored ? "" : formPm ? formMotionQuery(formPm) : null;
  useEffect(() => {
    setM(null);
    if (query === null || !ref) return;
    return observeUrl<Motion>(`${API}/combine/${r.analysis_id}/motion?ref=${encodeURIComponent(ref)}${query}`, setM, () => setM(null));
  }, [query, r.analysis_id, ref]);
  return m;
}

// The card that opens a stored-evidence analysis: source, per-exposure centres, the display-only policy and, when nothing is usable, what is disabled and why.
export function EvidenceNotice({ r }: { r: Analysis }) {
  const te = r.target_evidence;
  if (!te) return null;
  return (
    <section className="card ev" aria-labelledby="ev-h" data-testid="evidence-notice">
      <h2 id="ev-h">{te.name}: stored evidence{te.display_only ? " (display only)" : ""}</h2>
      <p className="hint">{te.source}. {te.n_cutouts} cutouts, every file checked against its SHA-256 in the ledger before it was read.</p>
      {te.display_only && (
        <p className="refuse" role="status" data-testid="display-only-banner">
          <b>Display only: nothing here is a measurement.</b> All {r.n_epochs} epochs have reject-level quality issues, so the images are shown with their flags and no photometry, brightness ratio,
          variability measure, spectrum point or co-add is offered.
        </p>
      )}
      <p>{te.policy.text}</p>
      <p className="hint" data-testid="evidence-position">{te.position.note}</p>
      {te.display_only && (
        <ul className="disabled-list" data-testid="disabled-features">
          {te.policy.disabled.map((d) => <li key={d.feature} data-feature={d.feature}><b>Disabled: {d.feature.replace(/_/g, " ")}.</b> {d.reason}</li>)}
        </ul>
      )}
      {te.identification && (
        <div className="ident" data-testid="identification-note">
          <h3>What identifies the source (and what does not)</h3>
          <p>{te.identification.statement}</p>
          <ul>{te.identification.limits.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </div>
      )}
      <ul>{te.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
      <p className="hint" data-testid="evidence-licence">{te.licence_note}</p>
    </section>
  );
}

// A measurement panel that is not offered, with the reason (shown instead of the panel).
export function DisabledPanel({ id, title, reason }: { id: string; title: string; reason: string }) {
  return (
    <section className="card disabled-panel" aria-labelledby={`${id}-h`} data-testid={`disabled-${id}`}>
      <h2 id={`${id}-h`}>{title} <span className="badge partial">DISABLED</span></h2>
      <p>{reason}</p>
    </section>
  );
}

// Why this epoch is flagged: each flag plane that touches the aperture, in plain words, with the pipeline's own definition from the file's header.
export function FlagExplainer({ e, glossary, stored = false }: { e: Epoch; glossary: Record<string, string>; stored?: boolean }) {
  if (e.usable) return null;
  const lines = flagLines(e, glossary);
  const nan = e.nan_pixels_in_aperture ?? (e.issues.some((i) => i.code === "nan_pixels") ? null : 0);
  return (
    <div className="flag-explainer" data-testid="flag-explainer">
      <p className="badt" data-testid="flagged-banner" role="status"><b>{isFlagged(e) ? FLAGGED_BANNER : REJECTED_BANNER}</b></p>
      {lines.length > 0 && (
        <dl>
          {lines.map((f) => (
            <div key={f.name}>
              <dt><span className="mono">{f.name}</span>{f.pixels != null ? ` (${f.pixels} px in the aperture)` : ""}</dt>
              <dd>{f.meaning}{f.definition ? <> <span className="hint">Pipeline definition: “{f.definition}”.</span></> : null}</dd>
            </div>
          ))}
        </dl>
      )}
      {(nan == null || nan > 0) && <p>{glossary.NAN ?? "No value at all for some pixels on the target."}{nan ? ` ${nan} pixel${nan === 1 ? "" : "s"} of the aperture.` : ""}</p>}
      <p className="hint">Dark red pixels in the image are flagged by the pipeline or have no value.{stored ? " The light-blue ring is the target aperture at the position predicted for this exposure's date." : " The light-blue ring is the target aperture."}</p>
    </div>
  );
}
