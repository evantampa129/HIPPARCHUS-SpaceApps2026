// HIPPARCHUS: Shows the offline demo evidence with SHA-256 checks.
// Pipeline stage: Observe. Inputs: /evidence/demo. Outputs: demo table.
import { useEffect, useState } from "react";
import { get } from "./api";
import { DemoStatus, demoVerdict, parseDemoStatus } from "./evidence";

// Shown only when the backend runs on the offline demonstration dataset. It says what the data are, what is not available and
// whether the files still match their recorded hashes. It never hides a failed check.
export default function OfflineDemo() {
  const [d, setD] = useState<DemoStatus | null>(null);
  useEffect(() => {
    const ctl = new AbortController();
    get<unknown>("/evidence/demo", {}, ctl.signal).then((x) => setD(parseDemoStatus(x))).catch(() => { /* an older backend has no such route: no banner */ });
    return () => ctl.abort();
  }, []);
  if (!d || !d.enabled) return null;
  const ok = d.all_verified === true;
  return (
    <aside className="card prov" role="region" aria-label="Offline demonstration data" data-testid="offline-demo">
      <p role="status" className="cx-wrap"><b>Offline demonstration data.</b> {d.label} {d.not_a_validation}</p>
      <p className="cx-wrap" style={ok ? undefined : { color: "var(--warn)" }}><b>Integrity:</b> {demoVerdict(d)}.{d.reason ? ` ${d.reason}.` : ""}</p>
      <details className="cx-details">
        <summary>What is available and what is not</summary>
        <ul className="cx-wrap">{d.unavailable_offline.map((u, i) => <li key={i}>{u}</li>)}</ul>
        <p className="sub cx-wrap">{d.acknowledgment} Redistribution terms: {d.redistribution_status}.</p>
        <div className="cx-scroll" role="region" aria-label="Demonstration files, scrolls sideways" tabIndex={0}>
          <table className="cx-table">
            <thead><tr><th>Target</th><th>Exposure</th><th>Role</th><th>SHA-256</th><th>Check</th></tr></thead>
            <tbody>{d.files.map((f) => (
              <tr key={f.fits_sha256}><td>{f.target}</td><td>{f.obs_id}</td><td>{f.role}</td><td><code className="cx-wrap">{f.fits_sha256}</code></td><td>{f.check}</td></tr>))}</tbody>
          </table>
        </div>
      </details>
    </aside>
  );
}
