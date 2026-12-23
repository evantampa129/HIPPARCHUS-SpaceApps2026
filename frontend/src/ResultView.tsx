// HIPPARCHUS: the result view of the redesign. A large compare stage (Split, Opacity, Difference) for the chosen pair, the epoch timeline under it, and a side panel.
// Explore says the answer in plain words with one number; Science adds the three error models, the floor note and the "Why not the other pairs?" bars.
// Pipeline stage: Explain. Display only: every number is one the analysis already holds (nothing is measured here), and the images are the server's pair images.
import { aladinUrl, simbadLink, validPosition, wiseviewUrl } from "./openIn";
import { bhLine } from "./bh";
import { Terms } from "./Term";
import { pairsCsv, splitText } from "./pairs";
import { download } from "./imaging";
import { useEffect, useMemo, useRef, useState } from "react";
import { API, Analysis, Epoch, Pair } from "./api";
import { Chip, ChipKind, chipFor } from "./Chip";
import { MEANING } from "./whatItMeans";
import { controlOutsideFloor, headlinePair, likelyBecause, pairView, runVerdict, withinAllowance } from "./verdict";
import { scopeNote } from "./liveScope";
import { FLOOR_INFO } from "./Home";
import { meaningLines, significantWithFloor } from "./calibration";
import type { Mode } from "./mode";
import { SaveInfo, csvFile, photoSource, printHtml, textFile } from "./saveResult";
import { APERTURE_NEIGHBOUR, RATIO_NA, RATIO_NOISE_DOMINATED, RATIO_NOISE_SENTENCE, allowanceSentence, neighbourSentence, noiseKind, ratioNoiseDominated } from "./noiseNote";
import { simpleMagLine } from "./simpleMag";
import { NOISE_LINE, brightnessBarsWithError, controlErrorPercent, controlPercent, plainAnswer, plainCount, withinNoise } from "./plain";
import SeriesChart from "./SeriesChart";
import { lightCurve } from "./series";
import { IGNORED_LEGEND } from "./ExploreHome";
import { ResultFeedback } from "./Feedback";
import { abLine, deltaMagText, floorMag, floorsInMag, fmtSize, magLine } from "./magnitude";
import { resultBadge } from "./resultBadge";
import { HowToRead, LimitationsLink } from "./HowToRead";
import { ReproduceResult } from "./ReproduceResult";
import { DownloadData } from "./DownloadData";
import { MagLightCurve } from "./MagLightCurve";
import { ResultSummary } from "./ResultSummary";
import { DmLambda } from "./DmLambda";
import { ShareImage } from "./ShareImage";
import { wordFor } from "./verdictWord";
import { num, typo, words } from "./typography";

// The three views of the compare stage.
export type StageMode = "split" | "opacity" | "difference";
export const STAGE_MODES: { id: StageMode; label: string }[] = [{ id: "split", label: "Split" }, { id: "opacity", label: "Opacity" }, { id: "difference", label: "Difference" }];

// Formats a number with one decimal, or "n/a" when it is missing.
const f1 = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "n/a" : num(x, 1));
// Formats a number with two decimals, or "n/a" when it is missing.
const f2 = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "n/a" : num(x, 2));
// The date part of an epoch's observation time.
const day = (e?: Epoch) => e?.date_obs.slice(0, 10) ?? "";

export { headlinePair, runVerdict };

/** The stored asteroid example is a moving object, so no sentence of it says "star" and no brightness verdict is given. */
export const movingHeadline = (name: string, frames: number): string => `${name}: tracked across ${frames} frames; no brightness comparison is made for a moving object`;
export const MOVING_SENTENCE = "This is a known moving object. The frames show it crossing the field, and the line follows it. No brightness comparison is made for a moving object.";

