// Pure helpers for the field of view and for the address of the page. No imports on purpose: the unit tests
// transpile this file alone (tests/urlstate.test.mjs).
//
// ======================= URL CONTRACT (the only description of it; there is no docs/*.md) =======================
// The page can be addressed, linked and embedded by its query string. Every parameter is optional and unknown keys are ignored (and kept when
// the page rewrites its own address). A link never throws and never starts an archive download by itself.
//
//   ra, dec      The position, as the form takes it: decimal degrees, or sexagesimal (RA with an h or as hh mm ss / hh:mm:ss is read as HOURS,
//                Dec is always degrees: 08h55m10.831s, -7d14m42.53s, -07:14:42.53). The text is put in the form unchanged and the server (/position, the
//                same parser as the form) reads it, so a bad value gives the same precise message as typing it. At most 64 characters, no control characters.
//   epoch, pm_ra, pm_dec
//                Optional: the decimal year of the position and its proper motion in mas/yr (pm_ra is mu_alpha cos delta). Same rules as the form.
//   detector     SPHEREx-D1 ... SPHEREx-D6 (default SPHEREx-D1).
//   fov          Field of view of the image series in arcmin, 2 to 12 in steps of 0.1 (default 3, the size of every stored cutout). Plain decimal text.
//                A value outside the rules is ignored (the default is used) and the page says why, with the words the server uses.
//   view         analysis (default) | sky | spectral | candidates. The #hash views keep working: when both are present the hash wins.
//   embed        1 (or true): compact layout for an <iframe>: no header and no judge links, same functionality. Anything else: normal layout.
//   autorun      0 (or false): never start anything on load. Absent: the rule below.
//   star         The id of a stored star (for example rw_aur, wise0855, barnard). It opens that star's stored result, the same one its card opens. This is the clean
//                link "Share this result" copies for a stored star. An id we do not store is reported and nothing starts.
//
// AUTO-RUN RULE (decided once, here). Only a link that carries ra and dec (or a star) can start work on load, never a bare page.
//   * RULE CHANGE: a position within PRESET_RADIUS_DEG of a stored preset, at that preset's detector (or with no detector in the link) and at
//     the default field, opens the stored result of that preset directly, on any server. No archive query is made. This comes before the rules below.
//   * Search lists (/observations) may start by themselves when the position is a stored preset OR the server is live.
//   * An analysis (/analyze) starts by itself only when ALL hold: the position and detector are a stored preset (exact decimal coordinates), the field is
//     the default, the view is the analysis view, and the server is stored-only (it can only read stored data). In live mode an analysis can download
//     cutouts, so it always waits for an explicit click on "2. Analyze epochs"; so does any position that is not a stored preset.
//   * A stored-only server with a position that is not a stored preset starts nothing: there is nothing stored to run, and the form shows what the
//     position means. autorun=0 turns all of this off. The page always states what it started and why not.
//
// "Copy link" builds the address from the form (ra, dec, detector, fov when not the default, epoch/pm when filled in, view when not the analysis view,
// embed=1 when embedded, autorun=0 when switched off). While the form changes the page rewrites its own query with history.replaceState (never pushState:
// the Back button is not touched) and leaves the #hash view and unknown keys alone.
// ==================================================================================================================

// The views the address can name, and the detectors it accepts.
export const VIEW_IDS = ["analysis", "sky", "spectral", "candidates"] as const;
export type ViewId = (typeof VIEW_IDS)[number];

export const DETECTOR_IDS = ["SPHEREx-D1", "SPHEREx-D2", "SPHEREx-D3", "SPHEREx-D4", "SPHEREx-D5", "SPHEREx-D6"] as const;
export const DEFAULT_DETECTOR = "SPHEREx-D1";

// The limits of the field of view; the server's /fov answer is the authority at run time (hipparchus/fov.py), this is what the page assumes until it arrives.
export interface FovLimitsLite { default_arcmin: number; min_arcmin: number; max_arcmin: number; step_arcmin: number }
export const FOV_LIMITS: FovLimitsLite = { default_arcmin: 3, min_arcmin: 2, max_arcmin: 12, step_arcmin: 0.1 };

/** How close a position has to be to a stored preset to be that preset (degrees; the radius the name search has always used: 0.6 arcmin, well inside the 3 arcmin cutout). */
export const PRESET_RADIUS_DEG = 0.01;
// Longest query, longest single value and longest field-of-view text accepted.
export const MAX_QUERY = 2000;
export const MAX_VALUE = 64;
export const MAX_FOV_TEXT = 16;

// Result of checking a typed field of view: the value in arcmin, or why it is refused.
export type FovCheck = { ok: true; arcmin: number; isDefault: boolean } | { ok: false; message: string };

