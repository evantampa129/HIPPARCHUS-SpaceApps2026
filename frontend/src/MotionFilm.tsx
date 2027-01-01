// Written by an AI coding assistant (Anthropic Claude).
// HIPPARCHUS: a film of one thing that moves, made of real pictures only (nothing is drawn between two dates), for position and never for brightness.
// Pipeline stage: Explain. Inputs: /motion/<id>.json (backend/scripts/make_motion_films.py). Outputs: the pictures, a mark where the object started,
// an optional path line, and a time line.
import React, { useEffect, useState } from "react";

interface Frame { date: string; date_last: string; time_utc?: string; telescope: string; at?: { x: number; y: number }; image: string }   // at: only where a published motion says where to look
export interface Motion { id: string; title: string; fov_arcmin: number; orientation: string; motion_source: string; frames: Frame[]; credits: string[]; beside?: { image: string; date: string; n_exposures: number; um: number[]; at: { x: number; y: number } } }

export const MOTION_IDS = ["barnard", "eps_indi_b", "wise0855", "eros"];
const STEP_MS = 900;
const reducedMotion = () => typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// What one picture is called: its real year (or day and time) and the telescope.
export const frameLabel = (f: Frame): string => `${f.time_utc ? `${f.date} ${f.time_utc} UT` : f.date.slice(0, 4)} · ${f.telescope}`;

// While a film is on its way its first picture is already there, and the place of the whole film is kept, so that nothing jumps.
export const MotionLoading = ({ id }: { id: string }) => (
  <div className="motion-film is-loading">
    <div className="film-view"><img className="sky" src={`${import.meta.env.BASE_URL}motion/${id}.first.webp`} alt="" /></div>
    <p className="hint" role="status">Loading the pictures.</p>
  </div>
);

