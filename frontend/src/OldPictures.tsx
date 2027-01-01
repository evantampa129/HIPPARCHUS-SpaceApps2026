// Written by an AI coding assistant (Anthropic Claude).
// HIPPARCHUS: "Go back to 2010" for any position. Pipeline stage: Explain (display only, never a measurement).
// Inputs: the SPHEREx pictures on screen, and GET /sky/wise (one WISE or NEOWISE picture per year, asked for only on a click).
// Outputs: one film of real pictures, oldest first, with the year and the telescope on each.
import React, { useEffect, useState } from "react";
import { API, get } from "./api";
import { newProgressId, progressText, type Progress } from "./progress";
import MotionFilm, { type Motion } from "./MotionFilm";
import type { Film } from "./skyFilm";

type Old = { date: string; date_last: string; telescope: string; image: string };
interface History { frames: Old[]; partial: boolean; n_years: number; credit: string }
const CREDIT = "WISE and NEOWISE (UCLA and JPL/Caltech; NASA), IRSA single exposures, W2 (4.6 µm). Public data, acknowledgement asked (IRSA).";

export default function OldPictures({ film, label }: { film: Film; label: string }) {
  const [old, setOld] = useState<History | null>(null);
  const [early, setEarly] = useState<Old[]>([]);   // pictures made so far, shown while the rest arrive
  const [busy, setBusy] = useState("Asking IRSA which WISE pictures cover this position.");
  const [error, setError] = useState<string | null>(null);
  const [turn, setTurn] = useState(0);   // "Try again"

  useEffect(() => {
    const ac = new AbortController();
    const pid = newProgressId();
    let done = false;
    let have = 0;
    setOld(null); setEarly([]); setError(null); setBusy("Asking IRSA which WISE pictures cover this position.");
    const poll = window.setInterval(() => {
      const asked = have;
      get<Progress & { pictures?: Old[] }>(`/progress/${pid}`, { pictures_after: asked }, ac.signal).then((p) => {
        if (ac.signal.aborted || done) return;
        const t = progressText(p);
        if (t) setBusy(t);
        if (p.pictures?.length && asked === have) { have += p.pictures.length; setEarly((e) => [...e, ...p.pictures!]); }
      }).catch(() => { /* progress is optional */ });
    }, 1500);
    get<History>("/sky/wise", { ra: film.ra, dec: film.dec, fov_arcmin: film.fov_arcmin, progress_id: pid }, ac.signal)
      .then((h) => { if (!ac.signal.aborted) setOld(h); })
      .catch((e: Error) => { if (!ac.signal.aborted) setError(e.message); })
      .finally(() => { done = true; window.clearInterval(poll); });
    return () => {
      ac.abort(); window.clearInterval(poll);
      if (!done) void fetch(`${API}/cancel/${pid}`, { method: "POST" }).catch(() => { /* the run then ends by itself */ });
    };
  }, [film.ra, film.dec, film.fov_arcmin, turn]);

  const retry = <button type="button" onClick={() => setTurn((v) => v + 1)}>Try again</button>;
  const pictures = old ? old.frames : early;
  if (!pictures.length) {
    if (error) return <p className="warn" role="alert" data-testid="since-error">{error} {retry}</p>;
    if (!old) return <p className="hint" role="status" data-testid="since-busy">{busy} This can take about a minute.</p>;
    return <p className="warn" data-testid="since-none">WISE has no picture of this position.</p>;
  }
  const motion: Motion = {
    id: "since", title: label, fov_arcmin: film.fov_arcmin, orientation: "north up, east left", motion_source: "",
    frames: [...pictures, ...film.visits.map((v) => ({ date: v.first_date, date_last: v.last_date, telescope: "SPHEREx", image: v.png }))]
      .sort((a, b) => a.date.localeCompare(b.date)),
    credits: [old?.credit ?? CREDIT, "SPHEREx (NASA; Caltech/IPAC), IRSA public data release."],
  };
  return (
    <>
      <MotionFilm key={`${film.ra},${film.dec},${film.fov_arcmin},${turn}`} given={motion} />
      {!old && !error && <p className="hint" role="status" data-testid="since-more">More years are on their way. This can take about a minute. {busy}</p>}
      {error && <p className="warn" role="alert" data-testid="since-error">{error} {retry}</p>}
      {old?.partial && <p className="warn" data-testid="since-partial">Some years could not be downloaded just now.</p>}
    </>
  );
}
