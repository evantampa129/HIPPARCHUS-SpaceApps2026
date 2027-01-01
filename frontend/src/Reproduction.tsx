// HIPPARCHUS: Shows how to reproduce the reports.
// Pipeline stage: Explain. Inputs: /reproduce. Outputs: instructions block.
import { useEffect, useState } from "react";
import { get } from "./api";
import { ReproCase, parseReproCases, reproLinks } from "./evidence";

// Links to the existing reproduction bundles and reports. They are rebuilt from the published evidence of each case
// (a historical record), so they say what was published, not that the current working tree is correct.
export default function Reproduction() {
  const [cases, setCases] = useState<ReproCase[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const ctl = new AbortController();
    get<unknown>("/reproduce", {}, ctl.signal).then((x) => setCases(parseReproCases(x))).catch((e) => { if (!ctl.signal.aborted) setError(String(e.message ?? e)); });
    return () => ctl.abort();
  }, []);
  return (
    <details className="cx-details" data-testid="reproduction">
      <summary>Verify: reproduction bundles and reports</summary>
      <p className="sub cx-wrap">Each bundle and report is built from the evidence published for that case (cached, not recomputed). It documents what was published and
        its hashes. It does not show that the current working tree reproduces it, and it does not validate the method.</p>
      {error && <p className="err-inline" role="alert">The reproduction list is unavailable: {error}</p>}
      {!cases && !error && <p role="status">Loading reproduction list...</p>}
      {cases && cases.length === 0 && <p role="status">No reproduction case is available.</p>}
      {cases && cases.length > 0 && (
        <ul className="cx-wrap">{cases.map((c) => {
          const l = reproLinks(c.case);
          return <li key={c.case}>{c.title}: <a href={l.report} target="_blank" rel="noreferrer">report (HTML)</a>, <a href={l.bundle} download>bundle (zip)</a></li>;
        })}</ul>
      )}
    </details>
  );
}

const PRESET_CASES = new Set(["rw_aur", "barnard", "wise0855"]);

// The historical report of an analysed preset target (the same ids as the reproduction cases). It is the published record.
export function TargetReport({ id }: { id: string }) {
  if (!PRESET_CASES.has(id)) return null;
  const l = reproLinks(id);
  return (
    <section className="card" aria-label="Historical report of this target" data-testid="target-report">
      <h3>Verify this target</h3>
      <p className="cx-wrap">Published report and reproduction bundle for this target: <a href={l.report} target="_blank" rel="noreferrer">report (HTML)</a>,{" "}
        <a href={l.bundle} download>bundle (zip)</a>.</p>
      <p className="sub cx-wrap">They are the historical published record (cached, not recomputed). They do not show that the current working tree reproduces it,
        and they are not an independent validation.</p>
    </section>
  );
}
