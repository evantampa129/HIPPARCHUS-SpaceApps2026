// Written by an AI coding assistant (Anthropic Claude).
// "What we found" on one screen. Every number is copied from a result file in the repository (tests/found.test.mjs keeps them equal).
import data from "./found.json";
import MotionFilm from "./MotionFilm";
import { blob } from "./repoLinks";

const W = 640, H = 300, L = 56, R = 28, T = 16, B = 34;
const x = (year: number) => L + ((year - 1945) / (2030 - 1945)) * (W - L - R);
const y = (v: number) => H - B - (v / 850) * (H - T - B);

/** Barnard's Star: how far north of its 1950 place it was found, by year. One series, so no legend. */
function Diagram() {
  const p = data.study.points, first = p[0], last = p[p.length - 1];
  return (
    <figure className="found-plot">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" data-testid="found-plot" aria-label={`Barnard's Star moved ${Math.round(last.moved)} arcseconds north between ${Math.floor(first.year)} and ${Math.floor(last.year)}, at a steady rate`}>
        {[0, 200, 400, 600, 800].map((v) => <g key={v}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="found-grid" /><text x={L - 8} y={y(v) + 4} textAnchor="end">{v}</text></g>)}
        {[1950, 1970, 1990, 2010, 2030].map((v) => <text key={v} x={x(v)} y={H - 12} textAnchor="middle">{v}</text>)}
        <line x1={x(first.year)} y1={y(first.moved)} x2={x(last.year)} y2={y(last.moved)} className="found-line" />
        {p.map((d) => <circle key={d.survey} cx={x(d.year)} cy={y(d.moved)} r="5" className="found-dot"><title>{`${d.survey}: ${d.moved} arcseconds`}</title></circle>)}
      </svg>
      <figcaption>Barnard's Star: arcseconds moved north since 1950, about {data.study.rate} a year.</figcaption>
    </figure>
  );
}

export default function Found({ onBack }: { onBack: () => void }) {
  const f = data.failed, p = data.pairs;
  return (
    <section className="card found" data-testid="found" aria-labelledby="found-h">
      <div className="about-bar"><button type="button" className="btn" data-testid="found-back" onClick={onBack}>← Back</button></div>
      <h2 id="found-h">What we found</h2>

      <h3>Three stars move, close to the published rates <span className="exp">EXPERIMENTAL</span></h3>
      <table data-testid="found-motion">
        <thead><tr><th scope="col">Star</th><th scope="col">We measured</th><th scope="col">Published</th></tr></thead>
        <tbody>{data.stars.map((s) => (
          <tr key={s.name + s.from}><th scope="row">{s.name}<small>{s.from}</small></th><td>{s.ours}</td><td>{s.published}<small>{s.source}</small></td></tr>
        ))}</tbody>
      </table>
      <p className="hint">Arcseconds a year, total motion.</p>
      <Diagram />
      <p className="hint" data-testid="found-north">The diagram shows only the motion to the north: {data.study.rate} arcseconds a year. The table gives the total motion, {data.study.total_motion}, which also has the small part to the west.</p>
      <MotionFilm id="barnard" />
      <p data-testid="found-used"><b>{data.study.used} of {data.study.total} images used.</b> The method and the pass mark were fixed before measuring. It passed.</p>
      <details data-testid="found-checked">
        <summary>How we checked</summary>
        <p>Left out: {data.study.saturated} WISE pictures, where the star is saturated (central pixels are missing), so the method finds no centre; and {data.study.no_spot} SPHEREx picture, where no spot could be picked by eye. The centre rule was in the measurement code saved before any position was measured, but not in the written plan.{" "}
          <a href={blob("submission/experiments/barnard_long_baseline/results.json")} target="_blank" rel="noreferrer">Result and reasons</a></p>
        <p data-testid="found-sensitivity">Checked afterwards, the result unchanged: leaving out one picture at a time gives {data.study.one_out[0]} to {data.study.one_out[1]}. A looser method that measures {data.study.looser.used} of the {data.study.total} gives {data.study.looser.value}.{" "}
          <a href={blob("submission/experiments/barnard_long_baseline/sensitivity.json")} target="_blank" rel="noreferrer">These checks</a></p>
      </details>

      <h3>Three known asteroids, found again</h3>
      <p>{data.asteroids.join(", ")}. None of them is new.</p>
      <MotionFilm id="eros" />

      <h3>Most “changes” were not changes</h3>
      <p data-testid="found-pairs">Simple subtraction called {p.naive} of {p.clean} clean RW Aurigae picture pairs “changed”. {p.refused} of those pairs should not be compared at all, mostly because the two pictures saw different colours. Our rules refuse them.</p>

      <h3>A test we failed</h3>
      <p data-testid="found-failed">We fixed the pass marks for an improved asteroid search, then tested it. <b>It failed.</b> With the dates shuffled it still reported a moving object in {f.shuffled[0]} of {f.shuffled[1]} runs (limit {f.shuffled[2]}%). In {f.unmatched[0]} of {f.unmatched[1]} fields it reported one that matches nothing known (limit {f.unmatched[2]}%).{" "}
        <a href={blob("submission/experiments/mover_v2/known_asteroids/results.json")} target="_blank" rel="noreferrer">The result</a></p>
    </section>
  );
}
