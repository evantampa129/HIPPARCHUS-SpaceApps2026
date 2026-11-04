// HIPPARCHUS: the result view of the redesign. A large compare stage (Split, Opacity, Difference) for the chosen pair, the epoch timeline under it, and a side panel.
// Explore says the answer in plain words with one number; Science adds the three error models, the floor note and the "Why not the other pairs?" bars.
// Pipeline stage: Explain. Display only: every number is one the analysis already holds (nothing is measured here), and the images are the server's pair images.
import { bhLine } from "./bh";
import { Terms } from "./Term";
import { pairsCsv, splitText } from "./pairs";
import { download } from "./imaging";
import { useEffect, useMemo, useRef, useState } from "react";
import { API, Analysis, Epoch, Pair } from "./api";
import { Chip, ChipKind } from "./Chip";
import { FLOOR_INFO } from "./Home";
import { meaningLines, significantWithFloor } from "./calibration";
import type { Mode } from "./mode";
import { brightnessBars, plainAnswer, plainCount } from "./plain";
import { ResultFeedback } from "./Feedback";

export type StageMode = "split" | "opacity" | "difference";
export const STAGE_MODES: { id: StageMode; label: string }[] = [{ id: "split", label: "Split" }, { id: "opacity", label: "Opacity" }, { id: "difference", label: "Difference" }];

const f1 = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "n/a" : x.toFixed(1));
const f2 = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "n/a" : x.toFixed(2));
const day = (e?: Epoch) => e?.date_obs.slice(0, 10) ?? "";

/** The verdict of the whole run, from the pairs it holds: changed when any valid pair is at or above the rule, refused when none can be compared, else not significant. */
export function runVerdict(r: Pick<Analysis, "comparisons">): ChipKind {
  if (r.comparisons.length === 0) return "refused";
  return r.comparisons.some((c) => c.changed) ? "changed" : "notsig";
}
/** The pair shown first: the strongest valid comparison. */
export const headlinePair = (r: Pick<Analysis, "comparisons">): Pair | null =>
  [...r.comparisons].sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0))[0] ?? null;

/** Plain headline of the result, built from the pair numbers only. */
export function resultTitle(name: string, kind: ChipKind, p: Pair | null): string {
  if (kind === "refused") return `${name}: no valid comparison`;
  if (kind === "notsig") return `${name}: no significant change`;
  return `${name} ${p && p.flux_ratio != null && p.flux_ratio < 1 ? "faded" : "brightened"}`;
}
/** How many valid pairs reach the 5σ rule under each error model (statistical only, central floor, conservative floor); the floors count only pairs that carry one. */
export function ruleCounts(r: Pick<Analysis, "comparisons">): { n: number; stat: number; central: number | null; conservative: number | null } {
  const rule = FLOOR_INFO.rule_sigma, c = r.comparisons;
  const ge = (v: number | null | undefined) => v != null && Math.abs(v) >= rule;
  const has = (k: "significance_with_floor" | "significance_with_floor_conservative") => c.length > 0 && c.every((p) => p[k] != null);
  return {
    n: c.length, stat: c.filter((p) => ge(p.significance)).length,
    central: has("significance_with_floor") ? c.filter((p) => ge(p.significance_with_floor)).length : null,
    conservative: has("significance_with_floor_conservative") ? c.filter((p) => ge(p.significance_with_floor_conservative)).length : null,
  };
}
/** The one sentence of the Explore panel. */
export function explainSentence(r: Pick<Analysis, "comparisons" | "n_usable" | "n_epochs">, kind: ChipKind): string {
  const k = ruleCounts(r);
  if (kind === "refused") return r.n_usable === 0 ? "No epoch passed the quality checks, so nothing was compared and nothing is said about the star." : "No pair of exposures can be compared, so nothing is said about the star.";
  if (kind === "notsig") return `None of the ${k.n} comparable pairs changes by ${FLOOR_INFO.rule_sigma}σ or more.`;
  const tail = k.conservative != null ? `; ${k.conservative} of ${k.n} still do with the cautious ${(FLOOR_INFO.conservative * 100).toFixed(0)}% calibration allowance` : "";
  return `${k.stat} of ${k.n} comparable pairs change by ${FLOOR_INFO.rule_sigma}σ or more on photon noise alone${tail}.`;
}

