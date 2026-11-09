// Pure helpers for the stored target evidence (Epsilon Indi B, R Draconis) and for the display of flagged epochs. Types only: the unit tests transpile this file alone
// (tests/targetEvidence.test.mjs). The rule behind all of it: an epoch with a reject-level quality issue is SHOWN as an image, labelled, and never measured.
import type { Analysis, Epoch, Target } from "./api";

// Labels and banners shown beside flagged and rejected epochs.
export const SHOW_FLAGGED_LABEL = "Show flagged epochs as images (not measurements)";
export const PLAY_USABLE_LABEL = "Play usable epochs in time order";
export const PLAY_ALL_LABEL = "Play all epochs in time order (flagged ones are labelled)";
export const FLAGGED_BANNER = "FLAGGED EPOCH: shown as an image only, not a measurement.";

// The epochs playback steps through, in time order: the usable ones (the default, unchanged) or, when asked, every epoch.
export function playbackEpochs(epochs: Epoch[], showFlagged: boolean): Epoch[] {
  return [...(showFlagged ? epochs : epochs.filter((e) => e.usable))].sort((a, b) => a.mjd - b.mjd);
}

// Playback needs two frames; "usable" is never relaxed, the flagged option only widens the set of frames.
export const canPlay = (epochs: Epoch[], showFlagged: boolean): boolean => playbackEpochs(epochs, showFlagged).length >= 2;

// Stepping one frame back or forward through the playback sequence. At the ends it wraps when looping, otherwise it stays on the end frame.
export function stepEpoch(seq: Epoch[], currentId: string | undefined, dir: 1 | -1, loop: boolean): Epoch | undefined {
  if (seq.length === 0) return undefined;
  const i = seq.findIndex((e) => e.obs_id === currentId);
  if (i < 0) return dir === 1 ? seq[0] : seq[seq.length - 1];
  const j = i + dir;
  if (j >= 0 && j < seq.length) return seq[j];
  return loop ? seq[(j + seq.length) % seq.length] : seq[i];
}

// True when playback should keep running after this frame (it stops at the last frame unless looping).
export const keepsPlaying = (seq: Epoch[], currentId: string | undefined, loop: boolean): boolean =>
  loop || seq.findIndex((e) => e.obs_id === currentId) < seq.length - 1;

// The date drawn on a frame: the UTC day of the observation.
export const frameDate = (e: Epoch): string => (e.date_obs ?? "").slice(0, 10);

// One line under the series: frame position, date, and (for a flagged frame) that it is an image, not a measurement.
export function frameCaption(seq: Epoch[], e: Epoch): string {
  const i = seq.findIndex((x) => x.obs_id === e.obs_id);
  const pos = i >= 0 ? `Frame ${i + 1} of ${seq.length}, ` : "";
  return `${pos}${frameDate(e)} UTC${e.usable ? "" : ", flagged: shown as an image, not a measurement"}.`;
}

// Helpers on the epochs and presets: any flagged epoch, a preset with stored evidence, and an analysis that only displays.
export const hasFlagged = (epochs: Epoch[]): boolean => epochs.some((e) => !e.usable);

export const isEvidencePreset = (t: Target): boolean => t.evidence !== undefined;

// The stored-evidence preset whose coordinates are exactly the typed text (detector "all"), if any.
export function evidencePresetAt(targets: Target[], ra: string, dec: string, detector: string): Target | undefined {
  return detector === "all" ? targets.find((t) => t.evidence !== undefined && String(t.ra) === ra.trim() && String(t.dec) === dec.trim()) : undefined;
}

export const isDisplayOnly = (r: Analysis | null | undefined): boolean => r?.target_evidence?.display_only === true;

// The reason a measurement panel is disabled for this analysis (null when it is not).
export function disabledReason(r: Analysis | null | undefined, feature: string): string | null {
  const d = r?.target_evidence?.policy.disabled.find((x) => x.feature === feature);
  return d ? d.reason : null;
}

// One flag of an epoch with its meaning, and the pattern of a flag in a quality message.
export interface FlagLine { name: string; pixels: number | null; meaning: string; definition: string }

const FLAG_IN_MESSAGE = /([A-Z][A-Z_]+) \((\d+) px\)/g;

// The flags of one epoch with their plain-language meaning. A stored-evidence epoch carries its flags; for any other analysis we read the names the quality rule wrote in its message.
export function flagLines(e: Epoch, glossary: Record<string, string>): FlagLine[] {
  if (e.flags && e.flags.length) return e.flags.map((f) => ({ name: f.name, pixels: f.pixels_in_aperture, meaning: glossary[f.name] ?? f.meaning, definition: f.pipeline_definition }));
  const out: FlagLine[] = [];
  for (const i of e.issues) {
    if (i.code !== "flagged_pixels") continue;
    for (const m of i.message.matchAll(FLAG_IN_MESSAGE)) out.push({ name: m[1], pixels: Number(m[2]), meaning: glossary[m[1]] ?? "A bad-pixel flag of the SPHEREx pipeline.", definition: "" });
  }
  return out;
}

// An epoch is "flagged" when pixels on the target carry a bad-pixel flag plane. An epoch rejected for another reason (target too near the edge, no wavelength...) is "rejected".
export const isFlagged = (e: Epoch): boolean => (e.flags ?? []).length > 0 || e.issues.some((i) => i.code === "flagged_pixels");

// The words of the status line of one epoch: never "usable" for a rejected one, and "flagged" only when a flag plane is involved.
export const epochStatusText = (e: Epoch): string => (e.usable ? "usable" : `${isFlagged(e) ? "flagged" : "rejected"}: image only, not a measurement`);

export const REJECTED_BANNER = "REJECTED EPOCH: shown as an image only, not a measurement.";

// The label of an epoch in lists: its detector when the analysis spans several.
export const epochDetector = (e: Epoch, fallback: string): string => e.detector ?? fallback;
