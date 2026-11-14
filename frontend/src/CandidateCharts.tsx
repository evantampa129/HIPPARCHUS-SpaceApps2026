// HIPPARCHUS: Small SVG charts of a candidate's per-epoch measurements against its threshold.
// Pipeline stage: Verify. Inputs: measurements and threshold from /candidates. Outputs: SVG charts (display only).
import { num } from "./typography";
import { useId, useMemo, useState } from "react";

// Charts of the stored measurements of one candidate. Plain SVG, no chart library.
// Everything plotted is a value the backend returned; the only derived thing is the pixel position.
// The nominal significance is an uncalibrated score: the charts label it so and never call it a probability.

// One measurement the charts can draw: value, error and the epoch it belongs to.
export interface ChartMeasurement {
  mjd_a: number | null; mjd_b: number | null;
  wavelength_a_um: number | null; wavelength_b_um: number | null;
  delta_flux: number | null; delta_flux_uncertainty: number | null;
  nominal_significance: number | null;
  obs_a: string | null; obs_b: string | null;
}

// A point already placed in chart coordinates.
interface Pt {
  key: string; x: number; y: number; err?: number; shape?: "circle" | "square"; accent?: boolean;
  label: string;     // full text for the tooltip and the accessible name
}
// A horizontal reference line and its label.
interface Line { y: number; label: string }
// A line segment in chart coordinates.
interface Seg { x1: number; y1: number; x2: number; y2: number }

const W = 640, H = 300, M = { l: 62, r: 14, t: 14, b: 46 };

// "Nice" tick values, so the axes read 5, 10, 15 and not 4.73, 9.46.
export function niceTicks(lo: number, hi: number, n = 5): number[] {
  if (!isFinite(lo) || !isFinite(hi)) return [];
  if (lo === hi) { lo -= 1; hi += 1; }
  const raw = (hi - lo) / n, p = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 5, 10].map((m) => m * p).find((s) => s >= raw) ?? 10 * p;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toPrecision(12));
  return out;
}

// Display only. Plain decimals with as many digits as the tick spacing needs, so MJD ticks read 61300.4 and not
// 6.1e+4 for every tick. Exponent form is kept only when the spacing is so small or large that decimals would be silly.
export function tickDecimals(ticks: number[]): number {
  if (ticks.length < 2) return 0;
  const step = Math.abs(ticks[1] - ticks[0]);
  return step > 0 ? Math.max(0, Math.ceil(-Math.log10(step) - 1e-9)) : 0;
}
// Formats an axis tick, switching to exponent form for very large or small values.
export const tick = (v: number, dec: number) => (dec > 6 || Math.abs(v) >= 1e9 ? v.toExponential(2).replace(/-/g, "\u2212") : num(v, dec));