/** E2 (owner 2026-12-15): a three-level "How sure are we" line made only from the counts the result already carries. */
export function bhText(r: Pick<Analysis, "comparisons">): string {
  const sig = r.comparisons.map((c) => c.significance_with_floor).filter((x): x is number => x != null && Number.isFinite(x));
  const k = ruleCounts(r);
  const main = (k.central ?? k.stat) > 0;
  return bhLine(sig, main);
}

export function sureLine(r: Pick<Analysis, "comparisons">): string {
  const k = ruleCounts(r);
  const of = (n: number | null) => (n == null ? "not measured" : `${n} of ${k.n} pairs`);
  const level = k.n === 0 ? "Nothing to judge" : k.conservative != null && k.conservative > 0 ? "Fairly sure" : k.central != null && k.central > 0 ? "Somewhat sure" : k.stat > 0 ? "Not very sure" : "No change seen";
  return `How sure are we: ${level}. Photon noise only: ${of(k.stat)}. Central floor: ${of(k.central)}. Cautious floor: ${of(k.conservative)}.`;
}

interface Props {
  r: Analysis;
  name: string;
  mode: Mode;
  pair: Pair | null;
  onPair: (p: Pair) => void;
  runTag: React.ReactNode;
  displayOnly: boolean;
  onNew: () => void;
  onScience: (anchor?: string) => void;
  onSimple: () => void;
}

export default function ResultView({ r, name, mode, pair, onPair, runTag, displayOnly, onNew, onScience, onSimple }: Props) {
  const kind = displayOnly ? null : runVerdict(r);
  const p = pair ?? headlinePair(r);
  const title = displayOnly ? `${name}: images only` : resultTitle(name, kind!, p);
  const [note, setNote] = useState("");
  const ea = p ? r.epochs.find((e) => e.obs_id === p.a) : undefined, eb = p ? r.epochs.find((e) => e.obs_id === p.b) : undefined;
  return (
    <section className="result" aria-labelledby="result-h" data-testid="result-view">
      <p className="eyebrow">{name.toUpperCase()} · {r.detector.replace("SPHEREx-", "SPHEREx ")}{p ? ` · ${f2(p.lambda_a_um)} ` : ""}{p && <span className="nu">µm</span>}</p>
      <div className="result-head">
        <h2 id="result-h">{title}</h2>
        {kind && <Chip kind={kind} />}
        {mode === "science" && <span className="runline">{runTag}</span>}
        <button type="button" className="btn" onClick={onNew} data-testid="new-target">← All cases</button>
        {/* One toggle per result: the plain answer, or every table and check (nothing is removed from the detailed view). */}
        {mode === "explore"
          ? <button type="button" className="btn" aria-expanded={false} onClick={() => onScience()} data-testid="to-science">Show details</button>
          : <button type="button" className="btn" aria-expanded={true} onClick={onSimple} data-testid="to-explore">Hide details</button>}
      </div>
      <div className="result-grid">
        <div className="result-main">
          {p ? <Stage r={r} p={p} ea={ea} eb={eb} explore={mode === "explore"} /> : <NoStage r={r} displayOnly={displayOnly} />}
          <StageTimeline r={r} p={p} explore={mode === "explore"} onPick={(e) => {
            const mine = r.comparisons.filter((c) => c.a === e.obs_id || c.b === e.obs_id);
            if (mine.length === 0) { setNote(`${day(e)} has no valid pair with another photo. The Why not? view says why.`); return; }
            setNote("");
            const other = p ? (p.a === e.obs_id ? p.b : p.b === e.obs_id ? p.a : null) : null;
            const keep = other ? mine.find((c) => c.a === other || c.b === other) : undefined;
            onPair(keep ?? [...mine].sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0))[0]);
          }} />
          <p className="hint" role="status" data-testid="stage-note">{note}</p>
        </div>
        <SidePanel name={name} r={r} p={p} kind={kind} mode={mode} displayOnly={displayOnly} onScience={onScience} />
      </div>
    </section>
  );
}

function NoStage({ r, displayOnly }: { r: Analysis; displayOnly: boolean }) {
  return (
    <div className="stage stage-empty" data-testid="stage-empty">
      <p>{displayOnly ? "This star is shown as photos only: we make no comparison." : "There is no pair to show. A refusal is a result: a comparison made anyway would measure the camera, not the star."}</p>
      <p className="hint">{r.n_epochs} photos, {r.n_usable} usable.</p>
    </div>
  );
}

