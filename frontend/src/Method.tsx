import { floorsInMag } from "./magnitude";
import m from "./methodPage.json";

const REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/";

/** "Method in one page" for experts: every constant is read from the code by backend/scripts/make_method_page.py. */
export default function Method({ onBack }: { onBack: () => void }) {
  return (
    <section className="card method-page" data-testid="method-page" aria-labelledby="mp-h">
      <div className="about-bar"><button type="button" className="btn" data-testid="method-back" onClick={onBack}>← Back</button></div>
      <h2 id="mp-h">{m.title}</h2>
      <h3>How a pair is judged</h3>
      <p className="mono" data-testid="method-formula">{m.formula.text}</p>
      <p>{m.formula.where} <a href={m.formula.code} target="_blank" rel="noreferrer">Code</a></p>
      <p>With negligible statistical error and a floor of 0.1003, a factor of 1.8 gives 4.4σ for brightening and 8.0σ for fading. The 5σ limits are factors of 2.01 and 1.50 respectively because the floor scales with the ratio.</p>
      <h3>Three verdict levels</h3>
      <ul>{m.levels.map(([a, b]) => <li key={a}><b>{floorsInMag(a)}.</b> {b}</li>)}</ul>
      <p data-testid="method-rule">{m.rule} <a href={m.rule_code} target="_blank" rel="noreferrer">Code</a></p>
      <h3>The word shown for a star</h3>
      <ul data-testid="method-display">{m.display.map((t) => <li key={t}>{t}</li>)}</ul>
      <p className="hint">{m.display_note} <a href={m.display_code} target="_blank" rel="noreferrer">Code</a></p>
      <h3>When we refuse a pair</h3>
      <ul>{m.refusals.map((t) => <li key={t}>{t}</li>)}</ul>
      <p className="hint">Bad flag planes: {m.constants.bad_planes.join(", ")}. <a href={m.refusal_code} target="_blank" rel="noreferrer">Code</a></p>
      <h3>What is frozen</h3>
      <ul>{m.frozen.map((t) => <li key={t}>{t}</li>)}</ul>
      <h3>Evidence</h3>
      <ul>{m.evidence.map(([l, p]) => <li key={p}><a href={REPO + p} target="_blank" rel="noreferrer">{l}</a></li>)}</ul>
    </section>
  );
}