/** Plain headline of the result, built from the pair numbers only. */
export function resultTitle(name: string, kind: ChipKind, p: Pair | null, cautious = false): string {
  if (kind === "refused") return `${name}: no valid comparison`;
  if (kind === "notsig") return `${name}: no clear change`;
  const down = !!p && p.flux_ratio != null && p.flux_ratio < 1;
  // A pair that is statistically different but fails the cautious floor says so in the headline, in the words the sentence below uses.
  if (kind === "likely" && cautious) return `${name}: statistically different, but not once the cautious calibration allowance is counted. Not confirmed`;
  if (kind === "likely") return `${name}: likely ${down ? "fainter" : "brighter"} — not confirmed`;
  return `${name} ${down ? "faded" : "brightened"}`;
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
/** The reason of ONE pair picked from the list, in the same terms as the star's sentence but about "this pair". */
function singlePairSentence(r: Pick<Analysis, "comparisons">, kind: ChipKind): string {
  const rule = FLOOR_INFO.rule_sigma, c = (FLOOR_INFO.central * 100).toFixed(1), k = (FLOOR_INFO.conservative * 100).toFixed(0);
  if (kind === "notsig" && withinAllowance(r)) return `This pair changes by ${rule}σ or more on photon noise alone, but not once the ${c}% calibration allowance is counted, so the difference is within the calibration allowance.`;
  if (kind === "notsig") return `This pair does not change by ${rule}σ or more.`;
  if (kind === "likely" && likelyBecause(r) === "cautious") return `This pair changes by ${rule}σ or more on photon noise alone and still does with the ${c}% calibration allowance, but not with the cautious ${k}% allowance, so the change is not confirmed.`;
  if (kind === "likely") return `This pair changes by ${rule}σ or more on photon noise alone, but ${r.comparisons.some((p) => p.control_check === "outside_floor") ? "a comparison star in the same photos differs by more than the calibration floor" : "no comparison star in these photos could check the calibration"}, so a calibration shift cannot be ruled out and the change is not confirmed.`;
  const cons = r.comparisons[0]?.significance_with_floor_conservative;
  return `This pair changes by ${rule}σ or more on photon noise alone${cons != null ? (Math.abs(cons) >= FLOOR_INFO.rule_sigma ? ", and still does with the cautious allowance" : ", but not with the cautious allowance") : ""}.`;
}
/** The one sentence of the Explore panel. */
export function explainSentence(r: Pick<Analysis, "comparisons" | "n_usable" | "n_epochs">, kind: ChipKind, single = false): string {
  const k = ruleCounts(r);
  // One pair's own reason is about "this pair"; the star's counts ("3 of 8 comparable pairs") are never turned into "1 of 1".
  if (single && kind !== "refused") return singlePairSentence(r, kind);
  if (kind === "refused") return r.n_usable === 0 ? "No epoch passed the quality checks, so nothing was compared and nothing is said about the star." : "No pair of exposures can be compared, so nothing is said about the star.";
  // Pairs that reach the rule on photon noise only, with none passing the central floor, are within the calibration allowance.
  if (kind === "notsig" && withinAllowance(r)) return `${k.stat} of ${k.n} comparable pairs ${k.stat === 1 ? "changes" : "change"} by ${FLOOR_INFO.rule_sigma}σ or more on photon noise alone, but none does once the ${(FLOOR_INFO.central * 100).toFixed(1)}% calibration allowance is counted, so the difference is within the calibration allowance.`;
  if (kind === "notsig") return `None of the ${k.n} comparable pairs changes by ${FLOOR_INFO.rule_sigma}σ or more.`;
  // "likely" also covers a change that holds with the central floor but not with the cautious one.
  if (kind === "likely" && likelyBecause(r) === "cautious") return `${k.stat} of ${k.n} comparable pairs ${k.stat === 1 ? "changes" : "change"} by ${FLOOR_INFO.rule_sigma}σ or more on photon noise alone and ${k.central ?? 0} still ${(k.central ?? 0) === 1 ? "does" : "do"} with the ${(FLOOR_INFO.central * 100).toFixed(1)}% calibration allowance, but none does with the cautious ${(FLOOR_INFO.conservative * 100).toFixed(0)}% allowance, so the change is not confirmed.`;
  const controlSigma = controlOutsideFloor(r)?.control_star?.significance;
  const offset = controlSigma == null ? "" : ` (${Math.abs(controlSigma).toFixed(1)}σ from no change, insufficient on its own to confirm a calibration shift)`;
  if (kind === "likely") return `${k.stat} of ${k.n} comparable pairs ${k.stat === 1 ? "changes" : "change"} by ${FLOOR_INFO.rule_sigma}σ or more on photon noise alone, but ${r.comparisons.some((c) => c.control_check === "outside_floor") ? "a comparison star in the same photos differs by more than the calibration floor" + offset : "no comparison star in these photos could check the calibration"}, so a calibration shift cannot be ruled out and the change is not confirmed.`;
  const tail = k.conservative != null ? `; ${k.conservative} of ${k.n} still ${k.conservative === 1 ? "does" : "do"} with the cautious ${(FLOOR_INFO.conservative * 100).toFixed(0)}% calibration allowance` : "";
  return `${k.stat} of ${k.n} comparable pairs ${k.stat === 1 ? "changes" : "change"} by ${FLOOR_INFO.rule_sigma}σ or more on photon noise alone${tail}.`;
}

/** A three-level "How sure are we" line made only from the counts the result already carries. */
export function bhText(r: Pick<Analysis, "comparisons">): string {
  const sig = r.comparisons.map((c) => c.significance_with_floor).filter((x): x is number => x != null && Number.isFinite(x));
  const k = ruleCounts(r);
  const main = (k.central ?? k.stat) > 0;
  return bhLine(sig, main);
}

/** The registry wording of the control-star caveat (claim rw_aur.control_deviation): the comparison star differs by about X% ± Y%, so a calibration shift cannot be ruled out. */
function likelyLevel(r: Pick<Analysis, "comparisons">): string {
  if (likelyBecause(r) === "cautious") return "Not confirmed, the change does not hold with the cautious calibration allowance";
  // A comparison star is named as a reason only when it really differs (outside its floor); 5% ± 10% is no difference.
  const cp = controlOutsideFloor(r);
  const how = cp?.control_star ? `a comparison star differs by about ${controlPercent(cp)}% ± ${controlErrorPercent(cp)}%` : "no comparison star could confirm the calibration";
  const significance = cp?.control_star?.significance;
  const note = significance == null ? "" : ` (${Math.abs(significance).toFixed(1)}σ from no change)`;
  if (!note) return `Not confirmed, ${how}, so a calibration shift cannot be ruled out`;
  return `Not confirmed, ${how}${note}. This comparison alone can neither confirm nor exclude a calibration shift.`;
}

// The "How sure are we" line, built from the counts the result already holds.
export function sureLine(r: Pick<Analysis, "comparisons">, single?: { total: number }): string {
  const k = ruleCounts(r);
  // For one picked pair the count is "5σ or more" / "below 5σ" for that pair; the star's own count stays the star's.
  const of = (n: number | null) => (n == null ? "not measured" : single ? (n > 0 ? `${FLOOR_INFO.rule_sigma}σ or more in this pair` : `below ${FLOOR_INFO.rule_sigma}σ in this pair`) : `${n} of ${k.n} pairs`);
  const level = k.n === 0 ? "Nothing to judge" : runVerdict(r) === "likely" ? likelyLevel(r) : withinAllowance(r) ? "No clear change, within the calibration allowance" : k.conservative != null && k.conservative > 0 ? "Fairly sure" : k.central != null && k.central > 0 ? "Somewhat sure" : k.stat > 0 ? "Not very sure" : "No change seen";
  return `How sure are we: ${level}. Photon noise only: ${of(k.stat)}. Central floor: ${of(k.central)}. Cautious floor: ${of(k.conservative)}.${single ? ` The star has ${single.total} comparable pairs in all.` : ""}`;
}

// Props of the result view.
interface Props {
  r: Analysis;
  name: string;
  /** The catalogue (SIMBAD) id of a searched star, shown in small text under the name the person typed. */
  official?: string;
  // The SIMBAD main identifier of a preset star (from its stored catalogue record); the SIMBAD link then opens that star by name, not a small cone around its position.
  simbadId?: string;
  /** Set when this is a live run on a star whose full analysis is stored: a labelled quick look that may differ from the stored verdict. */
  quickLook?: string;
  mode: Mode;
  pair: Pair | null;
  onPair: (p: Pair) => void;
  runTag: React.ReactNode;
  displayOnly: boolean;
  onNew: () => void;
  onScience: (anchor?: string) => void;
  onSimple: () => void;
  /** The clean link to this result (?star=<id> for a stored star, the position and detector otherwise). */
  shareUrl?: string;
  /** The stored star's id, when it is one (a caption that only applies to that star). */
  starId?: string;
}

// A line under the picture where the picture alone would mislead (WISE 0855 cannot be seen by eye).
const STAGE_NOTE: Record<string, string> = { wise0855: "Too faint to see by eye; measured anyway." };

/** The wavelength rule of the pair check: |Δλ| of at most this fraction of the narrower channel (backend/hipparchus/compare.py MAX_DLAMBDA_FRACTION; a test keeps the two equal). */
export const MAX_DLAMBDA_FRACTION = 0.5;

// The result page: compare stage, epoch timeline and side panel.
export default function ResultView({ r, name, official, simbadId, quickLook, mode, pair, onPair, runTag, displayOnly, onNew, onScience, onSimple, shareUrl, starId }: Props) {
  const moving = !!r.stored_example;
  const kind = displayOnly || moving ? null : runVerdict(r);
  const p = pair ?? headlinePair(r);
  const { pkind, pr } = pairView(r, p, kind);
  const title = moving ? movingHeadline(name, r.epochs.length) : displayOnly ? `${name}: images only` : resultTitle(name, kind!, p, kind === "likely" && likelyBecause(r) === "cautious");
  const badge = resultBadge(r);
  const [note, setNote] = useState("");
  const [shareNote, setShareNote] = useState("");
  const [pdfNote, setPdfNote] = useState("");
  // The server compiles the same report.tex that the LaTeX zip holds; when it cannot (no TeX, busy, too slow) it sends a plain sentence that we show.
  const downloadPdf = async () => {
    setPdfNote("Making the PDF…");
    try {
      const res = await fetch(`${API}/analysis/${r.analysis_id}/report.pdf`);
      if (!res.ok) { const j = await res.json().catch(() => null); setPdfNote(typo(String(j?.detail ?? "The PDF could not be made on this server. Use the LaTeX (.zip) under More formats."))); return; }
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a"); a.href = url; a.download = `hipparchus_${r.analysis_id}.pdf`; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000); setPdfNote("");
    } catch { setPdfNote("The PDF could not be reached. Use the LaTeX (.zip) under More formats."); }
  };
  const share = async () => {
    if (!shareUrl) return;
    try { await navigator.clipboard.writeText(shareUrl); setShareNote("Link copied."); }
    catch { setShareNote(`Your browser did not allow copying. The link is ${shareUrl}`); }
  };
  const ea = p ? r.epochs.find((e) => e.obs_id === p.a) : undefined, eb = p ? r.epochs.find((e) => e.obs_id === p.b) : undefined;
  // "Save this result" builds a one-page print view from what is already on screen. Nothing is computed or stored on the server.
  const saveInfo = (): SaveInfo => {
    const link = shareUrl ?? window.location.href;
    const base = p ? `${new URL(API, window.location.href).href.replace(/\/$/, "")}/analysis/${r.analysis_id}/pair/${p.pair_id}` : "";
    const answer = moving ? MOVING_SENTENCE : displayOnly ? "This star has photos only, so we report no change." : plainAnswer(name, pkind!, p, pr);
    const numbers: [string, string][] = [];
    if (p) {
      if (p.flux_ratio != null && kind !== "refused") numbers.push(["Brightness ratio (later / earlier)", ratioNoiseDominated(p.snr_a, p.snr_b) ? RATIO_NA : `×${f2(p.flux_ratio)} at ${f2(p.lambda_a_um)} µm, two photos ${Math.round(p.dt_days)} days apart`]);
      if (p.significance != null && kind !== "refused") numbers.push(["Statistical significance", `${p.significance.toFixed(1)}σ (threshold 5σ)${withinNoise(p, kind) ? (noiseKind({ significance: p.significance, significanceWithFloor: p.significance_with_floor, within: true, ruleSigma: FLOOR_INFO.rule_sigma }) === "allowance" ? ", clear on photon noise but within the calibration allowance, not a confirmed change" : ", within the noise") : ""}`]);
      if (p.control_star) numbers.push(["Control star", `ratio ${f2(p.control_star.ratio)}`]);
      const dmText = kind !== "refused" && !ratioNoiseDominated(p.snr_a, p.snr_b) ? deltaMagText(p.flux_ratio) : null;
      if (dmText) numbers.push(["Change in magnitude (later minus earlier)", dmText]);
      numbers.push(["Wavelength of the two photos", `${f2(p.lambda_a_um)} and ${f2(p.lambda_b_um)} µm`]);
    }
    numbers.push(["Photos", `${r.n_usable} usable of ${r.n_epochs}`]);
    const lc = document.querySelector('[data-testid="light-curve"] svg');
    return { name, title, answer, kindLabel: moving ? "Moving object" : displayOnly ? "Images only" : chipFor(kind!, kind === "likely" && likelyBecause(r) === "cautious").text, imageA: p ? `${base}/a.png` : undefined, imageB: p ? `${base}/b.png` : undefined,
      dateA: ea ? day(ea) : undefined, dateB: eb ? day(eb) : undefined, chartSvg: lc ? lc.outerHTML : undefined, numbers,
      source: photoSource(ea, eb), dois: [...new Set([ea, eb].map((e) => e?.provenance?.obs?.doi).filter((d): d is string => !!d))], link };
  };
  const savePdf = () => {
    const html = printHtml(saveInfo());
    const url = URL.createObjectURL(new Blob([html], { type: "text/html" }));
    const w = window.open(url, "_blank");
    if (!w) { setShareNote("Your browser blocked the new tab. Allow pop-ups for this page, then try again."); return; }
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  };
  const download = (kind2: "txt" | "csv") => {
    const i = saveInfo();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([kind2 === "txt" ? textFile(i) : csvFile(i)], { type: kind2 === "txt" ? "text/plain" : "text/csv" }));
    a.download = `hipparchus_${name.replace(/[^A-Za-z0-9]+/g, "_")}.${kind2}`; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  };
  return (
    <section className="result" aria-labelledby="result-h" data-testid="result-view">
      <p className={`result-badge ${badge.kind}`} data-testid="result-badge" data-kind={badge.kind}>{badge.text}</p>
      {kind && <ResultSummary r={r} kind={kind} />}
      <p className="eyebrow">{name.toUpperCase()} · {r.detector.replace("SPHEREx-", "SPHEREx ")}{p ? ` · ${f2(p.lambda_a_um)} ` : ""}{p && <span className="nu">µm</span>}</p>
      {official && official.replace(/^[*]\s*|^V\*\s*|^NAME\s*/i, "").toLowerCase() !== name.toLowerCase() && <p className="hint official-id" data-testid="official-id"><small>Catalogue name (SIMBAD): {official}</small></p>}
      {validPosition(r.ra, r.dec) && <p className="hint open-in" data-testid="open-in">Open this position in: <a href={simbadLink(r.ra, r.dec, simbadId)} target="_blank" rel="noopener noreferrer" data-testid="open-simbad">SIMBAD</a>{" · "}<a href={aladinUrl(r.ra, r.dec)} target="_blank" rel="noopener noreferrer" data-testid="open-aladin">Aladin Lite</a>{" · "}<a href={wiseviewUrl(r.ra, r.dec)} target="_blank" rel="noopener noreferrer" data-testid="open-wiseview">WiseView (WISE images)</a> <small>(opens in a new tab, on another site)</small></p>}
      {validPosition(r.ra, r.dec) && <p className="hint open-in-note" data-testid="open-in-note"><small>External tools; they may be offline.</small></p>}
      {quickLook && <p className="notice" role="note" data-testid="quick-look-note">{quickLook}</p>}
      <div className="result-head">
        <h2 id="result-h">{title}</h2>
        {kind && <Chip kind={kind} cautious={kind === "likely" && likelyBecause(r) === "cautious"} />}
        {mode === "science" && <span className="runline">{runTag}</span>}
        <button type="button" className="btn" onClick={onNew} data-testid="new-target">← All cases</button>
        {shareUrl && <button type="button" className="btn" onClick={share} data-testid="share-result">Share this result</button>}
        <button type="button" className="btn primary" onClick={savePdf} data-testid="save-result">⬇ Save this result</button>
        <button type="button" className="btn" onClick={() => void downloadPdf()} data-testid="download-pdf">Download PDF</button>
        <details className="more-formats" data-testid="more-formats"><summary>More formats</summary>
          <button type="button" className="linkish" onClick={() => download("txt")} data-testid="save-txt">Text (.txt)</button>{" · "}
          <button type="button" className="linkish" onClick={() => download("csv")} data-testid="save-csv">Table (.csv)</button>{" · "}
          <a href={`${API}/analysis/${r.analysis_id}/report.tex.zip`} data-testid="save-tex">LaTeX (.zip)</a>{" · "}
          <a href={`${API}/analysis/${r.analysis_id}/evidence.json`} target="_blank" rel="noreferrer" data-testid="save-json">Evidence (.json)</a>
        </details>
        <span className="hint" role="status" data-testid="share-result-note">{shareNote}</span>
        <span className="hint" role="status" data-testid="download-pdf-note">{pdfNote}</span>
        {/* One toggle per result: the plain answer, or every table and check (nothing is removed from the detailed view). */}
        {mode === "explore"
          ? <button type="button" className="btn" aria-expanded={false} onClick={() => onScience()} data-testid="to-science">Show details</button>
          : <button type="button" className="btn" aria-expanded={true} onClick={onSimple} data-testid="to-explore">Hide details</button>}
      </div>
      <div className="result-grid">
        <div className="result-main">
          {p ? <Stage r={r} p={p} ea={ea} eb={eb} explore={mode === "explore"} /> : <NoStage r={r} displayOnly={displayOnly} name={name} moving={moving} />}
          {starId && STAGE_NOTE[starId] && <p className="hint" data-testid="stage-caption">{STAGE_NOTE[starId]}</p>}
          <StageTimeline r={r} p={p} explore={mode === "explore"} onPick={(e) => {
            const mine = r.comparisons.filter((c) => c.a === e.obs_id || c.b === e.obs_id);
            if (mine.length === 0) { setNote(`${day(e)} has no valid pair with another photo. The Why not? view says why.`); return; }
            setNote("");
            const other = p ? (p.a === e.obs_id ? p.b : p.b === e.obs_id ? p.a : null) : null;
            const keep = other ? mine.find((c) => c.a === other || c.b === other) : undefined;
            onPair(keep ?? [...mine].sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0))[0]);
          }} />
          <p className="hint" role="status" data-testid="stage-note">{note}</p>
          {mode === "explore" && !displayOnly && kind && kind !== "refused" && <LightCurveCard r={r} p={p} kind={kind} name={name} />}
          {!displayOnly && kind && kind !== "refused" && <MagLightCurve r={r} p={p} name={name} />}
          {mode === "science" && !displayOnly && kind && kind !== "refused" && <DmLambda r={r} />}
        </div>
        <SidePanel name={name} r={r} p={p} kind={kind} mode={mode} displayOnly={displayOnly} onScience={onScience} starId={starId} />
      </div>
      {starId && MEANING[starId] && <WhatItMeans id={starId} />}
      <HowToRead />
      <LimitationsLink />
      {r.stored_result && <ReproduceResult id={r.stored_result.id} />}
      <DownloadData r={r} name={name} />
      {kind && <ShareImage input={{ name, word: wordFor(kind, kind === "likely" && likelyBecause(r) === "cautious"), ratio: ratioNoiseDominated(p?.snr_a, p?.snr_b) ? null : p?.flux_ratio ?? null, dmText: ratioNoiseDominated(p?.snr_a, p?.snr_b) ? null : deltaMagText(p?.flux_ratio), badge: badge.text, link: shareUrl ?? window.location.href, showNumber: kind === "changed" || kind === "likely" }} />}
    </section>
  );
}

