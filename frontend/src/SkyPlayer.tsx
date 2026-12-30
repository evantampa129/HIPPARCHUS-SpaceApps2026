// Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
// HIPPARCHUS: the front door's film. A position goes in; SPHEREx pictures of that patch, one per visit and all north up, play like a short video.
// Pipeline stage: Explain (display only, never a measurement). Inputs: a position or a name. Outputs: frames with dates and wavelengths.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { API, ApiError, get, type PositionResult, type Resolved } from "./api";
import { EMPTY_INPUTS, archiveCoords, positionParams } from "./position";
import { download } from "./imaging";
import { positionLink } from "./urlstate";
import { newProgressId, progressText, type Progress } from "./progress";
import { parseTypedPosition } from "./typedPosition";
import {
  ALL_EXPOSURES, CHALLENGE_TARGETS, DETECTORS, QUICK_EXPOSURES, FIELDS_ARCMIN, SPEEDS, frameRecord, filmLimit, filmNotice, filmQuery, movedWarning, frameDates, gaiaOnFrame, knownOnFrame, knownWords, KNOWN_WAIT_MS, KNOWN_TRIES, type Known, frameWavelength, framesOf, parseFilmQuery, stepIndex,
  wavelengthCaution, movedFrom, canAddExposures, ZOOMS, clampPan, scaleBar, offsetWords, placeOnPicture, type Film, type Prepared, type Step,
} from "./skyFilm";
import { FILM_WORDS } from "./filmTargets";
import { starByName, starByPosition } from "./fiveStars";
import Brightness, { BRIGHTNESS_IDS } from "./Brightness";
import MotionFilm, { MOTION_IDS, MotionLoading } from "./MotionFilm";
import OldPictures from "./OldPictures";

interface Want { ra: number; dec: number; detector: string; fov: number; label: string; limit?: number }

const reducedMotion = () => typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const asset = (name: string) => `${import.meta.env.BASE_URL}sky/${name}.json`;

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(url, { signal });
  if (!r.ok) throw new Error("The prepared pictures could not be loaded.");
  return r.json();
}

// The data releases of the exposures behind one picture, as words for its caption ("" when the film does not say).
function releaseWords(film: Film, frame: { obs_ids: string[] }): string {
  const found = [...new Set((film.exposures ?? []).filter((e) => frame.obs_ids.includes(e.obs_id) && e.release).map((e) => e.release!.replace("spherex_", "").toUpperCase()))].sort();
  return found.length ? `${found.join(" and ")}, ` : "";
}

// canMeasure: whether this server can run the measurement at a film's position (always on a live server; only stored targets otherwise).
// answers: the stars of the target list that have an answer to open (stored: from this server's files). onFind: look the typed name up among our answers.
// sim: the Tools copy of the player, which alone offers the SIMULATED Planet X.
interface Props {
  canMeasure?: (at: { ra: number; dec: number; detector: string }) => boolean;
  answers?: { id: string; stored: boolean }[]; onAnswer?: (id: string) => void; onFind?: (name: string) => void; names?: string[]; sim?: boolean;
  compact?: boolean;   // the first screen: the large film beside the title, the name box and the five stars
  real?: string;       // where "Is it real?" leads
  results?: string;    // where "What we found" is
  onTool?: (tool: FilmTool, at: { id?: string; ra: number; dec: number; detector: string }) => void;   // opens a tool of the measured result
}
export type FilmTool = "add" | "wise" | "flags" | "spectrum";
// Well-known fast stars that are not challenge targets; each has a stored film.
const FAST_STARS = [{ id: "kapteyn", name: "Kapteyn's Star" }, { id: "wolf359", name: "Wolf 359" }, { id: "luhman16", name: "Luhman 16" }];

