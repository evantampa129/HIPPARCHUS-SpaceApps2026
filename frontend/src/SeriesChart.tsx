// HIPPARCHUS: small SVG scatter of one quantity against time (no chart library). A point is a real epoch: click or press Enter to open it. Pipeline stage: Explain.
// Display only: the points come from series.ts, which reads the analysis the page already holds.
import { SeriesPoint, frame, mjdDate, wrapLabel } from "./series";

const W = 900, H = 230, M0 = { l: 62, r: 16, t: 12, b: 34 };
const LABEL_CHARS = 34, LINE_PX = 13;   // the plot is 184 px high: about 34 characters of the tick font fit along it
const fmtTick = (v: number) => (Math.abs(v) >= 1e5 || (v !== 0 && Math.abs(v) < 1e-2) ? v.toExponential(1) : String(+v.toPrecision(4)));

// Optional (the light curve of the Explore result): dates on the x axis, a light band for the calibration allowance, points that are not buttons, a text alternative.
export interface ChartExtras { dateAxis?: boolean; xLabel?: string; band?: { lo: number; hi: number; label: string }; readOnly?: boolean; text?: string }
export default function SeriesChart({ id, title, yLabel, points, selected, highlighted, onSelect, note, dateAxis, xLabel, band, readOnly, text }: {
  id: string; title: string; yLabel: string; points: SeriesPoint[]; selected: string | null; highlighted: string[]; onSelect: (id: string) => void; note?: string;
} & ChartExtras) {
  const lines = wrapLabel(yLabel, LABEL_CHARS);
  const M = { ...M0, l: M0.l + LINE_PX * (lines.length - 1) };   // one more line of label, one more line of margin
  const f = frame(points, W, H, M);
  if (!f) return <p className="hint" role="status" data-testid={`${id}-empty`}>{title}: nothing to draw, no epoch has this quantity.</p>;
  return (
    <figure className="series" data-testid={id}>
      <figcaption><b>{title}</b>{note ? <span className="hint"> {note}</span> : null}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role={readOnly ? "img" : "group"} aria-label={readOnly ? (text ?? title) : `${title}. ${points.length} points; each is an epoch you can open.`}>
        {band && <rect className="band" x={M.l} width={W - M.l - M.r} y={Math.max(M.t, Math.min(f.y(band.hi), f.y(band.lo)))} height={Math.max(0, Math.min(H - M.b, Math.max(f.y(band.hi), f.y(band.lo))) - Math.max(M.t, Math.min(f.y(band.hi), f.y(band.lo))))}><title>{band.label}</title></rect>}
        {f.yTicks.map((v) => (
          <g key={`y${v}`}><line x1={M.l} x2={W - M.r} y1={f.y(v)} y2={f.y(v)} className="grid" /><text x={M.l - 6} y={f.y(v) + 4} textAnchor="end" className="tick">{fmtTick(v)}</text></g>
        ))}
        {f.xTicks.map((v) => (
          <g key={`x${v}`}><line x1={f.x(v)} x2={f.x(v)} y1={M.t} y2={H - M.b} className="grid" /><text x={f.x(v)} y={H - M.b + 16} textAnchor="middle" className="tick">{dateAxis ? mjdDate(v) : fmtTick(v)}</text></g>
        ))}
        <text x={(M.l + W - M.r) / 2} y={H - 4} textAnchor="middle" className="tick">{xLabel ?? "MJD"}</text>
        {lines.map((ln, i) => <text key={i} transform={`translate(${12 + LINE_PX * i} ${(M.t + H - M.b) / 2}) rotate(-90)`} textAnchor="middle" className="tick" data-testid={i === 0 ? `${id}-ylabel` : undefined}>{ln}</text>)}
        {points.map((p) => {
          const cls = `pt ${p.usable ? "ok" : "bad"}${selected === p.id ? " sel" : ""}${highlighted.includes(p.id) ? " hl" : ""}`;
          return (
            <g key={p.id}>
              {p.err ? <line x1={f.x(p.mjd)} x2={f.x(p.mjd)} y1={f.y(p.y - p.err)} y2={f.y(p.y + p.err)} className="err" /> : null}
              {readOnly
                ? <circle cx={f.x(p.mjd)} cy={f.y(p.y)} r={5} className={cls}><title>{p.label}</title></circle>
                : <circle cx={f.x(p.mjd)} cy={f.y(p.y)} r={selected === p.id || highlighted.includes(p.id) ? 7 : 5} className={cls} tabIndex={0} role="button"
                    aria-pressed={selected === p.id} aria-label={p.label} onClick={() => onSelect(p.id)}
                    onKeyDown={(k) => { if (k.key === "Enter" || k.key === " ") { k.preventDefault(); onSelect(p.id); } }}><title>{p.label}</title></circle>}
            </g>
          );
        })}
      </svg>
      {text && <p className="hint" data-testid={`${id}-text`}>{text}</p>}
    </figure>
  );
}
