// Written by an AI coding assistant (Anthropic Claude).
// HIPPARCHUS: "Go back to 2010" for any position. Pipeline stage: Explain (display only, never a measurement).
// Inputs: the SPHEREx pictures on screen, and GET /sky/wise (one WISE or NEOWISE picture per year, asked for only on a click).
// Outputs: one film of real pictures, oldest first, with the year and the telescope on each.
import React, { useEffect, useState } from "react";
import { API, get } from "./api";
import { newProgressId, progressText, type Progress } from "./progress";
import MotionFilm, { type Motion } from "./MotionFilm";
import type { Film } from "./skyFilm";

interface History { frames: { date: string; date_last: string; telescope: string; image: string }[]; partial: boolean; n_years: number; credit: string }

export default function OldPictures({ film, label }: { film: Film; label: string }) {
  const [old, setOld] = useState<History | null>(null);
  const [busy, setBusy] = useState("Asking IRSA which WISE pictures cover this position.");
  const [error, setError] = useState<string | null>(null);
  const [turn, setTurn] = useState(0);   // "Try again"

  useEffect(() => {
    const ac = new AbortController();
    const pid = newProgressId();
    let done = false;
    setOld(null); setError(null); setBusy("Asking IRSA which WISE pictures cover this position.");
    const poll = window.setInterval(() => {
      get<Progress>(`/progress/${pid}`, {}, ac.signal).then((p) => { const t = progressText(p); if (t && !ac.signal.aborted) setBusy(t); }).catch(() => { /* progress is optional */ });
    }, 2000);
    get<History>("/sky/wise", { ra: film.ra, dec: film.dec, fov_arcmin: film.fov_arcmin, progress_id: pid }, ac.signal)
      .then((h) => { if (!ac.signal.aborted) setOld(h); })
      .catch((e: Error) => { if (!ac.signal.aborted) setError(e.message); })
      .finally(() => { done = true; window.clearInterval(poll); });
    return () => {
      ac.abort(); window.clearInterval(poll);
      if (!done) void fetch(`${API}/cancel/${pid}`, { method: "POST" }).catch(() => { /* the run then ends by itself */ });
    };
  }, [film.ra, film.dec, film.fov_arcmin, turn]);

  if (error) return <p className="warn" role="alert" data-testid="since-error">{error} <button type="button" onClick={() => setTurn((v) => v + 1)}>Try again</button></p>;
  if (!old) return <p className="hint" role="status" data-testid="since-busy">{busy}</p>;
  if (!old.frames.length) return <p className="warn" data-testid="since-none">WISE has no picture of this position.</p>;
  const motion: Motion = {
    id: "since", title: label, fov_arcmin: film.fov_arcmin, orientation: "north up, east left", motion_source: "",
    frames: [...old.frames, ...film.visits.map((v) => ({ date: v.first_date, date_last: v.last_date, telescope: "SPHEREx", image: v.png }))]
      .sort((a, b) => a.date.localeCompare(b.date)),
    credits: [old.credit, "SPHEREx (NASA; Caltech/IPAC), IRSA public data release."],
  };
  return (
    <>
      <MotionFilm key={`${film.ra},${film.dec},${film.fov_arcmin},${motion.frames.length}`} given={motion} />
      {old.partial && <p className="warn" data-testid="since-partial">Some years could not be downloaded just now.</p>}
    </>
  );
}