// The same rules, in the same words, as hipparchus/fov.py:parse_fov (tests/fixtures/fov_cases.json is checked by both sides).
// Python's "{x:g}": six significant digits, no trailing zeros.
const g = (x: number): string => String(Number(x.toPrecision(6)));
const FOV_NUMBER = /^[+-]?([0-9]{1,6}(\.[0-9]{0,9})?|\.[0-9]{1,9})$/;
// Checks a typed field of view against the limits, with the same rules and wording as the server.
export function checkFov(raw: string, lim: FovLimitsLite = FOV_LIMITS): FovCheck {
  const text = String(raw ?? "").trim().replace(/,/g, ".");
  if (text.length > MAX_FOV_TEXT || !FOV_NUMBER.test(text)) {
    const shown = text.slice(0, MAX_FOV_TEXT) + (text.length > MAX_FOV_TEXT ? "…" : "");
    return { ok: false, message: `fov_arcmin “${shown}” is not a number of arcminutes (for example 3 or 6.5).` };
  }
  const x = Number(text);
  if (!Number.isFinite(x) || x < lim.min_arcmin || x > lim.max_arcmin) {
    return { ok: false, message: `fov_arcmin ${g(x)} is outside the accepted range ${g(lim.min_arcmin)} to ${g(lim.max_arcmin)} arcmin.` };
  }
  const steps = Math.round(x / lim.step_arcmin);
  if (Math.abs(x - steps * lim.step_arcmin) > 1e-9) return { ok: false, message: `fov_arcmin ${g(x)} must be a multiple of ${g(lim.step_arcmin)} arcmin.` };
  const arcmin = Math.round(steps * lim.step_arcmin * 10) / 10;
  return { ok: true, arcmin, isDefault: arcmin === lim.default_arcmin };
}

// What /analyze and /observations get: nothing for the default (the request it always was), fov_arcmin for any other valid value.
export function fovQuery(raw: string, lim: FovLimitsLite = FOV_LIMITS): Record<string, string> {
  const c = checkFov(raw, lim);
  return c.ok && !c.isDefault ? { fov_arcmin: String(c.arcmin) } : {};
}

// A field of view as text, and the notice shown under the control.
export const fmtArcmin = (x: number): string => `${Number(x.toFixed(1))} arcmin`;

export interface FovNotice { kind: "default" | "stored-only" | "live" | "error"; text: string }

// The sentence under the field-of-view control. It says what the choice costs and, on a server that cannot download, that a non-default field is unavailable.
export function fovNotice(raw: string, storedOnly: boolean, lim: FovLimitsLite = FOV_LIMITS): FovNotice {
  const c = checkFov(raw, lim);
  if (!c.ok) return { kind: "error", text: c.message };
  if (c.isDefault) return { kind: "default", text: `${fmtArcmin(lim.default_arcmin)} is the default and the size of every stored cutout.` };
  const ratio = `${Number(((c.arcmin / lim.default_arcmin) ** 2).toFixed(1))} times the pixels of the default`;
  if (storedOnly) {
    return { kind: "stored-only", text: `${fmtArcmin(c.arcmin)} needs a live archive request (${ratio}). This server is stored-only and holds cutouts only for the default ${lim.default_arcmin} arcmin: "2. Analyze epochs" will answer "unavailable" and nothing is downloaded. The archive search still works.` };
  }
  return { kind: "live", text: `${fmtArcmin(c.arcmin)}: cutouts of this size are downloaded from the archive when you analyse (${ratio}, so more data to transfer).` };
}

// ---------------------------------------------------------------- reading the address

// What the address says (each field null when absent), the problems found in it, and the result of reading it.
export interface UrlState {
  ra: string | null; dec: string | null; epoch: string | null; pmRa: string | null; pmDec: string | null;
  detector: string | null; fov: string | null; view: ViewId | null; embed: boolean; autorun: boolean; star: string | null;
}
export interface UrlIssue { key: string; message: string }
export interface UrlParse { state: UrlState; issues: UrlIssue[]; hasPosition: boolean }

// An address that says nothing; and the characters that are never accepted in a value.
export const EMPTY_URL_STATE: UrlState = { ra: null, dec: null, epoch: null, pmRa: null, pmDec: null, detector: null, fov: null, view: null, embed: false, autorun: true, star: null };

// eslint-disable-next-line no-control-regex
const CONTROL = /[\u0000-\u001f\u007f]/;

