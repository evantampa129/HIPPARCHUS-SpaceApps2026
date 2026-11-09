// HIPPARCHUS: Shows the stored M1 completeness evidence (EXPERIMENTAL).
// Pipeline stage: Verify. Inputs: /evidence/m1/completeness. Outputs: read-only table.
import { useEffect, useState } from "react";
import { get } from "./api";
import { CompletenessRow, M1Completeness as Resp, curvesOf, fracText, intervalText, parseM1Completeness } from "./evidence";

// Completeness of the M1 detector on SYNTHETIC injections (stored summary). Read-only; every number is the stored one.
// It is not how the detector performs on real unknown sources, and it is not a calibrated detection probability.

// SVG chart of the fraction recovered against the S/N label, with and without the variance map.
function Chart({ rows, name }: { rows: CompletenessRow[]; name: string }) {
  const W = 520, H = 190, pad = 30;
  const x = (i: number) => pad + (i / Math.max(1, rows.length - 1)) * (W - 2 * pad);
  const y = (f: number) => H - pad - f * (H - 2 * pad);
  const line = (pick: (r: CompletenessRow) => number) => rows.map((r, i) => `${x(i).toFixed(1)},${y(pick(r)).toFixed(1)}`).join(" ");
  const v = (r: CompletenessRow) => r.with_variance_map.fraction, n = (r: CompletenessRow) => r.without_variance_map.fraction;
  return (
    <svg role="img" viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto" }}
      aria-label={`Completeness of the injected ${name} against the stated S/N label. With the variance map: ${rows.map((r) => `${r.level}: ${(100 * v(r)).toFixed(0)}%`).join(", ")}.`}>
      <rect x="0" y="0" width={W} height={H} fill="none" stroke="var(--line)" />
      <polyline points={line(v)} fill="none" stroke="var(--accent)" strokeWidth="2" />
      <polyline points={line(n)} fill="none" stroke="var(--warn)" strokeWidth="2" strokeDasharray="5 3" />
      <text x="8" y="14" fill="var(--muted)" fontSize="11">fraction recovered (0 to 1)</text>
      <text x={W - 8} y={H - 6} textAnchor="end" fill="var(--muted)" fontSize="11">S/N label: {rows[0].level} to {rows[rows.length - 1].level}</text>
      <text x={W - 8} y="14" textAnchor="end" fill="var(--accent)" fontSize="11">solid: with variance map; dashed: without</text>
    </svg>
  );
}

// Loads and shows the stored completeness table.
export default function M1CompletenessPanel() {
  const [r, setR] = useState<Resp | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [kind, setKind] = useState("psf_epsf");
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open || r || error) return;
    const ctl = new AbortController();
    get<unknown>("/evidence/m1/completeness", {}, ctl.signal).then((x) => setR(parseM1Completeness(x))).catch((e) => { if (!ctl.signal.aborted) setError(String(e.message ?? e)); });
    return () => ctl.abort();
  }, [open, r, error]);

  const d = r?.data ?? null;
  const labelCurves = d ? curvesOf(d, "label_expected_aperture_snr") : [];
  const cur = labelCurves.find((c) => c.kind === kind) ?? labelCurves[0];
  const mfCurves = d ? curvesOf(d, "matched_filter_snr_bin") : [];
  return (
    <details className="cx-details" data-testid="m1-completeness" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary>M1 detector completeness (synthetic injections)</summary>
      {error && <p className="err-inline" role="alert">Could not load the completeness summary: {error}</p>}
      {open && !r && !error && <p role="status">Loading completeness summary...</p>}
      {r && (
        <div>
          <p role="note" className="cx-wrap"><strong>{r.reading}</strong></p>
          {!d && <p role="status" className="cx-wrap"><strong>Completeness is unavailable:</strong> {r.unavailable?.reason}</p>}
          {d && cur && (
            <>
              <p className="sub cx-wrap">{d.label}. Detection threshold {d.detection_nsigma} sigma, match radius {d.match_radius_px} px, {d.n_host_epochs} host epochs, seed {d.seed}.
                The independent unit is the host epoch: {d.independent_unit}</p>
              <label>Injected kind{" "}
                <select value={cur.kind} onChange={(e) => setKind(e.target.value)} aria-label="Injected source kind">
                  {labelCurves.map((c) => <option key={c.kind} value={c.kind}>{c.kind}</option>)}
                </select>
              </label>
              <Chart rows={cur.rows} name={cur.kind} />
              <div className="cx-scroll" role="region" aria-label="Completeness by S/N label table, scrolls sideways" tabIndex={0}>
                <table className="cx-table">
                  <thead><tr><th>S/N label</th><th>Injected</th><th>With variance map</th><th>95% interval, independent trials</th><th>95% interval, host-epoch bootstrap</th><th>Without variance map</th></tr></thead>
                  <tbody>{cur.rows.map((row) => (
                    <tr key={row.level}><td>{row.level}</td><td>{row.n_injected}</td><td>{fracText(row.with_variance_map)}</td>
                      <td>{intervalText(row.with_variance_map.cp95_independent)}</td><td>{intervalText(row.with_variance_map.bootstrap95_host_epochs)}</td>
                      <td>{fracText(row.without_variance_map)}</td></tr>))}</tbody>
                </table>
              </div>
              <p className="sub cx-wrap">The independent-trials interval is too narrow here: the injections share 20 host epochs of one field. The S/N label is not a physical S/N.</p>
              {mfCurves.length > 0 && (
                <details className="cx-details"><summary>By matched-filter S/N bin (as stored)</summary>
                  {mfCurves.map((c) => (
                    <div key={c.kind} className="cx-scroll" role="region" aria-label={`Completeness by matched-filter S/N bin for ${c.kind}, scrolls sideways`} tabIndex={0}>
                      <table className="cx-table"><caption>{c.kind}</caption>
                        <thead><tr><th>Bin</th><th>Injected</th><th>With variance map</th><th>Interval, design-effect corrected</th><th>Without variance map</th></tr></thead>
                        <tbody>{c.rows.map((row) => (
                          <tr key={row.level}><td>{row.level}</td><td>{row.n_injected}</td><td>{fracText(row.with_variance_map)}</td>
                            <td>{intervalText(row.with_variance_map.cp95_design_effect_corrected)}</td><td>{fracText(row.without_variance_map)}</td></tr>))}</tbody>
                      </table>
                    </div>))}
                </details>
              )}
              <h4>Controls</h4>
              <ul className="cx-wrap"><li>{d.controls_negated_image_label}</li><li>{d.controls_nonrecurrent_label}</li><li>{d.controls_independence}</li></ul>
              <h4>Limitations of this benchmark</h4>
              <ul className="cx-wrap">{d.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
              <p className="sub cx-wrap">Source <code>{d.source.path}</code> sha256 <code>{d.source.sha256}</code>. Summary: {r.provenance[0]?.check}
                {" "}(<code>{r.provenance[0]?.sha256 ?? "unavailable"}</code>).</p>
            </>
          )}
        </div>
      )}
    </details>
  );
}
