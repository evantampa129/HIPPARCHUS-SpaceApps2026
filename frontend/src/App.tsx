// HIPPARCHUS: Top-level page: wires the target form, analysis views and evidence panels together.
// Pipeline stage: Explain. Inputs: user input and /api responses. Outputs: the rendered page; no science is computed here.
const HowWrong = lazyIn(() => import("./HowWrong"));
const Fooled = lazyIn(() => import("./Fooled"));
const Classroom = lazyIn(() => import("./Classroom"));
const Found = lazyIn(() => import("./Found"));
const Method = lazyIn(() => import("./Method"));
const Story = lazyIn(() => import("./Story"));

import { RATIO_NA, ratioNoiseDominated } from "./noiseNote";
import { useChartWidth } from "./useChartWidth";
const ShiftStackPanel = lazyIn(() => import("./ShiftStackPanel"), true);
import { deltaMagText, fmtSize, floorMag, floorsInMag } from "./magnitude";
import { ANIMATION_HINT, ANIMATION_LABEL, animationError, animationUrl, type AnimationFormat } from "./animationDownload";
import { suggestedLabel, suggestedPairs } from "./suggestedPairs";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { API, Analysis, Compat, Epoch, EpochPixels, ExploreMeta, FovLimits, Observations, Pair, PairPixels, PositionResult, Resolved, Robustness, Target, UseOfficialCoordinates, get, observe } from "./api";
import { lazyIn } from "./lazyIn";
import { Chip } from "./Chip";
import Info from "./Info";
import type { View } from "./PixelViewer";
const PixelViewer = lazyIn(() => import("./PixelViewer"));
const SkyExplorer = lazyIn(() => import("./SkyExplorer"));
const SpectralExplorer = lazyIn(() => import("./SpectralExplorer"));
const CandidateExplorer = lazyIn(() => import("./CandidateExplorer"));
const EpochCompare = lazyIn(() => import("./EpochCompare"));
import { useCompat } from "./useCompat";
import ExposureLinks from "./ExposureLinks";
const TargetReport = lazyIn(() => import("./Reproduction").then((m) => ({ default: m.TargetReport })), true);
const MotionTrackPanel = lazyIn(() => import("./MotionTrack"));
const MotionFirst = lazyIn(() => import("./MotionFirst"));
const OpticalCheck = lazyIn(() => import("./OpticalCheck"));
const ExternalCheck = lazyIn(() => import("./ExternalCheck"));
const NeossatCard = lazyIn(() => import("./NeossatCard"));
const MoverSearch = lazyIn(() => import("./MoverSearch"));
import MoverOverlay from "./MoverOverlay";
import { MoversAnswer, moverExamplePath, moverExampleAnalysisPath, storedPresetAnalysisPath } from "./movers";
const DetectorCoadds = lazyIn(() => import("./DetectorCoadds"));
import GaiaOverlay from "./GaiaOverlay";
import { GaiaFrame, catwisePath, gaiaCaption, gaiaPath, overlayStatus, validGaia } from "./gaiaFrame";
import { maskNote } from "./maskNote";
import { STORY } from "./story";
import Term from "./Term";
const TrustMap = lazyIn(() => import("./TrustMap"));
import CaseCards from "./Home";
import FirstRun from "./FirstRun";
const JudgeTour = lazyIn(() => import("./JudgeTour"));
import { Gallery, HeroBlink, HowItWorks } from "./ExploreHome";
import { didYouMean, plainError } from "./plain";
// The result view is large and the first screen has no result: it is loaded a little after the page, and at once when a result is asked for.
const loadResultView = () => import("./ResultView");
const ResultView = lazyIn(loadResultView);
import { ruleCounts } from "./ruleCounts";
import { FeedbackLink, feedbackOn } from "./Feedback";
import { Mode, setMode, useMode } from "./mode";
import { TOUR_TARGET, resultMessage } from "./trustMap";
const OfflineDemo = lazyIn(() => import("./OfflineDemo"), true);
const Provenance = lazyIn(() => import("./Provenance"), true);
import { fovResultNote } from "./fovNote";
import PositionNotice, { FovControl, OfficialTargetsPanel, usePosition } from "./PositionNotice";
import { EMPTY_INPUTS, PositionInputs, archiveCoords, blockingWarnings, officialInputs, positionParams } from "./position";
import { parseTypedPosition } from "./typedPosition";
import SkyPlayer, { type FilmTool } from "./SkyPlayer";
import { StoredCard } from "./StoredCard";
import { StoredAnalysis, liveTargetNote, quickLookNote, storedAt } from "./storedMatch";
import Logo from "./Logos";
import { cancelNoteFor, CANCEL_HONEST, CANCEL_NO_RUN } from "./cancelRules";
import { idsToPrefetch, mayPrefetch, startPrefetch, takeWarm, warmFromLink, warmNow, stopWarmUp } from "./prefetch";
import { flushSync } from "react-dom";
import ancientPm from "./ancientPm.json";
import planetxMap from "./assets/planetx_sensitivity_map.webp";
import "./hero.css";
import "./journey.css";
import whyIBuilt from "./whyIBuilt.json";
import CrossfadeImage from "./CrossfadeImage";
import { SPEEDS, fadeMs, frameDelay, speedLabel } from "./player";
import { Theme, applyTheme, loadTheme, otherTheme, toggleLabel } from "./theme";
import SeriesChart from "./SeriesChart";
import { beeswarm, fluxSeries, wavelengthSeries } from "./series";
import { Progress, newProgressId, progressFraction, progressText } from "./progress";
import { ProgressTrail } from "./ProgressTrail";
import { ApiError } from "./api";
import { Motion, motionForCentre } from "./handoff";
import { FluxUnit, fmtFlux, inUnit, unitLabel, unitShort } from "./units";
import { controlCell, controlLine, floorLine, meaningLines, nullTestText, verdictLine } from "./calibration";
import { PRIVACY_NOTE, PRIVACY_SUMMARY } from "./privacy";
import { APERTURE_PIXELS, CUTOUT_PIXELS, PAIR_GAP_DAYS, assess, days, relativeBrightness } from "./feasibility";
import TargetChecks from "./TargetChecks";
import { CHALLENGE_NOT_FOUND, CHALLENGE_PARAPHRASE, CHALLENGE_ROWS, CHALLENGE_TITLE, CHALLENGE_URL } from "./challenge";
import { Capacity, describeCapacity } from "./capacity";
import { RunStillFinishing } from "./RunStillFinishing";
import { FINISH_WAIT_SECONDS } from "./stillFinishing";
import { describeRun, runInfo, type RunInfo } from "./runTag";
import { STORED_LIST_WAIT_MS, settledWithin } from "./raceTimeout";
import { retrySeconds, secondsLeft, waitText, withoutWait } from "./rateWait";
import { typo, words } from "./typography";
import { capNotice, stabilityLabel, stabilityNote } from "./epochCap";
import { FOV_LIMITS, PRESET_RADIUS_DEG, ViewId, autorunPlan, buildSearch, checkFov, fmtArcmin, fovQuery, matchPreset, parseUrl, positionLink, shareLink, starLink } from "./urlstate";
import { VideoModal } from "./VideoModal";
import { bestDetector, nameSearchPlan } from "./plain";
import MotionOverlay, { MotionNotice } from "./MotionOverlay";
import FrameCompass from "./FrameCompass";
import { FORM_MOTION_CHECKBOX, STORED_MOTION_CHECKBOX, formMotion, nearStored, storedMotion, type FormMotion } from "./formMotion";
import { CITATION_FAILED, CITATION_LABEL, citationText } from "./citation";
import { PLAYER_KEYS_HINT, playerKey, type PlayerKey } from "./playerKeys";
import type { FrameGeometry } from "./frameCompass";
import { overlaysPath } from "./overlays";
import { DisabledPanel, EvidenceNotice, FlagExplainer, useFlagGlossary, useMotion } from "./TargetEvidence";
import { PLAY_ALL_LABEL, PLAY_USABLE_LABEL, SHOW_FLAGGED_LABEL, canPlay, disabledReason, epochDetector, epochStatusText, evidencePresetAt, frameCaption, frameDate, hasFlagged, isDisplayOnly, keepsPlaying, playbackEpochs, stepEpoch, FLAGGED_BANNER } from "./targetEvidence";

// Plain-language meaning of every refusal code the backend can return. We show
// it next to the counts, so a refusal is an explanation and not just a number.
const REFUSAL_TEXT: Record<string, string> = {
  wavelength_mismatch:
    "The star fell at a different wavelength in each visit. SPHEREx's filters change wavelength across the detector, so a brightness difference could just be the star's spectrum.",
  flagged_pixels:
    "Pixels on the star are flagged by the SPHEREx pipeline (saturation, persistence, cosmic rays...). Their values cannot be trusted.",
  off_edge: "The star sits too close to the edge of the image to measure it.",
  nan_pixels: "Some pixels on the star have no data.",
  bad_variance: "The noise estimate on the star is missing, so no significance can be computed.",
  bad_wavelength: "The wavelength lookup at the star returned a non-physical value.",
  different_detector: "The two images come from different detectors, which cover different wavelengths.",
  target_moved: "The target moved too far between the two exposures (its proper motion), so aligning them on the sky as for a static source would measure the wrong place.",
};

const DETECTORS = ["SPHEREx-D1", "SPHEREx-D2", "SPHEREx-D3", "SPHEREx-D4", "SPHEREx-D5", "SPHEREx-D6"];

// The several views of the page. We keep the choice in the URL hash, so a view can be linked to.
const VIEWS = [
  { id: "analysis", label: "Analysis" },
  { id: "sky", label: "All-Sky Explorer" },
  { id: "spectral", label: "Spectral Explorer" },
  { id: "candidates", label: "Candidates" },
] as const;
// Every inner page has its own address, so it can be linked, shared and left with the browser's Back button.
type Page = "wrong" | "method" | "about" | "story" | "tour" | "privacy" | "fooled" | "classroom" | "found";
const PAGE_HASH: Record<Page, string> = { wrong: "#wrong", method: "#method", about: "#about", story: "#story-rw_aur", tour: "#tour", privacy: "#privacy", fooled: "#false-discovery", classroom: "#classroom", found: "#found" };
// Reads which inner page the address hash names, or null for the front door.
const pageFromHash = (h: string): Page | null => ((Object.keys(PAGE_HASH) as Page[]).find((k) => PAGE_HASH[k] === h) ?? null);
// Reads which top-level view (Explore or Tools) the address hash names; Analysis is the default.
const viewFromHash = (): ViewId => (VIEWS.find((v) => `#${v.id}` === window.location.hash)?.id ?? "analysis");
const REPO_URL = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026";
const JUDGE_MODE = "https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/";
// The film and the two PDFs are the files Judge Mode serves (the PDFs are copies of the committed ones, made by backend/scripts/make_judge_site.py).
const FILM = `${JUDGE_MODE}media/hipparchus_demo_30s.mp4`;
const CLASSROOM_PDF = `${JUDGE_MODE}classroom.pdf`;
const REPORT_PDF = `${JUDGE_MODE}report.pdf`, SLIDES_PDF = `${JUDGE_MODE}slides.pdf`;

// Formats a number to fixed decimals, or "n/a" when it is missing.
const fmt = (x: number | null | undefined, d = 2) => (x == null || !isFinite(x) ? "n/a" : x.toFixed(d));

// The Analysis-form position as numbers for the All-Sky map; null while the fields are empty or not numeric.
function formPosition(ra: string, dec: string): { ra: number; dec: number } | null {
  const r = Number(ra), d = Number(dec);
  return ra.trim() && dec.trim() && Number.isFinite(r) && Number.isFinite(d) && Math.abs(d) <= 90 ? { ra: r, dec: d } : null;
}