/** "What does this mean?" for a stored star: two or three plain sentences; those with a source carry its number and the DOI link is listed below. */
function WhatItMeans({ id }: { id: string }) {
  const m = MEANING[id];
  return (
    <details className="what-it-means" data-testid="what-it-means">
      <summary>What does this mean?</summary>
      <ul>{m.lines.map((l) => <li key={l.text}>{l.text}{l.ref ? <sup> [{l.ref}]</sup> : null}</li>)}</ul>
      <ol className="hint">{m.refs.map((x) => <li key={x.id} value={Number(x.id)}>{x.cite}. <a href={`https://doi.org/${x.doi}`} target="_blank" rel="noreferrer">doi:{x.doi}</a></li>)}</ol>
    </details>
  );
}

// A refusal is a result, so it shows what was refused: the first and the last photo as the server draws them (the pixels we ignore in red, so the overloaded core is
// marked), and one plain sentence on why we say no. (This replaces the empty "There is no pair to show" box.)
/** True when every photo has its flagged pixels reported as saturated or overloaded (the message the pipeline wrote), so the plain reason is "too bright". */
export function tooBright(r: Pick<Analysis, "epochs" | "n_usable">): boolean {
  return r.n_usable === 0 && r.epochs.length > 0 && r.epochs.every((e) => e.issues.some((i) => i.code === "flagged_pixels" && /SATURAT|OVERFLOW|BLOOM/i.test(i.message)));
}
/** The reason on the result itself, in the owner's words, only when the pipeline's own flags say so. */
export const TOO_BRIGHT_LINE = "Too bright for SPHEREx: its pixels are overloaded, so SPHEREx cannot measure a change here.";
// One plain sentence on why no pair can be compared.
export function refusalSentence(r: Pick<Analysis, "n_epochs" | "n_usable">): string {
  return r.n_usable === 0
    ? `We say no: the pixels on the star are flagged as unusable (overloaded or otherwise bad) in all ${r.n_epochs} photos (red marks the pixels we ignore), so any comparison would measure the camera, not the star.`
    : `We say no: no two of the ${r.n_epochs} photos can be compared fairly, so any comparison would measure the camera, not the star.`;
}
// What the stage shows when there is no pair to compare.
function NoStage({ r, displayOnly, name, moving = false }: { r: Analysis; displayOnly: boolean; name: string; moving?: boolean }) {
  const eps = [...r.epochs].sort((a, b) => a.mjd - b.mjd);
  const pair = eps.length >= 2 ? [eps[0], eps[eps.length - 1]] : [];
  return (
    <div className="stage stage-empty" data-testid="stage-empty">
      {moving
        ? <p data-testid="moving-note">{MOVING_SENTENCE}</p>
        : displayOnly
        ? <p>This star is shown as photos only: we make no comparison.</p>
        : <>
          {pair.length === 2 && (
            <div className="thumbs refused-thumbs" data-testid="refused-thumbs">
              {pair.map((e, i) => (
                <figure key={e.obs_id}><img src={`${API}/analysis/${r.analysis_id}/epoch/${e.obs_id}.png`} width="288" height="288" alt={`${name} photo from ${day(e)}, the pixels we ignore in red`} /><figcaption>{i === 0 ? "First photo" : "Last photo"} · {day(e)}</figcaption></figure>
              ))}
            </div>
          )}
          {tooBright(r) && <p className="refusal-bright" data-testid="refusal-bright"><b>{TOO_BRIGHT_LINE}</b></p>}
          <p data-testid="refusal-why">{refusalSentence(r)}</p>
          <p className="hint" data-testid="refusal-legend">{IGNORED_LEGEND}</p>
        </>}
      {!moving && <p className="hint">{r.n_epochs} photos, {r.n_usable} usable.</p>}
    </div>
  );
}

