// HIPPARCHUS: SVG overlay of Gaia DR3 positions at the date of one frame. Pipeline stage: Explain. Inputs: the /gaia answer for this frame. Outputs: an SVG (display only).
// Same pixel-grid convention as MotionOverlay: origin lower left, drawn on the square that holds the cutout.
import { gridToSvg } from "./combine";
import { GaiaFrame, markRadius } from "./gaiaFrame";

export default function GaiaOverlay({ gaia }: { gaia: GaiaFrame }) {
  if (gaia.status !== "ok" || gaia.sources.length === 0) return null;
  const [ny, nx] = gaia.shape;
  const side = Math.max(nx, ny), dx = (side - nx) / 2, dy = (side - ny) / 2;
  return (
    <svg className="mo gaia" viewBox={`0 0 ${side} ${side}`} preserveAspectRatio="none" role="img" data-testid="gaia-overlay"
      aria-label={`Gaia DR3 positions at the date of this frame: ${gaia.sources.length} sources`}>
      <g transform={`translate(${dx} ${dy})`}>
        {gaia.sources.map((s) => {
          const [x, y] = gridToSvg(s.x, s.y, ny);
          const r = markRadius(s.g);
          return (
            <g key={s.id}>
              <title>{`Gaia DR3 ${s.id}${s.g != null ? `, G ${s.g.toFixed(1)}` : ""}${s.moves ? ", fast proper motion" : ""}`}</title>
              {s.moves ? <rect className="gaia-mark moving" x={x - r} y={y - r} width={2 * r} height={2 * r} /> : <circle className="gaia-mark" cx={x} cy={y} r={r} />}
            </g>
          );
        })}
      </g>
    </svg>
  );
}