// The whole page: owns the run state, the address history and the choice between Explore and Tools.
export default function App() {
  const [targets, setTargets] = useState<Target[]>([]);
  const [targetsReady, setTargetsReady] = useState(false);

  // The address of the page can carry the form (see the URL contract in urlstate.ts). Read once, at load; it never throws.
  const [fromUrl] = useState(() => parseUrl(window.location.search, window.location.hash));
  const u = fromUrl.state;
  const [ra, setRa] = useState(u.ra ?? "76.956");
  const [dec, setDec] = useState(u.dec ?? "30.401");
  const [detector, setDetector] = useState(u.detector ?? "SPHEREx-D1");
  // Optional epoch and proper motion (collapsed by default), and the request we hold back when the target would be outside the cutout.
  const [epoch, setEpoch] = useState(u.epoch ?? "");
  const [pmRa, setPmRa] = useState(u.pmRa ?? "");
  const [pmDec, setPmDec] = useState(u.pmDec ?? "");
  const [advOpen, setAdvOpen] = useState(!!(u.epoch || u.pmRa || u.pmDec));
  const [held, setHeld] = useState<"search" | "analyze" | null>(null);
  // Field of view of the image series. The limits come from the server (/fov); until they arrive, or on a server without that route, we use the
  // defaults and, without the route, we do not offer the choice (an old server would ignore the parameter and answer at 3 arcmin without saying so).
  const [fov, setFov] = useState(u.fov ?? String(FOV_LIMITS.default_arcmin));
  const [limits, setLimits] = useState<FovLimits | null>(null);
  const [limitsState, setLimitsState] = useState<"loading" | "ok" | "missing">("loading");
  const lim = limits ?? FOV_LIMITS;
  const fovParams = limitsState === "ok" ? fovQuery(fov, lim) : {};
  const embed = u.embed;
  const [autoNote, setAutoNote] = useState("");
  const [typedNote, setTypedNote] = useState<string | null>(null);   // a position typed in the name box is said to be a position, not a name
  // A searched position that lies within 10 arcsec of a star whose result this server stores: the visitor may open the stored result instead of the live run.
  const [storedOffer, setStoredOffer] = useState<{ t: Target; epochs: number } | null>(null);
  const [storedOfferNote, setStoredOfferNote] = useState<string | null>(null);
  // A link (?star=) that names a preset this server has no stored result for does not start a live run by itself: it shows what the star is and a button.
  const [liveOffer, setLiveOffer] = useState<Target | null>(null);
  // A position typed in the name box that is not a stored star is not run at once; the card offers the live run and waits for the click.
  const [positionOffer, setPositionOffer] = useState<{ at: Resolved; name: string; exact?: { ra: string; dec: string } } | null>(null);
  const [cancelNote, setCancelNote] = useState<string | null>(null);
  const [cancelUntil, setCancelUntil] = useState<number | null>(null);   // when the server did not confirm the stop, the run is still finishing: one countdown
  const inputs: PositionInputs = { ra, dec, epoch, pmRa, pmDec };
  const position = usePosition(inputs, fovParams);
  const [obs, setObs] = useState<Observations | null>(null);
  const [res, setRes] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [theme, setTheme] = useState<Theme>(loadTheme);
  const mode: Mode = useMode();
  const science = mode === "science";
  // "Show details" opens the full tables under this one result only. It never switches the app to Tools and is never remembered.
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [movers, setMovers] = useState<MoversAnswer | null>(null);
  const [seriesOpen, setSeriesOpen] = useState(false);   // Explore: the image series (player, blink, add/subtract, motion track) opens with one click
  // The name the visitor searched for, kept with the position it resolved to, so the result keeps the name in its heading and sentences.
  const [searched, setSearched] = useState<{ name: string; ra: number; dec: number; official?: string } | null>(null);
  const showSci = science || detailsOpen;
  const [story, setStory] = useState(() => pageFromHash(window.location.hash) === "story");   // the RW Aur story
  const [method, setMethod] = useState(() => pageFromHash(window.location.hash) === "method");   // "Method in one page"
  const [wrong, setWrong] = useState(() => pageFromHash(window.location.hash) === "wrong");   // "How we can be wrong" page
  const [about, setAbout] = useState(() => pageFromHash(window.location.hash) === "about");
  const [privacy, setPrivacy] = useState(() => pageFromHash(window.location.hash) === "privacy");   // "About the name" page (Explore); in Tools it is inline
  const [fooled, setFooled] = useState(() => pageFromHash(window.location.hash) === "fooled");
  const [found, setFound] = useState(() => pageFromHash(window.location.hash) === "found");
  const [classroom, setClassroom] = useState(() => pageFromHash(window.location.hash) === "classroom");
  const [tourOpen, setTourOpen] = useState(false);
  const [film, setFilm] = useState(false);   // the in-app video window
  const filmOpener = useRef<HTMLElement | null>(null);
  const openFilm = (e: React.MouseEvent<HTMLElement>) => { e.preventDefault(); filmOpener.current = e.currentTarget; setFilm(true); };
  const [foundAt, setFoundAt] = useState<{ ra: string; dec: string } | null>(null);   // the position the last archive search was for
  const [judgeTour, setJudgeTour] = useState(() => pageFromHash(window.location.hash) === "tour");
  const [edited, setEdited] = useState(false);   // Explore shows the "Read as ..." lines only for a position the visitor typed (or when there is a warning)
  const [fluxUnit, setFluxUnit] = useState<FluxUnit>("native");  // the unit of the aperture sums of the pairs
  const [tourStep, setTourStep] = useState<number | null>(null);  // the step of the first-visit tour, which marks the part of the page it is about
  const [hoverEpochs, setHoverEpochs] = useState<string[]>([]);  // the two exposures of the trust-map square under the pointer
  const [error, setError] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);   // the server's machine-readable cause, when it sent one
  const [capacity, setCapacity] = useState<Capacity | null>(null);   // which limit the last refusal was, when it resets, what still works
  const [waitUntil, setWaitUntil] = useState<number | null>(null);  // clock time at which the server will accept a live analysis again (after an HTTP 429)
  const [epochSel, setEpochSel] = useState<string | null>(null);
  const [pairSel, setPairSel] = useState<Pair | null>(null);
  const [view, setView] = useState<ViewId>(u.view ?? "analysis");
  const [meta, setMeta] = useState<ExploreMeta | null>(null);
  // Stars with a stored analysis but no preset (WASP-18, WASP-12): a search that lands on one opens the stored answer first; the live run is a "Quick look".
  const [storedList, setStoredList] = useState<{ items: StoredAnalysis[]; match_arcsec: number }>({ items: [], match_arcsec: 10 });
  const [storedHit, setStoredHit] = useState<{ s: StoredAnalysis; quick: () => void } | null>(null);
  const [frame, setFrame] = useState(26); // D2 channel 10, ~1.32 µm: a bright, clean frame to start on
  // Which other epochs may be compared with the selected one (the backend decides, see EpochCompare).
  const compat = useCompat(res, epochSel);
  const request = useRef<AbortController | null>(null);
  const autoran = useRef(false);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);

  useEffect(() => { if (!error) setCapacity(null); }, [error]);
  useEffect(() => { setSeriesOpen(false); }, [res?.analysis_id]);
  // The stored known-asteroid example of "Find moving objects": it opens the stored field in the player and draws the matched track on its frames.
  const pendingExample = useRef<MoversAnswer | null>(null);
  const [exampleNote, setExampleNote] = useState<string | null>(null);
  useEffect(() => {
    const ex = pendingExample.current;
    const atExample = (a: MoversAnswer | null) => !!a && !!res && a.ra != null && Math.abs(res.ra - a.ra) < 1e-3 && Math.abs(res.dec - (a.dec ?? 0)) < 1e-3;
    if (ex && atExample(ex)) { pendingExample.current = null; setMovers(ex); setSeriesOpen(true); return; }
    setMovers((m) => (m?.example && !atExample(m) ? null : m));
  }, [res?.analysis_id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const on = () => setView(viewFromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const go = useCallback((v: ViewId) => {
    setView(v);
    // The #hash is the live view. A `view` parameter of the link would contradict it after the first tab change, so it goes; the rest of the query stays.
    const q = new URLSearchParams(window.location.search);
    q.delete("view");
    const search = q.toString() ? `?${q}` : "";
    const next = window.location.pathname + search + (v === "analysis" ? "" : `#${v}`);
    if (next !== location.pathname + location.search + location.hash) history.pushState(null, "", next);
  }, []);
  // Tabs follow the WAI-ARIA pattern: arrow keys move between them, Home/End jump.
  const onTabKey = (e: React.KeyboardEvent, i: number) => {
    const n = VIEWS.length;
    const j = e.key === "ArrowRight" ? (i + 1) % n : e.key === "ArrowLeft" ? (i + n - 1) % n : e.key === "Home" ? 0 : e.key === "End" ? n - 1 : -1;
    if (j < 0) return;
    e.preventDefault(); go(VIEWS[j].id); tabs.current[j]?.focus();
  };

  // We take the presets from the backend, so the list and its explanations live in one place.
  // A link to one of the three stored stars asks for its stored result first, in parallel with the target list and the server limits below.
  useEffect(() => {
    const star = warmFromLink(u.star, u.autorun, embed);
    if (star && mayPrefetch((navigator as unknown as { connection?: { saveData?: boolean; effectiveType?: string } }).connection)) warmNow(star);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  // A typed position can arrive before the target list has (a stored star is then not recognised): openPosition waits for it, 5 s at most, and reads the list from the ref.
  const targetsLatest = useRef<Target[] | null>(null);
  const targetsLoaded = useRef<Promise<unknown>>(Promise.resolve());
  useEffect(() => {
    targetsLoaded.current = get<Target[]>("/targets", {}).then((t) => { targetsLatest.current = t; setTargets(t); }).catch(() => setTargets([])).finally(() => setTargetsReady(true));
  }, []);
  useEffect(() => { get<FovLimits>("/fov", {}).then((l) => { setLimits(l); setLimitsState("ok"); }).catch(() => setLimitsState("missing")); }, []);
  useEffect(() => { get<ExploreMeta>("/explore/meta", {}).then(setMeta).catch(() => setMeta(null)); }, []);
  // The list of stored analyses is asked once at load. A position typed before it has arrived waits for it (listReady), so the stored answer is never missed for being quick.
  const listLatest = useRef<{ items: StoredAnalysis[]; match_arcsec: number } | null>(null);
  const listReady = useRef<Promise<unknown>>(Promise.resolve());
  useEffect(() => {
    listReady.current = get<{ items: StoredAnalysis[]; match_arcsec: number }>("/explore/stored", {}).then((l) => { listLatest.current = l; setStoredList(l); }).catch(() => undefined);
  }, []);

  // The stability report exists only for the presets (it is precomputed).
  const preset = targets.find((t) => String(t.ra) === ra && String(t.dec) === dec && t.detector === detector);
  // The stored star the RESULT sits on: the form text when it matches exactly, else the result's own position and detector (a name search, a link or a typed
  // position that falls on the star). Tying this to the form text made the stored stability run vanish ("no stored stability run").
  const quickLook = res && !res.target_evidence ? (() => {
    const sa = storedAt(storedList.items, res.ra, res.dec, storedList.match_arcsec);
    if (sa) return quickLookNote(sa);
    // A live preset (Epsilon Indi B, R Draconis) whose stored evidence gives a verdict of its own: say what it is next to the live verdict, with the real n and N of this run.
    const lt = res.stored_result ? undefined : targets.find((t) => t.live && t.stored_verdict && t.detector === res.detector && Math.hypot((res.ra - t.ra) * Math.cos((res.dec * Math.PI) / 180), res.dec - t.dec) <= PRESET_RADIUS_DEG);
    return lt ? liveTargetNote(lt.name, lt.stored_verdict!.verdict, lt.id) : undefined;
  })() : undefined;
  const storedPreset = preset ?? (res ? targets.find((t) => t.detector === res.detector && Math.hypot((res.ra - t.ra) * Math.cos((res.dec * Math.PI) / 180), res.dec - t.dec) <= PRESET_RADIUS_DEG) : undefined);
  const evidenceAnalysis = res?.target_evidence !== undefined;

  useEffect(() => () => { request.current?.abort(); autoran.current = false; }, []);

  const cancelRequest = () => {
    request.current?.abort();
    request.current = null;
    setBusy(null);
    setProgress(null);
  };

  // Show one inner page (or none). The address does the navigating; this only follows it.
  const showPage = (p: Page | null) => {
    setAbout(p === "about"); setWrong(p === "wrong"); setMethod(p === "method"); setStory(p === "story"); setJudgeTour(p === "tour"); setPrivacy(p === "privacy"); setFooled(p === "fooled"); setClassroom(p === "classroom"); setFound(p === "found");
    if (p) { cancelRequest(); setRes(null); setObs(null); setError(null); setMode("explore"); setView("analysis"); window.scrollTo({ top: 0 }); }
  };
  // Leaving a page puts the plain address back as a new history entry, so Back returns to the page that was left.
  const closePage = () => { history.pushState(null, "", window.location.pathname + window.location.search); showPage(null); };
  useEffect(() => {
    const on = () => showPage(pageFromHash(window.location.hash));
    // A plain click on a link to an inner page shows the page first and then puts its address in the history, so the address never names a page that is not yet on screen.
    // (Back, Forward, a typed address and a modified click still go through "hashchange".)
    const onClick = (e: MouseEvent) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const a = (e.target as Element | null)?.closest?.("a[href^='#']") as HTMLAnchorElement | null;
      if (!a || (a.target && a.target !== "_self")) return;
      const h = a.getAttribute("href") ?? "";
      const pg = pageFromHash(h);
      if (!pg) return;
      if (window.location.hash === h) {
        e.preventDefault();
        const heading = document.querySelector<HTMLElement>("main h2, main h1");
        if (heading) {
          heading.tabIndex = -1;
          heading.focus({ preventScroll: true });
        }
        window.scrollTo({ top: 0, behavior: "instant" });
        return;
      }
      e.preventDefault();
      flushSync(() => showPage(pg));
      history.pushState(null, "", window.location.pathname + window.location.search + h);
    };
    window.addEventListener("hashchange", on);
    document.addEventListener("click", onClick);
    return () => { window.removeEventListener("hashchange", on); document.removeEventListener("click", onClick); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const pick = (t: Target) => {
    cancelRequest();
    setRa(String(t.ra)); setDec(String(t.dec)); setDetector(t.detector);
    setEpoch(""); setPmRa(""); setPmDec(""); setHeld(null);
    setObs(null); setRes(null); setPairSel(null); setEpochSel(null); setError(null);
  };

  const startRequest = () => {
    stopWarmUp();   // the idle warm-up of stored results never runs once the visitor has started anything
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    return controller.signal;
  };

  const search = async (pos?: { ra: string; dec: string }) => {
    const signal = startRequest();
    setBusy("Asking the IRSA archive which SPHEREx exposures cover this position..."); setError(null);
    setObs(null); setRes(null); setPairSel(null); setEpochSel(null); setFoundAt(pos ?? { ra, dec });
    try {
      const result = await get<Observations>("/observations", { ...(pos ?? { ra, dec }), ...fovParams }, signal);
      if (!signal.aborted) setObs(result);
    } catch (e) { if (!signal.aborted) { setError(String((e as Error).message)); setErrorCode(e instanceof ApiError ? e.code : null); setCapacity(capacityOf(e)); } }
    finally { if (!signal.aborted) setBusy(null); }
  };

  const openMoverExample = async (push = true) => {
    setExampleNote(null);
    try {
      // Both answers come from the stored files of this server. Nothing on the page changes until both have arrived: if the stored example is not there, the button only says so.
      const ex = await get<MoversAnswer>(moverExamplePath, {});
      if (ex.status !== "ok" || ex.ra == null || ex.dec == null || !ex.detector) { setExampleNote(ex.reason ?? "The example is not available on this server."); return; }
      const r = await get<Analysis>(moverExampleAnalysisPath, {});
      if (!r.stored_example || r.epochs.length !== ex.n_frames) { setExampleNote("The stored example is not available on this server, so nothing was opened."); return; }
      startRequest();   // ends any request still running: the example replaces what is on screen
      setAutoNote(""); setStoredOffer(null); setStoredOfferNote(null); setLiveOffer(null); setPositionOffer(null); setCancelNote(null);   // no note of the earlier result stays above the example
      // Opening the example is a step in the history, like opening a star, so Back returns to the result before it instead of leaving the app.
      // The step has its own query value (?example=moving), so Forward after Back can find it again and reopen the example instead of the home page.
      if (push) { const q = new URLSearchParams(window.location.search); for (const k of ["star", "ra", "dec", "detector"]) q.delete(k); q.set("example", "moving");
        const next = `${window.location.pathname}?${q.toString()}`; if (next !== window.location.pathname + window.location.search) history.pushState(null, "", next); }
      pendingExample.current = ex;
      // The form moves to the example too, so no other target's name (or ?star=) is left on a result that is not that target's.
      setRa(String(ex.ra)); setDec(String(ex.dec)); setDetector(ex.detector); setEpoch(""); setPmRa(""); setPmDec(""); setHeld(null);
      setSearched(null); setObs(null); setError(null); setWaitUntil(null); setBusy(null); setProgress(null); setEpochSel(null);
      setRes(r);
      setPairSel([...r.comparisons].sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0))[0] ?? null);
    } catch (e) { setExampleNote(`The example could not be opened: ${String((e as Error).message)}`); }
  };
  // The stored result of a preset star: read from the stored files of this server only (nothing is requested from the archive). The page changes only if it is found.
  const openStoredResult = async (t: Target, push = true, fallbackLive = false, afterLiveStart = false) => {
    setStoredOfferNote(null);
    const liveWasRunning = afterLiveStart && !!busy;   // read before startRequest() ends the page's wait for the live run
    const signal = startRequest();   // a request still running is ended: the stored result replaces what is on screen
    setAutoNote("");   // the note of the result that was open before does not stay above this one; a link sets its own note after this call
    setBusy("Loading a stored result. This usually takes under a minute."); setError(null);
    try {
      const r = await (takeWarm<Analysis>(storedPresetAnalysisPath(t.id)) ?? get<Analysis>(storedPresetAnalysisPath(t.id), {}, signal));
      if (signal.aborted) return;
      if (!r.stored_result || r.stored_result.id !== t.id) throw new Error("The stored result is not available on this server, so nothing was opened.");
      setStoredOffer(null); setStoredHit(null);
      if (push && new URLSearchParams(window.location.search).get("star") !== t.id) { const q = new URLSearchParams(window.location.search); for (const k of ["ra", "dec", "detector", "example"]) q.delete(k); q.set("star", t.id); history.pushState(null, "", `${window.location.pathname}?${q.toString()}`); }
      pick(t);
      setRa(String(t.ra)); setDec(String(t.dec)); setDetector(t.detector);
      setSearched(null); setObs(null); setError(null); setWaitUntil(null); setBusy(null); setProgress(null); setEpochSel(null);
      setRes(r);
      // The button after a live run was started: the sentence "Nothing was requested from the archive" would be false here (the live run did request it), so a different, true one is written.
      if (afterLiveStart) setAutoNote(liveWasRunning ? `Opened ${t.name} from this server's files. This view uses only stored files; the live run you started may still finish on the server.` : `Opened ${t.name} from this server's files. This view uses only stored files.`);
      setPairSel([...r.comparisons].sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0))[0] ?? null);
    } catch (e) {
      if (signal.aborted) return;
      setBusy(null);
      if (fallbackLive) { pick(t); void analyze({ ra: String(t.ra), dec: String(t.dec), detector: t.detector }); return; }   // the live run then says it is live
      setStoredOfferNote(`The stored result could not be opened: ${String((e as Error).message)}`);
    }
  };
  const analyze = async (args?: { ra: string; dec: string; detector: string }) => {
    const signal = startRequest();
    // The stored-evidence presets are read from the operator's evidence directory (all six detectors together), never downloaded.
    const ev = evidencePresetAt(targets, args?.ra ?? ra, args?.dec ?? dec, args?.detector ?? detector);
    // Only a result that is really read from stored files says so. A stored-only server reads the baked result of a preset; any other server asks the archive, and says that this is a live run.
    const storedCase = !ev && !!limits?.stored_only && !!matchPreset(targets, args?.ra ?? ra, args?.dec ?? dec, args?.detector ?? detector);
    setBusy(storedCase ? "Loading a stored result. This usually takes under a minute." : science ? (ev ? "Reading the stored cutouts and checking each file against its ledger. The first read of a target takes a few seconds."
      : "Live run, not a stored result. Downloading cutouts, checking quality and comparing epochs. The first run of a target can take a few minutes.")
      : (ev ? "Reading the stored photos. This takes a few seconds." : "Live run, not a stored result. Downloading photos from NASA, about 5 minutes."));
    const previous = { res, pairSel, epochSel };
    setError(null); setWaitUntil(null); setRes(null); setPairSel(null); setEpochSel(null); setProgress(null);
    // A live analysis reports how far it is: the page makes up an id, sends it with the request and polls /progress/<id> until the answer arrives.
    const pid = ev ? null : newProgressId();
    liveJob.current = pid;
    const poll = pid ? window.setInterval(() => {
      get<Progress>(`/progress/${pid}`, {}, signal).then((p) => { if (!signal.aborted) setProgress(p); }).catch(() => { /* progress is optional: a missed poll changes nothing */ });
    }, 1500) : null;
    try {
      const r = ev ? await get<Analysis>(`/target-evidence/${ev.id}/analysis`, {}, signal)
        : await get<Analysis>("/analyze", { ...(args ?? { ra, dec, detector }), ...fovParams, progress_id: pid! }, signal);
      if (signal.aborted) return;
      setRes(r);
      // We open the strongest comparison first, if there is one.
      const best = [...r.comparisons].sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0))[0];
      setPairSel(best ?? null);
    } catch (e) {
      if (signal.aborted) return;
      setError(String((e as Error).message)); setErrorCode(e instanceof ApiError ? e.code : null); setCapacity(capacityOf(e));
      // A refusal for too many live analyses must not cost the visitor what is already on screen: the previous result stays, with a countdown.
      if (e instanceof ApiError && e.status === 429) {
        const wait = retrySeconds(e.retryAfter);
        if (wait) setWaitUntil(Date.now() + wait * 1000);
        if (previous.res) { setRes(previous.res); setPairSel(previous.pairSel); setEpochSel(previous.epochSel); }
      }
    }
    finally { if (poll !== null) window.clearInterval(poll); if (liveJob.current === pid) liveJob.current = null; if (!signal.aborted) { setBusy(null); setProgress(null); } }
  };

  // From the sky map: we hand the position to the same real archive search as the form.
  const exploreHere = (r: number, d: number, motion?: Motion | null) => {
    setAutoNote(""); setStoredOffer(null); setStoredOfferNote(null); setLiveOffer(null); setPositionOffer(null); setCancelNote(null);
    const pos = { ra: String(r), dec: String(d) };
    setRa(pos.ra); setDec(pos.dec);
    // A name resolved by the explorer comes with its proper motion: the form keeps it with the epoch of the position, so it does not say it has none.
    setEpoch(motion ? String(motion.epoch) : ""); setPmRa(motion ? String(motion.pmRa) : ""); setPmDec(motion ? String(motion.pmDec) : "");
    go("analysis");
    search(pos);
  };
  // The form buttons go through the position service first: it reads sexagesimal text, applies the optional proper motion and tells us when the
  // target would be outside the cutout. In that case nothing is sent until the person confirms ("anyway"). A server without /position keeps the old behaviour.
  const submit = async (kind: "search" | "analyze", force = false, quick = false) => {
    const signal = startRequest();
    setError(null); setHeld(null); setStoredHit(null); setAutoNote(""); setStoredOffer(null); setStoredOfferNote(null); setLiveOffer(null); setPositionOffer(null); setCancelNote(null);
    let coords = { ra, dec };
    const fc = checkFov(fov, lim);
    if (!fc.ok) { setErrorCode(null); setError(fc.message); return; }
    try {
      const res = await get<PositionResult>("/position", positionParams(inputs, fovParams), signal);
      if (signal.aborted) return;
      if (!force && blockingWarnings(res).length > 0) { setHeld(kind); return; }
      coords = archiveCoords(inputs, res);
      // A position on a star with a stored analysis opens that first; the live run waits behind "Quick look".
      const sh = quick ? null : storedAt(storedList.items, Number(coords.ra), Number(coords.dec), storedList.match_arcsec);
      if (sh) { setStoredHit({ s: sh, quick: () => void submit(kind, force, true) }); return; }
    } catch (e) {
      if (signal.aborted) return;
      const msg = String((e as Error).message);
      const oldServer = /^(404|405|501) /.test(msg) && !epoch.trim() && !pmRa.trim() && !pmDec.trim();
      if (!oldServer) { setErrorCode(null); setError(msg); return; }
    }
    if (kind === "search") await search(coords); else await analyze({ ...coords, detector });
  };
  const editField = (set: (v: string) => void) => (e: { target: { value: string } }) => { setStoredHit(null); setEdited(true); cancelRequest(); setHeld(null); set(e.target.value); setObs(null); setRes(null); };
  // A new field of view makes the shown listing and analysis stale: they belong to the field they were asked for.
  const onFov = (v: string) => { cancelRequest(); setHeld(null); setFov(v); setObs(null); setRes(null); setPairSel(null); setEpochSel(null); setError(null); };
  const useOfficial = (u: UseOfficialCoordinates) => {
    cancelRequest(); setHeld(null);
    const v = officialInputs(u);
    setRa(v.ra); setDec(v.dec); setEpoch(v.epoch); setPmRa(v.pmRa); setPmDec(v.pmDec); setAdvOpen(true);
    setObs(null); setRes(null); setPairSel(null); setEpochSel(null); setError(null);
  };
  const [simTool, setSimTool] = useState(false);   // Tools: the film with the SIMULATED body is built once asked for
  const pickAStar = () => { const el = document.getElementById("pick-a-star"); if (el) { el.scrollIntoView({ block: "start" }); el.focus({ preventScroll: true }); } };
  // The name search of the front door: the existing resolver turns a name into a position; a stored star opens its stored answer, anything else is a live run.
  const findStar = async (name: string) => {
    const signal = startRequest();
    setError(null); setStoredHit(null); setAutoNote(""); setStoredOffer(null); setStoredOfferNote(null); setLiveOffer(null); setPositionOffer(null); setCancelNote(null); setTypedNote(null);
    // "279.23 38.78" was once sent to the name service and came back as Vega. Numbers are a position, never a name: they go to the
    // position service of the form (no outgoing name lookup) and the position used is exactly the one typed.
    const typed = parseTypedPosition(name);
    if (typed) {
      setBusy("Reading the position.");
      let pos: PositionResult;
      try { pos = await get<PositionResult>("/position", positionParams({ ...EMPTY_INPUTS, ...typed }, fovParams), signal); }
      catch (e) { if (signal.aborted) return; setBusy(null); setErrorCode(null); setError(String((e as Error).message)); return; }
      if (signal.aborted) return;
      setBusy(null);
      const c = archiveCoords({ ...EMPTY_INPUTS, ...typed }, pos);
      setTypedNote(`Read as a position: RA ${c.ra}, Dec ${c.dec} (not a star name)`);
      await openPosition({ ra: Number(c.ra), dec: Number(c.dec), oname: "", pm_ra_masyr: null, pm_dec_masyr: null } as unknown as Resolved, `RA ${c.ra}, Dec ${c.dec}`, signal, c, false, true);
      return;
    }
    setBusy("Looking up the star name.");
    let at: Resolved;
    try { at = await get<Resolved>("/explore/resolve", { name }, signal); }
    catch (e) { if (signal.aborted) return; setBusy(null); setErrorCode(e instanceof ApiError ? e.code : null); const guess = didYouMean(name, targets.map((x) => x.name)); setError(`Name not found: "${name}". ${String((e as Error).message)}${guess && !/did you mean/i.test(String((e as Error).message)) ? ` Did you mean "${guess}"?` : ""}`); return; }
    if (signal.aborted) return;
    setBusy(null);
    await openPosition(at, name, signal, undefined, false, true);   // "Find star" never starts a live archive run without a click
  };
  // The part of the name search after a position is known (resolved from a name, or typed as numbers): a stored star opens its stored answer, anything else is a live run.
  const openPosition = async (at: Resolved, name: string, signal: AbortSignal, exact?: { ra: string; dec: string }, quick = false, confirm = false) => {
    await settledWithin(targetsLoaded.current, STORED_LIST_WAIT_MS);
    const known = targetsLatest.current ?? targets;
    const t = known.find((x) => Math.abs(x.ra - at.ra) < PRESET_RADIUS_DEG && Math.abs(x.dec - at.dec) < PRESET_RADIUS_DEG);
    // A stored-only server, or a preset that only exists as stored evidence, has nothing else to run: the stored result opens. Anywhere else a searched position is run live, and a star stored within 10 arcsec is offered as a button next to it (never opened silently).
    if (t && (limits?.stored_only || (t.evidence && !t.live))) { analyzeTarget(t); return; }
    const near = nearStored(known, at.ra, at.dec);
    setStoredOffer(near && (near.stored_epochs ?? 0) > 0 ? { t: near, epochs: near.stored_epochs ?? 0 } : null); setStoredOfferNote(null); setAutoNote("");
    const shown = name.trim();
    const raText = exact?.ra ?? String(at.ra), decText = exact?.dec ?? String(at.dec);
    setSearched({ name: shown, ra: at.ra, dec: at.dec, official: at.oname || undefined });
    setRa(raText); setDec(decText);
    // Never wait more than 5 s for the stored list; without it the position is treated as not stored and the page carries on.
    await settledWithin(listReady.current, STORED_LIST_WAIT_MS);
    const list = listLatest.current ?? storedList;
    const sh = quick ? null : storedAt(list.items, at.ra, at.dec, list.match_arcsec);
    if (sh) { setStoredHit({ s: sh, quick: () => { const sig = startRequest(); setStoredHit(null); void openPosition(at, name, sig, exact, true); } }); return; }
    // The resolver moved the catalogue position by the proper motion it returned (HIP, Gaia and other names alike); the form keeps that motion and its epoch.
    const motion = motionForCentre(at, at);
    setEpoch(motion ? String(motion.epoch) : ""); setPmRa(motion ? String(motion.pmRa) : ""); setPmDec(motion ? String(motion.pmDec) : "");
    // A searched name or position asks for a click before the live run starts; nothing is requested from the archive until then.
    if (confirm && !limits?.stored_only) { setPositionOffer({ at, name, exact }); return; }
    // Coverage first: the detector is the one that has photos of this position, not always detector 1.
    setBusy("Asking the IRSA archive which SPHEREx photos cover this star.");
    let listing: Observations;
    try { listing = await get<Observations>("/observations", { ra: raText, dec: decText, ...fovParams }, signal); }
    catch (e) { if (signal.aborted) return; setBusy(null); setError(String((e as Error).message)); setErrorCode(e instanceof ApiError ? e.code : null); setCapacity(capacityOf(e)); return; }
    if (signal.aborted) return;
    const plan = nameSearchPlan(listing.per_detector, shown);
    if (plan.detector === null) { setBusy(null); setObs(listing); setErrorCode("no_coverage"); setError(plan.message); return; }
    setDetector(plan.detector);
    await analyze({ ra: raText, dec: decText, detector: plan.detector });
  };
  const analyzeTarget = (t: Target, push = true) => {
    void loadResultView().catch(() => { /* the section says so itself */ });
    // Opening a stored star is a step in the history (?star=<id>), so Back returns to the gallery and Forward reopens it.
    if (push && new URLSearchParams(window.location.search).get("star") !== t.id) { const q = new URLSearchParams(window.location.search); for (const k of ["ra", "dec", "detector", "example"]) q.delete(k); q.set("star", t.id); history.pushState(null, "", `${window.location.pathname}?${q.toString()}`); }
    // A preset whose result this (not stored-only) server stores opens through the stored route, whatever way it is opened (gallery, ready example, ?star= link, Back/Forward); only a real live run says "Live run".
    if (!limits?.stored_only && !t.evidence && (t.stored_epochs ?? 0) > 0) { void openStoredResult(t, false, true); return; }
    pick(t);
    analyze({ ra: String(t.ra), dec: String(t.dec), detector: t.detector });
  };

  // "More controls" on the first screen: open the measured result of the film's position and go to the tool that was asked for.
  const [wanted, setWanted] = useState<FilmTool | null>(null);
  const openTool = (tool: FilmTool, at: { id?: string; ra: number; dec: number; detector: string }) => {
    const t = targets.find((x) => x.id === at.id);
    if (!t) { window.location.assign(positionLink(window.location.pathname, at.ra, at.dec, at.detector)); return; }
    window.scrollTo({ top: 0 });
    analyzeTarget(t);
    // The Spectral Explorer has its own tab and says itself what it is waiting for or what went wrong; the other tools are inside the result, so they wait for it.
    if (tool === "spectrum") go("spectral"); else setWanted(tool);
  };
  useEffect(() => { if (error) setWanted(null); }, [error]);
  useEffect(() => {
    if (!wanted || !res) return;
    setSeriesOpen(true);
    const id = { add: "combine-panel", wise: "show-catwise", flags: "show-flagged" }[wanted as Exclude<FilmTool, "spectrum">];
    let tries = 0;
    const t = window.setInterval(() => {
      const el = document.querySelector<HTMLElement>(`[data-testid="${id}"]`);
      if (!el && ++tries < 100) return;
      window.clearInterval(t);
      setWanted(null);
      const at = el ?? document.querySelector<HTMLElement>('[data-testid="series-card"]');
      at?.scrollIntoView({ block: "center" });
      if (el instanceof HTMLInputElement) { if (wanted === "wise" && !el.checked) el.click(); el.focus({ preventScroll: true }); }
    }, 100);
    return () => window.clearInterval(t);
  }, [wanted, res]);

  useEffect(() => {
    const on = () => {
      const id = new URLSearchParams(window.location.search).get("star");
      const t = id ? targets.find((x) => x.id === id) : undefined;
      if (t) { if (shownStar?.id !== t.id) analyzeTarget(t, false); }
      else if (new URLSearchParams(window.location.search).get("example") === "moving") { if (!res?.stored_example) void openMoverExample(false); }
      else if (shownStar || res?.stored_example) clearResult();
    };
    window.addEventListener("popstate", on);
    return () => window.removeEventListener("popstate", on);
  }); // runs every render so it always sees the current result; cheap

  // A link that carries a position may start work on load, by the rule written in urlstate.ts (a search for a stored preset or on a live server; an analysis
  // only for a stored preset on a stored-only server). Once per page load; the page always says what it did.
  // On a phone, a link with ?star= scrolls to the result once it is shown.
  // A link that names a stored star. The sentence "Nothing was requested from the archive" is written only when that is true: on a stored-only server, for the stored-evidence presets,
  // and when the stored result of this server (its own stored files) is opened. Any other case is a live run and says so.
  const openStarFromLink = (t: Target, storedNote: string) => {
    if (limits?.stored_only || (t.evidence && !t.live)) { setAutoNote(storedNote); analyzeTarget(t); return; }
    if ((t.stored_epochs ?? 0) > 0) { void openStoredResult(t); setAutoNote(storedNote); return; }
    // Nothing stored here for this star: a link never starts a live run by itself. It says what the star is and offers the run.
    setAutoNote(`This server has no stored result for ${t.name}, so no run was started.`); setLiveOffer(t);
  };
  const scrollToResult = useRef(false);
  useEffect(() => {
    if (!res || !scrollToResult.current) return;
    scrollToResult.current = false;
    if (window.innerWidth <= 600) window.setTimeout(() => document.querySelector('[data-testid="result-view"]')?.scrollIntoView({ block: "start" }), 50);
  }, [res]);
  // Once the home page is idle, the three stored results are fetched quietly so the first click is fast (stored route only; see prefetch.ts).
  useEffect(() => {
    if (!targetsReady || limitsState === "loading" || limits?.stored_only || embed || view !== "analysis") return;
    if (!mayPrefetch((navigator as unknown as { connection?: { saveData?: boolean; effectiveType?: string } }).connection)) return;
    const ids = idsToPrefetch(targets);
    return ids.length ? startPrefetch(ids) : undefined;
  }, [targetsReady, limitsState]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (autoran.current || !targetsReady || limitsState === "loading") return;
    autoran.current = true;
    // A link, a refresh or a pasted ?example=moving opens the stored moving-object example, read-only, exactly as its button does. A link that also names a star or a position follows that instead.
    if (!u.star && !fromUrl.hasPosition && new URLSearchParams(window.location.search).get("example") === "moving") { void openMoverExample(false); return; }
    // A stored star, named by ?star= or by its position, opens its stored result directly; no archive query is made.
    if (u.autorun && u.star) {
      const t = targets.find((x) => x.id === u.star);
      if (t) { scrollToResult.current = true; openStarFromLink(t, `Opened ${t.name} from this server's files. Nothing was requested from the archive.`); return; }
      setAutoNote(`The link names a star we do not store (${u.star}), so nothing was started.`);
    }
    const hit = fromUrl.hasPosition && u.autorun && view === "analysis" ? autorunPlan({ hasUrlPosition: true, autorun: true, view, storedOnly: false, ra, dec, detector, fov, linkDetector: u.detector, presets: targets.map((t) => ({ id: t.id, ra: t.ra, dec: t.dec, detector: t.detector })) }) : null;
    if (hit?.run === "preset") {
      const t = targets.find((x) => x.id === hit.presetId);
      if (t) { openStarFromLink(t, hit.reason); return; }
    }
    if (limitsState === "missing") { if (fromUrl.hasPosition && u.autorun) setAutoNote("This server does not report its mode, so nothing was started from the link."); return; }
    const plan = autorunPlan({ hasUrlPosition: fromUrl.hasPosition, autorun: u.autorun, view, storedOnly: !!limits?.stored_only, ra, dec, detector, fov,
      presets: targets.map((t) => ({ id: t.id, ra: t.ra, dec: t.dec, detector: t.detector })) });
    if (plan.reason) setAutoNote(plan.reason);
    // A link with a position restores its RESULT too when that result is free (a stored preset, or already answered in memory); otherwise only the search starts.
    if (plan.run === "search") {
      get<{ cached: boolean }>("/explore/cached", { ra: ra.trim(), dec: dec.trim(), detector, ...fovParams })
        .then((c) => { if (c.cached) { setAutoNote("The result of this link was already available, so it was opened. Nothing new was requested from the archive."); void submit("analyze"); } else void submit("search"); })
        .catch(() => void submit("search"));
    }
    else if (plan.run === "analyze") void submit("analyze");
  }, [targetsReady, limitsState]); // eslint-disable-line react-hooks/exhaustive-deps

  // The page keeps its own address in step with the form (replaceState: the Back button is never touched; the #hash view and other keys stay).
  // Nothing is written before the person changes the form, unless the link already carried a position, so a plain page keeps its plain address and a
  // reload of it never starts anything. The candidate explorer owns the query while its tab is open.
  const initialForm = useRef(JSON.stringify([ra, dec, epoch, pmRa, pmDec, detector, fov]));
  // The stored star on screen (its id goes into the address). Defined here because the address effect below reads it.
  const shownStar = res ? (res.target_evidence ? targets.find((t) => t.id === res.target_evidence!.id) : targets.find((t) => t.ra === res.ra && t.dec === res.dec && t.detector === res.detector)) : undefined;
  // "all" (the stored-evidence presets) is not a detector a link can carry: the link then names the first one and opens on the same position.
  const shareState = { ra, dec, epoch, pmRa, pmDec, detector: detector === "all" ? "SPHEREx-D1" : detector, fov, view, embed, autorun: u.autorun, star: shownStar?.id ?? null, example: !!res?.stored_example && !shownStar };
  useEffect(() => {
    if (view === "candidates") return;
    if (!shownStar && !res && !obs && !science && view === "analysis" && !new URLSearchParams(window.location.search).has("star")) return;   // the Explore front door writes nothing until something is shown
    if (!shownStar && !fromUrl.hasPosition && JSON.stringify([ra, dec, epoch, pmRa, pmDec, detector, fov]) === initialForm.current) return;
    const timer = setTimeout(() => {
      try {
        // While the address names the stored example and it is not on screen yet (Forward just landed on it), this timer must not write the star it was set for over it.
        if (new URLSearchParams(window.location.search).get("example") === "moving" && !shareState.example) return;
        const next = buildSearch(window.location.search, shareState, { view: false });
        if (next !== window.location.search) history.replaceState(history.state, "", window.location.pathname + next + window.location.hash);
      } catch { /* an address we cannot rewrite is left as it is */ }
    }, 400);
    return () => clearTimeout(timer);
  }, [ra, dec, epoch, pmRa, pmDec, detector, fov, view, shownStar?.id, !!res, !!obs, science]); // eslint-disable-line react-hooks/exhaustive-deps
  const link = shareLink(`${window.location.origin}${window.location.pathname}`, shareState);
  const [linkNote, setLinkNote] = useState("");
  const formPm = res && !res.target_evidence ? (formMotion(epoch, pmRa, pmDec) ?? storedMotion(targets, res.ra, res.dec)) : null;   // any edit of the form clears the result, so these fields belong to the result shown
  const citation = res ? citationText(res.epochs, { ra: res.ra, dec: res.dec }) : null;
  const [citationNote, setCitationNote] = useState("");
  useEffect(() => { setCitationNote(""); }, [res?.analysis_id]);
  const copyCitation = async () => {
    if (!citation) return;
    try { await navigator.clipboard.writeText(citation); setCitationNote("Copied"); window.setTimeout(() => setCitationNote((n) => (n === "Copied" ? "" : n)), 3000); }
    catch { setCitationNote(CITATION_FAILED); }
  };
  const citationButton = <button type="button" className="btn" onClick={() => void copyCitation()} data-testid="copy-citation" title="The data DOIs of this result, as text">{CITATION_LABEL}</button>;
  const citationExtras = <>
    {citationNote && <p className="hint" role="status" data-testid="citation-note">{citationNote}</p>}
    {citationNote === CITATION_FAILED && citation && <textarea readOnly className="citation-text" data-testid="citation-text" aria-label="The citation, to select and copy" rows={Math.min(8, citation.split("\n").length + 1)} value={citation} onFocus={(e) => e.currentTarget.select()} />}
  </>;
  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setLinkNote("Link copied. Opening it fills the form with this position, detector, field of view and the optional epoch and proper motion.");
    } catch {
      setLinkNote("Your browser did not allow copying. The link is in the box: select it and copy it yourself.");
    }
  };

  // The Home: the analysis tab with nothing run yet. The hero, the guided cases and the form are shown only here; a result or another tab gets the compact header.
  const isHome = !embed && view === "analysis" && !res && !busy && !error && !obs && !about && !wrong && !method && !story && !privacy && !fooled && !classroom && !found;
  // In Tools the Planet X, Feasibility, SIMULATED and "Why the name" blocks sit above the tool, so choosing a tab seemed to change nothing on screen.
  // Choosing a tab there scrolls to the tool; with reduced motion the jump is instant.
  const scrollToTool = () => {
    const el = document.getElementById("main");
    if (!el) return;
    const reduce = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ block: "start", behavior: reduce ? "auto" : "smooth" });
  };
  const tabsNav = (
    <nav className="tabs" role="tablist" aria-label="Views">
      {VIEWS.map((v, i) => (
        <button key={v.id} role="tab" id={`tab-${v.id}`} aria-selected={view === v.id} aria-controls="main"
          tabIndex={view === v.id ? 0 : -1} ref={(el) => { tabs.current[i] = el; }}
          onClick={() => { go(v.id); if (science && !embed) window.setTimeout(scrollToTool, 60); }} onKeyDown={(e) => onTabKey(e, i)}>{v.label}</button>
      ))}
    </nav>
  );
  const goScience = (anchor?: string) => {
    setDetailsOpen(true);
    if (anchor) window.setTimeout(() => document.getElementById(anchor)?.scrollIntoView({ block: "start" }), 80);
  };
  // The logo: back to the Explore front door from any view (a result, Science, another tab, the judge tour). A modified click (new tab) keeps its normal link behaviour.
  const goHome = (e: React.MouseEvent) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    cancelRequest(); setRes(null); setObs(null); setPairSel(null); setEpochSel(null); setError(null); setBusy(null); setProgress(null);
    setJudgeTour(false); setAbout(false); setWrong(false); setMethod(false); setStory(false); setDetailsOpen(false); setMode("explore"); setView("analysis");
    history.replaceState(null, "", window.location.pathname);
    window.scrollTo({ top: 0 });
  };
  // Item 15: the clean link of the shown result. A stored star gets ?star=<id>; any other result gets its position and detector.
  const pageBase = `${window.location.origin}${window.location.pathname}`;
  const resultLink = res ? (shownStar ? starLink(pageBase, shownStar.id) : positionLink(pageBase, res.ra, res.dec, res.detector)) : "";
  const clearResult = () => {
    setStoredHit(null); setAutoNote(""); setStoredOffer(null); setStoredOfferNote(null); setLiveOffer(null); setPositionOffer(null); setCancelNote(null);
    { const q = new URLSearchParams(window.location.search); if (q.has("star") || q.has("example")) { q.delete("star"); q.delete("example"); const r = q.toString(); history.pushState(null, "", window.location.pathname + (r ? `?${r}` : "")); } }   // "All cases" is a step in the history too, and leaves neither ?star= nor ?example= in the address
    cancelRequest(); setDetailsOpen(false); setRes(null); setObs(null); setPairSel(null); setEpochSel(null); setError(null); };

  const liveJob = useRef<string | null>(null);   // the progress id of the live run on screen: the job id the server can cancel
  const cancelWaiting = () => {
    const job = liveJob.current;
    cancelRequest(); setAutoNote(""); setCancelNote(job ? CANCEL_HONEST : CANCEL_NO_RUN); setCancelUntil(null);
    // The server is asked to stop the run. Only a confirmed stop changes the words (and frees the slot at once); anything else keeps the honest text and says, once, that the run is still finishing.
    if (job) void fetch(`${API}/cancel/${job}`, { method: "POST" }).then((r) => (r.ok ? r.json() : null)).then((j) => { if (j?.status === "cancelled") setCancelNote(cancelNoteFor(j.status)); else setCancelUntil(Date.now() + FINISH_WAIT_SECONDS * 1000); }).catch(() => setCancelUntil(Date.now() + FINISH_WAIT_SECONDS * 1000));
    // Without a started live run (a name search, a stored result) nothing can be "still finishing": no countdown, no such sentence.
  };
  // A new result replaces the note about the run that was cancelled.
  useEffect(() => { if (res) { setCancelNote(null); setCancelUntil(null); } }, [res]);
  useEffect(() => {
    if ((liveOffer || positionOffer) && !busy) document.querySelector('[data-testid="position-offer"], [data-testid="live-offer"]')?.scrollIntoView({ block: "center" });
  }, [liveOffer, positionOffer, busy]);
  const liveOfferEl = liveOffer && !busy && !res ? (
    <section className="card" data-testid="live-offer" aria-labelledby="live-offer-h">
      <h2 id="live-offer-h">{liveOffer.name}</h2>
      <p>{liveOffer.why}</p>
      <p className="hint">A live run asks the NASA archive for its photos.</p>
      <p><button type="button" className="btn primary" data-testid="start-live-run" onClick={() => { const t = liveOffer; setLiveOffer(null); setPositionOffer(null); analyzeTarget(t); setAutoNote(`This server has no stored result for ${t.name}.`); }}>Start a live run (about {LIVE_RUN_MINUTES} minutes)</button></p>
    </section>) : null;
  const positionOfferEl = positionOffer && !busy && !res ? (
    <section className="card" data-testid="position-offer" aria-labelledby="position-offer-h">
      <h2 id="position-offer-h">{positionOffer.exact ? "A position, not a star" : positionOffer.name}</h2>
      {storedOffer
        ? <p className="hint" data-testid="position-offer-text">A stored result exists for {storedOffer.t.name}; a live run of this position is also possible. A live run asks the NASA archive for its photos.</p>
        : <p className="hint" data-testid="position-offer-text">No stored result is held for this {positionOffer.exact ? "position" : "star"}, so nothing was started. A live run asks the NASA archive for its photos.</p>}
      <p><button type="button" className="btn primary" data-testid="start-live-run" onClick={() => { const o = positionOffer; setPositionOffer(null); const sig = startRequest(); void openPosition(o.at, o.name, sig, o.exact, true, false); }}>Start a live run (about {LIVE_RUN_MINUTES} minutes)</button></p>
    </section>) : null;
  const typedNoteEl = typedNote && (busy || !res) ? <p className="hint" role="status" data-testid="typed-note">{typedNote}</p> : null;
  const cancelNoteEl = cancelNote && !busy ? <p className="hint" role="status" data-testid="cancel-note">{cancelNote}{cancelUntil && cancelNote === CANCEL_HONEST && <> <RunStillFinishing until={cancelUntil} testid="cancel-wait" /></>}</p> : null;
  // The searched position is a star whose result this server stores. The visitor chooses; nothing is opened for them.
  const storedOfferEl = storedOffer && !res?.stored_result ? (
    <p className="hint stored-offer" data-testid="stored-offer">
      <button type="button" className="btn" data-testid="open-stored-offer" onClick={() => void openStoredResult(storedOffer.t, true, false, true)}>Open the stored result for {storedOffer.t.name} ({storedOffer.epochs} epochs)</button>
      {" "}It reads this server's stored files; nothing is requested from the archive.
      {storedOfferNote && <span role="status" data-testid="stored-offer-note"> {storedOfferNote}</span>}
    </p>) : null;

  return (
    <div className={embed ? "page embed" : "page"} data-embed={embed ? "1" : undefined}>
      <a className="skip" href="#main">Skip to content</a>
      {!embed && (
        // The product first (mark and wordmark), the team second and muted; the pill tabs, the Explore/Science switch, the theme and the paper type are in the same bar.
        <div className="topbar" data-testid="topbar" role="banner">
          <div className="top-brand">
            <span className="top-logos">
              {/* The mark and the wordmark are one link to the Explore front door from every view; it never reloads the page. */}
              <a className="brand-home" href={window.location.pathname} aria-label="AI-generated HIPPARCHUS by AETHENOVA, home" data-testid="brand-home" onClick={goHome}>
                <Logo kind="mark" alt="" className="mark" />{" "}
                {isHome ? <span className="wordmark-wrap"><Logo kind="wordmark" alt="HIPPARCHUS" /></span> : <h1 className="wordmark-wrap"><Logo kind="wordmark" alt="HIPPARCHUS" /></h1>}
                {" "}<span className="by-wrap"><Logo kind="aethenova" alt="by AETHENOVA" /></span>
              </a>
            </span>
          </div>
          {(science || view !== "analysis") && tabsNav}
          <div className="top-tools">
            {science || view !== "analysis"
              ? <button type="button" className="nav-link" data-testid="mode-explore" onClick={() => { setMode("explore"); setView("analysis"); history.replaceState(null, "", window.location.pathname + window.location.search); }}>Simple view</button>
              : <button type="button" className="nav-link" data-testid="mode-science" onClick={() => { setAbout(false); setMode("science"); }}>Tools</button>}
            <button type="button" className="icon-btn theme-toggle" data-testid="theme-toggle" aria-label={toggleLabel(theme)} title={toggleLabel(theme)}
              onClick={() => { const t = otherTheme(theme); setTheme(t); applyTheme(t); }}>
              <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
                {theme === "dark"
                  ? <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>
                  : <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />}
              </svg>
            </button>
          </div>
        </div>
      )}
      {/* The first screen: the large film, the name box, the five stars and "Is it real?". */}
      {isHome && !science && <SkyPlayer compact real={PAGE_HASH.fooled} results={PAGE_HASH.found} onTool={openTool} canMeasure={(f) => {
        if (!limits) return false;
        if (!limits.stored_only) return true;
        const near = matchPreset(targets, String(f.ra), String(f.dec), f.detector);
        const t = near && targets.find((x) => x.id === near.id);
        return !!t && (!!t.evidence || (t.stored_epochs ?? 0) > 0);
      }} names={targets.map((t) => t.name)} onFind={findStar}
        answers={targets.map((t) => ({ id: t.id, stored: !t.live && (!!t.evidence || !!limits?.stored_only || (t.stored_epochs ?? 0) > 0) }))}
        onAnswer={(id) => { const t = targets.find((x) => x.id === id); if (t) analyzeTarget(t); }} />}
      {isHome && !science && (
        <section className="why-how" aria-label="About this tool" data-testid="why-how">
          <div><h2>Why it matters</h2><p>Two correct pictures, compared the wrong way, can show a discovery that is not there.</p></div>
          <div><h2>Who it is for</h2><p>Students aged 15 to 18, their teachers, amateur astronomers.</p></div>
          <div><h2>How it works</h2><ol><li>Pick a star.</li><li>We check whether the pictures can be compared.</li><li>We answer, or say why we can't.</li></ol></div>
        </section>
      )}
      {embed ? (
        // The embedded layout (?embed=1): no header and no judge links, one small title so the page keeps its heading.
        <>
          <h1 className="embed-title">HIPPARCHUS</h1>
          {tabsNav}
        </>
      ) : isHome && science && (
        <header className="hero" role="region" aria-label="Introduction" data-testid="hero">
          <div className="hero-copy">
            <h1>Has this star really changed?</h1>
            <p className="sub" data-testid="hero-sentence">We line up NASA's photos of a star from different dates and tell you plainly what we see.</p>
            <div className="hero-actions">
              <button type="button" data-testid="pick-star" onClick={pickAStar}>Pick a star</button>
            </div>
            <p className="hero-secondary"><a className="linkish" href={FILM} data-testid="hero-video" onClick={openFilm}>▶ Watch the 29-second film</a></p>
          </div>
          <HeroBlink />
        </header>
      )}

      {science && <OfflineDemo />}
      {science && !embed && <ChallengePanel />}
      {science && !embed && <FeasibilityPanel />}
      {science && !embed && <PlanetXMapPanel />}
      {/* A button, not a fold: opening every fold of a result must not start a film with its own dates beside that result. */}
      {science && !embed && !simTool && <p className="card"><button type="button" className="btn" data-testid="sim-tool" onClick={() => setSimTool(true)}>Show a SIMULATED Planet X drawn over a film</button></p>}
      {science && !embed && simTool && <SkyPlayer sim />}
      {science && !embed && limits?.classroom && <p className="card"><a href={PAGE_HASH.classroom} data-testid="foot-class">Classroom mode: a class votes on a real case</a></p>}
      {!embed && about && !science && <div className="about-bar"><button type="button" className="btn" data-testid="about-back" onClick={closePage}>← Back</button></div>}
      {!embed && about && <p className="tagline" data-testid="tagline">Ancient curiosity. Infinite discovery.</p>}
      {/* The owner's own words and photo (whyIBuilt.json); nothing is shown while they are empty, except on a preview copy, which names what is still to come. */}
      {!embed && about && !!document.querySelector('[data-testid="preview-banner"]') && (
        <ul className="to-add" data-testid="to-be-added" aria-label="Still to be added">
          {([["photo", "Photo"], ["text", "Why I built this"], ["tested", "Tests with people"], ["expert", "An expert's view"]] as const)
            .filter(([key]) => !whyIBuilt[key].trim()).map(([key, name]) => <li key={key}><b>{name}</b> To be added</li>)}
        </ul>
      )}
      {!embed && about && whyIBuilt.text.trim() && (
        <section className="card why-built" data-testid="why-built" aria-labelledby="why-h">
          {whyIBuilt.photo && <img src={`${import.meta.env.BASE_URL}${whyIBuilt.photo}`} width={160} height={160} alt={whyIBuilt.name} />}
          <div><h2 id="why-h">Why I built this</h2><p>{whyIBuilt.text}</p></div>
        </section>
      )}
      {!embed && about && whyIBuilt.tested.trim() && <section className="card" data-testid="who-tested" aria-labelledby="tested-h"><h2 id="tested-h">Who tested it and what changed</h2><p>{whyIBuilt.tested}</p></section>}
      {!embed && about && whyIBuilt.expert.trim() && <section className="card" data-testid="expert-view" aria-labelledby="expert-h"><h2 id="expert-h">An expert's view</h2><p>{whyIBuilt.expert}</p></section>}
      {!embed && (science || about) && <NameStory collapsed={false} />}

      {/* The main landmark stays a real <main>; the tab panel is its child, so a screen reader still finds the landmark. */}
      <main>
      <div id="main" role="tabpanel" aria-labelledby={`tab-${view}`} tabIndex={-1}>
      {view === "sky" && <>
        <SkyExplorer meta={meta} frame={frame} onFrame={setFrame} onExplore={exploreHere} follow={formPosition(ra, dec)} embed={embed} />
        <Provenance dois={meta?.release_dois} note="The map is the official SPHEREx DR1 all-sky HiPS cube from IRSA (a visual mosaic, not a time series); context layers come from 2MASS, AllWISE and DSS2 and are not SPHEREx." />
      </>}
      {view === "candidates" && <>
        <CandidateExplorer />
        <Provenance dois={meta?.release_dois} note="Candidates are measured on real SPHEREx cutouts from IRSA."  showEvidence/>
      </>}
      {view === "spectral" && (
        <>
          {busy && <BusyCard text={busy} progress={progress} explore={!science} onCancel={cancelWaiting} onExample={() => { const t = targets.find((x) => x.id === "rw_aur"); if (t) analyzeTarget(t); }} />}
          {typedNoteEl}{storedOfferEl}{liveOfferEl}{positionOfferEl}{cancelNoteEl}
          {error && <ErrorCard msg={error} code={errorCode} embed={embed} waitUntil={waitUntil} capacity={capacity} explore={!science} />}
          {storedHit && !busy && !res && <StoredCard s={storedHit.s} onQuick={storedHit.quick} busy={!!busy} />}
          <SpectralExplorer res={res} targets={targets} busy={!!busy} onAnalyzeTarget={analyzeTarget}
            onOpenChannel={(f) => { setFrame(f); go("sky"); }} />
          <Provenance dois={meta?.release_dois} note="Each point is one SPHEREx exposure from IRSA, measured on its own pixels; nothing is co-added." />
        </>
      )}
      {view === "analysis" && <>
      {isHome && judgeTour && <JudgeTour onExit={closePage} />}
      {isHome && science && <FirstRun open={tourOpen} onOpenChange={setTourOpen} onStep={setTourStep} />}
      {fromUrl.issues.length > 0 && (
        <div className="card" role="status" data-testid="url-issues">
          <p className="hint"><b>Some parts of the link were not used.</b></p>
          <ul>{fromUrl.issues.map((i, k) => <li key={k} className="warn" data-key={i.key}>{i.message}</li>)}</ul>
        </div>
      )}
      {!science && !busy && autoNote && <p className="hint" role="status" data-testid="autorun-note">{autoNote.replace("Check the position below.", "Pick one of the three stars below.")}</p>}
      {!embed && wrong && <HowWrong onBack={closePage} />}
      {!embed && fooled && <Fooled onBack={closePage} classroomOn={!!limits?.classroom} dois={meta?.release_dois} />}
      {!embed && classroom && limitsState !== "loading" && <Classroom on={!!limits?.classroom} onBack={closePage} />}
      {!embed && privacy && (
        <section className="card" data-testid="privacy-page" aria-labelledby="privacy-h">
          <p><button type="button" className="btn" data-testid="privacy-back" onClick={closePage}>← Back</button></p>
          <h2 id="privacy-h">Privacy</h2>
          <p data-testid="privacy-note">{PRIVACY_NOTE}</p>
        </section>
      )}
      {!embed && method && <Method onBack={closePage} />}
      {!embed && found && <Found onBack={closePage} />}
      {!embed && story && <Story onBack={closePage} onOpen={() => { closePage(); const t = targets.find((x) => x.id === "rw_aur"); if (t) analyzeTarget(t); }} />}
      {!science && !res && !embed && !about && !wrong && !method && !story && !privacy && !fooled && !classroom && !found && view === "analysis" && (
        <details className="more home-stars" data-testid="home-stars" open={!isHome || !!autoNote || undefined}>
          <summary>More stars</summary>
          <a className="linkish film-link" href={FILM} data-testid="hero-video" onClick={openFilm}>▶ Watch the 29-second film</a>
          <Gallery targets={targets} surpriseFrom={targets.filter((t) => !t.live && (t.evidence || limits?.stored_only || (t.stored_epochs ?? 0) > 0))} ready={targetsReady} onOpen={analyzeTarget} storyHref={PAGE_HASH.story} busy={!!busy} />
          {isHome && <HowItWorks />}
        </details>
      )}
      {isHome && science && (
        <details className="more home-more" data-testid="home-more"><summary>More</summary>
          <p><button type="button" className="btn" data-testid="how-it-works" aria-expanded={tourOpen} onClick={() => setTourOpen(!tourOpen)}>How it works?</button></p>
          {!science && <p className="hint">The coordinate form, the detector choice and every number are in the Science view (top right).</p>}
        </details>
      )}
      {science && (
      <section className={`card controls`}>
        {!science && <h2 className="eyebrow">Your own target</h2>}
        {science && <div id="pick-a-star" tabIndex={-1} data-testid="pick-a-star-tools" className={`presets${tourStep !== null && TOUR_TARGET[tourStep] === "presets" ? " tour-focus" : ""}`}>
          {targets.map((t) => (
            <button key={t.id} className="preset" onClick={() => pick(t)} title={t.why}>{t.name}</button>
          ))}
          <Info label="About the preset positions" text="Preset positions are approximate and only centre the cutout; the star is measured in the images." />
        </div>}
        <div className="row">
          <label>RA (deg) <span className="lab-sub">or e.g. 12h30m00s</span><input className="wide" value={ra} onChange={editField(setRa)} inputMode="text" autoComplete="off" spellCheck={false} aria-describedby="coord-help" /></label>
          <Info label="Coordinate formats" id="coord-help" text="RA: a plain number is read as degrees; written with h or as hh mm ss or hh:mm:ss it is read as hours (08h55m10.831s). Dec is always degrees: -7.2451, -7d14m42.53s or -07:14:42.53." />
          <label>Dec (deg) <span className="lab-sub">or e.g. -20d30m00s</span><input className="wide" value={dec} onChange={editField(setDec)} inputMode="text" autoComplete="off" spellCheck={false} aria-describedby="coord-help" /></label>
          <label>Detector
            <select value={detector} onChange={(e) => { cancelRequest(); setDetector(e.target.value); setRes(null); }}>
              {DETECTORS.map((d) => <option key={d}>{d}</option>)}
              {targets.some((t) => t.evidence && String(t.ra) === ra.trim() && String(t.dec) === dec.trim()) && <option value="all">All six detectors (stored evidence)</option>}
            </select>
          </label>
          <button onClick={() => submit("search")} disabled={!!busy}>1. Search archive</button>
          <button onClick={() => submit("analyze")} disabled={!!busy} className={`primary${tourStep !== null && TOUR_TARGET[tourStep] === "analyze" ? " tour-focus" : ""}`}>2. Analyze epochs</button>
        </div>
        {science && <details className="adv" data-testid="advanced" open={advOpen} onToggle={(e) => setAdvOpen((e.currentTarget as HTMLDetailsElement).open)}>
          <summary>Epoch and proper motion (optional)</summary>
          <p className="hint" id="pm-help">
            Use these when your coordinates come from a catalogue at an older epoch. We move the position in a straight line to 2026.0, the epoch of the presets and of the SPHEREx
            observations. The RA motion is the one catalogues print (mu_alpha cos delta), in milliarcseconds per year; give both components and the epoch, or none.
          </p>
          <div className="row">
            <label>Epoch (decimal year)<input value={epoch} onChange={editField(setEpoch)} inputMode="decimal" placeholder="2010.5" aria-describedby="pm-help" /></label>
            <label>PM RA, mu_alpha cos delta (mas/yr)<input value={pmRa} onChange={editField(setPmRa)} inputMode="decimal" placeholder="-8123.7" aria-describedby="pm-help" /></label>
            <label>PM Dec (mas/yr)<input value={pmDec} onChange={editField(setPmDec)} inputMode="decimal" placeholder="673.2" aria-describedby="pm-help" /></label>
          </div>
        </details>}
        <PositionNotice res={science || edited || (position.res?.warnings.length ?? 0) > 0 ? position.res : null} err={position.err} held={held} onProceed={() => held && submit(held, true)}
          onPreset={(id) => { const t = targets.find((x) => x.id === id); if (t) pick(t); }} />
        {science && (limitsState === "ok"
          ? <FovControl value={fov} onChange={onFov} limits={lim} storedOnly={!!limits?.stored_only} disabled={!!busy} />
          : limitsState === "missing" && <p className="hint" data-testid="fov-missing">This server does not offer a choice of field of view: every cutout is 3 arcmin.</p>)}
        {!science && limitsState === "ok" && (
          <details className="adv" data-testid="fov-explore" open={fov !== String(lim.default_arcmin)}>
            <summary>Field of view (optional)</summary>
            <FovControl value={fov} onChange={onFov} limits={lim} storedOnly={!!limits?.stored_only} disabled={!!busy} />
          </details>
        )}
        {autoNote && <p className="hint" role="status" data-testid="autorun-note">{autoNote}</p>}
        {/* The complete share link, field size included, is also shown in Explore. */}
        <div className="share">
          <button type="button" onClick={copyLink} data-testid="copy-link">Copy link</button>
          <label>Link to this view
            <input readOnly value={link} onFocus={(e) => e.currentTarget.select()} data-testid="share-url" aria-describedby="share-note" />
          </label>
        </div>
        <p className="hint linknote" id="share-note" role="status" data-testid="share-note">{linkNote || (detector === "all" ? "This link opens the position with detector D1. The stored-evidence view of all six detectors is not part of a link: pick the preset on that page to see it." : "")}</p>
      </section>
      )}

      {science && <OfficialTargetsPanel onUse={useOfficial} />}

      {busy && <BusyCard text={busy} progress={progress} explore={!science} onCancel={cancelWaiting} onExample={() => { const t = targets.find((x) => x.id === "rw_aur"); if (t) analyzeTarget(t); }} />}
      {typedNoteEl}{storedOfferEl}{liveOfferEl}{positionOfferEl}{cancelNoteEl}
      {error && <ErrorCard msg={error} code={errorCode} embed={embed} waitUntil={waitUntil} capacity={capacity} explore={!science} />}
          {storedHit && !busy && !res && <StoredCard s={storedHit.s} onQuick={storedHit.quick} busy={!!busy} />}

      {obs && (science
        ? <ObsPanel obs={obs} detector={detector} onDetector={(value) => { cancelRequest(); setDetector(value); setRes(null); }} />
        : <FoundCard obs={obs} busy={!!busy} onAnalyze={(d) => { cancelRequest(); setDetector(d); void analyze({ ...(foundAt ?? { ra, dec }), detector: d }); }}
            details={<ObsPanel obs={obs} detector={detector} onDetector={(value) => { cancelRequest(); setDetector(value); setRes(null); }} />} />)}
      {res && (
        <>
          <ResultView r={res} simbadId={storedPreset?.proper_motion?.main_id} name={res.target_evidence?.name ?? res.stored_example?.name ?? res.stored_result?.name ?? preset?.name ?? (searched && Math.abs(searched.ra - res.ra) < 0.01 && Math.abs(searched.dec - res.dec) < 0.01 ? searched.name : "This position")} quickLook={quickLook} official={!res.target_evidence && !preset && searched && Math.abs(searched.ra - res.ra) < 0.01 && Math.abs(searched.dec - res.dec) < 0.01 ? searched.official : undefined} mode={showSci ? "science" : "explore"} pair={pairSel} onPair={setPairSel}
            runTag={<RunTag info={runInfo(res)} />} displayOnly={isDisplayOnly(res)} onNew={clearResult} onScience={goScience} onSimple={() => { setDetailsOpen(false); setMode("explore"); }} shareUrl={resultLink} starId={shownStar?.id} />
          {storedPreset && storedPreset.has_motion_track !== false && <MotionFirst id={storedPreset.id} live={!!storedPreset.live} />}
          {showSci && <Summary r={res} fovArcmin={res.fov_arcmin ?? lim.default_arcmin} defaultArcmin={lim.default_arcmin} />}
          <EvidenceNotice r={res} />
          {fovResultNote(res.fov_arcmin, lim.default_arcmin, res.n_epochs, res.n_usable) && <p className="notice" role="note" data-testid="fov-result-note">{fovResultNote(res.fov_arcmin, lim.default_arcmin, res.n_epochs, res.n_usable)}</p>}
          {storedPreset?.live && <p className="hint" role="note" data-testid="live-ack">These images were fetched live from the NASA/IPAC Infrared Science Archive (IRSA) for this run and are not stored by HIPPARCHUS. This publication makes use of data products from the Spectro-Photometer for the History of the Universe, Epoch of Reionization and Ices Explorer (SPHEREx), which is a joint project of the Jet Propulsion Laboratory and the California Institute of Technology, and is funded by the National Aeronautics and Space Administration. This research has made use of the NASA/IPAC Infrared Science Archive, which is funded by the National Aeronautics and Space Administration and operated by the California Institute of Technology.</p>}
          {storedPreset?.id === "r_dra" && <OpticalCheck id="r_dra" />}
          {storedPreset?.id === "rw_aur" && <ExternalCheck id="rw_aur" />}
          <TargetChecks key={res.analysis_id} moving={!!res.stored_example} aid={res.analysis_id} target={storedPreset && !storedPreset.evidence && !storedPreset.live ? storedPreset.id : null} open={showSci} />
          {capNotice(res.epoch_cap, !!storedPreset && !storedPreset.live) && (
            <p className="notice" role="note" data-testid="epoch-cap-notice">
              {capNotice(res.epoch_cap, !!storedPreset && !storedPreset.live)}{storedPreset && !storedPreset.live ? ` Judge Mode, ${storedPreset.name} shows the full run.` : ""}
            </p>
          )}
          {science && <>
          <TrustMap aid={res.analysis_id} message={resultMessage(res)} onHover={setHoverEpochs} />
          <Timeline r={res} selected={epochSel} onSelect={setEpochSel} highlighted={hoverEpochs} compat={compat.data} fovArcmin={res.fov_arcmin ?? lim.default_arcmin} />
          {!evidenceAnalysis && <ExposureLinks obsId={epochSel} />}
          {isDisplayOnly(res)
            ? <DisabledPanel id="compare" title="Pair comparison, photometry and combination" reason={disabledReason(res, "pair_comparison") ?? "Disabled."} />
            : <EpochCompare r={res} refId={epochSel} onRef={setEpochSel} compat={compat} onPair={setPairSel} />}
          <Playback r={res} selected={epochSel} onSelect={setEpochSel} fovArcmin={res.fov_arcmin ?? lim.default_arcmin} movers={movers} formPm={formPm} />
          {!isDisplayOnly(res) && <Pairs r={res} selected={pairSel} onSelect={setPairSel} unit={fluxUnit} onUnit={setFluxUnit} />}
          {pairSel && <PairView r={res} p={pairSel} fovArcmin={res.fov_arcmin ?? lim.default_arcmin} unit={fluxUnit} />}
          {storedPreset && !storedPreset.evidence && !storedPreset.live && <Stability id={storedPreset.id} live={res.epoch_cap ?? { used: res.n_epochs, available: res.n_epochs }} />}
          {storedPreset && !storedPreset.evidence && !storedPreset.live && <TargetReport id={storedPreset.id} />}
          {storedPreset && storedPreset.has_motion_track !== false && <MotionTrackPanel id={storedPreset.id} />}
          {/* The co-added images per detector and the NEOSSat list are reachable from the Tools view too. */}
          {!isDisplayOnly(res) && <section className="card" data-testid="coadd-card-tools"><h2>Co-added image per detector</h2><DetectorCoadds aid={res.analysis_id} detector={detector} /></section>}
          {/* "Find moving objects" is reachable from the Tools view too, the same component; its tracks are drawn on the player above. */}
          {!isDisplayOnly(res) && <section className="card" data-testid="movers-card-tools"><h2>Moving objects</h2><MoverSearch aid={res.analysis_id} answer={movers} onAnswer={setMovers} onExample={() => void openMoverExample()} exampleNote={exampleNote} /></section>}
          {!isDisplayOnly(res) && <ShiftStackPanel />}
          {citation && <section className="card" data-testid="citation-card-tools"><h2>Cite the data</h2><p className="hint">The data DOIs of this result, as text.</p>{citationButton}{citationExtras}</section>}
          </>}
          {!science && (
            <section className="card" data-testid="series-card">
              <h2>Image series</h2>
              <p className="hint">Play the SPHEREx images of this position in time order, step through them, blink or combine two of them{storedPreset && storedPreset.has_motion_track !== false ? ", and see the measured motion track" : ""}. Modelled on WiseView (Caselden et al. 2018, ascl:1806.004); our own code.</p>
              <button type="button" className="btn" aria-expanded={seriesOpen} onClick={() => setSeriesOpen(!seriesOpen)} data-testid="open-series">{seriesOpen ? "Hide the image series" : "Play the images"}</button>{" "}
              <button type="button" className="btn" onClick={() => go("spectral")} data-testid="open-coadd">Co-added spectrum</button>
              {citation && <>{" "}{citationButton}</>}
              {citationExtras}
              {!isDisplayOnly(res) && <SuggestedPairs r={res} fovArcmin={res.fov_arcmin ?? lim.default_arcmin} unit={fluxUnit} shown={pairSel} onShow={setPairSel} />}
              {!isDisplayOnly(res) && <DetectorCoadds aid={res.analysis_id} detector={detector} plain />}
              {!isDisplayOnly(res) && <MoverSearch aid={res.analysis_id} answer={movers} onAnswer={setMovers} onExample={() => void openMoverExample()} exampleNote={exampleNote} />}
            </section>
          )}
          <NeossatCard ra={res.ra} dec={res.dec} />
          {!science && seriesOpen && <>
            <Playback r={res} selected={epochSel} onSelect={setEpochSel} fovArcmin={res.fov_arcmin ?? lim.default_arcmin} movers={movers} formPm={formPm} />
            {!isDisplayOnly(res) && <EpochCompare r={res} refId={epochSel} onRef={setEpochSel} compat={compat} onPair={setPairSel} />}
            {storedPreset && storedPreset.has_motion_track !== false && <MotionTrackPanel id={storedPreset.id} />}
          </>}
        </>
      )}
      {!(isHome && !science) && !fooled && (
      <Provenance dois={meta?.release_dois} note={res?.target_evidence
        ? "Cutouts retrieved earlier from the IRSA SPHEREx collections and read from the operator's evidence directory, each checked against its SHA-256 in the ledger; their redistribution terms are unverified (register L-31)."
        : res
        ? `Exposures ${res.epochs.length ? `${res.epochs[0].obs_id} … ${res.epochs[res.epochs.length - 1].obs_id}` : "(none)"} from the IRSA archive (${res.archive_status}); each cutout's URL and sha256 are in the evidence file.`
        : "Archive listings and cutouts come from the IRSA SPHEREx collections; checksums are kept in the evidence file of each analysis."} />
      )}
      </>}
      </div>
      </main>

      <footer className={embed ? undefined : "site-footer"}>
        {embed ? (
          "Data: NASA SPHEREx via NASA/IPAC Infrared Science Archive (IRSA). Not an official NASA product. Images are shown as measured; flagged pixels are drawn in dark red (grey on difference maps)."
        ) : (
          <>
            <FootFold closed={isHome && !science}>
            <nav className="foot-nav" aria-label="More" data-testid="foot-nav">
              <a className="linkish" href={PAGE_HASH.about} data-testid="foot-about">About the name</a>
              <a className="linkish" href={PAGE_HASH.found} data-testid="foot-found">What we found</a>
              <a className="linkish" href={PAGE_HASH.wrong} data-testid="foot-wrong">How we can be wrong</a>
              <a className="linkish" href={PAGE_HASH.fooled} data-testid="foot-fooled">Make a false discovery</a>
              <a className="linkish" href={PAGE_HASH.method} data-testid="foot-method">Method in one page</a>
              <a className="linkish" href={PAGE_HASH.tour} data-testid="judge-tour-open">60-second tour</a>
              <a className="linkish" href="/api/docs" target="_blank" rel="noopener noreferrer" data-testid="foot-api">API</a>
            </nav>
            <div className="foot-cols">
              <section aria-labelledby="fc-data"><p className="foot-h" id="fc-data">DATA</p><p className="foot-line">NASA/IPAC Infrared Science Archive (IRSA), SPHEREx DR1 and QR3.</p></section>
              <section aria-labelledby="fc-credits"><p className="foot-h" id="fc-credits">CREDITS</p>
                <p className="foot-line" data-testid="foot-credits"><a href={REPO_URL} target="_blank" rel="noopener noreferrer" data-testid="repo-link">GitHub repository</a> · <a href={JUDGE_MODE} target="_blank" rel="noopener noreferrer" data-testid="judge-link">Judge Mode</a>. Logos are AI-generated. Most code added after the hackathon deadline was written by AI coding assistants.</p>
                {feedbackOn && <p className="foot-line" data-testid="foot-media"><FeedbackLink testid="foot-feedback" /></p>}</section>
              <section aria-labelledby="fc-judges" data-testid="foot-judges"><p className="foot-h" id="fc-judges">For judges &amp; experts</p>
                <p className="foot-line"><a href={REPORT_PDF} target="_blank" rel="noopener noreferrer" data-testid="foot-report">Read the report (PDF)</a></p>
                <p className="foot-line"><a href={SLIDES_PDF} target="_blank" rel="noopener noreferrer" data-testid="foot-slides">Slides (PDF)</a></p>
                <p className="foot-line"><a href={FILM} data-testid="foot-video" onClick={openFilm}>Watch the video</a></p>
                <p className="foot-line"><a className="small" href={`${REPO_URL}/tree/main/report`} target="_blank" rel="noopener noreferrer" data-testid="foot-latex">LaTeX source on GitHub</a></p></section>
              <section aria-labelledby="fc-teachers" data-testid="foot-teachers"><p className="foot-h" id="fc-teachers">For teachers</p>
                <p className="foot-line"><a href={CLASSROOM_PDF} target="_blank" rel="noopener noreferrer" data-testid="foot-classroom">Classroom activity, 15 minutes (draft PDF)</a></p>
</section>
              <section aria-labelledby="fc-privacy"><p className="foot-h" id="fc-privacy">PRIVACY</p>
                <p className="foot-line" data-testid="foot-privacy">No cookies, no accounts, no analytics. <a href={PAGE_HASH.privacy} data-testid="foot-privacy-link">Privacy</a></p></section>
            </div>
            </FootFold>
            <div className="foot-cols foot-warning">
              <section aria-labelledby="fc-nasa"><p className="foot-h" id="fc-nasa">NOT NASA</p><p className="foot-line" data-testid="foot-disclaimer">Team AETHENOVA · NASA Space Apps Challenge 2026. Independent student project, not endorsed by NASA. Its measurements are experimental: a flag or a significance is not a discovery. Simulated values are labelled SIMULATED.</p></section>
            </div>
          </>
        )}
      </footer>
      <VideoModal open={film} onClose={() => setFilm(false)} src={FILM} returnTo={filmOpener} />
    </div>
  );
}