// Reads a query string (and the hash). It never throws: anything it cannot use becomes an issue and the field stays empty.
export function parseUrl(search: string, hash = ""): UrlParse {
  const state: UrlState = { ...EMPTY_URL_STATE };
  const issues: UrlIssue[] = [];
  try {
    if (search.length > MAX_QUERY) {
      return { state, issues: [{ key: "", message: `The link's query is ${search.length} characters long (limit ${MAX_QUERY}); all of it was ignored.` }], hasPosition: false };
    }
    const q = new URLSearchParams(search);
    const one = (key: string): string | null => {
      const all = q.getAll(key);
      if (all.length === 0) return null;
      if (all.length > 1) issues.push({ key, message: `The link gives ${key} ${all.length} times; the first value was used.` });
      return all[0].trim();
    };
    const text = (key: string): string | null => {
      const v = one(key);
      if (v === null || v === "") return null;
      if (v.length > MAX_VALUE) { issues.push({ key, message: `The link's ${key} is longer than ${MAX_VALUE} characters and was ignored.` }); return null; }
      if (CONTROL.test(v)) { issues.push({ key, message: `The link's ${key} contains control characters and was ignored.` }); return null; }
      return v;
    };
    state.ra = text("ra"); state.dec = text("dec");
    const star = text("star");
    if (star !== null) { if (/^[a-z0-9_]{1,40}$/i.test(star)) state.star = star; else issues.push({ key: "star", message: `The link's star “${star.slice(0, 20)}” is not a star id; it was ignored.` }); }
    state.epoch = text("epoch"); state.pmRa = text("pm_ra"); state.pmDec = text("pm_dec");
    if ((state.ra === null) !== (state.dec === null)) issues.push({ key: state.ra === null ? "ra" : "dec", message: `The link gives ${state.ra === null ? "dec but no ra" : "ra but no dec"}; only the one given was filled in.` });
    const det = one("detector");
    if (det) {
      if ((DETECTOR_IDS as readonly string[]).includes(det)) state.detector = det;
      else issues.push({ key: "detector", message: `The link's detector “${det.slice(0, MAX_VALUE)}” is not one of SPHEREx-D1 ... SPHEREx-D6; ${DEFAULT_DETECTOR} was kept.` });
    }
    const f = one("fov");
    if (f !== null && f !== "") {
      const c = checkFov(f);
      if (c.ok) state.fov = String(c.arcmin);
      else issues.push({ key: "fov", message: `${c.message} The default ${FOV_LIMITS.default_arcmin} arcmin was kept.` });
    }
    const v = one("view");
    if (v) {
      if ((VIEW_IDS as readonly string[]).includes(v)) state.view = v as ViewId;
      else issues.push({ key: "view", message: `The link's view “${v.slice(0, MAX_VALUE)}” is not one of ${VIEW_IDS.join(", ")}; the analysis view was kept.` });
    }
    const e = one("embed");
    if (e !== null && e !== "") {
      if (e === "1" || e.toLowerCase() === "true") state.embed = true;
      else if (e !== "0" && e.toLowerCase() !== "false") issues.push({ key: "embed", message: `The link's embed “${e.slice(0, MAX_VALUE)}” is not 1; the normal layout was kept.` });
    }
    const a = one("autorun");
    if (a !== null && (a === "0" || a.toLowerCase() === "false")) state.autorun = false;
    // The hash view keeps working and wins over the view parameter: it is what the tabs write.
    const fromHash = VIEW_IDS.find((id) => `#${id}` === hash);
    if (fromHash) state.view = fromHash;
  } catch (err) {
    issues.push({ key: "", message: `The link could not be read (${String((err as Error)?.message ?? err).slice(0, 80)}); it was ignored.` });
    return { state: { ...EMPTY_URL_STATE }, issues, hasPosition: false };
  }
  return { state, issues, hasPosition: state.ra !== null && state.dec !== null };
}

// ---------------------------------------------------------------- writing the address

// What the page writes into a link.
export interface ShareState { ra: string; dec: string; epoch: string; pmRa: string; pmDec: string; detector: string; fov: string; view: ViewId; embed: boolean; autorun: boolean; star?: string | null; example?: boolean }

// The query keys this page owns; every other key is left alone.
const OWN_KEYS = ["star", "ra", "dec", "detector", "fov", "epoch", "pm_ra", "pm_dec", "view", "embed", "autorun"] as const;

// The query for `s`, written over `current`: our keys are replaced or removed, every other key stays where it was. `view` goes into a link, not into the
// page's own address (the #hash keeps the view there).
export function buildSearch(current: string, s: ShareState, opts: { view: boolean }): string {
  let q: URLSearchParams;
  try { q = new URLSearchParams(current.length <= MAX_QUERY ? current : ""); } catch { q = new URLSearchParams(); }
  for (const k of OWN_KEYS) q.delete(k);
  q.delete("example");   // written below only for the stored example, never beside a star or a position
  const put = (k: string, v: string) => { const t = v.trim(); if (t && t.length <= MAX_VALUE && !CONTROL.test(t)) q.set(k, t); };
  const hasPosition = s.ra.trim() !== "" && s.dec.trim() !== "";
  // A shown stored star is named by its id alone, for every star (RW Aur too), instead of by a position.
  // The stored moving-object example is named by ?example=moving ALONE; it is never written together with star, ra, dec or detector.
  if (s.example) q.set("example", "moving");
  else if (s.star && /^[a-z0-9_]{1,40}$/i.test(s.star)) q.set("star", s.star);
  else { put("ra", s.ra); put("dec", s.dec); if (hasPosition) put("detector", s.detector); }
  const f = checkFov(s.fov);
  if (f.ok && !f.isDefault) q.set("fov", String(f.arcmin));
  put("epoch", s.epoch); put("pm_ra", s.pmRa); put("pm_dec", s.pmDec);
  if (opts.view && s.view !== "analysis") q.set("view", s.view);
  if (s.embed) q.set("embed", "1");
  if (!s.autorun) q.set("autorun", "0");
  const out = q.toString();
  return out ? `?${out}` : "";
}