export default function SkyPlayer({ canMeasure, answers = [], onAnswer, onFind, names = [], sim: simTool = false, compact = false, real, results, onTool }: Props) {
  const [prepared, setPrepared] = useState<Prepared[]>([]);
  const [arriving, setArriving] = useState(true);   // the list of prepared films is still on its way
  const [fast, setFast] = useState<string | null>(null);   // one of the other fast stars, shown from its stored film
  const [atHome, setAtHome] = useState(() => !/[?&](sky|ra)=/.test(window.location.search));   // nothing else has been asked for yet
  const [film, setFilm] = useState<Film | null>(null);
  const [label, setLabel] = useState("");
  const [want, setWant] = useState<Want | null>(null);
  const [offer, setOffer] = useState<Want | null>(null);   // a shared link to a position with no prepared film: fetched only after a click
  const [text, setText] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [step, setStep] = useState<Step>("visits");
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<number>(SPEEDS[1].ms);
  const [change, setChange] = useState(false);
  const [mark, setMark] = useState(true);
  const [stars, setStars] = useState(false);   // Gaia catalogue positions drawn over the picture
  const [known, setKnown] = useState<{ key: string; answer: Known } | null>(null);   // JPL predictions, for one frame only
  const knownRun = useRef(0);
  const [simOn, setSimOn] = useState(false);   // the SIMULATED Planet X drawn over the film
  const [simAu, setSimAu] = useState(1000);
  const [sim, setSim] = useState<typeof import("./planetX") | null>(null);   // the model is fetched only when asked for
  const [stale, setStale] = useState<{ id: string | null; text: string } | null>(null);   // the typed position is out of date for a known target
  const [zoom, setZoom] = useState<number>(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const drag = useRef<{ px: number; py: number; x: number; y: number } | null>(null);
  const [copied, setCopied] = useState("");
  const [shortOnly, setShortOnly] = useState(false);   // the first screen: the visitor asked for the SPHEREx pictures alone, not the long film
  const [detector, setDetector] = useState("SPHEREx-D3");
  const [fov, setFov] = useState<number>(6);
  const request = useRef<AbortController | null>(null);
  const shown = useRef<Want | null>(null);      // what the picture on screen was asked for
  const job = useRef<string | null>(null);      // the progress id of a run the server is still working on

  // Leaving a request is not enough: the server is told to stop, so it downloads no more and the visitor's one live slot is free again.
  const stopServer = useCallback(async () => {
    const id = job.current;
    job.current = null;
    if (id) await fetch(`${API}/cancel/${id}`, { method: "POST" }).catch(() => { /* the run then ends by itself */ });
  }, []);
  // After a stop or a failure the selectors describe the picture on screen again.
  const restore = useCallback(() => { const s = shown.current; if (s) { setDetector(s.detector); setFov(s.fov); } }, []);

  const show = useCallback((f: Film, w: Want) => {
    shown.current = w; setFilm(f); setWant(w); setLabel(w.label); setDetector(w.detector); setFov(w.fov); setOffer(null);
    setZoom(1); setPan({ x: 0, y: 0 }); setCopied("");
    setStep("visits"); setFrame(0); setPlaying(f.visits.length > 1 && !reducedMotion());
  }, []);

  // A prepared film answers at once; any other position is fetched from the archive by the server.
  const load = useCallback(async (w: Want, list: Prepared[], share: boolean) => {
    request.current?.abort();
    const ac = new AbortController();
    request.current = ac;
    setError(null); setOffer(null); setStale(null); setPlaying(false);
    setBusy("Loading the pictures.");      // at once: what is said about the last position must not pass for the new one
    const done = (f: Film) => {
      show(f, w);
      if (share) window.history.replaceState(null, "", window.location.pathname + filmQuery(w.ra, w.dec, w.detector, w.fov) + window.location.hash);
    };
    await stopServer();
    if (ac.signal.aborted) return;
    const hit = list.find((p) => Math.abs(p.ra - w.ra) < 1e-3 && Math.abs(p.dec - w.dec) < 1e-3 && p.detector === w.detector && p.fov_arcmin === w.fov);
    let poll = 0;
    try {
      if (hit && !w.limit) {
        setBusy("Loading the pictures.");
        const f = await getJson<Film>(asset(hit.id), ac.signal);
        if (!ac.signal.aborted) done(f);
      } else {
        const pid = newProgressId();
        job.current = pid;
        setBusy("Asking NASA's archive for pictures. The first time can take a few minutes.");
        poll = window.setInterval(() => {
          get<Progress>(`/progress/${pid}`, {}, ac.signal).then((p) => { const t = progressText(p); if (t && !ac.signal.aborted) setBusy(t); }).catch(() => { /* progress is optional */ });
        }, 2000);
        // A stopped run can take a while to let go of the visitor's one live slot: wait for it rather than fail.
        let f: Film;
        for (let attempt = 0; ; attempt++) {
          try {
            f = await get<Film>("/sky/frames", { ra: w.ra, dec: w.dec, detector: w.detector, fov_arcmin: w.fov, limit: w.limit ?? QUICK_EXPOSURES, progress_id: pid }, ac.signal);
            break;
          } catch (e) {
            if (!(e instanceof ApiError && e.code === "request_running") || attempt >= 8 || ac.signal.aborted) throw e;
            setBusy("Waiting for your last request to stop.");
            await new Promise((r) => window.setTimeout(r, 5000));
            if (ac.signal.aborted) return;
          }
        }
        if (!ac.signal.aborted) { job.current = null; done(f); }
      }
    } catch (e) {
      if (!ac.signal.aborted) {
        setError(String((e as Error).message));
        // A refusal of more exposures or another setting leaves the picture of this position on screen; another position's picture must not stand in.
        if (shown.current && shown.current.ra === w.ra && shown.current.dec === w.dec) restore();
        else { shown.current = null; setFilm(null); setWant(w); setLabel(w.label); }
      }
    } finally {
      window.clearInterval(poll);
      if (!ac.signal.aborted) setBusy(null);
    }
  }, [show, stopServer, restore]);

  // On arrival: the film named in the link, else the first prepared film, so the first picture needs no click at all.
  useEffect(() => {
    const ac = new AbortController();
    const asked = parseFilmQuery(window.location.search);
    getJson<Prepared[]>(asset("index"), ac.signal).then((list) => {
      if (ac.signal.aborted) return;
      setPrepared(list);
      if (!asked && !list.length) setArriving(false);
      if (request.current) return;          // the visitor was quicker than the list of prepared films
      if (asked) {
        const w = { ...asked, label: `RA ${asked.ra.toFixed(5)}°, Dec ${asked.dec.toFixed(5)}°` };
        const hit = list.find((p) => p.id === starByPosition(w.ra, w.dec)?.id && p.detector === w.detector && p.fov_arcmin === w.fov);
        if (hit) void load({ ra: hit.ra, dec: hit.dec, detector: hit.detector, fov: hit.fov_arcmin, label: CHALLENGE_TARGETS.find((t) => t.id === hit.id)?.name ?? w.label }, list, false);
        else { setOffer(w); setDetector(w.detector); setFov(w.fov); }
      } else {
        const first = list[0];
        if (first) void load({ ra: first.ra, dec: first.dec, detector: first.detector, fov: first.fov_arcmin, label: CHALLENGE_TARGETS.find((t) => t.id === first.id)?.name ?? first.id }, list, false);
      }
    }).catch(() => {
      if (!ac.signal.aborted) setArriving(false);
      if (!ac.signal.aborted && asked) setOffer({ ...asked, label: `RA ${asked.ra.toFixed(5)}°, Dec ${asked.dec.toFixed(5)}°` });
    });
    return () => { ac.abort(); request.current?.abort(); request.current = null; void stopServer(); };
  }, [load, stopServer]);

  const frames = film ? framesOf(film, step) : [];
  const i = Math.min(frame, Math.max(frames.length - 1, 0));
  const now = frames[i];

  useEffect(() => {
    if (!playing || frames.length < 2) return;
    const t = window.setInterval(() => setFrame((v) => stepIndex(v, 1, frames.length)), speed);
    return () => window.clearInterval(t);
  }, [playing, speed, frames.length]);

  const chooseStep = async (next: Step) => {
    if (next === "days" && film?.days_file && film.days.length === 0 && film.id) {
      const of = film, asked = request.current;
      try {
        const days = await getJson<Film["days"]>(asset(`${film.id}.days`));
        if (request.current !== asked) return;      // another picture was chosen while these were on their way
        setFilm((f) => (f === of ? { ...of, days } : f));
      } catch (e) {
        setError(String((e as Error).message));
        return;
      }
    }
    setStep(next); setFrame(0);
  };
  const move = (by: number) => { setPlaying(false); setFrame(stepIndex(i, by, frames.length)); };

  const zoomTo = (z: number) => { setZoom(z); setPan((p) => clampPan(z, p.x, p.y)); };
  const shift = (x: number, y: number) => setPan((p) => clampPan(zoom, p.x + x, p.y + y));
  // Arrow keys move the view (not the sky): right shows what lies to the right.
  const panKeys = (e: React.KeyboardEvent) => {
    const by: Record<string, [number, number]> = { ArrowLeft: [10, 0], ArrowRight: [-10, 0], ArrowUp: [0, 10], ArrowDown: [0, -10] };
    const d = by[e.key];
    if (zoom === 1 || !d) return;
    e.preventDefault(); shift(d[0], d[1]);
  };
  const startDrag = (e: React.PointerEvent<HTMLDivElement>) => {
    if (zoom === 1) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = { px: e.clientX, py: e.clientY, x: pan.x, y: pan.y };
  };
  const moveDrag = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (!d) return;
    const width = e.currentTarget.clientWidth * zoom;
    setPan(clampPan(zoom, d.x + ((e.clientX - d.px) / width) * 100, d.y + ((e.clientY - d.py) / width) * 100));
  };
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAtHome(false); setFast(null);
    const q = text.trim();
    if (!q) { setError("Type a position (RA and Dec) or a star name."); return; }
    // One of the five stars, by name: its stored film opens at once, with no name service and no archive.
    const named = prepared.find((p) => p.id === starByName(q));
    if (named) { pick(named.id, CHALLENGE_TARGETS.find((t) => t.id === named.id)?.name ?? named.id); return; }
    request.current?.abort();
    const ac = new AbortController();
    request.current = ac;
    setError(null); setBusy("Reading the position.");
    await stopServer();
    if (ac.signal.aborted) return;
    try {
      const typed = parseTypedPosition(q);
      let ra: number, dec: number, name: string;
      let moved: ReturnType<typeof movedWarning> = null;
      if (typed) {
        const pos = await get<PositionResult>("/position", { ...positionParams({ ...EMPTY_INPUTS, ...typed }), fov_arcmin: fov }, ac.signal);
        moved = movedWarning(pos.warnings);
        const c = archiveCoords({ ...EMPTY_INPUTS, ...typed }, pos);
        ra = Number(c.ra); dec = Number(c.dec); name = `RA ${c.ra}°, Dec ${c.dec}°`;
      } else {
        const r = await get<Resolved>("/explore/resolve", { name: q }, ac.signal);
        ra = r.ra; dec = r.dec; name = r.oname ?? q;
      }
      if (ac.signal.aborted) return;
      const match = starByPosition(ra, dec);
      const star = prepared.find((p) => p.id === match?.id);
      if (star) {
        const who = CHALLENGE_TARGETS.find((t) => t.id === star.id)?.name ?? star.id;
        const done = load({ ra: star.ra, dec: star.dec, detector: star.detector, fov: star.fov_arcmin, label: who }, prepared, true);
        if (match?.old && !star.note) setStale({ id: null, text: `These are old coordinates for ${who}: it has moved since. The film shows it where it is now.` });
        await done;
        return;
      }
      const done = load({ ra, dec, detector, fov, label: name }, prepared, true);
      setStale(moved);          // after load has cleared the last one; shown at once, while the pictures are still on their way
      await done;
    } catch (err) {
      if (!ac.signal.aborted) {
        shown.current = null; setFilm(null); setWant(null); setLabel(""); setPlaying(false); setStale(null); setOffer(null);
        setBusy(null); setError(String((err as Error).message));
      }
    }
  };

  const pick = (id: string, name: string) => {
    setAtHome(false); setFast(null);
    const p = prepared.find((x) => x.id === id);
    if (p) void load({ ra: p.ra, dec: p.dec, detector: p.detector, fov: p.fov_arcmin, label: name }, prepared, true);
  };
  const reload = (next: Partial<Want>) => {
    const base = want ? { ...want, limit: undefined } : offer;
    if (next.detector) setDetector(next.detector);
    if (next.fov) setFov(next.fov);
    if (base) void load({ ...base, ...next }, prepared, true);
  };
  const cancel = () => { request.current?.abort(); setBusy(null); restore(); void stopServer(); };

  const limit = film ? filmLimit(film, step) : "";
  const here = want ? prepared.find((p) => Math.abs(p.ra - want.ra) < 1e-3 && Math.abs(p.dec - want.dec) < 1e-3) : undefined;
  const gone = want && !here ? movedFrom(prepared, want.ra, want.dec) : undefined;
  const words = here ? FILM_WORDS[here.id] : undefined;
  const answer = here ? answers.find((a) => a.id === here.id) : undefined;
  const bar = film ? scaleBar(film, zoom) : null;
  const marks = stars && film?.gaia?.status === "ok" && now ? gaiaOnFrame(film, now.mjd) : [];
  // The predictions belong to one day's picture: another frame, film or view hides them.
  const knownKey = film && now ? `${film.ra},${film.dec},${film.fov_arcmin},${now.mjd}` : "";
  const found = known && known.key === knownKey && step === "days" ? known.answer : null;
  const rocks = film && found?.status === "ok" ? knownOnFrame(film, found.objects) : [];
  // Where the simulated body would be on every picture of the film, about the film's centre at its mean date.
  const simTrack = simOn && sim && film && frames.length ? (() => {
    const mid = film.visits.reduce((t, v) => t + v.mjd, 0) / film.visits.length;
    return frames.map((f) => {
      const o = sim.planetXOffset(film.ra, film.dec, simAu, f.mjd, mid);
      return { ...o, at: placeOnPicture(film, film.ra + o.east / 3600 / Math.cos((film.dec * Math.PI) / 180), film.dec + o.north / 3600) };
    });
  })() : null;
  const simNow = simTrack?.[i] ?? null;
  const toggleSim = (on: boolean) => {
    setSimOn(on);
    if (on && !sim) void import("./planetX").then(setSim).catch(() => setSimOn(false));
  };
  const askKnown = async () => {
    if (!film || !now) return;
    const run = ++knownRun.current;
    const params = { ra: film.ra, dec: film.dec, fov_arcmin: film.fov_arcmin, mjd: now.mjd };
    const unavailable: Known = { status: "unavailable", objects: [], limit_mag: 0, source: "" };
    const keep = (answer: Known) => setKnown({ key: knownKey, answer });
    setPlaying(false);
    keep({ ...unavailable, status: "working" });
    for (let n = 0; n < KNOWN_TRIES; n += 1) {
      let answer: Known;
      try { answer = await get<Known>("/sky/known", params); }
      catch { answer = unavailable; }
      if (run !== knownRun.current) return;
      keep(answer);
      if (answer.status !== "working") return;
      await new Promise((resolve) => setTimeout(resolve, KNOWN_WAIT_MS));
      if (run !== knownRun.current) return;
    }
    keep(unavailable);
  };

  const presets = prepared.length > 0 && (
        <div className="presets" role="group" aria-label="Ready-made examples">
          {CHALLENGE_TARGETS.filter((t) => prepared.some((p) => p.id === t.id)).map((t) => (
            <button key={t.id} type="button" className="preset" data-testid={`sky-target-${t.id}`} title={t.tip} aria-pressed={!fast && label === t.name} onClick={() => pick(t.id, t.name)}>{t.name}</button>
          ))}
        </div>
      );

  const steps = frames.length > 0 && <div className="row" role="group" aria-label="Playback">
              <button type="button" onClick={() => move(-1)} disabled={frames.length < 2} aria-label="Previous picture">◀</button>
              {!compact && <button type="button" data-testid="sky-play" onClick={() => setPlaying((p) => !p)} disabled={frames.length < 2}>{playing ? "Pause" : "Play"}</button>}
              <button type="button" onClick={() => move(1)} disabled={frames.length < 2} aria-label="Next picture">▶</button>
            </div>;
  const scrub = now && (
    <>
            <label>Time
              <input type="range" data-testid="sky-scrub" min={0} max={Math.max(frames.length - 1, 0)} value={i} aria-valuetext={frameDates(now)}
                onChange={(e) => { setPlaying(false); setFrame(Number(e.target.value)); }} />
            </label>
            <label className="sky-check"><input type="checkbox" data-testid="sky-change" checked={change} onChange={(e) => setChange(e.target.checked)} /> Show what changed</label>
            {change && <p className="hint">Orange appeared since the first picture. Blue went away.</p>}
    </>
  );

  const form = (
      <form className="row sky-form" onSubmit={submit}>
        <label className="sky-where">{compact ? "Star name or coordinates" : "RA and Dec, or a name"}
          <input data-testid="sky-input" value={text} onChange={(e) => setText(e.target.value)} placeholder="08h55m10.8s -07d14m42s" maxLength={64} autoComplete="off" spellCheck={false} list={names.length ? "star-names" : undefined} />
        </label>
        {names.length > 0 && <datalist id="star-names">{names.map((n) => <option key={n} value={n} />)}</datalist>}
        <button type="submit" className={compact ? undefined : "primary"} data-testid="sky-go">Show pictures</button>
        {/* One box, two things to do with what is in it: the second appears once something is typed. */}
        {onFind && text.trim() && <button type="button" data-testid="sky-answer" onClick={() => onFind(text.trim())}>Find our answer</button>}
      </form>
  );
  const notices = (
    <>
      {offer && !busy && (
        <p data-testid="sky-offer">This link points to {offer.label}. <button type="button" onClick={() => void load(offer, prepared, false)}>Load its pictures</button></p>
      )}
      {busy && <p className="hint" role="status" data-testid="sky-busy">{busy} <button type="button" onClick={cancel}>Stop</button></p>}
      {error && <p className="warn" role="alert" data-testid="sky-error">{error}</p>}
      {stale && (
        <p className="warn" data-testid="sky-stale">{stale.text}{" "}
          {prepared.some((x) => x.id === stale.id) && <button type="button" onClick={() => pick(stale.id!, CHALLENGE_TARGETS.find((t) => t.id === stale.id)?.name ?? stale.id!)}>Show it where it is now</button>}</p>
      )}
      {film && filmNotice(film) && <p className="warn" data-testid="sky-partial">{filmNotice(film)}</p>}
      {here?.note && !busy && <p className="hint" data-testid="sky-note">{here.note}</p>}
      {gone && !busy && (
        <p data-testid="sky-moved">{CHALLENGE_TARGETS.find((t) => t.id === gone.id)?.name} has moved since it was at this position.{" "}
          <button type="button" onClick={() => pick(gone.id, CHALLENGE_TARGETS.find((t) => t.id === gone.id)?.name ?? gone.id)}>Show it where it is now</button></p>
      )}
      {film && limit && <p className="warn" data-testid="sky-limit">{limit}</p>}
      {film && want && !busy && canAddExposures(film, want.limit !== undefined) && (
        <p className="hint" data-testid="sky-quick">A quick look: {film.n_exposures} of {film.n_available} exposures.{" "}
          <button type="button" onClick={() => void load({ ...want, limit: ALL_EXPOSURES }, prepared, false)}>Add more, up to {ALL_EXPOSURES} (slower)</button></p>
      )}
      {film && want?.limit !== undefined && film.limit < Math.min(ALL_EXPOSURES, film.n_available) && (
        <p className="hint">This server shows at most {film.limit} exposures of a new position.</p>
      )}
    </>
  );
  const picture = film && now && (
            <div className={zoom > 1 ? "film-view zoomed" : "film-view"} data-testid="sky-view" role="group" tabIndex={zoom > 1 ? 0 : -1}
              aria-label={zoom > 1 ? `Picture magnified ${zoom} times. Arrow keys or dragging move the view.` : "Picture"}
              onKeyDown={panKeys} onPointerDown={startDrag} onPointerMove={moveDrag} onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}>
              <div className="film-zoom" data-testid="sky-zoomed" style={{ transform: `scale(${zoom}) translate(${pan.x}%, ${pan.y}%)`, ["--z" as string]: zoom }}>
                <img className="sky" data-testid="sky-frame" draggable={false} src={change ? now.change_png : now.png}
                  alt={`${label} on ${frameDates(now)}, ${frameWavelength(now)}${change ? ", showing what differs from the first picture" : ""}`} />
                {mark && <span className="sky-mark" aria-hidden="true" />}
                {marks.map((g) => (
                  <span key={g.id} className={g.fast ? "gaia-star fast" : "gaia-star"} data-testid="sky-gaia-star" style={{ left: `${g.left}%`, top: `${g.top}%` }}
                    title={`Gaia DR3 ${g.id}${g.g !== null ? `, G ${g.g.toFixed(1)}` : ""}`} aria-hidden="true" />
                ))}
                {simTrack?.map((s, n) => s.at && n !== i && <span key={n} className="sim-dot" style={{ left: `${s.at.left}%`, top: `${s.at.top}%` }} aria-hidden="true" />)}
                {simNow?.at && <span className="sim-body" data-testid="sky-sim-body" style={{ left: `${simNow.at.left}%`, top: `${simNow.at.top}%` }} aria-hidden="true"><b>SIMULATED</b></span>}
                {rocks.map((o) => (
                  <span key={o.name} className="known-object" data-testid="sky-known-object" style={{ left: `${o.left}%`, top: `${o.top}%` }} title={o.name} aria-hidden="true" />
                ))}
              </div>
              {simNow && <span className="sim-badge" data-testid="sky-sim-badge">SIMULATED Planet X</span>}
              <span className="sky-compass" aria-hidden="true">N ↑&nbsp;&nbsp;← E</span>
              {bar && <span className="sky-scale" style={{ width: `${bar.percent}%` }} aria-hidden="true">{bar.label}</span>}
            </div>
  );
  const fovSelect = (
            <label>Width of the picture
              <select data-testid="sky-fov" value={fov} onChange={(e) => reload({ fov: Number(e.target.value) })}>{FIELDS_ARCMIN.map((f) => <option key={f} value={f}>{f} arcminutes</option>)}</select>
            </label>
  );
  const detectorSelect = (
            <label>Infrared colour (wavelength)
              <select data-testid="sky-detector" value={detector} onChange={(e) => reload({ detector: e.target.value })}>{DETECTORS.map((d) => <option key={d.id} value={d.id}>{d.um} µm</option>)}</select>
            </label>
  );
  const gaiaToggle = film?.gaia?.status === "ok" && now && (
              <label className="sky-check"><input type="checkbox" data-testid="sky-gaia" checked={stars} onChange={(e) => setStars(e.target.checked)} /> Show catalogued stars (Gaia)</label>
  );
  const extras = film && now && (
    <>
              <div className="row">
              <label>Speed
                <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>{SPEEDS.map((s) => <option key={s.ms} value={s.ms}>{s.label}</option>)}</select>
              </label>
              </div>
              <div className="row" role="group" aria-label="Magnification">
                {ZOOMS.map((z) => <button key={z} type="button" data-testid={`sky-zoom-${z}`} aria-pressed={zoom === z} onClick={() => zoomTo(z)}>{z}×</button>)}
              </div>
              <label>One picture per
                <select data-testid="sky-step" value={step} onChange={(e) => void chooseStep(e.target.value as Step)}>
                  <option value="visits">visit</option>
                  <option value="days">day (hours to days apart)</option>
                </select>
              </label>
              <label className="sky-check"><input type="checkbox" checked={mark} onChange={(e) => setMark(e.target.checked)} /> Mark the chosen place</label>
              {stars && <p className="hint">Squares: where the Gaia catalogue puts its brightest stars on this date. A star that moves fast has a dashed square. Gaia sees visible light, so faint red objects are missing. Star positions: ESA/Gaia/DPAC.</p>}
              {step === "days" && <button type="button" data-testid="sky-known" disabled={found?.status === "working"} onClick={() => void askKnown()}>Find known asteroids on this day</button>}
              {found && <p className="hint" role="status" data-testid="sky-known-status">{knownWords(found, rocks.length)}</p>}
              {rocks.length > 0 && <ul data-testid="sky-known-list">{rocks.map((o) => <li key={o.name}>{o.name}{o.v !== null ? `, V ${o.v.toFixed(1)}` : ""}{o.rate_arcsec_h !== null ? `, moving ${o.rate_arcsec_h.toFixed(0)} arcsec an hour` : ""}</li>)}</ul>}
              {stars && marks.length > 0 && (
                <details data-testid="sky-gaia-list"><summary>The {marks.length} squares as a list</summary>
                  <ul>{marks.map((g) => <li key={g.id}>{g.g !== null ? `G ${g.g.toFixed(1)}` : "brightness unknown"}: {offsetWords(film, g)} of the centre{g.fast ? ", moves fast" : ""}</li>)}</ul>
                </details>
              )}
    </>
  );
  const more = (film || offer || error) && (

        <details className="sky-more">
          <summary>{compact ? "Sources" : "More choices and where this comes from"}</summary>
          {!compact && (
          <div className="row">
            <label>Width of the picture
              <select data-testid="sky-fov" value={fov} onChange={(e) => reload({ fov: Number(e.target.value) })}>{FIELDS_ARCMIN.map((f) => <option key={f} value={f}>{f} arcminutes</option>)}</select>
            </label>
            <label>Infrared colour (wavelength)
              <select data-testid="sky-detector" value={detector} onChange={(e) => reload({ detector: e.target.value })}>{DETECTORS.map((d) => <option key={d.id} value={d.id}>{d.um} µm</option>)}</select>
            </label>
          </div>
          )}
          {film && (
            <p className="hint" data-testid="sky-provenance">
              {film.n_exposures} exposures of {film.n_available} listed{film.n_failed ? `, ${film.n_failed} could not be downloaded` : ""}. {film.data.source}. DOI: {film.data.doi.join(", ")}.
              The pictures are turned so north is up and resampled for viewing. They are not measurements.{film.days_truncated ? ` The day view shows ${film.days.length} of the days, spread over the whole time.` : ""}
            </p>
          )}
          {film && now && <button type="button" onClick={() => {
            const record = frameRecord(film, step, now, change);
            download(new Blob([JSON.stringify(record, null, 2)], {type: "application/json"}),
              `hipparchus-${film.detector}-${now.mjd}.json`);
          }}>Save this frame’s sources (JSON)</button>}
        </details>
  );
  const after = (
    <>
      {film?.centre_no_data && now && <p className="hint" data-testid="sky-saturated">Part of the middle of the picture has no data. A very bright star that saturates the camera can cause this; so can a bad pixel or the edge of a cutout.</p>}
      {film && wavelengthCaution(frames) && <p className="hint" data-testid="sky-wavelength">Wavelengths differ between pictures: trust movement more than brightness.</p>}
    </>
  );
  const copy = async () => {
    if (!film) return;
    const url = window.location.origin + window.location.pathname + filmQuery(film.ra, film.dec, film.detector, film.fov_arcmin) + (older ? "&since=2010" : "");
    try { await navigator.clipboard.writeText(url); setCopied("Link copied."); }
    catch { setCopied(url); }
  };
  const tools = !!film && !!onTool && (!!answer || !!canMeasure?.(film));
  const tool = (id: FilmTool, text: string) => (
    <button type="button" data-testid={`tool-${id}`} disabled={!tools} onClick={() => film && onTool?.(id, { id: here?.id, ra: film.ra, dec: film.dec, detector: film.detector })}>{text}</button>
  );

  // A star that moves has a long film (old sky surveys, then SPHEREx); the tools below work on the SPHEREx pictures and switch to them.
  const long = here && !busy && MOTION_IDS.includes(here.id) && here.detector === film?.detector && here.fov_arcmin === film?.fov_arcmin ? here.id : null;
  const showLong = !!long && !shortOnly;
  // The home page opens on Barnard's Star. Until its pictures arrive, its first picture stands there; never for another position, and never after a failure.
  const opening = atHome && arriving && !film && !error && !offer;
  // A star that changes brightness without moving gets its own title and a diagram of its years.
  const flare = here && !busy && BRIGHTNESS_IDS.includes(here.id) ? here.id : null;
  // "Go back to 2010" belongs to the position on screen; a link with since=2010 opens it.
  const spot = film ? `${film.ra},${film.dec},${film.fov_arcmin}` : "";
  const [since, setSince] = useState<string | null>(() => (new URLSearchParams(window.location.search).get("since") === "2010" ? "link" : null));
  useEffect(() => { if (spot && since === "link") setSince(spot); }, [spot, since]);
  const older = !!spot && since === spot && !showLong;
  const goBack = () => {
    const next = !older;
    setSince(next ? spot : null);
    const q = new URLSearchParams(window.location.search);
    if (next && film) { const link = new URLSearchParams(filmQuery(film.ra, film.dec, film.detector, film.fov_arcmin)); link.set("since", "2010"); window.history.replaceState(null, "", `${window.location.pathname}?${link}${window.location.hash}`); }
    else if (q.has("since")) { q.delete("since"); window.history.replaceState(null, "", `${window.location.pathname}${q.size ? `?${q}` : ""}${window.location.hash}`); }
  };

  // The first screen: the film large, and beside it the title, the box, the five stars, the question and one menu.
  if (compact) return (
    <section className={arriving && !film && !offer && !error ? "sky-player front waiting" : "sky-player front"} aria-labelledby="sky-h" data-testid="sky-player">
      <div className="front-head" data-testid="hero">
        {flare && !fast ? <h1 id="sky-h">See what changed.</h1> : <h1 id="sky-h">See what moved.</h1>}
        <p data-testid="hero-sentence">Learn whether to believe it.</p>
      </div>
      <figure className="front-film" data-testid="front-film">
        {fast ? <MotionFilm key={fast} id={fast} /> : showLong ? <MotionFilm key={long} id={long!} /> : opening ? <MotionLoading id="barnard" /> : older ? <OldPictures film={film!} label={label} /> : picture}
        {film && now && !fast && !showLong && !older && (
          <figcaption data-testid="sky-caption">
            {frames.length > 1 && <button type="button" data-testid="sky-play" onClick={() => setPlaying((p) => !p)}>{playing ? "Pause" : "Play"}</button>}
            <span><b>{label}</b> · <span data-testid="sky-date">{frameDates(now)}</span> · {i + 1} of {frames.length}</span>
          </figcaption>
        )}
        {film && !busy && !fast && !showLong && !opening && <p className="front-switch"><button type="button" data-testid="since-2010" aria-pressed={older} onClick={goBack}>{older ? "SPHEREx pictures only" : "Go back to 2010"}</button></p>}
        {long && !fast && <p className="front-switch"><button type="button" data-testid="motion-switch" onClick={() => setShortOnly((v) => !v)}>{showLong ? "SPHEREx pictures only" : "The long film"}</button>
          {showLong && <span> {label}</span>}</p>}
        {flare && !fast && <Brightness id={flare} />}
      </figure>
      <div className="front-side">
        {real && <p className="fooled-open"><a className="btn primary spot-btn" href={real} data-testid="fooled-open">Is it real?</a></p>}
        {!fast && !busy && words && here && (
          <div className="sky-words" data-testid="sky-words">
            <p data-testid="sky-motion"><b>Motion:</b> {words.motion}</p>
            <p data-testid="sky-brightness"><b>Brightness:</b> {words.brightness}</p>
            {answer && onAnswer && <p className="sky-links"><a href={`?star=${answer.id}`} data-testid="sky-open-answer" onClick={(e) => { e.preventDefault(); onAnswer(answer.id); }}>{answer.stored ? "Our answer" : "Ask the archive about this star"}</a></p>}
            {results && <p className="sky-links"><a href={results} data-testid="found-open">What we found</a></p>}
          </div>
        )}
        {form}
        {presets}
        <div className="fast-stars" role="group" aria-label="Try another fast star">
          <span className="hint">Try another fast star</span>
          {FAST_STARS.map((f) => <button key={f.id} type="button" className="preset" data-testid={`fast-${f.id}`} aria-pressed={fast === f.id} onClick={() => setFast(f.id)}>{f.name}</button>)}
          {fast && <p className="hint" data-testid="fast-note">{FAST_STARS.find((f) => f.id === fast)!.name} is not one of the challenge's five targets. These are stored pictures; the path is its published motion.</p>}
        </div>
        {notices}
        <details className="sky-controls-more" data-testid="sky-controls-more">
          <summary>More controls</summary>
          {film && now && (
            <div className="sky-controls" onChangeCapture={() => setShortOnly(true)}>
              <div className="row tool-row">{tool("add", "Add pictures")}{tool("wise", "WISE positions")}{tool("flags", "Flags")}{tool("spectrum", "Spectrum")}
                <button type="button" data-testid="tool-link" onClick={() => void copy()}>Copy link</button></div>
              {copied && <p className="hint" role="status" data-testid="tool-copied">{copied}</p>}
              <label className="sky-check"><input type="checkbox" data-testid="sky-change" checked={change} onChange={(e) => setChange(e.target.checked)} /> Subtract the first picture</label>
              {change && <p className="hint">Orange appeared since the first picture. Blue went away.</p>}
              {fovSelect}
              {gaiaToggle || <p className="hint">Gaia positions are not available for this picture.</p>}
              {steps}
              <label>Time
                <input type="range" data-testid="sky-scrub" min={0} max={Math.max(frames.length - 1, 0)} value={i} aria-valuetext={frameDates(now)} onChange={(e) => { setPlaying(false); setFrame(Number(e.target.value)); }} />
              </label>
              {detectorSelect}
              <p className="hint">{frameWavelength(now)} · SPHEREx {releaseWords(film, now)}detector {film.detector.split("-").pop()}</p>
              {words && <><p className="sky-see" data-testid="sky-see">{words.see}</p>{words.evidence && <p className="sky-links"><a href={words.evidence.href} target="_blank" rel="noopener noreferrer" data-testid="sky-evidence">{words.evidence.label}</a></p>}</>}
              {canMeasure?.(film) && <p className="hint"><a data-testid="sky-measure" href={positionLink(window.location.pathname, film.ra, film.dec, film.detector)}>Is a change real? Measure this position</a></p>}
              {extras}
              <p className="hint">These pictures are for looking. They are not measurements.</p>
            </div>
          )}
        </details>
        {more}
        {after}
      </div>
    </section>
  );

  // Until the first pictures (or a reason there are none) arrive, the block keeps a screenful, so what follows does not jump down the page.
  return (
    <section className={arriving && !film && !offer && !error ? "card sky-player waiting" : "card sky-player"} aria-labelledby="sky-h" data-testid="sky-player">
      {simTool ? <h2 id="sky-h">A film with a SIMULATED Planet X</h2> : <h1 id="sky-h">Watch the sky change</h1>}
      <p className="hint">NASA's SPHEREx photographs the sky again and again.</p>
      {form}
      {presets}
      {notices}
      {film && now && (
        <div className="sky-stage">
          <figure>
            {picture}
            <figcaption data-testid="sky-caption"><b>{label}</b> · <span data-testid="sky-date">{frameDates(now)}</span> · {frameWavelength(now)} · SPHEREx {releaseWords(film, now)}detector {film.detector.split("-").pop()} · {i + 1} of {frames.length}{simNow && <> · <b>includes a SIMULATED body</b></>}</figcaption>
          </figure>
          <div className="sky-controls">
            {words && here && (
              <div className="sky-words" data-testid="sky-words">
                <p className="sky-see" data-testid="sky-see">{words.see}</p>
                <p data-testid="sky-motion"><b>Motion:</b> {words.motion}</p>
                <p data-testid="sky-brightness"><b>Brightness:</b> {words.brightness}</p>
                <p className="sky-links">
                  {answer && !busy && onAnswer && <a href={`?star=${answer.id}`} data-testid="sky-open-answer" onClick={(e) => { e.preventDefault(); onAnswer(answer.id); }}>{answer.stored ? "Open our answer for this star" : "Ask the archive about this star"}</a>}
                  {words.evidence && <a href={words.evidence.href} target="_blank" rel="noopener noreferrer" data-testid="sky-evidence">{words.evidence.label}</a>}
                </p>
              </div>
            )}
            {steps}{scrub}
            {simTool && (
              <>
                <label className="sky-check"><input type="checkbox" data-testid="sky-sim" checked={simOn} onChange={(e) => toggleSim(e.target.checked)} /> Add a SIMULATED Planet X</label>
                {simOn && sim && (
                  <div data-testid="sky-sim-controls">
                    <label>Distance of the SIMULATED body: {simAu} AU
                      <input type="range" data-testid="sky-sim-au" min={sim.PLANET_X_AU.min} max={sim.PLANET_X_AU.max} step={sim.PLANET_X_AU.step} value={simAu} aria-valuetext={`${simAu} astronomical units, simulated`}
                        onChange={(e) => setSimAu(Number(e.target.value))} />
                    </label>
                    {simNow && <p className="hint" data-testid="sky-sim-words">SIMULATED: on this date the body is {Math.abs(simNow.east / 60).toFixed(1)}′ {simNow.east >= 0 ? "east" : "west"}, {Math.abs(simNow.north / 60).toFixed(1)}′ {simNow.north >= 0 ? "north" : "south"} of the centre{simNow.at ? "" : ", outside this picture"}.</p>}
                    <p className="hint">Most of its back-and-forth is Earth's own motion (parallax): up to {(sim.planetXSwing(simAu) / 60).toFixed(1)}′ either side at this distance. The nearer the body, the larger the swing. It is drawn on top and is not in the data: no such body has been found, and this does not show that SPHEREx could see one.</p>
                  </div>
                )}
              </>
            )}
            <details className="sky-controls-more" data-testid="sky-controls-more">
              <summary>More controls</summary>
              <div className="row">
              <label>Speed
                <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>{SPEEDS.map((s) => <option key={s.ms} value={s.ms}>{s.label}</option>)}</select>
              </label>
              </div>
              <div className="row" role="group" aria-label="Magnification">
                {ZOOMS.map((z) => <button key={z} type="button" data-testid={`sky-zoom-${z}`} aria-pressed={zoom === z} onClick={() => zoomTo(z)}>{z}×</button>)}
              </div>
              <label>One picture per
                <select data-testid="sky-step" value={step} onChange={(e) => void chooseStep(e.target.value as Step)}>
                  <option value="visits">visit</option>
                  <option value="days">day (hours to days apart)</option>
                </select>
              </label>
              <label className="sky-check"><input type="checkbox" checked={mark} onChange={(e) => setMark(e.target.checked)} /> Mark the chosen place</label>
              {film.gaia?.status === "ok" && <label className="sky-check"><input type="checkbox" data-testid="sky-gaia" checked={stars} onChange={(e) => setStars(e.target.checked)} /> Show catalogued stars (Gaia)</label>}
              {stars && <p className="hint">Squares: where the Gaia catalogue puts its brightest stars on this date. A star that moves fast has a dashed square. Gaia sees visible light, so faint red objects are missing. Star positions: ESA/Gaia/DPAC.</p>}
              {step === "days" && <button type="button" data-testid="sky-known" disabled={found?.status === "working"} onClick={() => void askKnown()}>Find known asteroids on this day</button>}
              {found && <p className="hint" role="status" data-testid="sky-known-status">{knownWords(found, rocks.length)}</p>}
              {rocks.length > 0 && <ul data-testid="sky-known-list">{rocks.map((o) => <li key={o.name}>{o.name}{o.v !== null ? `, V ${o.v.toFixed(1)}` : ""}{o.rate_arcsec_h !== null ? `, moving ${o.rate_arcsec_h.toFixed(0)} arcsec an hour` : ""}</li>)}</ul>}
              {stars && marks.length > 0 && (
                <details data-testid="sky-gaia-list"><summary>The {marks.length} squares as a list</summary>
                  <ul>{marks.map((g) => <li key={g.id}>{g.g !== null ? `G ${g.g.toFixed(1)}` : "brightness unknown"}: {offsetWords(film, g)} of the centre{g.fast ? ", moves fast" : ""}</li>)}</ul>
                </details>
              )}
              <p className="hint">These pictures are for looking. They are not measurements.</p>
            </details>
            {canMeasure?.(film) && <p className="hint"><a data-testid="sky-measure" href={positionLink(window.location.pathname, film.ra, film.dec, film.detector)}>Is a change real? Measure this position</a></p>}
          </div>
        </div>
      )}
      {(film || offer || error) && (
        <details className="sky-more">
          <summary>More choices and where this comes from</summary>
          <div className="row">
            <label>Width of the picture
              <select data-testid="sky-fov" value={fov} onChange={(e) => reload({ fov: Number(e.target.value) })}>{FIELDS_ARCMIN.map((f) => <option key={f} value={f}>{f} arcminutes</option>)}</select>
            </label>
            <label>Infrared colour (wavelength)
              <select data-testid="sky-detector" value={detector} onChange={(e) => reload({ detector: e.target.value })}>{DETECTORS.map((d) => <option key={d.id} value={d.id}>{d.um} µm</option>)}</select>
            </label>
          </div>
          {film && (
            <p className="hint" data-testid="sky-provenance">
              {film.n_exposures} exposures of {film.n_available} listed{film.n_failed ? `, ${film.n_failed} could not be downloaded` : ""}. {film.data.source}. DOI: {film.data.doi.join(", ")}.
              The pictures are turned so north is up and resampled for viewing. They are not measurements.{film.days_truncated ? ` The day view shows ${film.days.length} of the days, spread over the whole time.` : ""}
            </p>
          )}
          {film && now && <button type="button" onClick={() => {
            const record = frameRecord(film, step, now, change);
            download(new Blob([JSON.stringify(record, null, 2)], {type: "application/json"}),
              `hipparchus-${film.detector}-${now.mjd}.json`);
          }}>Save this frame’s sources (JSON)</button>}
        </details>
      )}
      {film?.centre_no_data && now && <p className="hint" data-testid="sky-saturated">Part of the middle of the picture has no data. A very bright star that saturates the camera can cause this; so can a bad pixel or the edge of a cutout.</p>}
      {film && wavelengthCaution(frames) && <p className="hint" data-testid="sky-wavelength">Wavelengths differ between pictures: trust movement more than brightness.</p>}
    </section>
  );
}
