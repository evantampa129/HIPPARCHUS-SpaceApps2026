// HIPPARCHUS: the Explore front door. One plain sentence, two buttons, three steps, a star search and a gallery of stars that already have photos stored.
// Display only: nothing is measured here and nothing new is downloaded; a card opens the same stored analysis as before.
import { FormEvent, ReactNode, useEffect, useState } from "react";
import thumbs from "./caseThumbs.json";
import { HOME_CASES } from "./Home";
import { PLAIN_SENTENCES } from "./plain";
import { Chip } from "./Chip";
import type { Target } from "./api";

const STEP_ICONS = [
  <svg key="1" viewBox="0 0 48 48" width="44" height="44" aria-hidden="true"><circle cx="24" cy="24" r="4" fill="currentColor" /><g stroke="currentColor" strokeWidth="2" fill="none"><circle cx="24" cy="24" r="12" /><path d="M24 4v8M24 36v8M4 24h8M36 24h8" /></g></svg>,
  <svg key="2" viewBox="0 0 48 48" width="44" height="44" aria-hidden="true"><g stroke="currentColor" strokeWidth="2" fill="none"><rect x="5" y="10" width="22" height="22" rx="2" /><rect x="21" y="16" width="22" height="22" rx="2" /></g></svg>,
  <svg key="3" viewBox="0 0 48 48" width="44" height="44" aria-hidden="true"><g fill="currentColor"><rect x="8" y="26" width="8" height="14" /><rect x="20" y="16" width="8" height="24" /><rect x="32" y="6" width="8" height="34" opacity=".5" /></g></svg>,
];
const STEPS = [
  ["Choose a star", "Type a name or pick one."],
  ["We line up its photos", "We keep only the fair photos."],
  ["You see the answer", "Brighter, fainter, or no change. Or a clear no."],
];

export function HowItWorks() {
  return (
    <section className="how" aria-labelledby="how-h" data-testid="how-it-works-steps">
      <h2 id="how-h" className="cases-h">How it works</h2>
      <ol className="how-steps">
        {STEPS.map(([h, t], i) => (
          <li key={h} className="card how-step"><span className="how-icon">{STEP_ICONS[i]}</span><b>{i + 1}. {h}</b><span>{t}</span></li>
        ))}
      </ol>
    </section>
  );
}

export function StarSearch({ onSearch, busy, names = [] }: { onSearch: (name: string) => void; busy: boolean; names?: string[] }) {
  const [q, setQ] = useState("");
  const [hint, setHint] = useState("");
  // Audit L12: the button stays enabled; an empty box says what to type instead of doing nothing.
  const go = (e: FormEvent) => { e.preventDefault(); if (!q.trim()) { setHint("Type a star name."); return; } setHint(""); onSearch(q.trim()); };
  return (
    <form className="star-search" onSubmit={go} role="search" data-testid="star-search">
      <label htmlFor="star-name">Star name</label>
      <input id="star-name" value={q} onChange={(e) => { setQ(e.target.value); setHint(""); }} placeholder="for example: Barnard's Star" autoComplete="off" spellCheck={false} list="star-names" aria-describedby="star-hint" />
      <datalist id="star-names">{names.map((n) => <option key={n} value={n} />)}</datalist>
      <button type="submit" className="btn" disabled={busy} data-testid="star-search-go">Find star</button>
      <span className="hint" id="star-hint" role="status" data-testid="star-search-hint">{hint}</span>
    </form>
  );
}

// The real pictures: two exposures from the stored SPHEREx cutouts (backend/scripts/make_case_thumbs.py). Never synthetic, never AI-made.
type Thumb = { star: string; a: { file: string; date: string }; b: { file: string; date: string }; wavelength_um: number; note: string; clean?: { a: string; b: string } };
const THUMBS = thumbs.cases as unknown as Record<string, Thumb>;
const IMG = import.meta.glob("./assets/cases/*.webp", { eager: true, import: "default" }) as Record<string, string>;
const src = (file: string) => IMG[`./assets/cases/${file}`];
/** The picture file of one side. Red marks (the pixels we ignore) are off by default on the home; a star without a clean file has no marks at all. */
export const thumbFile = (t: Thumb, side: "a" | "b", marked: boolean): string => (!marked && t.clean ? t.clean[side] : t[side].file);
export const IGNORED_LEGEND = "red = pixels we ignore";
// Order of the three cards: changed, no clear change, we cannot tell.
const ORDER = ["rw_aur", "wise0855", "barnard"];