// The stage: the two cutouts of the chosen pair on one grid and one brightness scale (the server's a.png and b.png), or their difference (diff.png, the same grid).
// The control is a real range input laid over the picture, so the keyboard and the pointer both work and a screen reader hears both epochs and wavelengths.
function Stage({ r, p, ea, eb, explore }: { r: Analysis; p: Pair; ea?: Epoch; eb?: Epoch; explore: boolean }) {
  const [mode, setMode] = useState<StageMode>("split");
  const [v, setV] = useState(50);
  const [fail, setFail] = useState(false);
  useEffect(() => setFail(false), [p.pair_id]);
  const base = `${API}/analysis/${r.analysis_id}/pair/${p.pair_id}`;
  const la = `A, ${day(ea)}, ${f2(p.lambda_a_um)} µm`, lb = `B, ${day(eb)}, ${f2(p.lambda_b_um)} µm`;
  const tag = (k: string, d: string, lam: number) => `${k} · ${d} · λ ${lam.toFixed(2)} µm`;
  return (
    <div>
      <div className={`stage stage-${mode}`} data-testid="stage" data-mode={mode}>
        {mode === "difference" ? (
          <img src={`${base}/diff.png`} alt={`Difference, later minus earlier, of ${la} and ${lb}`} className="sky" onError={() => setFail(true)} />
        ) : (
          <>
            <img src={`${base}/b.png`} alt={`Later epoch, ${lb}`} className="sky" onError={() => setFail(true)} />
            <img src={`${base}/a.png`} alt={`Earlier epoch, ${la}`} className="sky top" onError={() => setFail(true)}
              style={mode === "split" ? { clipPath: `inset(0 ${100 - v}% 0 0)` } : { opacity: 1 - v / 100 }} />
          </>
        )}
        {mode !== "difference" && (
          <>
            <span className="stage-tag tl">{tag("A", day(ea), p.lambda_a_um)}</span>
            <span className="stage-tag tr">{tag("B", day(eb), p.lambda_b_um)}</span>
            {mode === "split" && <span className="divider" style={{ left: `${v}%` }} aria-hidden="true"><span className="handle">‹ ›</span></span>}
            <input type="range" className="stage-range" min={0} max={100} step={1} value={v} onChange={(e) => setV(Number(e.target.value))} data-testid="stage-range"
              aria-label={mode === "split" ? `Split position. Left of the line: ${la}. Right of it: ${lb}.` : `Opacity. Fades from ${la} to ${lb}.`}
              aria-valuetext={mode === "split" ? `${v} percent shows ${la} on the left, ${100 - v} percent shows ${lb} on the right` : `${100 - v} percent ${la}, ${v} percent ${lb}`} />
          </>
        )}
        {mode === "difference" && <><span className="stage-tag tl">B − A</span><span className="stage-tag tr">{tag("A", day(ea), p.lambda_a_um)} · {tag("B", day(eb), p.lambda_b_um)}</span></>}
      </div>
      <div className="stage-tools">
        <div role="group" aria-label="Compare mode" className="seg">
          {STAGE_MODES.map((m) => <button key={m.id} type="button" aria-pressed={mode === m.id} onClick={() => setMode(m.id)} data-testid={`stage-mode-${m.id}`}>{m.label}</button>)}
        </div>
        <span className="hint">{explore ? "Slide to compare the two photos. They share one scale." : "Cyan ring: measurement aperture. Both epochs share one grid and one brightness scale."}</span>
      </div>
      {fail && <p className="err-inline" role="alert">The images of this pair could not be loaded. Try again, or open the pair in the table below.</p>}
    </div>
  );
}