// The footer's links and columns: folded on the first screen, as they are everywhere else.
function FootFold({ closed, children }: { closed: boolean; children: React.ReactNode }) {
  return closed ? <details className="foot-fold" data-testid="foot-fold"><summary>About, sources and privacy</summary>{children}</details> : <>{children}</>;
}

// The challenge, objective by objective, in plain words (rows in challenge.ts, checked against the stored evidence by a test).
function NameStory({ collapsed = false }: { collapsed?: boolean }) {
  const body = (
    <>
      {STORY.paragraphs.map((t) => <p key={t}>{t}</p>)}
      <AncientPmPanel />
      <p className="hint" data-testid="story-sources">{"Sources: "}{STORY.sources.map((x, i) => <span key={x.label}>{i > 0 && "; "}{x.label}</span>)}.</p>
    </>
  );
  // Explore keeps the story one click away; Science shows it as before.
  if (collapsed) return <details className="story-d" data-testid="name-story"><summary>{STORY.title}</summary>{body}</details>;
  return (
    <aside className="card story" aria-labelledby="story-h" data-testid="name-story">
      <h2 id="story-h">{STORY.title}</h2>
      {body}
    </aside>
  );
}

// Education: two thousand years of proper motion. Data: docs/data/ancient_proper_motion_sources.json via backend/scripts/make_ancient_pm.py. Never used in any HIPPARCHUS result.
function AncientPmPanel() {
  const a = ancientPm;
  return (
    <details className="story-d" data-testid="ancient-pm-panel">
      <summary>Two thousand years of proper motion (education only)</summary>
      <p className="hint"><b>Education only: this is not a result of HIPPARCHUS and is used in no measurement.</b> In 1717 Edmond Halley compared the positions of Aldebaran, Sirius and Arcturus in the old catalogue of Ptolemy (epoch 137 AD) with his own and suspected that the stars move. Today we know the motions precisely from Hipparcos. The table gives, for each star, the catalogue position, the motion expected over {Math.round(a.baseline_years)} years, and the size of the catalogue's own errors.</p>
      <table className="challenge-table">
        <thead><tr><th scope="col">Star</th><th scope="col">Ptolemy 137 AD (ecliptic longitude, latitude)</th><th scope="col">Proper motion today</th><th scope="col">Expected motion since then</th></tr></thead>
        <tbody>
          {a.stars.map((s) => (
            <tr key={s.hip}>
              <th scope="row">{s.name}</th>
              <td className="mono">{s.ptolemy_longitude}, {s.ptolemy_latitude}</td>
              <td className="mono">{s.pm_total_arcsec_per_year.toFixed(2)} arcsec/yr</td>
              <td className="mono">{s.expected_total_motion_arcmin} arcmin ({s.motion_over_ptolemy_sigma_total.toFixed(1)} times the catalogue error width)</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint">Known errors: Ptolemy's positions scatter by about {a.ptolemy_sigma_arcmin.longitude} arcmin in longitude and {a.ptolemy_sigma_arcmin.latitude} arcmin in latitude (Gaussian widths), and his longitudes are on average about 1 degree too small. So only the largest motion, Arcturus, stands clearly above the catalogue noise for a single star; Sirius is marginal and Aldebaran is hidden. The catalogue's epoch is also debated (137 AD is the one used by the cited authors; some argue for earlier). The motions are Hipparcos 1991.25 values applied unchanged over the whole baseline, a straight-line approximation. A 2019 paper argues that Halley's own data held no significant evidence of motion.</p>
      <p className="hint">Sources: {a.sources.halley}; {a.sources.ptolemy}; {a.sources.hipparcos}.</p>
    </details>
  );
}

// The challenge page: each objective in plain words, checked against the stored evidence.
function ChallengePanel() {
  return (
    <details className="card challenge" data-testid="challenge-panel">
      <summary><b>{CHALLENGE_TITLE}</b></summary>
      <p className="hint">{CHALLENGE_NOT_FOUND}</p>
      <p className="hint" data-testid="challenge-paraphrase">{CHALLENGE_PARAPHRASE} <a href={CHALLENGE_URL} target="_blank" rel="noreferrer">Official challenge page</a>.</p>
      <table className="challenge-table">
        <thead><tr><th scope="col">The challenge asks</th><th scope="col">What HIPPARCHUS does</th><th scope="col">Evidence</th></tr></thead>
        <tbody>
          {CHALLENGE_ROWS.map((r) => (
            <tr key={r.objective}>
              <th scope="row">{r.objective}</th>
              <td>{r.feature}</td>
              <td><a href={r.evidence.href} target="_blank" rel="noreferrer">Open the evidence</a></td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

// What a distant planet would need to be caught or refused. Geometry and a stored simulation only (see feasibility.ts); not a detection limit.
function FeasibilityPanel() {
  const [au, setAu] = useState(500);
  const [gap, setGap] = useState(PAIR_GAP_DAYS.min);
  const [flux, setFlux] = useState(20);
  const [phase, setPhase] = useState(0);
  const [lon, setLon] = useState(0);
  const v = assess(au, gap, flux, phase, lon);
  const dd = v.disp;
  return (
    <details className="card feasibility" data-testid="feasibility-panel">
      <summary><b>Feasibility illustration: how far would a distant planet move between two exposures?</b></summary>
      <p className="hint">Feasibility illustration, not a detection limit. It uses geometry and our stored SIMULATED injection test, in flux-error units: there is no calibrated zero point, so no magnitudes. HIPPARCHUS has not found Planet X.</p>
      <div className="row">
        <label>Distance: {au} AU
          <input type="range" min={200} max={1500} step={50} value={au} onChange={(e) => setAu(Number(e.target.value))} aria-valuetext={`${au} astronomical units`} />
        </label>
        <label>Time between the two exposures: {days(gap)}
          <input type="range" min={1} max={400} step={1} value={gap} onChange={(e) => setGap(Number(e.target.value))} aria-valuetext={days(gap)} />
        </label>
        <label>First exposure, day of Earth's year (counted from 0): {phase}
          <input type="range" min={0} max={364} step={1} value={phase} onChange={(e) => setPhase(Number(e.target.value))} aria-valuetext={`day ${phase}`} />
        </label>
        <label>Direction of the body along the ecliptic: {lon} degrees
          <input type="range" min={0} max={359} step={1} value={lon} onChange={(e) => setLon(Number(e.target.value))} aria-valuetext={`${lon} degrees`} />
        </label>
        <label>Source strength at 400 AU: {flux} local flux errors
          <input type="range" min={1} max={40} step={1} value={flux} onChange={(e) => setFlux(Number(e.target.value))} aria-valuetext={`${flux} local flux errors`} />
        </label>
      </div>
      <div role="status" aria-live="polite" className="feas-out" data-testid="feasibility-result">
        <p><b className={`feas-${v.level === "caught" && v.inAperture ? "ok" : v.inAperture ? "warn" : "bad"}`}>{v.summary}</b></p>
        <ul>
          <li>Displacement between the two exposures: {dd.actualArcsec.toFixed(0)} arcsec = {dd.actualPx.toFixed(1)} px (parallax {dd.parallaxArcsec.toFixed(0)} arcsec plus orbital {dd.orbitalArcsec.toFixed(0)} arcsec; 6.15 arcsec pixels). The most it could be for this gap is {dd.maxArcsec.toFixed(0)} arcsec = {dd.maxPx.toFixed(1)} px. At this distance it {v.motion}.</li>
          <li>Brightness: {relativeBrightness(au).toFixed(2)} times its 400 AU brightness (reflected light, inverse fourth power: an assumption). It is {v.flux}.</li>
        </ul>
        <p className="hint">The 8 accepted RW Aur pairs are {PAIR_GAP_DAYS.min} to {PAIR_GAP_DAYS.max} days apart. A body that leaves the {APERTURE_PIXELS}-pixel aperture between two exposures, and even more one that leaves the {CUTOUT_PIXELS}-pixel cutout, needs a search across closely spaced visits, which is the EXPERIMENTAL shift-and-stack, not the pair check. Formula: parallax in arcsec = 206265 × (change of Earth's position across the line of sight, in AU) / (distance in AU), using Earth's positions from the astropy built-in ephemeris; orbital = 360 degrees / P per year with P = distance^1.5 years (circular orbit, seen face-on). The two are added. "The most it could be" takes the largest change of Earth's position over this gap at any time of year, on Earth's eccentric orbit, for a body at ecliptic latitude 0.</p>
      </div>
    </details>
  );
}

// The sensitivity map of SIMULATED slow movers (submission/evidence/planetx_sensitivity_map.json). Rearranged from the stored shift-and-stack run; no detection limit.
function PlanetXMapPanel() {
  return (
    <details className="card feasibility" data-testid="planetx-map-panel">
      <summary><b>SIMULATED: what the stored cutouts could and could not show of a slow distant mover</b></summary>
      <p className="hint">Every figure and number here is SIMULATED: artificial point sources injected into the real RW Aur cutouts. It is a map of the recovered fraction, not a detection limit, and HIPPARCHUS has not found Planet X.</p>
      <img src={planetxMap} width={1400} height={Math.round(1400 * 748 / 2380)} loading="lazy" style={{ width: "100%", height: "auto" }}
        alt="Three panels, all SIMULATED. Two heat maps of the recovered fraction of injected movers against brightness and motion (0 to 1.4 pixels per day) for two groups of close epochs: 0 to 10% at 2 flux errors, 5 to 50% at 3, 25 to 70% at 4, 95 to 100% at 6 and 100% at 8. A third panel shows the blind spot: a body at 400 to 1000 AU moves a cutout width in 19 to 50 days at the earliest, the close epochs are refused as pairs, and the accepted pairs are 182 to 371 days apart." />
      <p className="hint"><b>What the map does not claim.</b> No brightness or mass limit (there is no calibrated photometry); no detection probability (false alarms are not controlled: the static residual of RW Aur stacks to a high signal-to-noise even with shuffled times); one field, 29 pixel cutouts and an assumed Gaussian PSF. Blind spots: the accepted pairs are 182 to 371 days apart but a body at 400 to 1000 AU moves a whole cutout width in 19 to 50 days at the earliest; the epochs close enough in time are refused as pairs because their wavelengths differ; about 42% of the pixels are flagged.</p>
    </details>
  );
}

/** The minutes the busy text and the live-run button name for a live run of a new target (the same "about 5 minutes" as the waiting card). */
const LIVE_RUN_MINUTES = 5;

// The card shown while a request is running, with the progress trail and a cancel button.
function BusyCard({ text, progress, explore = false, onExample, onCancel }: { text: string; progress: Progress | null; explore?: boolean; onExample?: () => void; onCancel?: () => void }) {
  // The message stays; below it, once the server reports, the current step and a bar. role="status" announces the step changes politely.
  const step = progressText(progress);
  const frac = progressFraction(progress);
  return (
    <div className="card busy" role="status" data-testid="busy">
      {/* The original mark, small, above the text. Decorative here (the text says what is happening), so it has no alt text and the busy texts are unchanged. */}
      <div className="busy-logo" data-testid="busy-logo"><Logo kind="mark" alt="" className="busy-mark" /></div>
      {text}
      {step && <p className="hint" data-testid="progress-step">{step}</p>}
      <ProgressTrail progress={progress} live={/^Live run/.test(text)} />
      {step && frac !== null && <progress className="bar" max={100} value={Math.round(frac * 100)} aria-label="Analysis progress" data-testid="progress-bar" />}
      {explore && (!step || frac === null) && <progress className="bar" aria-label="Working" data-testid="progress-bar-wait" />}
      {explore && /Downloading/.test(text) && <p className="hint" data-testid="busy-help">If the server has been resting, it may take about a minute to wake up. Meanwhile you can{" "}
        <button type="button" className="linkish" onClick={onExample} data-testid="busy-example">see a ready example</button>.</p>}
      {onCancel && <p><button type="button" className="btn" onClick={onCancel} data-testid="cancel-run">Cancel</button> <span className="hint">This only stops this page from waiting; the server may still finish the run.</span></p>}
    </div>
  );
}

/** The label that says which run a section's numbers come from: the run id, stored or live, the date and the epoch count. */
function RunTag({ info }: { info: RunInfo }) {
  return <span className="runtag" data-testid="run-tag" data-run={info.id} data-source={info.source}>{describeRun(info)}</span>;
}

// Small label saying whether a result is stored, live or from stored files.
function Badge({ status, stored = false, usesStoredFiles = false }: { status: string; stored?: boolean; usesStoredFiles?: boolean }) {
  // The badge is how the user knows whether they are looking at a live archive
  // answer or at a listing saved earlier while IRSA was unreachable.
  if (stored) return <span className="badge partial">STORED evidence (operator directory)</span>;
  // A stored result reads its stored listing on purpose; it must not suggest that the archive is down.
  if (usesStoredFiles && status === "cached") return <span className="badge partial" data-testid="stored-listing-badge">Stored listing (this result uses stored files)</span>;
  return <span className={`badge ${status}`}>{status === "live" ? "LIVE archive" : status === "cached" ? "CACHED listing (archive offline)" : status.toUpperCase()}</span>;
}

// Errors are shown as the backend wrote them. When the archive is the problem we
// also point to the static Judge Mode page, which needs neither IRSA nor our server.
function RateCountdown({ until }: { until: number }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(t); }, [until]);
  const left = secondsLeft(until, now);
  return (
    <p className="hint" data-testid="rate-wait">
      {left > 0 ? <>You can run another live analysis in <strong role="timer" data-testid="rate-wait-left">{waitText(left)}</strong>. The result on screen is kept; stored targets are not limited.</>
        : <>You can run another live analysis now.</>}
    </p>
  );
}

// Turns a server refusal into a capacity description, or null for any other error.
const capacityOf = (e: unknown): Capacity | null => (e instanceof ApiError ? describeCapacity(e.status, e.message, retrySeconds(e.retryAfter), Date.now()) : null);

// Plain-words card for a failed request, with the countdown and what still works.
function ErrorCard({ msg, code = null, embed = false, waitUntil = null, capacity = null, explore = false }: { msg: string; code?: string | null; embed?: boolean; waitUntil?: number | null; capacity?: Capacity | null; explore?: boolean }) {
  // The "needs a live archive request" answer (a non-default field of view on a stored-only server) is a choice the server made, not an outage.
  // "You already have a request running" is ONE message with one countdown (never the line that says a live run can start now beside it).
  if (capacity?.kind === "running") return <div className="card err" role="alert" data-testid="running-notice"><RunStillFinishing until={waitUntil} /></div>;
  const archive = /IRSA|archive|50[234]|Bad Gateway|timed? ?out|Failed to fetch|NetworkError/i.test(msg) && !/needs a live archive request/.test(msg);
  if (explore && !waitUntil) {
    const pe = plainError(msg, code);
    return (
      <div className="card err" role="alert" data-testid="plain-error">
        <p><b>{pe.what}</b></p>
        <p className="hint" data-testid="error-next">{pe.next}</p>
        <details className="more"><summary>Show the server's message</summary><p className="mono">{msg}</p></details>
      </div>
    );
  }
  return (
    <div className="card err" role="alert">
      {waitUntil ? withoutWait(msg) : msg}
      {waitUntil && <RateCountdown until={waitUntil} />}
      {capacity && <p className="capacity" data-testid="capacity" data-kind={capacity.kind}><strong>Capacity:</strong> {capacity.limit} {capacity.resets} {capacity.works}</p>}
      <p className="hint" data-testid="error-next">To try next: press one of the stored targets (they need no archive), or run the analysis again in a minute.</p>
      {archive && <p className="hint">This looks like an archive or network outage, not a problem with the data.{!embed && <> The static{" "}
        Judge Mode page (link in the footer) shows every result and image without live services.</>}</p>}
    </div>
  );
}

/** Explore, a live archive result for a position that is not a stored star: one plain card and one button. The best-covered detector is chosen for the visitor;
 *  the detector choice, the query hashes and the releases are behind "Show details". */
function FoundCard({ obs, onAnalyze, busy, details }: { obs: Observations; onAnalyze: (d: string) => void; busy: boolean; details: React.ReactNode }) {
  const best = bestDetector(obs.per_detector);
  return (
    <section className="card found" data-testid="found-card" aria-labelledby="found-h">
      <h2 id="found-h" className="sr-only">Photos found</h2>
      {best
        ? <>
          <p className="found-text" data-testid="found-text">We found {best.n} photos of this spot. Want us to analyse them? It takes about 5 minutes.</p>
          <p><button type="button" className="primary" disabled={busy} data-testid="found-analyze" onClick={() => onAnalyze(best.detector)}>Analyse these photos</button></p>
        </>
        : <p className="found-text" data-testid="found-text">We found no photos of this spot.</p>}
      <details className="more" data-testid="found-details"><summary>Show details</summary>{details}</details>
    </section>
  );
}

// The observations panel: picks a detector and lists its exposures.
function ObsPanel({ obs, detector, onDetector }: { obs: Observations; detector: string; onDetector: (d: string) => void }) {
  return (
    <section className="card">
      <h2>Archive search <Badge status={obs.archive_status} stored={!!obs.target_evidence} /></h2>
      <p>{obs.observations.length} SPHEREx science exposures cover this position.</p>
      <div className="dets">
        {Object.entries(obs.per_detector).sort().map(([d, n]) => obs.target_evidence
          ? <span key={d} className="det">{d}: {n}</span>
          : <button key={d} className="det" aria-pressed={d === detector} onClick={() => onDetector(d)}>{d}: {n}</button>)}
      </div>
      {obs.target_evidence
        ? <p className="hint" data-testid="obs-stored">{obs.target_evidence.message}</p>
        : <p className="hint">Pick a detector, then “2. Analyze epochs”. Each detector covers its own wavelength range.</p>}
      <ul className="src">
        {(obs.sources ?? []).map((s) => (
          <li key={s.release}>
            <span>{s.release} query</span>{" "}
            <span className="mono">sha256 {s.sha256.slice(0, 12)}…</span>
          </li>
        ))}
      </ul>
      {obs.errors.length > 0 && <p className="warn">Archive errors: {obs.errors.join("; ")}</p>}
      {obs.fov && <p className={obs.fov.cutouts_available ? "hint" : "warn"} data-testid="obs-fov">Field of view {fmtArcmin(obs.fov.fov_arcmin)}: {obs.fov.message} The listing above is the same for every field of view.</p>}
    </section>
  );
}

// The field of view the series was cut at, in words, for headers and captions: the default is named as such.
const fovWords = (arcmin: number, def: number) => `${fmtArcmin(arcmin)}${arcmin === def ? " (default)" : ""}`;

// Short summary of the analysis: counts, field size and run label.
function Summary({ r, fovArcmin, defaultArcmin }: { r: Analysis; fovArcmin: number; defaultArcmin: number }) {
  const changed = r.comparisons.filter((c) => c.changed).length;
  const rc = ruleCounts(r);
  return (
    <section className="card">
      <h2>{r.target_evidence ? `${r.target_evidence.name}, ${r.detector}` : r.detector} at RA {r.ra}, Dec {r.dec} <Badge status={r.archive_status} stored={!!r.target_evidence} usesStoredFiles={!!(r.stored_result || r.stored_example)} /> <span className="fov-tag" data-testid="result-fov">Field of view {fovWords(fovArcmin, defaultArcmin)}</span></h2>
      <p className="hint"><RunTag info={runInfo(r)} /></p>
      <div className="stats" data-testid="run-stats">
        <div><b>{r.n_epochs}</b><span>{r.target_evidence ? "stored epochs" : "epochs downloaded"}</span></div>
        <div><b>{r.n_usable}</b><span>passed quality checks</span></div>
        <div><b>{r.comparisons.length}</b><span>valid comparisons</span></div>
        <div data-testid="stat-changes"><b>{changed}</b><span>changes ≥ 5<Term k="sigma">σ</Term> (photon noise only)</span>{rc.central != null && <small className="hint" data-testid="stat-floors">{rc.central} pass the central floor, {rc.conservative ?? "n/a"} the conservative floor</small>}</div>
        <div><b>{nullTestText(r).ran ? r.null_tests.length : "none"}</b><span>{nullTestText(r).ran ? "same-visit null tests" : "null test not possible"}</span></div>
      </div>
      {!nullTestText(r).ran && <p className="hint" data-testid="null-test-status">{nullTestText(r).detail}</p>}
      {r.comparisons.length === 0 && (
        <p className="refuse">
          <b>No valid comparison.</b> HIPPARCHUS will not compare these observations, for the reasons below. That is a result, not a failure.
        </p>
      )}
      <ul className="refusals">
        {Object.entries(r.refused_pairs).map(([code, n]) => (
          <li key={code}><Chip kind="refused" /> <b>{n} pairs refused: {words(code)}.</b> {REFUSAL_TEXT[code] ?? ""}</li>
        ))}
      </ul>
      <a className="btn" href={`${API}/analysis/${r.analysis_id}/evidence.json`}>Download evidence (JSON)</a>
      <span className="hint"> Every identifier, checksum, setting and number behind this page.</span>
      {" "}
      <a className="btn" href={`${API}/analysis/${r.analysis_id}/report.tex.zip`} data-testid="latex-download">Download LaTeX source</a>
      <span className="hint"> The source of the report: a zip with report.tex and its figures. For the finished document use Download PDF.</span>
    </section>
  );
}

// Time-ordered chart of the epochs; clicking a point selects that epoch.
function Timeline({ r, selected, onSelect, highlighted, compat, fovArcmin }: { r: Analysis; selected: string | null; onSelect: (id: string) => void; highlighted: string[]; compat: Compat | null; fovArcmin: number }) {
  // The strip is drawn at its real screen width, so its 12 px date labels stay 12 px on a 390 px phone.
  const [W, chartRef] = useChartWidth();
  // With a first epoch selected, epochs that cannot be compared with it are drawn hollow and say why.
  const verdict = new Map((compat?.others ?? []).map((c) => [c.obs_id, c]));
  if (r.epochs.length === 0) {
    return <section className="card"><h2>Timeline</h2><p className="hint" role="status">No exposures to show: the archive returned no usable epochs for this detector and position.</p></section>;
  }
  // We place the epochs on a real time axis (MJD), so gaps between visits are visible.
  const pad = 20;
  const t0 = Math.min(...r.epochs.map((e) => e.mjd)), t1 = Math.max(...r.epochs.map((e) => e.mjd));
  const x = (m: number) => pad + ((m - t0) / Math.max(t1 - t0, 1)) * (W - 2 * pad);
  // 56 epochs fall in 3 visits, so the dots lay on top of each other and no epoch could be picked. Dots that would overlap are stacked
  // above and below the axis (a beeswarm), so every dot keeps its true date and every dot can be clicked.
  const lay = beeswarm(r.epochs.map((e) => x(e.mjd)), 11, 11);
  const H = 70 + Math.max(0, lay.rows - 3) * 11;
  const mid = H / 2 - 5;
  const byDate = (m: number) => new Date((m - 40587) * 86400000).toISOString().slice(0, 10);
  return (
    <section className="card">
      <h2>Timeline <RunTag info={runInfo(r)} /></h2>
      <div ref={chartRef as React.RefObject<HTMLDivElement>}>
      <svg viewBox={`0 0 ${W} ${H}`} className="timeline" data-testid="timeline" role="img" aria-label="Epochs over time">
        <line x1={pad} x2={W - pad} y1={mid} y2={mid} className="axis" />
        {r.epochs.map((e, i) => (
          <circle key={e.obs_id} cx={x(e.mjd)} cy={mid + lay.offsets[i]} r={selected === e.obs_id || highlighted.includes(e.obs_id) ? 7 : 5}
            className={`${e.usable ? "ok" : "bad"} ${selected && verdict.has(e.obs_id) && !verdict.get(e.obs_id)!.comparable ? "dim" : ""} ${highlighted.includes(e.obs_id) ? "hl" : ""}`} onClick={() => onSelect(e.obs_id)}
            tabIndex={0} role="button" aria-pressed={selected === e.obs_id}
            aria-label={`Epoch ${e.obs_id}, ${e.date_obs}, ${epochDetector(e, r.detector)}, ${fmt(e.wavelength_um, 3)} micrometres, ${e.usable ? "usable" : "rejected"}${selected && verdict.has(e.obs_id) ? (verdict.get(e.obs_id)!.comparable ? ", comparable with the selected epoch" : ", cannot be compared with the selected epoch") : ""}`}
            onKeyDown={(k) => { if (k.key === "Enter" || k.key === " ") { k.preventDefault(); onSelect(e.obs_id); } }}>
            <title>{`${e.obs_id}  ${e.date_obs}  ${epochDetector(e, r.detector)}  λ=${fmt(e.wavelength_um, 3)} µm  ${e.usable ? "usable" : "rejected"}${selected && verdict.has(e.obs_id) && !verdict.get(e.obs_id)!.comparable ? `  not comparable with ${selected}: ${verdict.get(e.obs_id)!.codes.join(", ")}` : ""}`}</title>
          </circle>
        ))}
        <text x={pad} y={H - 4} className="tick">{byDate(t0)}</text>
        <text x={W - pad} y={H - 4} className="tick" textAnchor="end">{byDate(t1)}</text>
      </svg>
      </div>
      <p className="hint"><span className="dot ok" /> usable <span className="dot bad" /> rejected by the quality checks. <span className="dot dim" /> hollow: cannot be compared with the selected epoch. Click an epoch to inspect it or to use it as the first epoch below. <span data-testid="timeline-fov">Every cutout of this series is {fmtArcmin(fovArcmin)} wide.</span></p>
      <SeriesChart id="chart-wavelength" title="Wavelength against time" yLabel="wavelength at target (µm)" points={wavelengthSeries(r.epochs)} selected={selected}
        highlighted={highlighted} onSelect={onSelect} note="Every epoch; only epochs at the same wavelength can be compared." />
      <SeriesChart id="chart-flux" title="Flux against time" yLabel="aperture flux (MJy/sr summed over aperture pixels)" points={fluxSeries(r.epochs, r.comparisons)} selected={selected}
        highlighted={highlighted} onSelect={onSelect} note="Epochs inside a valid pair, with the pair's flux error. Points at different wavelengths are not comparable with each other." />
    </section>
  );
}

// The image series player: frame by frame, blink and add/subtract with the overlays.
function Playback({ r, selected, onSelect, fovArcmin, movers, formPm }: { r: Analysis; selected: string | null; onSelect: (id: string) => void; fovArcmin: number; movers?: MoversAnswer | null; formPm?: FormMotion | null }) {
  const usable = useMemo(() => r.epochs.filter((e) => e.usable), [r]);
  const [playing, setPlaying] = useState(false);
  const [inspect, setInspect] = useState(false);
  // An explicit, labelled option: flagged epochs are shown as images (never measured). It is ON by default (every epoch with an image is played, flagged ones labelled); unticking it returns to the usable epochs only.
  const [showFlagged, setShowFlagged] = useState(true);
  const [loop, setLoop] = useState(true);
  const [showMotion, setShowMotion] = useState(true);
  const [showGaia, setShowGaia] = useState(false);
  const [gaia, setGaia] = useState<GaiaFrame | null>(null);
  const [showWise, setShowWise] = useState(false);
  const [wise, setWise] = useState<GaiaFrame | null>(null);
  const [gaiaFailed, setGaiaFailed] = useState(false);
  const [wiseFailed, setWiseFailed] = useState(false);
  const [speed, setSpeed] = useState<number>(1);
  const [crossfade, setCrossfade] = useState(true);
  const reducedMotion = typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const [px, setPx] = useState<EpochPixels | null>(null);
  const [pxErr, setPxErr] = useState<string | null>(null);
  const sequence = useMemo(() => playbackEpochs(r.epochs, showFlagged), [r, showFlagged]);
  const flagged = hasFlagged(r.epochs);
  const ep: Epoch | undefined = r.epochs.find((e) => e.obs_id === selected) ?? usable[0] ?? r.epochs[0];
  const glossary = useFlagGlossary(flagged);
  const motion = useMotion(r, ep?.obs_id, formPm);
  useEffect(() => { setShowFlagged(true); setPlaying(false); }, [r.analysis_id]);
  // North, east and the pixel scale of every frame (from its WCS), for the compass and the scale bar on each frame; one request per analysis.
  const [geoms, setGeoms] = useState<Record<string, FrameGeometry>>({});
  useEffect(() => {
    setGeoms({});
    return observe<{ epochs: Record<string, FrameGeometry> }>(`/explore/frame_geometry/${r.analysis_id}`, (g) => setGeoms(g.epochs), () => setGeoms({}));
  }, [r.analysis_id]);
  const [animBusy, setAnimBusy] = useState(false);
  const [animMsg, setAnimMsg] = useState<string | null>(null);
  useEffect(() => { setAnimMsg(null); }, [r.analysis_id]);
  // The file is built on the server from the frames the player shows (same order, same speed), then saved from here.
  async function downloadAnimation(format: AnimationFormat) {
    setAnimBusy(true); setAnimMsg(null);
    try {
      const resp = await fetch(animationUrl(API, r.analysis_id, format, speed, showFlagged));
      if (!resp.ok) { setAnimMsg(animationError(format, resp.status)); return; }
      const url = URL.createObjectURL(await resp.blob());
      const a = document.createElement("a"); a.href = url; a.download = `hipparchus_${r.analysis_id}.${format}`;
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch { setAnimMsg(animationError(format, 0)); } finally { setAnimBusy(false); }
  }

  // Chronological playback steps through every epoch with an image by default, or through the usable ones when the flagged option is off: a rejected frame
  // would flash a saturated or flagged image and look like a real change, so then every flagged frame is labelled as such.
  useEffect(() => {
    if (!playing || sequence.length === 0) return;
    const id = setInterval(() => {
      if (!keepsPlaying(sequence, ep?.obs_id, loop)) { setPlaying(false); return; }
      const nx = stepEpoch(sequence, ep?.obs_id, 1, loop);
      if (nx) onSelect(nx.obs_id);
    }, frameDelay(speed));
    return () => clearInterval(id);
  }, [playing, sequence, ep, onSelect, speed, loop]);

  // Keyboard shortcuts (Space, Left, Right, L): one listener for the life of the player, calling the current handlers through a ref. See playerKeys.ts for when a key is left alone.
  const keyAction = useRef<(k: PlayerKey) => void>(() => undefined);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { const box = document.querySelector("[data-testid=epoch-section]")?.getBoundingClientRect();
      if (!box || box.bottom < 0 || box.top > window.innerHeight) return;    // the player is not on screen: the page keeps its keys (Space scrolls)
      const k = playerKey({ key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, altKey: e.altKey, shiftKey: e.shiftKey, defaultPrevented: e.defaultPrevented, target: e.target as Element | null }); if (k) { e.preventDefault(); keyAction.current(k); } };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Gaia DR3 positions at this frame's date; fetched only when switched on, for the frame in view.
  useEffect(() => {
    setGaia(null); setGaiaFailed(false);
    if (!showGaia || !ep) return;
    return observe<GaiaFrame>(gaiaPath(r.analysis_id, ep.obs_id), (v) => { if (validGaia(v)) setGaia(v); else setGaiaFailed(true); }, () => setGaiaFailed(true));
  }, [showGaia, ep?.obs_id, r.analysis_id]);

  // CatWISE2020 positions at this frame's date (the WISE overlay); same path as the Gaia overlay, fetched only when switched on.
  useEffect(() => {
    setWise(null); setWiseFailed(false);
    if (!showWise || !ep) return;
    return observe<GaiaFrame>(catwisePath(r.analysis_id, ep.obs_id), (v) => { if (validGaia(v)) setWise(v); else setWiseFailed(true); }, () => setWiseFailed(true));
  }, [showWise, ep?.obs_id, r.analysis_id]);

  // Native pixels for the inspector; fetched only when it is open.
  useEffect(() => {
    setPx(null); setPxErr(null);
    if (!inspect || !ep) return;
    return observe<EpochPixels>(`/explore/pixels/${r.analysis_id}/epoch/${ep.obs_id}`, setPx, setPxErr);
  }, [inspect, ep?.obs_id, r.analysis_id]);

  if (!ep) return null;
  const togglePlay = () => { if (!playing && !loop && !keepsPlaying(sequence, ep.obs_id, false) && sequence.length) onSelect(sequence[0].obs_id); setPlaying(!playing); setInspect(false); };
  const stepBy = (dir: 1 | -1) => { setPlaying(false); const x = stepEpoch(sequence, ep.obs_id, dir, loop); if (x) onSelect(x.obs_id); };
  keyAction.current = (k) => { if (k === "toggle") { if (canPlay(r.epochs, showFlagged)) togglePlay(); } else if (k === "loop") setLoop(!loop); else if (sequence.length > 1) stepBy(k === "back" ? -1 : 1); };
  const te = r.target_evidence;
  const glossaryOf = te ? { ...glossary, ...te.flag_glossary } : glossary;
  return (
    <section className="card epoch" data-testid="epoch-section">
      <h2><Term k="epoch">Epoch</Term> {ep.obs_id} <RunTag info={runInfo(r)} /></h2>
      <div className="split">
        <div>
          {inspect && px ? (
            <PixelViewer key={ep.obs_id} title={`SPHEREx ${px.meta.detector} ${ep.obs_id}`} frames={[{ label: ep.obs_id, data: px.image }]}
              masked={px.masked} kind="flux" unit={px.unit} x={px.x} y={px.y} rAp={px.aperture_radius_px}
              annulus={px.sky_annulus_px} pixelArcsec={px.pixel_arcsec} fileStem={`hipparchus_${ep.obs_id}`}
              meta={epochMetaLines(px.meta)} overlaysPath={overlaysPath(r.analysis_id, ep.obs_id)} />
          ) : (
            // The PNG keeps one brightness scale for all epochs, which is what playback needs.
            <>
            <div className="cb-img" data-testid="epoch-frame">
              <CrossfadeImage src={`${API}/analysis/${r.analysis_id}/epoch/${ep.obs_id}.png`} alt={`SPHEREx cutout ${ep.obs_id}, ${ep.date_obs}, ${ep.usable ? "usable" : epochStatusText(ep)}`} className="sky"
                fadeMs={crossfade && playing ? fadeMs(speed, reducedMotion) : 0}
                preload={(() => { const nx = stepEpoch(sequence, ep.obs_id, 1, true); return nx ? `${API}/analysis/${r.analysis_id}/epoch/${nx.obs_id}.png` : undefined; })()} />
              {(te || formPm) && showMotion && motion && (ep.shape ?? geoms[ep.obs_id]?.shape) && <MotionOverlay motion={motion} shape={(ep.shape ?? geoms[ep.obs_id]?.shape)!} />}
              {geoms[ep.obs_id] && <FrameCompass geometry={geoms[ep.obs_id]} />}
              {showGaia && gaia && <GaiaOverlay gaia={gaia} />}
              {showWise && wise && <GaiaOverlay gaia={wise} kind="catwise" />}
              {movers && (ep.shape ?? movers.shape) && <MoverOverlay movers={movers} obsId={ep.obs_id} shape={(ep.shape ?? movers.shape)!} />}
              <span className="frame-date" data-testid="frame-date">{frameDate(ep)}</span>
              {!ep.usable && <span className="frame-flag" data-testid="frame-flag">{FLAGGED_BANNER}</span>}
            </div>
            {(te || formPm) && showMotion && motion && motion.objects.length > 0 && (ep.shape ?? geoms[ep.obs_id]?.shape) && <p className="hint" data-testid="motion-note">Dashed path: predicted from the stored proper motion of this star, not a detection.</p>}
            {showGaia && gaia && <p className="hint" data-testid="gaia-caption">{gaiaCaption(gaia)}</p>}
            {showWise && wise && <p className="hint" data-testid="catwise-caption">{gaiaCaption(wise, "CatWISE2020")}</p>}
            {showGaia && overlayStatus("Gaia DR3", gaia, gaiaFailed, !ep.usable) && <p className="hint" role="status" data-testid="gaia-status">{overlayStatus("Gaia DR3", gaia, gaiaFailed, !ep.usable)}</p>}
            {showWise && overlayStatus("CatWISE2020", wise, wiseFailed, !ep.usable) && <p className="hint" role="status" data-testid="catwise-status">{overlayStatus("CatWISE2020", wise, wiseFailed, !ep.usable)}</p>}
            <p className="hint" data-testid="frame-caption">{frameCaption(sequence.length ? sequence : [ep], ep)}</p>
            </>
          )}
          {maskNote(ep.issues) && <p className="hint mask-note" data-testid="mask-note" role="note"><span className="dot bad" /> {maskNote(ep.issues)}</p>}
          <p className="hint" data-testid="epoch-fov">Field of view {fmtArcmin(fovArcmin)} (the cutout is this wide, centred on the position).</p>
          {inspect && !px && !pxErr && <p className="hint" role="status">Loading native pixels…</p>}
          {pxErr && <p className="err-inline" role="alert">Pixel inspector unavailable ({pxErr}); showing the rendered image.</p>}
          {!te && !formPm && <p className="hint" data-testid="no-predicted-path">No predicted path is drawn: no proper motion is known for this position (give one in the form to see it).</p>}
          {(te || formPm) && motion && motion.objects.length > 0 && (
            <label className="check"><input type="checkbox" checked={showMotion} onChange={(e) => setShowMotion(e.target.checked)} data-testid="show-motion" /> {te || formPm?.source === "stored" ? STORED_MOTION_CHECKBOX : FORM_MOTION_CHECKBOX}</label>
          )}
        </div>
        <div>
          <button onClick={togglePlay} disabled={!canPlay(r.epochs, showFlagged)}>{playing ? "Pause" : showFlagged ? PLAY_ALL_LABEL : PLAY_USABLE_LABEL}</button>{" "}
          <button onClick={() => stepBy(-1)} disabled={sequence.length < 2} data-testid="step-back" aria-label="Previous frame">◀ Step</button>{" "}
          <button onClick={() => stepBy(1)} disabled={sequence.length < 2} data-testid="step-forward" aria-label="Next frame">Step ▶</button>{" "}
          <button aria-pressed={inspect} onClick={() => { setInspect(!inspect); setPlaying(false); }}>{inspect ? "Back to playback image" : "Inspect native pixels"}</button>
          {" "}<button type="button" onClick={() => void downloadAnimation("gif")} disabled={sequence.length < 2 || animBusy} data-testid="download-animation" title={ANIMATION_HINT}>{animBusy ? "Making the animation…" : ANIMATION_LABEL}</button>
          {" "}<button type="button" className="linkish" onClick={() => void downloadAnimation("mp4")} disabled={sequence.length < 2 || animBusy} data-testid="download-animation-mp4">MP4</button>
          {animMsg && <p className="hint" role="status" data-testid="animation-status">{animMsg}</p>}
          <p className="hint" data-testid="player-keys-hint">{PLAYER_KEYS_HINT}</p>
          <div className="player-opts">
            <label>Speed <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} data-testid="player-speed" aria-label="Playback speed">
              {SPEEDS.map((v) => <option key={v} value={v}>{speedLabel(v)}</option>)}</select></label>
            <label className="check"><input type="checkbox" checked={showGaia} onChange={(e) => setShowGaia(e.target.checked)} data-testid="show-gaia" /> Show Gaia DR3 positions at this frame's date</label>
            <label className="check"><input type="checkbox" checked={showWise} onChange={(e) => setShowWise(e.target.checked)} data-testid="show-catwise" /> Show CatWISE2020 positions at this frame's date</label>
            <label className="check"><input type="checkbox" checked={loop} onChange={(e) => setLoop(e.target.checked)} data-testid="player-loop" /> Loop</label>
            <label className="check"><input type="checkbox" checked={crossfade && !reducedMotion} disabled={reducedMotion} onChange={(e) => setCrossfade(e.target.checked)} data-testid="player-crossfade" /> Crossfade between frames{reducedMotion ? " (off: reduced motion)" : ""}</label>
          </div>
          {flagged && (
            <label className="check show-flagged"><input type="checkbox" checked={showFlagged} onChange={(e) => { setShowFlagged(e.target.checked); setPlaying(false); }} data-testid="show-flagged" /> {SHOW_FLAGGED_LABEL}</label>
          )}
          {flagged && usable.length < 2 && !showFlagged && <p className="hint" data-testid="play-hint">Playback of usable epochs needs at least two usable epochs ({usable.length} here). The option above shows the flagged ones as images instead; it never turns them into measurements.</p>}
          <table className="kv"><tbody>
            <tr><th scope="row">Observed (UTC)</th><td>{ep.date_obs}</td></tr>
            <tr><th scope="row">MJD</th><td>{fmt(ep.mjd, 5)}</td></tr>
            {ep.detector && <tr><th scope="row">Detector</th><td>{ep.detector}</td></tr>}
            <tr><th scope="row">Wavelength at star</th><td>{fmt(ep.wavelength_um, 4)} µm (channel width {fmt(ep.bandwidth_um, 4)} µm)</td></tr>
            <tr><th scope="row">Status</th><td className={ep.usable ? "okt" : "badt"}>{epochStatusText(ep)}</td></tr>
            <tr><th scope="row">Release</th><td>{ep.provenance.obs.release} (doi:{ep.provenance.obs.doi})</td></tr>
            <tr><th scope="row">Source file</th><td>{te ? <span>stored cutout</span> : <span>IRSA cutout</span>} <span className="mono">sha256 {ep.provenance.cutout.sha256.slice(0, 12)}…</span></td></tr>
          </tbody></table>
          <FlagExplainer e={ep} glossary={glossaryOf} stored={!!te} />
          {ep.issues.length > 0 && (
            <ul className="issues">{ep.issues.map((i, k) => <li key={k} className={i.severity}>{i.severity === "reject" ? "✗" : "!"} {typo(i.message)}</li>)}</ul>
          )}
        </div>
      </div>
      {(te || formPm) && motion && showMotion && !inspect && <MotionNotice motion={motion} />}
    </section>
  );
}

// Offers epoch pairs that can be compared, and shows the one the visitor picks.
function SuggestedPairs({ r, fovArcmin, unit, shown, onShow }: { r: Analysis; fovArcmin: number; unit: FluxUnit; shown: Pair | null; onShow: (p: Pair) => void }) {
  const [sel, setSel] = useState<Pair | null>(null);
  const list = useMemo(() => suggestedPairs(r.comparisons, r.null_tests), [r.comparisons, r.null_tests]);
  const dates = useMemo(() => new Map(r.epochs.map((e) => [e.obs_id, e.date_obs.slice(0, 10)])), [r.epochs]);
  useEffect(() => { setSel(null); }, [r.analysis_id]);
  return (
    <div data-testid="suggested-pairs">
      <h3>Suggested pairs at the same wavelength</h3>
      {list.length === 0
        ? <p className="hint" data-testid="suggested-none">No two images of this position were taken at nearly the same wavelength, so there is no pair to suggest.</p>
        : <ul className="suggested">
            {list.map((s) => (
              <li key={s.pair.pair_id}>
                {/* A valid pair becomes THE comparison shown above (its A and B dates change); a same-visit control keeps its own view under the list. */}
                <button type="button" className="linkish" data-testid="suggested-pair" aria-pressed={s.valid ? shown?.pair_id === s.pair.pair_id : sel?.pair_id === s.pair.pair_id}
                  onClick={() => { if (s.valid) { setSel(null); onShow(s.pair); document.querySelector('[data-testid="stage"]')?.scrollIntoView({ block: "center" }); } else setSel(sel?.pair_id === s.pair.pair_id ? null : s.pair); }}>{suggestedLabel(s, (id) => dates.get(id) ?? id)}</button>
              </li>
            ))}
          </ul>}
      {sel && <PairView r={r} p={sel} fovArcmin={fovArcmin} unit={unit} />}
    </div>
  );
}

// Table of all epoch pairs with their verdicts; clicking a row selects the pair.
function Pairs({ r, selected, onSelect, unit, onUnit }: { r: Analysis; selected: Pair | null; onSelect: (p: Pair) => void; unit: FluxUnit; onUnit: (u: FluxUnit) => void }) {
  const rows = [...r.comparisons].sort((a, b) => Math.abs(b.significance ?? 0) - Math.abs(a.significance ?? 0));
  if (rows.length === 0 && r.null_tests.length === 0) return null;
  return (
    <section className="card">
      <h2>Valid comparisons <RunTag info={runInfo(r)} /></h2>
      <fieldset className="unit-choice" data-testid="flux-unit">
        <legend>Unit of the flux columns (default: MJy/sr summed over aperture pixels)</legend>
        <label className="check"><input type="radio" name="pair-unit" checked={unit === "native"} onChange={() => onUnit("native")} /> MJy/sr summed over aperture pixels (as measured)</label>
        <label className="check"><input type="radio" name="pair-unit" checked={unit === "mjy"} onChange={() => onUnit("mjy")} /> mJy in the aperture (converted)</label>
      </fieldset>
      <table className="pairs" data-testid="pairs-table">
        <thead><tr><th>Earlier</th><th>Later</th><th>Δt (days)</th><th><Term k="wavelength">λ</Term> (µm)</th><th>Flux change ({unitShort(unit)})</th><th><Term k="sigma">Significance (statistical)</Term></th><th><Term k="floor">With floor</Term> (conservative · central)</th><th>Centroid shift</th><th>Control star</th></tr></thead>
        <tbody>
          {[...rows, ...r.null_tests].map((p) => (
            <tr key={p.pair_id} onClick={() => onSelect(p)} className={selected?.pair_id === p.pair_id ? "sel" : ""}
              tabIndex={0} aria-selected={selected?.pair_id === p.pair_id}
              onKeyDown={(k) => { if (k.key === "Enter" || k.key === " ") { k.preventDefault(); onSelect(p); } }}>
              <td className="mono">{p.a}</td><td className="mono">{p.b}</td>
              <td>{fmt(p.dt_days, 1)}{p.dt_days < 0.5 ? " (null test)" : ""}</td>
              <td>{fmt(p.lambda_a_um, 3)} / {fmt(p.lambda_b_um, 3)}</td>
              <td>{fmtFlux(inUnit(p.delta_flux, p.sr_per_pixel, unit), unit)} ± {fmtFlux(inUnit(p.delta_flux_err, p.sr_per_pixel, unit), unit)}</td>
              <td className={p.changed ? "badt" : ""}>{fmt(p.significance, 1)}σ <Chip kind={p.changed ? "changed" : "notsig"} /></td>
              <td>{p.significance_with_floor_conservative != null ? `${fmt(p.significance_with_floor_conservative, 1)}σ · ${p.significance_with_floor != null ? fmt(p.significance_with_floor, 1) : "n/a"}σ` : p.significance_with_floor != null ? `${fmt(p.significance_with_floor, 1)}σ` : "n/a"}</td>
              <td>{fmt(p.centroid_shift_arcsec.total, 2)}″</td>
              <td>{controlCell(p)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint" data-testid="flux-unit-note">Flux change: {unitLabel(unit)}. It is the aperture sum above the local sky, after removing the pipeline's zodiacal-light model. The significance does not depend on the unit.</p>
      {r.calibration_floor && (
        <p className="hint" data-testid="floor-note">
          Calibration floor (EXPERIMENTAL): {(100 * r.calibration_floor.floor).toFixed(1)}% ({fmtSize(floorMag(r.calibration_floor.floor) ?? NaN)} mag) (68% interval {(100 * r.calibration_floor.interval_68[0]).toFixed(1)}–{(100 * r.calibration_floor.interval_68[1]).toFixed(1)}%,
          95% upper limit {(100 * r.calibration_floor.upper_95).toFixed(1)}% ({fmtSize(floorMag(r.calibration_floor.upper_95) ?? NaN)} mag)), measured from {r.calibration_floor.n_ratios} control-star ratios, all in the stored RW Aur evidence, so it is poorly constrained.
          "Significant with floor" is decided with the conservative value, the 95% upper limit; the central value is shown beside it. Both sit next to the
          statistical significance and replace nothing; the detection rule is unchanged.
          {r.calibration_floor.control_floor && <span data-testid="control-floor-note"> EXPERIMENTAL: a later run on 24 control stars measured {(100 * r.calibration_floor.control_floor.floor).toFixed(1)}% (68% interval {(100 * r.calibration_floor.control_floor.interval_68[0]).toFixed(1)}–{(100 * r.calibration_floor.control_floor.interval_68[1]).toFixed(1)}%). All 24 stars occupy one 1.1° patch. The estimate cannot represent the whole sky. It replaces no published number and changes no verdict.</span>}
        </p>
      )}
    </section>
  );
}

// Turns the metadata of one epoch image into labelled text lines.
function epochMetaLines(m: EpochPixels["meta"]): Record<string, string> {
  return {
    Exposure: `${m.obs_id} (${m.detector}, ${m.release ?? "?"}${m.doi ? `, doi:${m.doi}` : ""})`,
    "Observed (UTC)": m.date_obs,
    "Wavelength at star": `${m.wavelength_um?.toFixed(4)} µm, channel width ${m.bandwidth_um?.toFixed(4)} µm`,
    "Cutout sha256": m.cutout_sha256 ?? "n/a",
  };
}

// The detail view of one pair: images, numbers and the checks behind the verdict.
function PairView({ r, p, fovArcmin, unit }: { r: Analysis; p: Pair; fovArcmin: number; unit: FluxUnit }) {
  const [px, setPx] = useState<PairPixels | null>(null);
  const [pxErr, setPxErr] = useState<string | null>(null);
  // One zoom and pan for the three panels, so the same pixel stays under the eye.
  const [shared, setShared] = useState<View | null>(null);
  useEffect(() => {
    setPx(null); setPxErr(null); setShared(null);
    return observe<PairPixels>(`/explore/pixels/${r.analysis_id}/pair/${p.pair_id}`, setPx, setPxErr);
  }, [r.analysis_id, p.pair_id]);
  const base = `${API}/analysis/${r.analysis_id}/pair/${p.pair_id}`;
  const h = px?.shape[0] ?? 0, w = px?.shape[1] ?? 0;
  const v = shared ?? { zoom: 1, cx: (w - 1) / 2, cy: (h - 1) / 2 };
  const common = px && {
    masked: px.masked, x: px.x, y: px.y, rAp: px.aperture_radius_px, annulus: px.sky_annulus_px,
    pixelArcsec: px.pixel_arcsec, view: v, onView: setShared,
  };
  const pairMeta = px && {
    Earlier: `${px.meta_a.obs_id}, ${px.meta_a.date_obs}, ${px.meta_a.wavelength_um?.toFixed(4)} µm (${px.meta_a.release ?? "?"}${px.meta_a.doi ? `, doi:${px.meta_a.doi}` : ""})`,
    Later: `${px.meta_b.obs_id}, ${px.meta_b.date_obs}, ${px.meta_b.wavelength_um?.toFixed(4)} µm (${px.meta_b.release ?? "?"}${px.meta_b.doi ? `, doi:${px.meta_b.doi}` : ""})`,
    Detector: px.meta_a.detector,
    Grid: "later epoch resampled onto the earlier epoch's pixels",
  };
  return (
    <section className="card">
      <h2>Comparison {p.a} → {p.b} <RunTag info={runInfo(r)} /></h2>
      <p className="hint" data-testid="pair-fov">Field of view {fmtArcmin(fovArcmin)}, the same for both epochs.</p>
      {pxErr && <p className="err-inline" role="alert">Pixel explorer unavailable ({pxErr}); showing the rendered images.</p>}
      <div className="grid4">
        {px && common && pairMeta ? (
          <>
            <figure>
              <PixelViewer title="Blink, shared colour scale" frames={[{ label: p.a, data: px.a }, { label: p.b, data: px.b }]}
                kind="flux" unit={px.unit} meta={pairMeta} fileStem={`hipparchus_pair${p.pair_id}`} {...common} />
              <figcaption>Blink: both epochs on one colour scale, so only real changes flicker.</figcaption>
            </figure>
            <figure>
              <PixelViewer title="Difference (later − earlier)" frames={[{ label: "difference", data: px.diff }]}
                kind="diff" unit={px.unit} meta={pairMeta} fileStem={`hipparchus_pair${p.pair_id}`} {...common} />
              <figcaption>Difference after each epoch's local sky is removed; warm = brighter later.</figcaption>
            </figure>
            <figure>
              <PixelViewer title="Significance map" frames={[{ label: "significance", data: px.z }]}
                kind="z" unit="σ" meta={pairMeta} fileStem={`hipparchus_pair${p.pair_id}`} {...common} />
              <figcaption>Difference divided by its own noise, pixel by pixel.</figcaption>
            </figure>
          </>
        ) : (
          <>
            <figure><img src={`${base}/a.png`} alt={`Earlier epoch ${p.a}`} className="sky" /><figcaption>Earlier: {p.a}</figcaption></figure>
            <figure><img src={`${base}/diff.png`} alt="Difference image" className="sky" /><figcaption>Difference (later − earlier), red = brighter</figcaption></figure>
            <figure><img src={`${base}/z.png`} alt="Significance map" className="sky" /><figcaption>Significance map, scale ±5σ</figcaption></figure>
          </>
        )}
        <div className="verdict">
          <p className={`${verdictLine(p).tone === "bad" ? "badt" : verdictLine(p).tone === "ok" ? "okt" : "warn"} big`} data-testid="pair-verdict">{verdictLine(p).text}</p>
          <div className="meaning" data-testid="pair-meaning"><b>What does this mean?</b>{meaningLines(p).map((t) => <p key={t}>{t}</p>)}</div>
          {floorLine(p) && <p data-testid="pair-floor">{floorsInMag(floorLine(p) ?? "", [p.calibration_floor, p.calibration_floor_conservative])}</p>}
          <p data-testid="pair-flux">Aperture sum {fmtFlux(inUnit(p.flux_a.flux, p.sr_per_pixel, unit), unit)} ± {fmtFlux(inUnit(p.flux_a.flux_err, p.sr_per_pixel, unit), unit)} → {fmtFlux(inUnit(p.flux_b.flux, p.sr_per_pixel, unit), unit)} ± {fmtFlux(inUnit(p.flux_b.flux_err, p.sr_per_pixel, unit), unit)} ({unitLabel(unit)})</p>
          <p>Ratio later / earlier: {ratioNoiseDominated(p.snr_a, p.snr_b) ? RATIO_NA : `×${fmt(p.flux_ratio, 2)}`}{!ratioNoiseDominated(p.snr_a, p.snr_b) && deltaMagText(p.flux_ratio) ? ` (${deltaMagText(p.flux_ratio)})` : ""}</p>
          <p>Time between epochs: {fmt(p.dt_days, 1)} days</p>
          <p className={controlLine(p).tone === "ok" ? "okt" : controlLine(p).tone === "bad" ? "badt" : "warn"} data-testid="pair-control">
            {floorsInMag(controlLine(p, p.control_star?.x, p.control_star?.y).text, [p.calibration_floor, p.calibration_floor_conservative])}
          </p>
          <p>Centroid shift: ΔRA {fmt(p.centroid_shift_arcsec.dra, 2)}″, ΔDec {fmt(p.centroid_shift_arcsec.ddec, 2)}″ (pixel = 6.15″)</p>
          {px && <p className="hint">{px.note}</p>}
          <p className="hint">A measured change is not a discovery. It needs independent confirmation, e.g. from other surveys or follow-up observations.</p>
        </div>
      </div>
    </section>
  );
}

// Heatmap of the result under other reasonable analysis settings (mask as
// flagged, no extra calibration). Green: the claim still holds; red: it does
// not; grey: some pairs could not be measured with that setting.
/** What the checks of one claim are made of, from the stored counts (the 12 table cells are only one part of them). */
function checkBreakdown(c: Robustness["claims"][number]): string {
  if (!c.settings_grid || !c.leave_one_pair_out || !c.wavelength_rule || !c.with_current_floors) return "";
  return `The ${c.n_checks} checks are the ${c.settings_grid[1]} aperture × annulus cells in the table below, ${c.leave_one_pair_out[1]} leave-one-pair-out runs, 2 calibration floors (central and conservative) and ${c.wavelength_rule[1]} wavelength rules. The table shows the as-flagged mask without extra calibration; the other masks and calibrations were also run.`;
}

// Shows how stable the verdict is across the stored robustness cells.
function Stability({ id, live }: { id: string; live: { used: number; available: number } | null }) {
  const [d, setD] = useState<Robustness | null>(null);
  useEffect(() => {
    setD(null);
    return observe<Robustness>(`/robustness/${id}`, setD, () => setD(null));
  }, [id]);
  if (!d) return null;
  const first = d.claims[0]?.claim;
  const fl = d.floors != null ? [d.floors.central, d.floors.conservative] : undefined;   // the floors this table was checked with; a % of one of them gets its size in magnitudes
  const cells = d.stability.filter((c) => c.mask === "as_flagged" && c.calibration === "none");
  const cell = (r: number, an: [number, number]) =>
    cells.find((c) => c.r_ap === r && c.annulus[0] === an[0] && c.annulus[1] === an[1]);
  return (
    <section className="card">
      <h2>How stable is the conclusion? <span className="tag" data-testid="stability-label">{stabilityLabel(d.run?.n_epochs)}</span></h2>
      {d.run && <p className="hint"><RunTag info={{ id: d.run.file.split("/").pop() ?? d.run.file, source: "stored", date: "", epochs: d.run.n_epochs }} /></p>}
      <p className="hint" data-testid="stability-note">{stabilityNote(d.run?.n_epochs, live)}</p>
      <p className="hint" data-testid="stability-rule">{floorsInMag(`${d.source}. Rule: ${d.settings.rule}`, fl)}</p>
      <ul>
        {d.claims.map((c) => (
          <li key={c.claim}><b>{c.verdict}</b>: {floorsInMag(typo(c.claim), fl)} (holds in {c.n_holding} of {c.n_checks} checks){checkBreakdown(c) && <span className="hint" data-testid="stability-breakdown"> {checkBreakdown(c)}</span>}</li>
        ))}
        {d.claims.length === 0 && <li>{floorsInMag(d.verdict, fl)}</li>}
      </ul>
      {cells.length > 0 && first && (
        <table className="heat">
          <thead>
            <tr><th>aperture radius (px) \ sky annulus (px)</th>
              {d.settings.annuli_px.map((an) => <th key={an.join("-")}>{an[0]}–{an[1]}</th>)}</tr>
          </thead>
          <tbody>
            {d.settings.apertures_px.map((r) => (
              <tr key={r}><th>{r}{r === 2 ? " (used)" : ""}</th>
                {d.settings.annuli_px.map((an) => {
                  const c = cell(r, an);
                  const ok = c?.claim_holds ? c.claim_holds[first] : null;
                  return (
                    <td key={an.join("-")} className={ok === null || ok === undefined ? "na" : ok ? "ok" : "no"}
                        title={c ? `${c.n_pairs} pairs; strongest ratio ${c.strongest_ratio?.toFixed(2)}${deltaMagText(c.strongest_ratio) ? ` (${deltaMagText(c.strongest_ratio)})` : ""}; max |sigma| ${c.max_abs_sig?.toFixed(1)}` : ""}>
                      {c?.strongest_ratio != null ? `×${c.strongest_ratio.toFixed(2)}` : "–"}
                      <br /><small>{c?.max_abs_sig != null ? `${c.max_abs_sig.toFixed(1)}σ` : ""}</small>
                    </td>);
                })}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {first && <p className="hint">Cells test: “{floorsInMag(typo(first), fl)}”. Value: strongest flux ratio and largest |significance| over the pairs.</p>}
      {d.floors != null && (
        <p className="hint" data-testid="stability-floors">Checked with the current control-star calibration floors: {floorsInMag(`${(100 * d.floors.central).toFixed(1)}% (central) and ${(100 * d.floors.conservative).toFixed(1)}% (conservative 95% upper limit).`, [d.floors.central, d.floors.conservative])} {floorsInMag(d.floor_note ?? "", fl)} These labels follow a fixed rule and are not probabilities.</p>
      )}
    </section>
  );
}