// The stage: the two cutouts of the chosen pair on one grid and one brightness scale (the server's a.png and b.png), or their difference (diff.png, the same grid).
// The control is a real range input laid over the picture, so the keyboard and the pointer both work and a screen reader hears both epochs and wavelengths.
function Stage({ r, p, ea, eb, explore }: { r: Analysis; p: Pair; ea?: Epoch; eb?: Epoch; explore: boolean }) {
  const [mode, setMode] = useState<StageMode>("split");
  // The split line starts off the centre, where the star is, so the handle does not hide it.
  const [v, setV] = useState(30);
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
      {ea && eb && Number.isFinite(ea.bandwidth_um) && Number.isFinite(eb.bandwidth_um) && (
        <p className="hint" data-testid="pair-dlambda">Wavelength difference Δλ {Math.abs(p.lambda_a_um - p.lambda_b_um).toFixed(3)} µm, within the ±{(MAX_DLAMBDA_FRACTION * Math.min(ea.bandwidth_um, eb.bandwidth_um)).toFixed(3)} µm tolerance.</p>
      )}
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
      {!r.stored_example && <p className="hint" data-testid="timeline-count">{explore ? `${eps.length} photos · ${nUse} good enough to use · pick one to compare` : `${eps.length} epochs · ${nUse} usable · pick one to compare`}</p>}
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


/** The line for a pair inside the noise: "within the noise" only where photon noise itself is below the rule; otherwise the allowance sentence. */
function noiseLine(p: Pair, kind: ChipKind | null, explore: boolean): string | null {
  const nk = noiseKind({ significance: p.significance, significanceWithFloor: p.significance_with_floor, within: withinNoise(p, kind, FLOOR_INFO.rule_sigma), ruleSigma: FLOOR_INFO.rule_sigma });
  if (nk === null) return null;
  if (nk === "noise") return NOISE_LINE;
  return allowanceSentence({ significance: p.significance!, significanceWithFloor: p.significance_with_floor!, floorPercent: ((p.calibration_floor ?? FLOOR_INFO.central) * 100).toFixed(1), floorMagText: floorMag(p.calibration_floor ?? FLOOR_INFO.central) == null ? null : fmtSize(floorMag(p.calibration_floor ?? FLOOR_INFO.central)!) }, explore);
}

/** The words after the big ratio. A ratio that is within the noise is never worded as "fainter" or "brighter"; it says so. */
function bigNumUnit(p: Pair, kind: ChipKind | null): string {
  const d = Math.round(p.dt_days);
  // A ratio of two fluxes with S/N below 5 in either photo is mostly noise: say so (Judge Mode shows "n/a (S/N<5)" for it).
  if (ratioNoiseDominated(p.snr_a, p.snr_b)) return `between two photos ${d} ${d === 1 ? "day" : "days"} apart. ${RATIO_NOISE_SENTENCE}`;
  const nl = noiseLine(p, kind, false);
  return nl ? `between two photos ${d} ${d === 1 ? "day" : "days"} apart. ${nl}` : `${p.flux_ratio! >= 1 ? "brighter" : "fainter"} in ${d} d`;
}

// The side panel with the verdict, the numbers and the next steps for the chosen pair.
function SidePanel({ r, p, kind, mode, displayOnly, onScience, name, starId }: { starId?: string; name: string; r: Analysis; p: Pair | null; kind: ChipKind | null; mode: Mode; displayOnly: boolean; onScience: (anchor?: string) => void }) {
  const { pkind, pr, single } = pairView(r, p, kind);
  const moving = !!r.stored_example;
  const refused = Object.entries(r.refused_pairs).sort((a, b) => b[1] - a[1]);
  const possible = (r.n_epochs * (r.n_epochs - 1)) / 2;
  const k = ruleCounts(r);
  const evidence = `${API}/analysis/${r.analysis_id}/evidence.json`, tex = `${API}/analysis/${r.analysis_id}/report.tex.zip`;
  const num = p?.flux_ratio != null ? (ratioNoiseDominated(p.snr_a, p.snr_b) ? RATIO_NOISE_DOMINATED : `×${f2(p.flux_ratio)}`) : null;
  const neighbour = starId ? APERTURE_NEIGHBOUR[starId] : undefined;   // a field star the stored evidence puts inside the aperture
  return (
    <aside className="side card" aria-label="This pair" data-testid="side-panel" data-mode={mode}>
      <p className="eyebrow">{moving ? "Moving object" : displayOnly ? "Images only" : "This pair"}</p>
      {moving && <p className="plain-answer" data-testid="plain-answer">{MOVING_SENTENCE}</p>}
      {mode === "explore" && (
        <div className="plain-card" data-testid="plain-card">
          {!displayOnly && kind && <p className="plain-answer" data-testid="plain-answer">{plainAnswer(name, pkind!, p, pr)}</p>}
          {!displayOnly && kind && kind !== "refused" && p && <BeforeAfter p={p} kind={pkind} />}
          {!displayOnly && (pkind === "changed" || pkind === "likely") && p && p.flux_ratio != null && !ratioNoiseDominated(p.snr_a, p.snr_b) && simpleMagLine(`×${f2(p.flux_ratio)}`, deltaMagText(p.flux_ratio)) && <p className="hint" data-testid="plain-mag">{simpleMagLine(`×${f2(p.flux_ratio)}`, deltaMagText(p.flux_ratio))}</p>}
          {kind === "refused" && <p className="hint">{plainCount(r, kind)}</p>}
          {!displayOnly && scopeNote(r, kind) && <p className="hint" data-testid="scope-note">{scopeNote(r, kind)}</p>}
          {displayOnly && <p className="plain-answer">This star has photos only, so we report no change.</p>}
        </div>
      )}
      {mode === "science" && num && kind !== "refused" && <p className="big-num" data-testid="side-number">{num} <span className="unit">{bigNumUnit(p!, pkind)}</span></p>}
      {mode === "science" && kind !== "refused" && <MagLines p={p} />}
      {mode === "science" && kind && <p className="side-sentence" data-testid="side-sentence">{floorsInMag(explainSentence({ ...pr, n_epochs: r.n_epochs, n_usable: r.n_usable }, pkind!, single))}</p>}
      {neighbour && !displayOnly && <p className="hint" data-testid="aperture-neighbour">{neighbourSentence(name, neighbour)}</p>}
      {mode === "science" && displayOnly && <p className="side-sentence">This target has no pair comparison, so no brightness change is reported.</p>}
      {mode === "explore" && !displayOnly && kind && (
        <details className="meaning-d" data-testid="how-do-we-know">
          <summary>How do we know?</summary>
          {num && kind !== "refused" && <p className="big-num" data-testid="side-number">{num} <span className="unit">{bigNumUnit(p!, pkind)}</span></p>}
          {kind !== "refused" && <MagLines p={p} />}
          <p className="side-sentence" data-testid="side-sentence">{floorsInMag(explainSentence({ ...pr, n_epochs: r.n_epochs, n_usable: r.n_usable }, pkind!, single))}</p>
          {starId === "rw_aur" && p && kind !== "refused" && <p className="hint" data-testid="blend-note">SPHEREx does not separate RW Aur A and B; the measurement includes both. The two photos of this pair were taken {Math.round(p.dt_days)} days apart.</p>}
          {p && kind !== "refused" && <div data-testid="side-meaning">{meaningLines(p).map((t) => <p key={t}>{t}</p>)}</div>}
          <p className="hint"><a href={evidence} target="_blank" rel="noreferrer" data-testid="how-evidence">Open the evidence file</a> (new tab): the raw numbers behind this answer, as one JSON file. Every check and number is also under Show details.</p>
        </details>
      )}
      {mode === "science" && !moving && kind !== "refused" && <p className="hint" data-testid="sure-line"><Terms text={floorsInMag(sureLine(pr, single ? { total: r.comparisons.length } : undefined))} /></p>}
      {mode === "science" && !moving && kind !== "refused" && <p className="hint" data-testid="bh-line"><Terms text={floorsInMag(bhText(r))} /></p>}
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
              <tr><th scope="row"><Terms text={floorsInMag(`Central floor ${p.calibration_floor != null ? `${(p.calibration_floor * 100).toFixed(1)}%` : ""}`, [p.calibration_floor])} /></th><td className="mono">{f1(p.significance_with_floor)}σ</td><td className="mono">{k.central ?? "n/a"} / {k.n}</td></tr>
              <tr><th scope="row"><Terms text={floorsInMag(`Conservative floor ${p.calibration_floor_conservative != null ? `${(p.calibration_floor_conservative * 100).toFixed(0)}%` : ""}`, [p.calibration_floor_conservative])} /></th><td className="mono">{f1(p.significance_with_floor_conservative)}σ</td><td className="mono">{k.conservative ?? "n/a"} / {k.n}</td></tr>
            </tbody>
          </table>
          {splitText(p) && <p className="hint" data-testid="split-line"><Terms text={splitText(p) ?? ""} /></p>}
          <p><button type="button" className="btn" data-testid="pairs-csv" onClick={() => download(new Blob([pairsCsv(r.comparisons, name, new Date().toISOString())], { type: "text/csv" }), `hipparchus_pairs_${name.replace(/[^A-Za-z0-9]+/g, "_")}.csv`)}>Download the pair table (CSV)</button></p>
          <p className="hint" data-testid="floor-note">{FLOOR_INFO.note}{significantWithFloor(p) === null ? " No floor was applied to this run." : ""}</p>
        </>
      )}
      {mode === "science" && !moving && refused.length > 0 && (
        <div className="whynot-bars" data-testid="whynot-bars">
          <p className="eyebrow">Why not the other {Math.max(possible - k.n, 0).toLocaleString("en-US")} pairs?</p>
          {refused.map(([code, n]) => (
            <button key={code} type="button" className="bar" onClick={() => onScience("trust-h")} aria-label={`${words(code)}: ${n.toLocaleString("en-US")} pairs. Open the Why not? drawings.`}>
              <span>{words(code)} <span className="mono">{n.toLocaleString("en-US")}</span></span>
              <span className="bar-track"><span className="bar-fill" style={{ width: `${Math.min(100, (100 * n) / Math.max(possible, 1))}%` }} /></span>
            </button>
          ))}
          <p className="hint">A pair can carry more than one reason.</p>
        </div>
      )}
      <div className="side-actions">
        {mode === "explore" && !moving && refused.length > 0 && <button type="button" className="btn" onClick={() => onScience("trust-h")} data-testid="why-others">Why not the others?</button>}
        {mode === "science" && <><a className="btn" href={evidence} data-testid="stage-evidence">Evidence JSON</a><a className="btn" href={tex} data-testid="stage-latex">LaTeX report</a></>}
      </div>
      {(displayOnly || kind) && !moving && <ResultFeedback star={name} answer={displayOnly ? "This star has photos only, so we report no change." : plainAnswer(name, pkind!, p, pr)} />}
    </aside>
  );
}