// The strip of epochs in time: usable ones are bright and can be clicked, rejected ones are faint, the two epochs of the shown pair are ringed.
function StageTimeline({ r, p, onPick, explore }: { r: Analysis; p: Pair | null; onPick: (e: Epoch) => void; explore: boolean }) {
  const eps = useMemo(() => [...r.epochs].sort((a, b) => a.mjd - b.mjd), [r.epochs]);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  if (eps.length === 0) return null;
  const lo = eps[0].mjd, hi = eps[eps.length - 1].mjd, span = Math.max(hi - lo, 1);
  const x = (m: number) => 2 + (96 * (m - lo)) / span;
  const nUse = eps.filter((e) => e.usable).length;
  return (
    <div className="strip" data-testid="stage-timeline">
      <p className="hint">{explore ? `${eps.length} photos · ${nUse} good enough to use · pick one to compare` : `${eps.length} epochs · ${nUse} usable · pick one to compare`}</p>
      <div className="strip-line" role="group" aria-label="Epochs in time">
        {eps.map((e, i) => {
          const on = !!p && (p.a === e.obs_id || p.b === e.obs_id);
          const style = { left: `${x(e.mjd)}%` };
          return e.usable ? (
            <button key={e.obs_id} type="button" ref={(el) => { refs.current[i] = el; }} className={`tick use${on ? " on" : ""}`} style={style} aria-pressed={on}
              aria-label={`${day(e)}, ${f2(e.wavelength_um)} µm, usable${on ? ", in the shown pair" : ""}`} onClick={() => onPick(e)} />
          ) : <span key={e.obs_id} className="tick no" style={style} aria-hidden="true" />;
        })}
      </div>
      <p className="strip-axis"><span>{day(eps[0])}</span><span>{day(eps[eps.length - 1])}</span></p>
    </div>
  );
}

