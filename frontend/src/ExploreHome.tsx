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

// Short explanation of how the app works, shown on the front door.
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

// Name or position search box with the list of stored star names.
export function StarSearch({ onSearch, busy, names = [] }: { onSearch: (name: string) => void; busy: boolean; names?: string[] }) {
  const [q, setQ] = useState("");
  const [hint, setHint] = useState("");
  // The button stays enabled; an empty box says what to type instead of doing nothing.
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
// Finds the bundled image for a case card by file name.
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
        <img className="blink-a" ref={seen} fetchPriority="high" decoding="async" src={src(thumbFile(t, "a", false))} width="288" height="288" alt={`${t.star}, SPHEREx photo from ${t.a.date}`} />
        <img className="blink-b" loading="lazy" decoding="async" src={src(thumbFile(t, "b", false))} width="288" height="288" alt={`${t.star}, SPHEREx photo from ${t.b.date}, brighter`} />
      </div>
      <figcaption>{t.star} · SPHEREx photos from {t.a.date} and {t.b.date} · {t.wavelength_um.toFixed(2)} µm</figcaption>
    </figure>
  );
}

const HINTS_KEY = "hipparchus.hints.seen";
/** Three tips, shown on the first visit only (a browser flag remembers that they were closed). */
function FirstVisitHints() {
  const [open, setOpen] = useState(() => { try { return localStorage.getItem(HINTS_KEY) !== "1"; } catch { return false; } });
  if (!open) return null;
  const close = () => { try { localStorage.setItem(HINTS_KEY, "1"); } catch { /* private mode */ } setOpen(false); };
  return (
    <aside className="card hints" aria-label="Three tips" data-testid="first-visit-hints">
      <ol><li><b>Pick a star.</b> Press a card to open its answer.</li><li><b>Slide to compare.</b> Drag the line over the two photos.</li><li><b>Show details.</b> Every number and check is one press away.</li></ol>
      <button type="button" className="btn" onClick={close} data-testid="hints-close">Got it</button>
    </aside>
  );
}
const SKIP_KEY = "hipparchus.astronomer.hidden";
/** "Be the astronomer": two real photos, a guess, then the answer. No score and nothing is stored, except a browser preference to hide this box. */
function Astronomer({ cases, targets, onOpen, busy }: { cases: typeof HOME_CASES; targets: Target[]; onOpen: (t: Target) => void; busy: boolean }) {
  const [hidden, setHidden] = useState(() => { try { return localStorage.getItem(SKIP_KEY) === "1"; } catch { return false; } });
  const [i] = useState(() => Math.floor(Math.random() * Math.max(cases.length, 1)));
  const [guess, setGuess] = useState<string | null>(null);
  const c = cases[i], th = c && THUMBS[c.id], t = c && targets.find((x) => x.id === c.id);
  if (hidden || !c || !th) return null;
  const hide = () => { try { localStorage.setItem(SKIP_KEY, "1"); } catch { /* private mode */ } setHidden(true); };
  return (
    <section className="astronomer card" aria-labelledby="astro-h" data-testid="astronomer">
      <h2 id="astro-h" className="cases-h">Be the astronomer</h2>
      <p>Here are two photos of the same star, taken months apart. Did it change?</p>
      <div className="thumbs">
        <figure><img src={src(thumbFile(th, "a", false))} width="144" height="144" loading="lazy" alt={`A star, SPHEREx photo A`} /><figcaption>Photo A</figcaption></figure>
        <figure><img src={src(thumbFile(th, "b", false))} width="144" height="144" loading="lazy" alt={`The same star, SPHEREx photo B`} /><figcaption>Photo B</figcaption></figure>
      </div>
      {guess === null ? (
        <p className="astro-buttons">
          {["It got brighter or fainter", "It looks the same", "I cannot tell"].map((g) => <button key={g} type="button" className="btn" data-testid="astro-guess" onClick={() => setGuess(g)}>{g}</button>)}
          <button type="button" className="linkish" data-testid="astro-skip" onClick={hide}>Skip</button>
        </p>
      ) : (
        <div role="status" data-testid="astro-answer">
          <p><b>{th.star}.</b> {PLAIN_SENTENCES[c.id]}</p>
          <p className="hint" data-testid="astro-ring">The ring marks where the star should be. Its bright pixels can sit a little off the ring. That is normal.</p>
          <p><button type="button" className="btn" disabled={!t || busy} onClick={() => t && onOpen(t)}>Open this star</button> <button type="button" className="linkish" onClick={hide}>Do not show this again</button></p>
        </div>
      )}
    </section>
  );
}

// The cards of the stored stars, with a surprise button and the search box.
export function Gallery({ targets, surpriseFrom, onOpen, busy = false, search, storyHref, ready = true }: { targets: Target[]; surpriseFrom?: Target[]; onOpen: (t: Target) => void; busy?: boolean; search?: ReactNode; storyHref?: string; ready?: boolean }) {
  // "Surprise me" draws only from stars whose result this server stores (never a live run).
  const pool = surpriseFrom ?? targets.filter((t) => !t.live);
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
      <p className="surprise"><button type="button" className="btn" data-testid="surprise-me" disabled={busy || pool.length === 0} onClick={() => { const t = pool[Math.floor(Math.random() * pool.length)]; if (t) onOpen(t); }}>Surprise me</button></p>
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
      <FirstVisitHints />
      <Astronomer cases={cases} targets={targets} onOpen={onOpen} busy={busy} />
      {search}
      {others.length > 0 && (
        <details className="more" data-testid="more-stars" open><summary>More stars: all five presets are here</summary>
          <p>{others.map((t) => <button key={t.id} type="button" className="btn" disabled={busy} onClick={() => onOpen(t)}>{t.name}</button>)}</p>
        </details>
      )}
    </section>
  );
}