// SVG scatter of one quantity with error bars and optional reference lines.
function Scatter(props: {
  title: string; summary: string; xLabel: string; yLabel: string; xInt?: boolean;
  pts: Pt[]; lines?: Line[]; segs?: Seg[]; legend?: string; empty: string;
}) {
  const { pts, lines = [], segs = [] } = props;
  const [tip, setTip] = useState<Pt | null>(null);
  const id = useId();
  const g = useMemo(() => {
    if (!pts.length) return null;
    const xs = pts.map((p) => p.x);
    const ys = [...pts.flatMap((p) => [p.y - (p.err ?? 0), p.y + (p.err ?? 0)]), ...lines.map((l) => l.y)];
    let x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    if (x0 === x1) { x0 -= 1; x1 += 1; }
    const ypad = (y1 - y0 || 1) * 0.06, xpad = (x1 - x0) * 0.04;
    x0 -= xpad; x1 += xpad; y0 -= ypad; y1 += ypad;
    const sx = (v: number) => M.l + ((v - x0) / (x1 - x0)) * (W - M.l - M.r);
    const sy = (v: number) => H - M.b - ((v - y0) / (y1 - y0)) * (H - M.t - M.b);
    return { sx, sy, xt: niceTicks(x0, x1).filter((t) => !props.xInt || Number.isInteger(t)), yt: niceTicks(y0, y1), xd: 0, yd: 0 };
  }, [pts, lines, props.xInt]);
  if (g) { g.xd = tickDecimals(g.xt); g.yd = tickDecimals(g.yt); }

  return (
    <figure style={{ margin: "10px 0", position: "relative" }} aria-labelledby={`${id}-t`} aria-describedby={`${id}-s`}>
      <figcaption id={`${id}-t`} style={{ fontWeight: 600 }}>{props.title}</figcaption>
      <p id={`${id}-s`} className="sub">{props.summary}</p>
      {!g ? <p role="status">{props.empty}</p> : (
        <>
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="group" aria-label={`${props.title}. ${pts.length} points. Each point is focusable; the values are also in the table below.`}
            style={{ maxWidth: W, height: "auto", display: "block" }} onMouseLeave={() => setTip(null)}>
            <rect x={M.l} y={M.t} width={W - M.l - M.r} height={H - M.t - M.b} fill="none" stroke="var(--line)" />
            {g.yt.map((t) => (
              <g key={`y${t}`}>
                <line x1={M.l} x2={W - M.r} y1={g.sy(t)} y2={g.sy(t)} stroke="var(--line)" strokeDasharray="2 4" />
                <text x={M.l - 6} y={g.sy(t) + 4} textAnchor="end" fontSize="12" fill="var(--muted)">{tick(t, g.yd)}</text>
              </g>
            ))}
            {g.xt.map((t) => (
              <g key={`x${t}`}>
                <line x1={g.sx(t)} x2={g.sx(t)} y1={H - M.b} y2={H - M.b + 4} stroke="var(--muted)" />
                <text x={g.sx(t)} y={H - M.b + 17} textAnchor="middle" fontSize="12" fill="var(--muted)">{tick(t, g.xd)}</text>
              </g>
            ))}
            <text x={(M.l + W - M.r) / 2} y={H - 6} textAnchor="middle" fontSize="12" fill="var(--text)">{props.xLabel}</text>
            <text transform={`translate(14 ${(M.t + H - M.b) / 2}) rotate(-90)`} textAnchor="middle" fontSize="12" fill="var(--text)">{props.yLabel}</text>
            {lines.map((l) => (
              <g key={l.label + l.y}>
                <line x1={M.l} x2={W - M.r} y1={g.sy(l.y)} y2={g.sy(l.y)} stroke="var(--warn)" strokeDasharray="6 4" />
                <text x={W - M.r - 4} y={g.sy(l.y) - 4} textAnchor="end" fontSize="12" fill="var(--warn)">{l.label}</text>
              </g>
            ))}
            {segs.map((s, i) => <line key={i} x1={g.sx(s.x1)} y1={g.sy(s.y1)} x2={g.sx(s.x2)} y2={g.sy(s.y2)} stroke="var(--muted)" strokeWidth="1" />)}
            {pts.map((p) => {
              const cx = g.sx(p.x), cy = g.sy(p.y), fill = p.accent ? "var(--warn)" : "var(--accent)";
              const on = { onMouseEnter: () => setTip(p), onFocus: () => setTip(p), onBlur: () => setTip(null) };
              return (
                <g key={p.key}>
                  {p.err != null && p.err > 0 && (
                    <g stroke="var(--muted)" aria-hidden="true">
                      <line x1={cx} x2={cx} y1={g.sy(p.y - p.err)} y2={g.sy(p.y + p.err)} />
                      <line x1={cx - 3} x2={cx + 3} y1={g.sy(p.y - p.err)} y2={g.sy(p.y - p.err)} />
                      <line x1={cx - 3} x2={cx + 3} y1={g.sy(p.y + p.err)} y2={g.sy(p.y + p.err)} />
                    </g>
                  )}
                  {p.shape === "square"
                    ? <rect x={cx - 4} y={cy - 4} width={8} height={8} fill={fill} tabIndex={0} role="img" aria-label={p.label} data-point {...on} />
                    : <circle cx={cx} cy={cy} r={4.5} fill={fill} tabIndex={0} role="img" aria-label={p.label} data-point {...on} />}
                </g>
              );
            })}
          </svg>
          {props.legend && <p className="sub">{props.legend}</p>}
          <div role="status" aria-live="off" style={{ minHeight: "1.4em", fontSize: "0.85rem" }} data-tooltip>
            {tip ? tip.label : "Hover or focus a point (Tab) to read its values."}
          </div>
          <details className="cx-details">
            <summary>Values as a table</summary>
            <table className="pairs cx-table">
              <thead><tr><th>Point</th><th>Values</th></tr></thead>
              <tbody>{pts.map((p) => <tr key={p.key}><td>{p.key}</td><td>{p.label}</td></tr>)}</tbody>
            </table>
          </details>
        </>
      )}
    </figure>
  );
}