/** A slow before/after blink of the real RW Aurigae cutouts, labelled with the star and both dates. With reduced motion the two pictures sit side by side. */
export function HeroBlink() {
  const t = THUMBS.rw_aur;
  const [loaded, setLoaded] = useState(false);   // until the real photo is there, a quiet placeholder keeps its place
  const seen = (el: HTMLImageElement | null) => { if (el?.complete && el.naturalWidth > 0) setLoaded(true); };
  return (
    <figure className="blink" data-testid="hero-blink">
      <div className={`blink-stack${loaded ? "" : " skeleton"}`} data-testid={loaded ? undefined : "hero-skeleton"} onLoad={() => setLoaded(true)}>
        <img className="blink-a" ref={seen} src={src(thumbFile(t, "a", false))} width="288" height="288" alt={`${t.star}, SPHEREx photo from ${t.a.date}`} />
        <img className="blink-b" src={src(thumbFile(t, "b", false))} width="288" height="288" alt={`${t.star}, SPHEREx photo from ${t.b.date}, brighter`} />
      </div>
      <figcaption>{t.star} · SPHEREx photos from {t.a.date} and {t.b.date} · {t.wavelength_um.toFixed(2)} µm</figcaption>
    </figure>
  );
}

export function Gallery({ targets, onOpen, busy = false, search, storyHref, ready = true }: { targets: Target[]; onOpen: (t: Target) => void; busy?: boolean; search?: ReactNode; storyHref?: string; ready?: boolean }) {
  const others = targets.filter((t) => !HOME_CASES.some((c) => c.id === t.id));
  const cases = ORDER.map((id) => HOME_CASES.find((c) => c.id === id)!).filter(Boolean);
  const [marked, setMarked] = useState(false);   // "Show ignored pixels": the red marks are off until the visitor asks
  // The placeholders appear only when the data is slow (a quarter of a second): a fast answer never flashes them.
  const [slow, setSlow] = useState(false);
  useEffect(() => { if (ready) { setSlow(false); return; } const t = window.setTimeout(() => setSlow(true), 250); return () => window.clearTimeout(t); }, [ready]);
  const anyMarks = cases.some((c) => THUMBS[c.id]?.clean);
  return (
    <section id="pick-a-star" className="home-cases" aria-labelledby="gallery-h" data-testid="home-cases" tabIndex={-1}>
      <h2 id="gallery-h" className="cases-h">Stars with ready answers</h2>
      {/* "Surprise me": one stored star, chosen at random, opened at once (nothing is requested from the archive). */}
      <p className="surprise"><button type="button" className="btn" data-testid="surprise-me" disabled={busy || targets.length === 0} onClick={() => { const t = targets[Math.floor(Math.random() * targets.length)]; if (t) onOpen(t); }}>Surprise me</button></p>
      {anyMarks && (
        <p className="ignored-toggle">
          <button type="button" className="linkish" aria-pressed={marked} data-testid="show-ignored" onClick={() => setMarked(!marked)}>{marked ? "Hide ignored pixels" : "Show ignored pixels"}</button>
          {marked && <span className="hint" data-testid="ignored-legend"> {IGNORED_LEGEND}</span>}
        </p>
      )}
      <div className="cases" aria-busy={!ready}>
        {!ready && slow && cases.map((c) => <div key={c.id} className="case card skeleton-card" data-testid={`skeleton-${c.id}`} aria-hidden="true"><span className="sk sk-img" /><span className="sk sk-line" /><span className="sk sk-line short" /></div>)}
        {(ready || !slow) && cases.map((c) => {
          const t = targets.find((x) => x.id === c.id);
          const th = THUMBS[c.id];
          return (
            // The whole card opens the case (a bigger target for a pointer); the Open button stays for the keyboard and for screen readers.
            <article key={c.id} className="case card clickable" data-testid={`case-${c.id}`}
              onClick={(e) => { if (t && !busy && !(e.target as HTMLElement).closest("button, a, input, label")) onOpen(t); }}>
              <div className="thumbs" data-testid={`thumbs-${c.id}`}>
                <figure><img src={src(thumbFile(th, "a", marked))} width="144" height="144" loading="lazy" alt={`${th.star}, SPHEREx photo from ${th.a.date}${marked && th.clean ? ", ignored pixels in red" : ""}`} /><figcaption>{th.a.date}</figcaption></figure>
                <figure><img src={src(thumbFile(th, "b", marked))} width="144" height="144" loading="lazy" alt={`${th.star}, SPHEREx photo from ${th.b.date}${marked && th.clean ? ", ignored pixels in red" : ""}`} /><figcaption>{th.b.date}</figcaption></figure>
              </div>
              <h3><Chip kind={c.kind} /></h3>
              <p className="case-star" data-testid={`case-star-${c.id}`}>{c.star}</p>
              <p className="case-key" data-testid={`case-key-${c.id}`}>{PLAIN_SENTENCES[c.id]}</p>
              <button type="button" className="btn" disabled={!t || busy} aria-label={`Open the case: ${c.title}`} onClick={() => t && onOpen(t)}>Open</button>
              {c.id === "rw_aur" && storyHref && <a className="linkish" href={storyHref} data-testid="story-open-card">The story in 3 screens</a>}
            </article>
          );
        })}
      </div>
      {search}
      {others.length > 0 && (
        <details className="more" data-testid="more-stars"><summary>More stars</summary>
          <p>{others.map((t) => <button key={t.id} type="button" className="btn" disabled={busy} onClick={() => onOpen(t)}>{t.name}</button>)}</p>
        </details>
      )}
    </section>
  );
}