/** The same change in magnitudes (display only): the change, its photon-noise error and the two floors; the absolute magnitudes where the pixel solid angle is known. The plain sentence above stays first. */
function MagLines({ p }: { p: Pair | null }) {
  const m = magLine(p), a = abLine(p);
  if (!m || ratioNoiseDominated(p?.snr_a, p?.snr_b)) return null;   // a noise-dominated ratio gets no magnitude difference either
  return <>
    <p className="hint" data-testid="mag-line"><Terms text={m} /></p>
    {a && <p className="hint" data-testid="ab-line">{a}</p>}
  </>;
}

/** Before and after as two bars on one scale, with the pair's own uncertainty on each bar and, when the difference is inside it, the plain line saying so
 *  (a result that is not significant never gets bars that look like a big change). */
function BeforeAfter({ p, kind }: { p: Pair; kind: ChipKind | null }) {
  const b = brightnessBarsWithError(p);
  if (!b) return null;
  const noise = withinNoise(p, kind, FLOOR_INFO.rule_sigma);
  const noteText = noiseLine(p, kind, true) ?? NOISE_LINE;
  const whisk = (v: number, e: number) => ({ left: `${Math.max(0, v - e)}%`, width: `${Math.max(0.5, Math.min(100, v + e) - Math.max(0, v - e))}%` });
  return (
    <div className={`ba${noise ? " noise" : ""}`} data-testid="before-after" role="img"
      aria-label={`Brightness before: ${Math.round(b.before)} out of 100, give or take ${Math.round(b.beforeErr)}. After: ${Math.round(b.after)} out of 100, give or take ${Math.round(b.afterErr)}.${noise ? ` ${noteText}` : ""}`}>
      <div className="ba-row"><span>Before</span><span className="ba-track"><span className="ba-fill before" style={{ width: `${b.before}%` }} /><span className="ba-err" data-testid="ba-err-before" style={whisk(b.before, b.beforeErr)} /></span></div>
      <div className="ba-row"><span>After</span><span className="ba-track"><span className="ba-fill after" style={{ width: `${b.after}%` }} /><span className="ba-err" data-testid="ba-err-after" style={whisk(b.after, b.afterErr)} /></span></div>
      <p className="hint ba-note" data-testid="ba-note">{noise ? noteText : "The thin line on each bar is the uncertainty."}</p>
    </div>
  );
}