// Full link to share, built from the form state.
export const shareLink = (base: string, s: ShareState): string => `${base}${buildSearch("", s, { view: true })}`;
/** The clean link of a stored star: only its id. */
export const starLink = (base: string, id: string): string => `${base}?star=${encodeURIComponent(id)}`;
/** The clean link of a result at a position: the position and the detector, nothing else. */
export const positionLink = (base: string, ra: number | string, dec: number | string, detector: string): string => `${base}?${new URLSearchParams({ ra: String(ra), dec: String(dec), detector }).toString()}`;

// ---------------------------------------------------------------- the auto-run rule

// A stored preset as the auto-run rule reads it, and the situation it decides on.
export interface PresetLite { ra: number; dec: number; detector: string; id?: string }
export interface AutorunContext {
  hasUrlPosition: boolean; autorun: boolean; view: ViewId; storedOnly: boolean;
  ra: string; dec: string; detector: string; fov: string; presets: PresetLite[];
  /** The detector the link itself carried (null: none). Absent: `detector` is taken as the link's. */
  linkDetector?: string | null;
}
// What to start on load: nothing, the archive search, the analysis, or a stored preset, with the reason to tell the visitor.
export interface AutorunPlan { run: "none" | "search" | "analyze" | "preset"; reason: string; presetId?: string }

// A plain decimal number, with an optional sign.
const PLAIN = /^[+-]?(\d+(\.\d*)?|\.\d+)$/;

/** The nearest stored preset within PRESET_RADIUS_DEG of a plain-number position at that preset's detector (any detector when the link names none). */
export function matchPreset(presets: PresetLite[], ra: string, dec: string, detector: string | null): PresetLite | null {
  if (!PLAIN.test(ra.trim()) || !PLAIN.test(dec.trim())) return null;
  const r = Number(ra), d = Number(dec);
  let best: PresetLite | null = null, bestD = Infinity;
  for (const t of presets) {
    if (detector !== null && t.detector !== detector) continue;
    const dd = Math.hypot((r - t.ra) * Math.cos((d * Math.PI) / 180), d - t.dec);
    if (dd <= PRESET_RADIUS_DEG && dd < bestD) { best = t; bestD = dd; }
  }
  return best;
}

// Applies the auto-run rule described at the top of this file.
export function autorunPlan(c: AutorunContext): AutorunPlan {
  if (!c.hasUrlPosition) return { run: "none", reason: "" };
  if (!c.autorun) return { run: "none", reason: "The link says autorun=0, so nothing was started." };
  if (c.view !== "analysis") return { run: "none", reason: "" };
  const f = checkFov(c.fov);
  if (!f.ok) return { run: "none", reason: "The field of view in the link is not usable, so nothing was started." };
  const hit = f.isDefault ? matchPreset(c.presets, c.ra, c.dec, c.linkDetector === undefined ? c.detector : c.linkDetector) : null;
  if (hit) return { run: "preset", presetId: hit.id, reason: "This position is a stored star, so its stored result was opened. Nothing was requested from the archive." };
  const plain = PLAIN.test(c.ra.trim()) && PLAIN.test(c.dec.trim());
  const atPreset = plain && c.presets.some((t) => Number(c.ra) === t.ra && Number(c.dec) === t.dec);
  const isPreset = atPreset && c.presets.some((t) => Number(c.ra) === t.ra && Number(c.dec) === t.dec && t.detector === c.detector);
  if (c.storedOnly) {
    if (isPreset && f.isDefault) return { run: "analyze", reason: "This is a stored preset on a stored-only server, so the analysis was started: it reads stored data only." };
    if (atPreset) return { run: "search", reason: f.isDefault ? "The archive search was started (a stored preset)." : "The archive search was started; an analysis at a non-default field needs a live archive request, so it waits for your click." };
    return { run: "none", reason: "This server is stored-only and the position is not a stored preset, so nothing was started: there is nothing stored to run. Check the position below." };
  }
  return { run: "search", reason: "The archive search was started. An analysis can download cutouts from the archive, so it starts only when you click \"2. Analyze epochs\"." };
}
