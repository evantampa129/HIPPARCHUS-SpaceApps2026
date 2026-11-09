// HIPPARCHUS: SVG overlay of the fitted position of each found moving track on one frame. Pipeline stage: Explain. Display only.
// Same pixel-grid convention as GaiaOverlay and MotionOverlay: origin lower left, drawn on the square that holds the cutout.
import { gridToSvg } from "./combine";
import { MoversAnswer } from "./movers";

// SVG marks for the fitted position of each found track on one frame.
export default function MoverOverlay({ movers, obsId, shape }: { movers: MoversAnswer; obsId: string; shape: number[] }) {
  const marks = movers.tracks.map((t) => ({ t, f: t.frames[obsId] })).filter((m) => m.f);
  if (marks.length === 0) return null;
  const [ny, nx] = shape;
  const side = Math.max(nx, ny), dx = (side - nx) / 2, dy = (side - ny) / 2;
  return (
    <svg className="mo mover" viewBox={`0 0 ${side} ${side}`} preserveAspectRatio="none" role="img" data-testid="mover-overlay" aria-label={`${marks.length} moving track${marks.length === 1 ? "" : "s"} on this frame`}>
      <g transform={`translate(${dx} ${dy})`}>
        {marks.map(({ t, f }) => {
          const [x, y] = gridToSvg(f.x, f.y, ny);
          const line = Object.values(t.frames).map((q) => gridToSvg(q.x, q.y, ny).join(",")).join(" ");   // the track: its fitted position on every frame, in time order
          return (
            <g key={t.id}>
              <polyline className="mover-line" points={line} />
              <title>{`Track ${t.id}, ${t.speed_arcsec_per_hour.toFixed(1)} arcsec per hour${f.detected ? ", detected on this frame" : ", fitted position (no detection on this frame)"}`}</title>
              <circle className={`mover-mark${f.detected ? " detected" : ""}`} cx={x} cy={y} r="2.6" />
              <text className="mover-id" x={x + 3.2} y={y - 3.2}>{t.id}</text>
            </g>
          );
        })}
      </g>
    </svg>
  );
}
