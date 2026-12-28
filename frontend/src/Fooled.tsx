import { useEffect, useRef, useState } from "react";

// Written mostly by an AI coding assistant (Anthropic Claude).
// "Make a false discovery": two real stored pairs of RW Aurigae. Every number comes from public/fooled/data.json
// (backend/scripts/make_fooled.py reads it from the stored evidence).

type Pair = { a: string; b: string; date_a: string; date_b: string; release: string; wavelength_a_um: number; wavelength_b_um: number };
export type FooledData = {
  detector: string;
  star: string;
  refused: Pair & { minutes_apart: number; percent: number; sigma: number };
  passing: Pair & { days_apart: number; ratio: number; brighter: "first" | "second"; control_percent: number };
  counts: { clean_pairs: number; naive_changes: number; naive_changes_in_refused_pairs: number; naive_changes_in_comparison_pairs: number };
};

const file = (name: string) => `${import.meta.env.BASE_URL}fooled/${name}`;
const TITLES = ["Two pictures of one star", "It looks like a discovery", "Why it is refused", "A pair that passes"];
const NEXT = ["Subtract them", "Check this pair", "Show a pair that passes", "Start again"];

export default function Fooled({ onBack }: { onBack: () => void }) {
  const [data, setData] = useState<FooledData | null>(null);
  const [failed, setFailed] = useState(false);
  const [step, setStep] = useState(0);
  const head = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);

  useEffect(() => {
    const ac = new AbortController();
    fetch(file("data.json"), { signal: ac.signal }).then((r) => (r.ok ? r.json() : Promise.reject(new Error()))).then(setData)
      .catch(() => { if (!ac.signal.aborted) setFailed(true); });
    return () => ac.abort();
  }, []);
  // After a button press the new step is read out from its heading.
  useEffect(() => { if (moved.current) head.current?.focus(); }, [step]);

  const kind = step === 3 ? "passing" : "refused";
  const pair = data && (step === 3 ? data.passing : data.refused);
  return (
    <section className="card fooled" data-testid="fooled" aria-labelledby="fooled-h">
      <p><button type="button" className="btn" data-testid="fooled-back" onClick={onBack}>← Back</button></p>
      <h2 id="fooled-h">Make a false discovery</h2>
      {failed && <p role="alert">The stored pictures could not be loaded.</p>}
      {data && pair && <>
        <p className="hint" data-testid="fooled-step">Step {step + 1} of 4 · {data.star}, real SPHEREx {pair.release} pictures, detector {data.detector}</p>
        <h3 ref={head} tabIndex={-1}>{TITLES[step]}</h3>
        <div className="fooled-pictures">
          {(["a", "b"] as const).map((side, i) => (
            <figure key={kind + side}>
              <img src={file(`${kind}_${side}.png`)} width={320} height={320} alt={`${data.star}, ${i ? "second" : "first"} picture: the star inside the blue ring`} />
              <figcaption>{i ? "Second" : "First"} picture, {(i ? pair.wavelength_b_um : pair.wavelength_a_um).toFixed(3)} µm · {i ? pair.date_b : pair.date_a} · <span className="mono">{i ? pair.b : pair.a}</span></figcaption>
            </figure>
          ))}
          {(step === 1 || step === 2) && (
            <figure className="fooled-diff">
              <img src={file("refused_diff.png")} width={320} height={320} alt="Plain subtraction, second picture minus first: coloured pixels remain at the star" />
              <figcaption>Second minus first. Red: more light. Blue: less. Grey: flagged.</figcaption>
            </figure>
          )}
        </div>
        <div data-testid="fooled-text">
          {step === 0 && <p>They were taken {data.refused.minutes_apart} minutes apart. Did the star change? Subtract one from the other.</p>}
          {step === 1 && <p className="fooled-big">The star differs by {data.refused.percent}%, at {data.refused.sigma} times the measurement noise. A new variable event in {data.refused.minutes_apart} minutes?</p>}
          {step === 2 && <>
            <p><b>HIPPARCHUS refuses this pair.</b> The two pictures see the star at different wavelengths, more than half a filter channel apart. A star's brightness depends on wavelength, so this pair cannot separate a change in time from the star's colour.</p>
            <p data-testid="fooled-count">Plain subtraction calls {data.counts.naive_changes} of {data.counts.clean_pairs} clean pairs of this star a change. {data.counts.naive_changes_in_refused_pairs} of those are pairs HIPPARCHUS refuses. Refused does not mean the star stayed the same: that pair just cannot show it.</p>
          </>}
          {step === 3 && <p><b>Likely changed, not confirmed.</b> {data.passing.days_apart} days apart, at nearly the same wavelength, the star is ×{data.passing.ratio} brighter in the {data.passing.brighter} picture. The comparison star differs by {data.passing.control_percent}%, so a calibration shift remains possible.</p>}
        </div>
        <p><button type="button" className="btn primary" data-testid="fooled-next" onClick={() => { moved.current = true; setStep((step + 1) % 4); }}>{NEXT[step]}</button></p>
        <p className="hint">Flagged pixels are drawn in dark red. The star pictures use one brightness scale.</p>
      </>}
    </section>
  );
}
