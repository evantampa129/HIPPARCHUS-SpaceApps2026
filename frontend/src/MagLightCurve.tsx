import { useMemo } from "react";
import type { Analysis } from "./api";
import { Listen } from "./Listen";
import { magCurve, yScale } from "./magCurve";
import { mjdDate } from "./series";
import { chartHeight, useChartWidth } from "./useChartWidth";

const M = { l: 62, r: 16, t: 14, b: 40 };
// One comparison of the analysis.
type Pair = Analysis["comparisons"][number];

/** "Brightness over time in AB magnitudes": brighter is up, one error bar per epoch, the calibration allowance as a band, the photos that were not used marked on the
 *  time axis and explained, and the same numbers as a table for anyone who does not use the picture. Shown beside the flux curve, never instead of it. */
export function MagLightCurve({ r, p, name }: { r: Analysis; p: Pair | null; name: string }) {
  const [W, ref] = useChartWidth();
  const H = chartHeight(W, 260);
  const c = useMemo(() => magCurve(r.epochs as never, r.comparisons as never, p as never), [r, p]);
  if (!c) return null;
  const s = yScale(c, M.t, H - M.b);
  const xs = [...c.points.map((q) => q.mjd), ...c.flagged.map((q) => q.mjd)];
  const x0 = Math.min(...xs), x1 = Math.max(...xs), x = (v: number) => M.l + ((v - x0) / ((x1 > x0 ? x1 : x0 + 1) - x0)) * (W - M.l - M.r);
  const mid = [...c.points].map((q) => q.m).sort((a, b) => a - b)[Math.floor(c.points.length / 2)];
  const text = `${c.points.length} AB magnitudes of ${name} from ${c.first} to ${c.last}, all at ${c.lam}, measured close to the star only; brighter is up.${c.flagged.length ? ` ${c.flagged.length === 1 ? "1 photo was not used and is" : `${c.flagged.length} photos were not used and are`} marked with a cross.` : ""}`;
  return (
    <section className="lightcurve mag-curve" data-testid="mag-curve" aria-labelledby="mc-h">
      <h3 id="mc-h" className="cases-h">The same curve in AB magnitudes</h3>
      <figure className="series" ref={ref as React.RefObject<HTMLElement>}>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={text}>
          {c.floor !== null && <rect className="band" x={M.l} width={W - M.l - M.r} y={s.y(mid - c.floor)} height={Math.max(0, s.y(mid + c.floor) - s.y(mid - c.floor))} data-testid="mag-band" />}
          {c.floor !== null && <text x={W - M.r - 4} y={Math.max(M.t + 12, s.y(mid + c.floor) - 5)} textAnchor="end" className="tick band-label" data-testid="mag-band-label">calibration allowance around the median level</text>}
          {s.ticks.map((v) => <g key={`y${v}`}><line x1={M.l} x2={W - M.r} y1={s.y(v)} y2={s.y(v)} className="grid" /><text x={M.l - 6} y={s.y(v) + 4} textAnchor="end" className="tick">{v.toFixed(2)}</text></g>)}
          <text transform={`translate(14 ${(M.t + H - M.b) / 2}) rotate(-90)`} textAnchor="middle" className="tick">AB magnitude (brighter is up)</text>
          {[x0, (x0 + x1) / 2, x1].map((v, i) => <text key={v} x={x(v)} y={H - M.b + 16} textAnchor={i === 0 ? "start" : i === 2 ? "end" : "middle"} className="tick">{mjdDate(v)}</text>)}
          {c.points.map((q) => <g key={q.id}>
            {q.err ? <line x1={x(q.mjd)} x2={x(q.mjd)} y1={s.y(q.m - q.err)} y2={s.y(q.m + q.err)} className="err" /> : null}
            <circle cx={x(q.mjd)} cy={s.y(q.m)} r={5} className="pt ok"><title>{`${q.date}: m = ${q.m.toFixed(3)}${q.err ? ` ± ${q.err.toFixed(3)}` : ""}`}</title></circle>
          </g>)}
          {c.flagged.map((q) => <g key={q.id} data-testid="mag-flagged"><title>{`${q.date}: not used (${q.reason})`}</title><path d={`M ${x(q.mjd) - 4} ${H - M.b - 4} l 8 8 m -8 0 l 8 -8`} className="flag-x" stroke="currentColor" fill="none" strokeWidth={2} /></g>)}
        </svg>
        <figcaption className="hint" data-testid="mag-curve-text">{text} The light band is the calibration allowance around the median level, in magnitudes. A photo that was not used has no measurement; the reason is shown on hover and in the table.</figcaption>
      </figure>
      <Listen curve={c} />
      <details className="mag-table" data-testid="mag-table">
        <summary>The same numbers as a table</summary>
        <table><caption className="sr-only">AB magnitude of {name} at each used photo, and the photos that were not used</caption>
          <thead><tr><th scope="col">Date</th><th scope="col">AB magnitude</th><th scope="col">Error (mag)</th><th scope="col">Used</th></tr></thead>
          <tbody>
            {c.points.map((q) => <tr key={q.id}><td>{q.date}</td><td>{q.m.toFixed(3)}</td><td>{q.err !== null ? q.err.toFixed(3) : "—"}</td><td>yes</td></tr>)}
            {c.flagged.map((q) => <tr key={q.id}><td>{q.date}</td><td>—</td><td>—</td><td>no: {q.reason}</td></tr>)}
          </tbody></table>
      </details>
    </section>
  );
}
