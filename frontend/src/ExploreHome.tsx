// HIPPARCHUS: the Explore front door. One plain sentence, two buttons, three steps, a star search and a gallery of stars that already have photos stored.
// Display only: nothing is measured here and nothing new is downloaded; a card opens the same stored analysis as before.
import { FormEvent, ReactNode, useState } from "react";
import thumbs from "./caseThumbs.json";
import { HOME_CASES } from "./Home";
import { PLAIN_SENTENCES } from "./plain";
import type { Target } from "./api";

const STEP_ICONS = [
  <svg key="1" viewBox="0 0 48 48" width="44" height="44" aria-hidden="true"><circle cx="24" cy="24" r="4" fill="currentColor" /><g stroke="currentColor" strokeWidth="2" fill="none"><circle cx="24" cy="24" r="12" /><path d="M24 4v8M24 36v8M4 24h8M36 24h8" /></g></svg>,
  <svg key="2" viewBox="0 0 48 48" width="44" height="44" aria-hidden="true"><g stroke="currentColor" strokeWidth="2" fill="none"><rect x="5" y="10" width="22" height="22" rx="2" /><rect x="21" y="16" width="22" height="22" rx="2" /></g></svg>,
  <svg key="3" viewBox="0 0 48 48" width="44" height="44" aria-hidden="true"><g fill="currentColor"><rect x="8" y="26" width="8" height="14" /><rect x="20" y="16" width="8" height="24" /><rect x="32" y="6" width="8" height="34" opacity=".5" /></g></svg>,
];
const STEPS = [
  ["Pick a star", "Type a name or pick one."],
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

export function StarSearch({ onSearch, busy }: { onSearch: (name: string) => void; busy: boolean }) {
  const [q, setQ] = useState("");
  const go = (e: FormEvent) => { e.preventDefault(); if (q.trim()) onSearch(q.trim()); };
  return (
    <form className="star-search" onSubmit={go} role="search" data-testid="star-search">
      <label htmlFor="star-name">Star name</label>
      <input id="star-name" value={q} onChange={(e) => setQ(e.target.value)} placeholder="for example: Barnard's Star" autoComplete="off" spellCheck={false} />
      <button type="submit" className="btn" disabled={busy || !q.trim()} data-testid="star-search-go">Find star</button>
    </form>
  );
}

// The real pictures: two exposures from the stored SPHEREx cutouts (backend/scripts/make_case_thumbs.py). Never synthetic, never AI-made.
const THUMBS = thumbs.cases as unknown as Record<string, { star: string; a: { file: string; date: string }; b: { file: string; date: string }; wavelength_um: number; note: string }>;
const IMG = import.meta.glob("./assets/cases/*.webp", { eager: true, import: "default" }) as Record<string, string>;
const src = (file: string) => IMG[`./assets/cases/${file}`];
const PLAIN_LABEL: Record<string, string> = { changed: "Changed", notsig: "No clear change", refused: "We can't tell" };
// Order of the three cards: changed, no clear change, we cannot tell.
const ORDER = ["rw_aur", "wise0855", "barnard"];

/** A slow before/after blink of the real RW Aurigae cutouts, labelled with the star and both dates. With reduced motion the two pictures sit side by side. */
export function HeroBlink() {
  const t = THUMBS.rw_aur;
  return (
    <figure className="blink" data-testid="hero-blink">
      <div className="blink-stack">
        <img className="blink-a" src={src(t.a.file)} width="288" height="288" alt={`${t.star}, SPHEREx photo from ${t.a.date}`} />
        <img className="blink-b" src={src(t.b.file)} width="288" height="288" alt={`${t.star}, SPHEREx photo from ${t.b.date}, brighter`} />
      </div>
      <figcaption>{t.star} · SPHEREx photos from {t.a.date} and {t.b.date} · {t.wavelength_um.toFixed(2)} µm</figcaption>
    </figure>
  );
}

export function Gallery({ targets, onOpen, busy = false, search, onStory }: { targets: Target[]; onOpen: (t: Target) => void; busy?: boolean; search?: ReactNode; onStory?: () => void }) {
  const others = targets.filter((t) => !HOME_CASES.some((c) => c.id === t.id));
  const cases = ORDER.map((id) => HOME_CASES.find((c) => c.id === id)!).filter(Boolean);
  return (
    <section id="pick-a-star" className="home-cases" aria-labelledby="gallery-h" data-testid="home-cases" tabIndex={-1}>
      <h2 id="gallery-h" className="cases-h">Pick a star</h2>
      <div className="cases">
        {cases.map((c) => {
          const t = targets.find((x) => x.id === c.id);
          const th = THUMBS[c.id];
          return (
            <article key={c.id} className="case card" data-testid={`case-${c.id}`}>
              <div className="thumbs" data-testid={`thumbs-${c.id}`}>
                <figure><img src={src(th.a.file)} width="144" height="144" loading="lazy" alt={`${th.star}, SPHEREx photo from ${th.a.date}${c.id === "barnard" ? ", flagged pixels in red" : ""}`} /><figcaption>{th.a.date}</figcaption></figure>
                <figure><img src={src(th.b.file)} width="144" height="144" loading="lazy" alt={`${th.star}, SPHEREx photo from ${th.b.date}${c.id === "barnard" ? ", flagged pixels in red" : ""}`} /><figcaption>{th.b.date}</figcaption></figure>
              </div>
              <h3><span className={`chip chip-${c.kind}`} data-testid={`chip-${c.kind}`}>{PLAIN_LABEL[c.kind]}</span></h3>
              <p className="case-star" data-testid={`case-star-${c.id}`}>{c.star}</p>
              <p className="case-key" data-testid={`case-key-${c.id}`}>{PLAIN_SENTENCES[c.id]}</p>
              <button type="button" className="btn" disabled={!t || busy} aria-label={`Open the case: ${c.title}`} onClick={() => t && onOpen(t)}>Open</button>
              {c.id === "rw_aur" && onStory && <button type="button" className="linkish" data-testid="story-open-card" onClick={onStory}>The story in 3 screens</button>}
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