/** "Brightness over time": the points the pairs already hold at the shown pair's wavelength, with their errors, the calibration allowance as a light band, and a text alternative. */
function LightCurveCard({ r, p, kind, name }: { r: Analysis; p: Pair | null; kind: ChipKind; name: string }) {
  const lc = useMemo(() => lightCurve(r.epochs, r.comparisons, p), [r, p]);
  if (!lc) return null;
  const mid = [...lc.points].map((q) => q.y).sort((a, b) => a - b)[Math.floor(lc.points.length / 2)];
  const band = lc.floor != null && mid !== 0 ? { lo: mid - Math.abs(mid) * lc.floor, hi: mid + Math.abs(mid) * lc.floor, label: floorsInMag(`Calibration allowance, ${(lc.floor * 100).toFixed(1)}% of the brightness`, [lc.floor]) } : undefined;
  const lam = lc.lamMax - lc.lamMin < 0.01 ? `${lc.lamMin.toFixed(2)} µm` : `${lc.lamMin.toFixed(2)} to ${lc.lamMax.toFixed(2)} µm`;
  const times = p?.flux_ratio != null ? (p.flux_ratio >= 1 ? p.flux_ratio : 1 / p.flux_ratio).toFixed(2) : "";
  const dir = p?.flux_ratio != null && p.flux_ratio >= 1 ? "brighter" : "fainter";
  // A likely change is never written as a plain "the change is": the comparison star differs, so a calibration shift cannot be ruled out and it is not confirmed.
  const change = ratioNoiseDominated(p?.snr_a, p?.snr_b) && (kind === "changed" || kind === "likely") ? "the ratio of its brightest pair is dominated by noise"
    : kind === "changed" && p?.flux_ratio != null ? `the change is ×${times} ${dir}`
    // A pair that fails the cautious floor is not called "likely"; the caption follows the chip and the headline.
    : kind === "likely" && p?.flux_ratio != null && likelyBecause(r) === "cautious" ? `×${times} ${dir} in this pair, not significant once the cautious calibration allowance is counted${p.significance_with_floor_conservative != null ? ` (${Math.abs(p.significance_with_floor_conservative).toFixed(1)}σ)` : ""}: not confirmed`
    : kind === "likely" && p?.flux_ratio != null ? `the likely change is ×${times} ${dir}, not confirmed`
    : "there is no clear change";
  const text = `${lc.points.length} measurements of ${name} from ${lc.first} to ${lc.last}, all at ${lam}; ${change}.`;
  return (
    <section className="lightcurve" data-testid="light-curve" aria-labelledby="lc-h">
      <h3 id="lc-h" className="cases-h">Brightness over time</h3>
      <SeriesChart id="chart-lightcurve" title="Brightness over time" yLabel="Brightness (MJy/sr summed over aperture pixels)" xLabel="Date" points={lc.points} selected={null} highlighted={[]} onSelect={() => {}}
        dateAxis readOnly band={band} text={text} note={band ? "The light band is the calibration allowance." : undefined} />
    </section>
  );
}
