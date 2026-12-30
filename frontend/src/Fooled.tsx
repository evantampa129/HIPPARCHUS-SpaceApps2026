import { useEffect, useRef, useState } from "react";
import BigPicture from "./BigPicture";
import FoolUs from "./FoolUs";
import { BADGE_MARK, SOURCE, WORDS, type Answer, type Badge, type Cause } from "./journeyText";

// Written mostly by an AI coding assistant (Anthropic Claude).
// "Make a false discovery", the student journey: Look, Guess, Learn why, Score, Help. Every number and every correct answer comes from
// public/fooled/data.json (backend/scripts/make_fooled.py reads it from the stored evidence). Progress and score stay in this browser only.

export interface JourneyPair {
  key: string; star: string; name: string; img: string; a: string; b: string; date_a: string; date_b: string; wavelength_a_um: number; wavelength_b_um: number;
  time_a: string; time_b: string; answer: Answer; cause: Cause; badge: Badge; percent?: number; minutes_apart?: number; times?: number; control_percent?: number;
}
export type FooledData = {
  journey: JourneyPair[];
  counts: { clean_pairs: number; naive_changes: number; naive_changes_in_refused_pairs: number; naive_changes_in_comparison_pairs: number };
};

type Screen = "look" | "guess" | "why" | "score" | "big" | "help" | "fool";
interface Saved { screen: Screen; i: number; answers: Answer[] }

const KEY = "hipparchus.journey";
const FRESH: Saved = { screen: "look", i: 0, answers: [] };
const SCREENS: Screen[] = ["look", "guess", "why", "score", "big", "help", "fool"];
const restore = (): Saved => {
  try {
    const s = JSON.parse(window.localStorage.getItem(KEY) ?? "") as Saved;
    if (SCREENS.includes(s.screen) && Array.isArray(s.answers) && s.i >= 0 && s.i < 4) return { ...FRESH, ...s };
  } catch { /* nothing saved, or storage blocked */ }
  return FRESH;
};

const file = (name: string) => `${import.meta.env.BASE_URL}fooled/${name}`;
const reducedMotion = () => typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** LOOK: the stored film of Barnard's Star, about ten seconds, with a circle that stays in the middle. */
function Look({ alt }: { alt: string }) {
  const [frames, setFrames] = useState<{ png: string; first_date: string }[]>([]);
  const [i, setI] = useState(0);
  useEffect(() => {
    const ac = new AbortController();
    fetch(`${import.meta.env.BASE_URL}sky/barnard.json`, { signal: ac.signal }).then((r) => (r.ok ? r.json() : Promise.reject(new Error()))).then((f) => setFrames(f.visits))
      .catch(() => { /* the words still say what happens */ });
    return () => ac.abort();
  }, []);
  useEffect(() => {
    if (frames.length < 2) return;
    if (reducedMotion()) { setI(frames.length - 1); return; }
    const t = window.setInterval(() => setI((v) => (v + 1) % frames.length), Math.round(10000 / frames.length));
    return () => window.clearInterval(t);
  }, [frames.length]);
  const f = frames[i];
  return (
    <figure className="journey-look" data-testid="journey-look">
      {f ? <div className="journey-film"><img src={f.png} alt={alt} width={320} height={320} /><span className="sky-mark" aria-hidden="true" /></div> : <div className="journey-film skeleton" />}
      <figcaption>{SOURCE}{f ? ` · ${f.first_date}` : ""}</figcaption>
    </figure>
  );
}

/** Three small moving drawings. They explain an idea; they are not data. */
function Drawing({ kind, caption, label }: { kind: "wavelength" | "saturation" | "calibration"; caption: string; label: string }) {
  return (
    <figure className={`journey-draw draw-${kind}`} data-testid={`draw-${kind}`}>
      <svg viewBox="0 0 240 120" role="img" aria-label={`${label}: ${caption}`}>
        {kind === "wavelength" && <>
          <circle className="draw-star-a" cx="70" cy="56" r="16" /><circle className="draw-star-b" cx="170" cy="56" r="30" />
          <text x="70" y="112" textAnchor="middle">1</text><text x="170" y="112" textAnchor="middle">2</text>
        </>}
        {kind === "saturation" && <>
          <rect className="draw-fill" x="92" y="24" width="56" height="74" />
          <path className="draw-line" d="M90 20 V100 H150 V20" fill="none" />
          <path className="draw-line draw-dash" d="M80 24 H160" />
        </>}
        {kind === "calibration" && <>
          <path className="draw-line" d="M20 90 H220" />
          <g className="draw-shift"><rect className="draw-bar" x="60" y="40" width="30" height="50" /><rect className="draw-bar draw-check" x="150" y="62" width="30" height="28" /></g>
          <text x="75" y="112" textAnchor="middle">★</text><text x="165" y="112" textAnchor="middle">☆</text>
        </>}
      </svg>
      <figcaption><b className="draw-label">{label}</b></figcaption>
    </figure>
  );
}

