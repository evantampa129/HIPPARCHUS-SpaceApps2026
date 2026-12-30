import { useEffect, useState } from "react";

// Written mostly by an AI coding assistant (Anthropic Claude).
// EXPERIMENTAL. "Can you fool HIPPARCHUS?": SIMULATED CHANGE on real images. Every answer is read from public/foolus/data.json
// (backend/scripts/make_fool_us.py runs the frozen comparison on the edited picture); the page computes nothing.

interface Answer { times: number; word: string; codes: string[]; ratio: number | null }
interface FoolData { label: string; star: string; times: number[]; pairs: { key: "comparable" | "refused"; answers: Answer[] }[] }

const file = (name: string) => `${import.meta.env.BASE_URL}foolus/${name}`;
const TITLES = { comparable: "A pair we can compare", refused: "A pair we cannot compare" };

/** What the answer means for the visitor's trick: we are fooled only when we report a change that was made by hand. */
export const outcome = (a: Answer): string => {
  if (a.times === 1) return "Nothing was changed yet. Move the slider.";
  if (a.word === "We can't tell") return "Not fooled. These pictures cannot be compared, whatever you change.";
  if (a.word === "Changed" || a.word === "Likely changed") return "You fooled us: we report your made-up change. We cannot see that a picture was edited.";
  return "Not fooled: we do not confirm your change.";
};

function Pair({ pair, times }: { pair: FoolData["pairs"][number]; times: number[] }) {
  const [i, setI] = useState(times.indexOf(1));
  const a = pair.answers[i];
  return (
    <section className="foolus-pair" data-testid={`fool-${pair.key}`} aria-label={TITLES[pair.key]}>
      <h3>{TITLES[pair.key]}</h3>
      <div className="fooled-pictures">
        <figure><img src={file(`${pair.key}_a.png`)} width={320} height={320} alt="First picture, as measured" /><figcaption>NASA SPHEREx · first</figcaption></figure>
        <figure><img src={file(`${pair.key}_b${i}.png`)} width={320} height={320} alt={`Second picture, star brightness times ${a.times}`} /><figcaption>NASA SPHEREx · second, star × {a.times}</figcaption></figure>
      </div>
      <label>Star brightness in the second picture: × {a.times}
        <input type="range" data-testid={`fool-slider-${pair.key}`} min={0} max={times.length - 1} step={1} value={i} aria-valuetext={`times ${a.times}`} onChange={(e) => setI(Number(e.target.value))} />
      </label>
      <p role="status" data-testid={`fool-answer-${pair.key}`}><b>Our answer: {a.word}.</b> {outcome(a)}</p>
    </section>
  );
}

export default function FoolUs() {
  const [data, setData] = useState<FoolData | null>(null);
  useEffect(() => {
    const ac = new AbortController();
    fetch(file("data.json"), { signal: ac.signal }).then((r) => (r.ok ? r.json() : Promise.reject(new Error()))).then(setData).catch(() => { /* the heading stays */ });
    return () => ac.abort();
  }, []);
  if (!data) return null;
  return (
    <div data-testid="foolus">
      <p className="foolus-label" data-testid="fool-label"><b>{data.label}</b> · <span className="tag">EXPERIMENTAL</span></p>
      <p>Change the star in {data.star} by hand, and see what we answer.</p>
      {data.pairs.map((p) => <Pair key={p.key} pair={p} times={data.times} />)}
      <p className="hint">Without an allowance for the camera changing between dates, our first blind test wrongly flagged 3 of 5 stable stars.</p>
    </div>
  );
}