export default function MotionFilm({ id = "", given }: { id?: string; given?: Motion }) {      // given: a film made on the spot instead of a stored one
  const [loaded, setFilm] = useState<Motion | null>(null);
  const film = given ?? loaded;
  const [error, setError] = useState(false);
  const [i, setI] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [path, setPath] = useState(true);
  const [started, setStarted] = useState(false);   // the first picture is held a little before the film begins

  useEffect(() => {
    if (given) { setPlaying(!reducedMotion()); return; }
    const ac = new AbortController();
    setFilm(null); setError(false); setI(0); setStarted(false);
    fetch(`${import.meta.env.BASE_URL}motion/${id}.json`, { signal: ac.signal })
      .then((r) => { if (!r.ok) throw new Error(); return r.json() as Promise<Motion>; })
      .then((f) => { setFilm(f); setPlaying(!reducedMotion()); })
      .catch(() => { if (!ac.signal.aborted) setError(true); });
    return () => ac.abort();
  }, [id]);

  // A given film may gain pictures while it plays: the picture on screen stays the same one.
  const dates = given?.frames.map((f) => `${f.date} ${f.telescope}`) ?? [];
  const [seen, setSeen] = useState(dates);
  if (dates.join() !== seen.join()) {
    setSeen(dates);
    setI(Math.max(0, dates.indexOf(seen[i])));
  }

  const n = film?.frames.length ?? 0;
  useEffect(() => {
    if (!playing || n < 2) return;
    // The last picture stays a little longer, so that the whole way travelled can be seen.
    const wait = !started ? 4 * STEP_MS : i === n - 1 ? 2 * STEP_MS : STEP_MS;
    const t = window.setTimeout(() => { setStarted(true); setI((v) => (v + 1) % n); }, wait);
    return () => window.clearTimeout(t);
  }, [playing, n, i, started]);

  if (error) return <p className="warn" role="alert">The pictures could not be loaded.</p>;
  if (!film) return <MotionLoading id={id} />;
  const now = film.frames[Math.min(i, n - 1)];
  const when = (f: Frame) => Date.parse(`${f.date}T${f.time_utc ?? "00:00"}:00Z`);
  const t0 = when(film.frames[0]), span = when(film.frames[n - 1]) - t0 || 1;
  const sph = now.telescope === "SPHEREx";
  const go = (k: number) => { setPlaying(false); setI(k); };
  const asteroid = film.id === "eros";
  const path_ = film.frames.every((f) => f.at) ? film.frames.map((f) => f.at!) : null;
  return (
    <div className={film.beside ? "motion-film has-beside" : "motion-film"} data-testid="motion-film">
      {film.beside && <p className="motion-banner" data-testid="motion-banner"><b>WISE images, not SPHEREx.</b></p>}
      <div className={sph && !asteroid ? "film-view is-spherex" : "film-view"}>
        <img className="sky" data-testid="motion-frame" src={now.image} alt={`${film.title}: ${frameLabel(now)}. North is up.`} />
        <svg className="motion-over" viewBox="0 0 100 100" aria-hidden="true">
          {path && path_ && <polyline className="motion-path" data-testid="motion-path" points={path_.map((p) => `${p.x},${p.y}`).join(" ")} />}
          <circle className="motion-start" cx={path_ ? path_[0].x : 50} cy={path_ ? path_[0].y : 50} r="3" />
        </svg>
        <span className="motion-badge" data-testid="motion-badge">{frameLabel(now)}</span>
        <span className="sky-compass" aria-hidden="true">N ↑&nbsp;&nbsp;← E</span>
      </div>
      {film.beside && (
        <figure className="motion-beside" data-testid="motion-beside">
          <div className="film-view is-spherex">
            <img className="sky" src={film.beside.image} alt={`${film.title}: SPHEREx picture of ${film.beside.date}. The object is a faint dot in the circle. North is up.`} />
            <svg className="motion-over" viewBox="0 0 100 100" aria-hidden="true"><circle className="motion-start" cx={film.beside.at.x} cy={film.beside.at.y} r="4" /></svg>
          </div>
          <figcaption>SPHEREx, {film.beside.um[0]} to {film.beside.um[1]} µm, {film.beside.date}, {film.beside.n_exposures} exposures. <b>The object is there, but faint:</b> the dot in the circle.</figcaption>
        </figure>
      )}
      <div className="motion-time" role="group" aria-label="Time line">
        {film.frames.map((f, k) => (
          <button key={k} type="button" className={f.telescope === "SPHEREx" && !asteroid ? "tick spherex" : "tick"} aria-label={frameLabel(f)} aria-current={k === i ? "true" : undefined}
            style={{ left: `${((when(f) - t0) / span) * 100}%` }} onClick={() => go(k)} />
        ))}
      </div>
      <div className="motion-ends" aria-hidden="true"><span>{frameLabel(film.frames[0]).split(" · ")[0]}</span><span>{frameLabel(film.frames[n - 1]).split(" · ")[0]}</span></div>
      <div className="row motion-controls">
        <button type="button" data-testid="motion-play" onClick={() => setPlaying((p) => !p)}>{playing ? "Pause" : "Play"}</button>
        <button type="button" data-testid="motion-first-last" onClick={() => go(i === 0 ? n - 1 : 0)}>First / Last</button>
        {path_ && <label className="sky-check"><input type="checkbox" data-testid="motion-show-path" checked={path} onChange={(e) => setPath(e.target.checked)} /> Show path</label>}
      </div>
      <p className="motion-note" data-testid="motion-note">
        {asteroid
          ? <><b>A known asteroid, found again. Not a new discovery.</b> Time is sped up: these pictures span {Math.round(span / 3.6e6)} hours.</>
          : <>Different telescopes and colours: compare position, not brightness. Time is sped up: {film.frames[0].date.slice(0, 4)} to {film.frames[n - 1].date.slice(0, 4)}.</>}
        {" "}{path_ ? <>Circle: where it started. Line: the path from {film.motion_source}.</> : "Circle: the position you asked for."}
      </p>
      <details className="motion-credits"><summary>Picture sources</summary><ul>{film.credits.map((c) => <li key={c}>{c}</li>)}</ul>
        {!given && <p><a href={`${import.meta.env.BASE_URL}motion/${film.id}.sources.json`} target="_blank" rel="noopener noreferrer">Every file, date and checksum</a></p>}</details>
    </div>
  );
}