function BadgeMark({ badge }: { badge: Badge }) {
  return <span className={`trust trust-${badge}`} data-testid={`badge-${badge}`}><span aria-hidden="true">{BADGE_MARK[badge]}</span> {WORDS.badge} {WORDS.badges[badge]}</span>;
}

export default function Fooled({ onBack, classroomOn = false, dois }: { onBack: () => void; classroomOn?: boolean; dois?: Record<string, string> }) {
  const [data, setData] = useState<FooledData | null>(null);
  const [failed, setFailed] = useState(false);
  const [s, setS] = useState<Saved>(restore);
  // Red marks over ignored pixels: off, except on the pair where those pixels are the cause; the visitor's choice holds for one pair.
  const [choice, setChoice] = useState<{ i: number; on: boolean } | null>(null);
  const head = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  const w = WORDS;

  useEffect(() => {
    const ac = new AbortController();
    fetch(file("data.json"), { signal: ac.signal }).then((r) => (r.ok ? r.json() : Promise.reject(new Error()))).then(setData)
      .catch(() => { if (!ac.signal.aborted) setFailed(true); });
    return () => ac.abort();
  }, []);
  useEffect(() => { try { window.localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* storage blocked: progress is then not kept */ } }, [s]);
  // After a step the new screen is read out from its heading.
  useEffect(() => { if (moved.current) head.current?.focus(); }, [s.screen, s.i]);

  const go = (next: Partial<Saved>) => { moved.current = true; setS((v) => ({ ...v, ...next })); };
  const pairs = data?.journey ?? [];
  const pair = pairs[s.i];
  const score = pairs.reduce((n, p, i) => n + (s.answers[i] === p.answer ? 1 : 0), 0);
  const answer = (a: Answer) => { const answers = s.answers.slice(0, s.i); answers[s.i] = a; go({ screen: "why", answers }); };
  const onward = () => (s.i + 1 < pairs.length ? go({ screen: "guess", i: s.i + 1 }) : go({ screen: "score" }));
  const title = s.screen === "look" ? w.look.title : s.screen === "guess" ? w.guess.question : s.screen === "score" ? w.score.title(score, pairs.length) : s.screen === "big" ? w.big.title : s.screen === "fool" ? w.help.fool : w.help.title;
  const marks = choice && choice.i === s.i ? choice.on : pair?.cause === "saturation";
  const taken = (side: "a" | "b") => {
    const day = side === "a" ? pair!.date_a : pair!.date_b;
    return pair!.date_a === pair!.date_b ? `${day} · ${side === "a" ? pair!.time_a : pair!.time_b} UT` : day;
  };
  const picture = (side: "a" | "b") => pair && (
    <figure key={pair.key + side}>
      <img src={file(`${pair.img}_${side}${marks ? "_marked" : ""}.png`)} width={406} height={406} data-testid={`pair-${side}`}
        alt={`${pair.name}, ${side === "a" ? w.guess.first : w.guess.second}, ${taken(side)}, north up`} />
      <figcaption>{SOURCE} · {taken(side)}</figcaption>
    </figure>
  );
  const numbers: Record<string, number> = { percent: pair?.percent ?? 0, times: pair?.times ?? 0, control_percent: pair?.control_percent ?? 0 };

  return (
    <section className="card fooled journey" data-testid="fooled" aria-labelledby="fooled-h">
      <div className="journey-bar">
        <button type="button" className="btn" data-testid="fooled-back" aria-label={w.exit} title={w.exit} onClick={onBack}><span aria-hidden="true">←</span></button>
        {s.screen !== "look" && <button type="button" className="btn" data-testid="journey-restart" aria-label={w.help.again} title={w.help.again} onClick={() => go({ screen: "look", i: 0, answers: [] })}><span aria-hidden="true">↺</span></button>}
      </div>
      {failed && <p role="alert">The stored pictures could not be loaded.</p>}
      {data && pair && <>
        {s.screen === "guess" && <p className="hint" data-testid="fooled-step">{w.of(s.i + 1, pairs.length)} · {pair.name}</p>}
        <h2 id="fooled-h" ref={head} tabIndex={-1} data-testid="journey-title">{s.screen === "why" ? <BadgeMark badge={pair.badge} /> : title}</h2>

        {s.screen === "look" && <>
          <p data-testid="fooled-text">{w.look.text}</p>
          <Look alt={w.look.alt} />
          <p><button type="button" className="btn primary" data-testid="fooled-next" onClick={() => go({ screen: "guess", i: 0, answers: [] })}>{w.look.go}</button></p>
        </>}

        {s.screen === "guess" && <>
          <div className="fooled-pictures">
            {picture("a")}{picture("b")}
            {pair.key === "trap" && (
              <figure className="fooled-diff">
                <img src={file("refused_diff.png")} width={406} height={406} alt={`${w.guess.subtract}, north up`} />
                <figcaption>{SOURCE} · {w.guess.subtract}</figcaption>
              </figure>
            )}
          </div>
          {pair.cause === "saturation" && <p data-testid="journey-moves">{w.guess.moves}</p>}
          <label className="journey-toggle"><input type="checkbox" data-testid="journey-marks" checked={marks} onChange={(e) => setChoice({ i: s.i, on: e.target.checked })} /> {w.guess.ignored}</label>
          <p className="journey-answers">
            {(["changed", "no_change", "cant_tell"] as const).map((a) => <button key={a} type="button" className="btn" data-testid={`answer-${a}`} onClick={() => answer(a)}>{w.answers[a]}</button>)}
          </p>
        </>}

        {s.screen === "why" && <>
          <p className="journey-verdict" data-testid="journey-verdict">{pair.cause === "calibration"
            ? (s.answers[s.i] === pair.answer ? w.why.rightLikely : w.why.wrongLikely)
            : (s.answers[s.i] === pair.answer ? w.why.right : w.why.wrong(w.answers[pair.answer]))}</p>
          {pair.cause !== "noise" && <Drawing kind={pair.cause} label={w.why.illustration} caption={w.draw[pair.cause]} />}
          <p data-testid="fooled-text">{w.explain[pair.cause](numbers)}</p>
          {pair.key === "trap" && <p className="hint" data-testid="journey-not-same">{w.why.notSame}</p>}
          <p><a className="linkish" href={`?star=${pair.star}`} data-testid="journey-evidence">{w.why.evidence}</a></p>
          <p><button type="button" className="btn primary" data-testid="fooled-next" onClick={onward}>{w.next}</button></p>
        </>}

        {s.screen === "score" && <>
          <p data-testid="fooled-text">{w.score.learned}</p>
          <p data-testid="fooled-count">{w.score.subtraction(data.counts.naive_changes, data.counts.clean_pairs, data.counts.naive_changes_in_refused_pairs)}</p>
          <p><button type="button" className="btn primary" data-testid="fooled-next" onClick={() => go({ screen: "big" })}>{w.score.big}</button></p>
        </>}

        {s.screen === "big" && <>
          <BigPicture />
          <p><button type="button" className="btn primary" data-testid="fooled-next" onClick={() => go({ screen: "help" })}>{w.score.help}</button></p>
        </>}

        {s.screen === "help" && <>
          <p><a className="btn primary" href="./" data-testid="journey-own">{w.help.own}</a></p>
          <p><a className="btn" href={classroomOn ? "#classroom" : `${import.meta.env.BASE_URL}class/classroom_el_DRAFT.pdf`} {...(classroomOn ? {} : { target: "_blank", rel: "noopener noreferrer" })} data-testid="journey-class">{w.help.classroom}</a></p>
          <p className="hint" data-testid="journey-class-note">{classroomOn ? w.help.classOn : w.help.classOff}</p>
          <p><a className="linkish" href="https://www.zooniverse.org/projects/marckuchner/backyard-worlds-planet-9" target="_blank" rel="noopener noreferrer" data-testid="journey-worlds">{w.help.worlds}</a></p>
          <p className="hint">{w.help.worldsNote}</p>
          <p><button type="button" className="btn" data-testid="journey-fool" onClick={() => go({ screen: "fool" })}>{w.help.fool}</button></p>
          <aside className="prov-end" data-testid="journey-provenance" aria-label={`${w.help.provenance} and attribution`}>
            <h3>{w.help.provenance}</h3>
            <p className="hint">{w.help.notNasa}{Object.values(dois ?? {}).map((d) => <span key={d} className="mono"> doi:{d}</span>)}</p>
          </aside>
        </>}

        {s.screen === "fool" && <>
          <FoolUs />
          <p><button type="button" className="btn" data-testid="fool-back" onClick={() => go({ screen: "help" })}>{w.help.back}</button></p>
        </>}
      </>}
    </section>
  );
}