function SidePanel({ r, p, kind, mode, displayOnly, onScience, name }: { name: string; r: Analysis; p: Pair | null; kind: ChipKind | null; mode: Mode; displayOnly: boolean; onScience: (anchor?: string) => void }) {
  const refused = Object.entries(r.refused_pairs).sort((a, b) => b[1] - a[1]);
  const possible = (r.n_epochs * (r.n_epochs - 1)) / 2;
  const k = ruleCounts(r);
  const evidence = `${API}/analysis/${r.analysis_id}/evidence.json`, tex = `${API}/analysis/${r.analysis_id}/report.tex.zip`;
  const num = p?.flux_ratio != null ? `×${f2(p.flux_ratio)}` : null;
  return (
    <aside className="side card" aria-label="This pair" data-testid="side-panel" data-mode={mode}>
      <p className="eyebrow">{displayOnly ? "Images only" : "This pair"}</p>
      {mode === "explore" && (
        <div className="plain-card" data-testid="plain-card">
          {!displayOnly && kind && <p className="plain-answer" data-testid="plain-answer">{plainAnswer(name, kind, p, r)}</p>}
          {!displayOnly && kind && kind !== "refused" && p && <BeforeAfter p={p} />}
          {kind === "refused" && <p className="hint">{plainCount(r, kind)}</p>}
          {displayOnly && <p className="plain-answer">This star has photos only, so we report no change.</p>}
        </div>
      )}
      {mode === "science" && num && kind !== "refused" && <p className="big-num" data-testid="side-number">{num} <span className="unit">{p!.flux_ratio! >= 1 ? "brighter" : "fainter"} in {Math.round(p!.dt_days)} d</span></p>}
      {mode === "science" && kind && <p className="side-sentence" data-testid="side-sentence">{explainSentence(r, kind)}</p>}
      {mode === "science" && displayOnly && <p className="side-sentence">This target has no pair comparison, so no brightness change is reported.</p>}
      {mode === "explore" && !displayOnly && kind && (
        <details className="meaning-d" data-testid="how-do-we-know">
          <summary>How do we know?</summary>
          {num && kind !== "refused" && <p className="big-num" data-testid="side-number">{num} <span className="unit">{p!.flux_ratio! >= 1 ? "brighter" : "fainter"} in {Math.round(p!.dt_days)} d</span></p>}
          <p className="side-sentence" data-testid="side-sentence">{explainSentence(r, kind)}</p>
          {p && kind !== "refused" && <div data-testid="side-meaning">{meaningLines(p).map((t) => <p key={t}>{t}</p>)}</div>}
          <p className="hint"><a href={evidence} data-testid="how-evidence">Open the evidence file</a>. Every check and number is also in the Science view.</p>
        </details>
      )}
      {mode === "science" && kind !== "refused" && <p className="hint" data-testid="sure-line"><Terms text={sureLine(r)} /></p>}
      {mode === "science" && kind !== "refused" && <p className="hint" data-testid="bh-line"><Terms text={bhText(r)} /></p>}
      {mode === "science" && p && kind !== "refused" && (
        <details className="meaning-d" data-testid="side-meaning">
          <summary>What does this mean?</summary>
          {meaningLines(p).map((t) => <p key={t}>{t}</p>)}
        </details>
      )}
      {mode === "science" && p && kind !== "refused" && (
        <>
          <table className="err-table" data-testid="err-table">
            <caption className="sr-only">Significance of this pair under three error models</caption>
            <thead><tr><th scope="col">Error model</th><th scope="col">This pair</th><th scope="col">Pairs ≥{FLOOR_INFO.rule_sigma}σ</th></tr></thead>
            <tbody>
              <tr><th scope="row">Statistical only</th><td className="mono">{f1(p.significance)}σ</td><td className="mono">{k.stat} / {k.n}</td></tr>
              <tr><th scope="row"><Terms text={`Central floor ${p.calibration_floor != null ? `${(p.calibration_floor * 100).toFixed(1)}%` : ""}`} /></th><td className="mono">{f1(p.significance_with_floor)}σ</td><td className="mono">{k.central ?? "n/a"} / {k.n}</td></tr>
              <tr><th scope="row"><Terms text={`Conservative floor ${p.calibration_floor_conservative != null ? `${(p.calibration_floor_conservative * 100).toFixed(0)}%` : ""}`} /></th><td className="mono">{f1(p.significance_with_floor_conservative)}σ</td><td className="mono">{k.conservative ?? "n/a"} / {k.n}</td></tr>
            </tbody>
          </table>
          {splitText(p) && <p className="hint" data-testid="split-line"><Terms text={splitText(p) ?? ""} /></p>}
          <p><button type="button" className="btn" data-testid="pairs-csv" onClick={() => download(new Blob([pairsCsv(r.comparisons, name, new Date().toISOString())], { type: "text/csv" }), `hipparchus_pairs_${name.replace(/[^A-Za-z0-9]+/g, "_")}.csv`)}>Download the pair table (CSV)</button></p>
          <p className="hint" data-testid="floor-note">{FLOOR_INFO.note}{significantWithFloor(p) === null ? " No floor was applied to this run." : ""}</p>
        </>
      )}
      {mode === "science" && refused.length > 0 && (
        <div className="whynot-bars" data-testid="whynot-bars">
          <p className="eyebrow">Why not the other {Math.max(possible - k.n, 0).toLocaleString("en-US")} pairs?</p>
          {refused.map(([code, n]) => (
            <button key={code} type="button" className="bar" onClick={() => onScience("trust-h")} aria-label={`${code.replace(/_/g, " ")}: ${n.toLocaleString("en-US")} pairs. Open the Why not? drawings.`}>
              <span>{code.replace(/_/g, " ")} <span className="mono">{n.toLocaleString("en-US")}</span></span>
              <span className="bar-track"><span className="bar-fill" style={{ width: `${Math.min(100, (100 * n) / Math.max(possible, 1))}%` }} /></span>
            </button>
          ))}
          <p className="hint">A pair can carry more than one reason.</p>
        </div>
      )}
      <div className="side-actions">
        {mode === "explore" && refused.length > 0 && <button type="button" className="btn" onClick={() => onScience("trust-h")} data-testid="why-others">Why not the others?</button>}
        {mode === "science" && <><a className="btn" href={evidence} data-testid="stage-evidence">Evidence JSON</a><a className="btn" href={tex} data-testid="stage-latex">LaTeX report</a></>}
      </div>
      {(displayOnly || kind) && <ResultFeedback star={name} answer={displayOnly ? "This star has photos only, so we report no change." : plainAnswer(name, kind!, p, r)} />}
    </aside>
  );
}

/** Before and after as two bars on one scale, with the words next to them (a picture and a sentence say the same thing). */
function BeforeAfter({ p }: { p: Pair }) {
  const b = brightnessBars(p);
  if (!b) return null;
  return (
    <div className="ba" data-testid="before-after" role="img" aria-label={`Brightness before: ${Math.round(b.before)} out of 100. After: ${Math.round(b.after)} out of 100.`}>
      <div className="ba-row"><span>Before</span><span className="ba-track"><span className="ba-fill before" style={{ width: `${b.before}%` }} /></span></div>
      <div className="ba-row"><span>After</span><span className="ba-track"><span className="ba-fill after" style={{ width: `${b.after}%` }} /></span></div>
    </div>
  );
}