// Formats a number to fixed decimals.
const f = (x: number, d = 3) => x.toFixed(d);

// The set of charts for one candidate's measurements against the threshold.
export default function CandidateCharts({ measurements, threshold }: { measurements: ChartMeasurement[]; threshold: number | null }) {
  const sig: Pt[] = [], dflux: Pt[] = [], wl: Pt[] = [];
  const wlSegs: Seg[] = [];
  measurements.forEach((m, i) => {
    const n = i + 1, who = `Measurement ${n}${m.obs_a && m.obs_b ? ` (${m.obs_a} vs ${m.obs_b})` : ""}`;
    const mjd = m.mjd_b;
    if (mjd != null && m.nominal_significance != null) {
      // Marked only when the stored threshold says so; the threshold comes from the backend.
      const over = threshold != null && Math.abs(m.nominal_significance) >= threshold;
      sig.push({ key: `#${n}`, x: mjd, y: m.nominal_significance, accent: over,
        label: `${who}: nominal significance ${f(m.nominal_significance, 2)} (uncalibrated) at MJD ${f(mjd, 2)}${over ? ", at or above the stored threshold" : ""}` });
    }
    if (mjd != null && m.delta_flux != null) {
      dflux.push({ key: `#${n}`, x: mjd, y: m.delta_flux, err: m.delta_flux_uncertainty ?? undefined,
        label: `${who}: flux difference ${f(m.delta_flux)} ± ${m.delta_flux_uncertainty == null ? "n/a" : f(m.delta_flux_uncertainty)} (MJy/sr, summed over aperture pixels) at MJD ${f(mjd, 2)}` });
    }
    if (m.wavelength_a_um != null) wl.push({ key: `#${n} A`, x: n, y: m.wavelength_a_um, shape: "circle", label: `${who}: epoch A wavelength ${f(m.wavelength_a_um, 4)} µm` });
    if (m.wavelength_b_um != null) wl.push({ key: `#${n} B`, x: n, y: m.wavelength_b_um, shape: "square", label: `${who}: epoch B wavelength ${f(m.wavelength_b_um, 4)} µm` });
    if (m.wavelength_a_um != null && m.wavelength_b_um != null) wlSegs.push({ x1: n, y1: m.wavelength_a_um, x2: n, y2: m.wavelength_b_um });
  });
  const lines: Line[] = threshold != null
    ? [{ y: threshold, label: `stored flag threshold +${threshold}` }, { y: -threshold, label: `stored flag threshold -${threshold}` }] : [];

  return (
    <>
      <Scatter title="Nominal significance versus time (nominal significance, not calibrated)"
        summary="Each point is one stored measurement, placed at the MJD of its epoch B. The dashed lines are the flag threshold stored with the candidate. A point beyond them is only flagged; the score is not a probability and not a p-value."
        xLabel="MJD of epoch B (days)" yLabel="nominal significance (dimensionless, uncalibrated)"
        pts={sig} lines={lines} empty="No measurement has both an MJD and a significance." />
      <Scatter title="Flux difference with its uncertainty"
        summary="Epoch B minus epoch A for each stored pair; the bars are the stored one-sigma formal uncertainty of the difference."
        xLabel="MJD of epoch B (days)" yLabel="flux difference (MJy/sr, summed over aperture pixels)"
        pts={dflux} empty="No measurement has a flux difference." />
      <Scatter title="Wavelength of each pair"
        summary="The two exposures of a pair sit at different wavelengths because the SPHEREx filter varies across the detector."
        xLabel="measurement number" yLabel="wavelength (µm)" xInt
        pts={wl} segs={wlSegs} legend="Circle: epoch A. Square: epoch B. A line joins the two exposures of one pair." empty="No measurement has a wavelength." />
    </>
  );
}
