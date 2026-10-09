// HIPPARCHUS: the 60-second tour for judges. Five steps, each with a link to the evidence file it reads (one click), a progress count and an exit.
// Every number is read from the generated homeCases.json (backend/scripts/make_home_cases.py, from the stored evidence); nothing is typed in here.
import { useEffect, useRef, useState } from "react";
import { FeedbackLink } from "./Feedback";
import { HOME_CASES } from "./Home";
import { PLAIN_SENTENCES, TOUR_BLIND } from "./plain";

const REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026";
const JUDGE = "https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/";
const EVIDENCE: Record<string, string> = {
  rw_aur: "submission/evidence/rw_aur_spherex-d1.json", barnard: "submission/evidence/barnard_spherex-d6.json", wise0855: "submission/evidence/wise0855_spherex-d6.json",
};
const FILM = `${JUDGE}media/hipparchus_aethenova_29s.mp4`, FILM_CAPTIONS = `${JUDGE}media/hipparchus_aethenova_29s.en.vtt`;
// Tour order = the order of the gallery cards (audit L4/Q17).
const GALLERY_ORDER = ["rw_aur", "wise0855", "barnard"];
const blob = (p: string) => `${REPO}/blob/main/${p}`;

export default function JudgeTour({ onExit }: { onExit: () => void }) {
  const [i, setI] = useState(0);
  const root = useRef<HTMLElement>(null);
  // Audit M9/Q12: the tour is plain content, not a dialog: focus moves to it when it opens, and Escape leaves it.
  useEffect(() => { root.current?.focus({ preventScroll: false }); }, []);
  const N = 5;
  const b = TOUR_BLIND;
  const steps = [
    <div key="film"><h2>Watch the film (29 seconds)</h2><p>Real screen recordings and real NASA images, with English subtitles.</p>
      {/* Audit Q13: the film plays here, in the tour. No autoplay; nothing is downloaded until Play. */}
      <video controls preload="none" playsInline crossOrigin="anonymous" data-testid="tour-video" aria-label="HIPPARCHUS, the 30-second video, with captions" style={{ width: "100%", maxWidth: 640 }}>
        <source src={FILM} type="video/mp4" /><track kind="captions" srcLang="en" label="English" src={FILM_CAPTIONS} default />
      </video>
      <p><a href={FILM} target="_blank" rel="noreferrer">Open the film in its own tab</a></p></div>,
    <div key="cases"><h2>Three real answers</h2>
      <ul className="tour-cases">{[...HOME_CASES].sort((a, b) => GALLERY_ORDER.indexOf(a.id) - GALLERY_ORDER.indexOf(b.id)).map((c) => (
        <li key={c.id}><b>{c.title}</b> <span className="hint">{PLAIN_SENTENCES[c.id]}</span> <a href={blob(EVIDENCE[c.id])} target="_blank" rel="noreferrer">Evidence</a></li>
      ))}</ul></div>,
    <div key="blind"><h2>Our own test did not pass</h2>
      <p>We wrote the test rules before we looked. {b.variables_refused} of {b.variables_total} variable stars could not be compared. {b.steady_flagged} of {b.steady_n} steady stars were wrongly marked as changed by the plain rule. {b.steady_flagged_with_calibration} of {b.steady_n} were once we add calibration. Overall: {b.overall === "failed" ? "not passed" : b.overall}. We publish it as it came out.</p>
      <p><a href={blob(b.evidence)} target="_blank" rel="noreferrer">Evidence</a> · <a href={blob(b.doc)} target="_blank" rel="noreferrer">The rules we wrote first</a> · <a href={`${JUDGE}#wrong`} target="_blank" rel="noreferrer">How we can be wrong</a></p></div>,
    <div key="repro"><h2>Check it yourself with one command</h2><p><code>./reproduce.sh</code></p>
      <p className="hint">It rebuilds the headline numbers from the stored photos and compares them with the published ones. No download.</p>
      <p><a href={blob("REPRODUCE.md")} target="_blank" rel="noreferrer">What it needs</a></p></div>,
    <div key="sub"><h2>All our files in one list</h2><p>One short line says what each file is.</p>
      <p><a className="btn" href={blob("SUBMISSION.md")} target="_blank" rel="noreferrer">Open SUBMISSION.md</a></p>
      <p><FeedbackLink testid="tour-feedback" /></p></div>,
  ];
  return (
    <section className="card tour" ref={root} tabIndex={-1} aria-labelledby="tour-h" data-testid="judge-tour" onKeyDown={(e) => { if (e.key === "Escape") onExit(); }}>
      <p className="eyebrow" id="tour-h"><span data-testid="tour-progress">{i + 1}/{N}</span> · 60-second tour</p>
      {steps[i]}
      <div className="side-actions">
        <button type="button" className="btn" onClick={() => setI(i - 1)} disabled={i === 0}>Back</button>
        {i < N - 1 ? <button type="button" className="btn primary" onClick={() => setI(i + 1)} data-testid="tour-next">Next</button>
          : <button type="button" className="btn primary" onClick={onExit}>Done</button>}
        <button type="button" className="btn" onClick={onExit} data-testid="tour-exit">Exit tour</button>
      </div>
    </section>
  );
}
