// HIPPARCHUS: Shows data credits, DOIs and the stored evidence index.
// Pipeline stage: Explain. Inputs: /evidence. Outputs: provenance block.
import { useEffect, useState } from "react";
import { get } from "./api";
import Reproduction from "./Reproduction";
import { EvidenceIndex, STATE_TEXT, parseEvidenceIndex } from "./evidence";

// Data attribution shown at the bottom of every view, so a screenshot of any one view still carries it.

// Status of the stored scientific modules (read-only). It lists what each module is allowed to claim, not how well it did.
function EvidenceStatus() {
  const [idx, setIdx] = useState<EvidenceIndex | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const ctl = new AbortController();
    get<unknown>("/evidence", {}, ctl.signal).then((x) => setIdx(parseEvidenceIndex(x))).catch((e) => { if (!ctl.signal.aborted) setError(String(e.message ?? e)); });
    return () => ctl.abort();
  }, []);
  return (
    <details className="cx-details" data-testid="module-status">
      <summary>Scientific module status</summary>
      {error && <p className="err-inline" role="alert">Module status is unavailable: {error}</p>}
      {!idx && !error && <p role="status">Loading module status...</p>}
      {idx && (
        <div className="cx-scroll" role="region" aria-label="Scientific module status table, scrolls sideways" tabIndex={0}>
          <table className="cx-table">
            <thead><tr><th>Module</th><th>Status</th><th>Stored evidence</th><th>Independent review</th></tr></thead>
            <tbody>{idx.modules.map((m) => (
              <tr key={m.module}><td>{m.module} {m.name}</td><td>{m.scientific_status}</td><td>{STATE_TEXT[m.evidence_state]}</td><td>{m.review.verdict ?? "none yet"}</td></tr>))}</tbody>
          </table>
        </div>
      )}
      {idx && (
        <>
          <h3>Three different kinds of "verified" (they are not equivalent)</h3>
          <ul className="cx-wrap" data-testid="verify-levels">
            <li><b>Historical reproducibility:</b> the published evidence of a case, its hashes and its report, as they were released. The reports and bundles below show this only.</li>
            <li><b>Current implementation reproducibility:</b> the stored artifacts below still match the SHA-256 recorded in the registry, and an isolated snapshot of the code passes its tests. It does not recompute the science here.</li>
            <li><b>Independent scientific validation:</b> a reviewer who did not write the code judges the method. No module has reached it: each status above is the most any module may claim.</li>
          </ul>
          <details className="cx-details" data-testid="artifact-hashes">
            <summary>Stored artifacts and their SHA-256 checks</summary>
            <div className="cx-scroll" role="region" aria-label="Stored artifacts table, scrolls sideways" tabIndex={0}>
              <table className="cx-table">
                <thead><tr><th>Module</th><th>Artifact</th><th>Check</th><th>Status</th><th>SHA-256</th></tr></thead>
                <tbody>{idx.modules.flatMap((m) => m.artifacts.map((a) => (
                  <tr key={a.id}><td>{m.module}</td><td><code className="cx-wrap">{a.path}</code></td><td>{a.check}</td><td>{a.artifact_status}{a.stale_reason ? ` (${a.stale_reason})` : ""}</td>
                    <td><code className="cx-wrap">{a.sha256 ?? "unavailable"}</code></td></tr>)))}</tbody>
              </table>
            </div>
            {idx.registry && <p className="sub cx-wrap">Registry <code>{idx.registry.path}</code> ({idx.registry.check}), sha256 <code className="cx-wrap">{idx.registry.sha256 ?? "unavailable"}</code>.</p>}
          </details>
        </>
      )}
    </details>
  );
}

// Block listing the data DOIs, credits and the evidence files.
export default function Provenance({ dois, note, showEvidence }: { dois?: Record<string, string>; note: string; showEvidence?: boolean }) {
  return (
    <aside className="card prov" aria-label="Data provenance and attribution">
      <h2>Data provenance</h2>
      <p>
        <b>Data: NASA/IPAC Infrared Science Archive (IRSA), SPHEREx.</b>{" "}
        {dois && Object.keys(dois).length > 0
          ? <>Releases: {Object.entries(dois).map(([rel, doi], i) => (
              <span key={rel}>{i ? "; " : ""}{rel} <span className="mono">doi:{doi}</span></span>))}.</>
          : <>Release DOIs: see the evidence file.</>}
      </p>
      {/* Credit to the IRSA SPHEREx tutorial notebooks, whose use of the SIA and cutout services we follow. */}
      <p className="hint" data-testid="irsa-tutorial-credit">Our use of the IRSA SPHEREx services follows the SPHEREx tutorial notebooks of NASA/IPAC IRSA (<a href="https://caltech-ipac.github.io/irsa-tutorials/spherex-intro/" target="_blank" rel="noreferrer">introduction</a>, <a href="https://caltech-ipac.github.io/irsa-tutorials/spherex-cutouts/" target="_blank" rel="noreferrer">cutouts</a>). The code is our own. Student project, not NASA.</p>
      <details className="prov-note" data-testid="prov-details">
        <summary>Where these data come from</summary>
        <p>{note}</p>
      </details>
      {showEvidence && <EvidenceStatus />}
      {showEvidence && <Reproduction />}
    </aside>
  );
}
