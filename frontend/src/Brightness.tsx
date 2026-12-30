// Written by an AI coding assistant (Anthropic Claude).
// HIPPARCHUS: how bright RW Aurigae and R Draconis were each year, seen from the ground, with the dates of the SPHEREx pictures marked. Pipeline stage: Explain.
// Inputs: the stored yearly values (brightness.json, made from ASAS-SN light curves). Outputs: a small diagram and its table. No value is compared with a SPHEREx value.
import data from "./brightness.json";

type Star = (typeof data)["rw_aur"];

export const BRIGHTNESS_IDS = Object.keys(data);

const NOTES: Record<string, string> = {
  rw_aur: "The light measured includes its close companion and nearby stars.",
  r_dra: "R Draconis swells and fades within a year. Nights too bright for the camera are left out, so its brightest nights are missing.",
};

const W = 360, H = 220, LEFT = 34, RIGHT = 8, TOP = 22, BOTTOM = 52;

// A date as a year with a fraction.
const decimal = (date: string) => { const d = new Date(`${date}T00:00:00Z`), y = d.getUTCFullYear(); return y + (d.getTime() - Date.UTC(y, 0, 1)) / (366 * 86400000); };

export default function Brightness({ id }: { id: string }) {
  const star = (data as Record<string, Star>)[id];
  if (!star) return null;
  const years = star.years;
  const first = years[0].year, last = years[years.length - 1].year;
  const top = Math.floor(Math.min(...years.map((y) => y.brightest))), bottom = Math.ceil(Math.max(...years.map((y) => y.faintest)));
  const x = (t: number) => LEFT + ((t - first) / (last + 1 - first)) * (W - LEFT - RIGHT);
  const y = (mag: number) => TOP + ((mag - top) / (bottom - top)) * (H - TOP - BOTTOM);   // a smaller magnitude is brighter, so it is higher
  const grid = Array.from({ length: bottom - top + 1 }, (_, i) => top + i);
  const strip = H - 26;
  return (
    <div className="brightness" data-testid="brightness">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${star.name}: brightness each year from ${first} to ${last}. The table below gives the values.`}>
        <text x={0} y={11}>Magnitude (higher is brighter)</text>
        {grid.map((m) => <g key={m}><line className="grid" x1={LEFT} x2={W - RIGHT} y1={y(m)} y2={y(m)} /><text x={LEFT - 6} y={y(m) + 4} textAnchor="end">{m}</text></g>)}
        {years.map((v) => (
          <g key={v.year}>
            <title>{`${v.year}: middle night ${v.middle}, from ${v.brightest} to ${v.faintest}, ${v.nights} nights`}</title>
            <line className="range" x1={x(v.year + 0.5)} x2={x(v.year + 0.5)} y1={y(v.brightest)} y2={y(v.faintest)} />
            <circle className="mid" cx={x(v.year + 0.5)} cy={y(v.middle)} r={4.5} />
          </g>
        ))}
        {years.map((v, i) => (i % 2 === (years.length - 1) % 2 ? <text key={v.year} x={x(v.year + 0.5)} y={H - 36} textAnchor="middle">{v.year}</text> : null))}
        {star.spherex_dates.map((d) => <line key={d} className="spherex" data-testid="brightness-spherex" x1={x(decimal(d))} x2={x(decimal(d))} y1={strip} y2={strip + 10}><title>{`SPHEREx picture: ${d}`}</title></line>)}
        <text x={x(decimal(star.spherex_dates[0])) - 6} y={strip + 9} textAnchor="end">SPHEREx pictures</text>
      </svg>
      <p className="hint">Dot: the middle night of each year. Line: faintest to brightest night. {NOTES[id]} {last} is not a full year.</p>
      <p className="hint">Ground telescopes of ASAS-SN, green light (g). These are not SPHEREx values and are not compared with them. Kochanek et al. 2017; Shappee et al. 2014; release {star.release_id.slice(0, 8)}.</p>
      <details>
        <summary>The numbers</summary>
        <table>
          <thead><tr><th>Year</th><th>Middle</th><th>Brightest</th><th>Faintest</th><th>Nights</th></tr></thead>
          <tbody>{years.map((v) => <tr key={v.year}><td>{v.year}</td><td>{v.middle}</td><td>{v.brightest}</td><td>{v.faintest}</td><td>{v.nights}</td></tr>)}</tbody>
        </table>
      </details>
    </div>
  );
}
