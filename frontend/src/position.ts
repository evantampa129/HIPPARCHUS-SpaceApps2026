// Pure helpers for the position form: what we send to /position, which coordinates the archive request gets, and the sentences we show.
// No runtime imports on purpose (the unit tests transpile this file alone): the fetch itself lives in PositionNotice.tsx.
import type { PositionResult, PositionWarning, UseOfficialCoordinates } from "./api";

// The text of the form fields, as typed.
export interface PositionInputs { ra: string; dec: string; epoch: string; pmRa: string; pmDec: string }

export const EMPTY_INPUTS: PositionInputs = { ra: "", dec: "", epoch: "", pmRa: "", pmDec: "" };

// One string per set of inputs, so a late answer for older text is never shown against newer text.
// The field of view is part of the key only when one is given, so the key of a plain request is what it always was.
export const inputsKey = (i: PositionInputs, fov = ""): string => JSON.stringify([i.ra.trim(), i.dec.trim(), i.epoch.trim(), i.pmRa.trim(), i.pmDec.trim(), ...(fov ? [fov.trim()] : [])]);

// The optional parameters are sent only when filled in, so a plain RA/Dec request is exactly the request it always was.
// `fovParams` is what urlstate.fovQuery gives: empty for the default field, so the cutout warnings keep the 3 arcmin they always had.
export function positionParams(i: PositionInputs, fovParams: Record<string, string> = {}): Record<string, string> {
  const p: Record<string, string> = { ra: i.ra.trim(), dec: i.dec.trim(), ...fovParams };
  if (i.epoch.trim()) p.epoch = i.epoch.trim();
  if (i.pmRa.trim()) p.pm_ra = i.pmRa.trim();
  if (i.pmDec.trim()) p.pm_dec = i.pmDec.trim();
  return p;
}

// A plain decimal number, with an optional sign and no exponent.
const PLAIN_DECIMAL = /^[+-]?(\d+(\.\d*)?|\.\d+)$/;
export const isPlainDecimal = (s: string): boolean => PLAIN_DECIMAL.test(s.trim());

// A number with at most six decimals, as text.
const round6 = (x: number): string => String(Number(x.toFixed(6)));

// The coordinates the archive request gets. A plain decimal pair with no epoch or proper motion goes out exactly as typed (that is what presets and
// the old form did, and the stored listings are keyed on it); anything else goes out as the decimal degrees the server resolved at 2026.0.
export function archiveCoords(i: PositionInputs, res: PositionResult): { ra: string; dec: string } {
  const untouched = !i.epoch.trim() && !i.pmRa.trim() && !i.pmDec.trim() && isPlainDecimal(i.ra) && isPlainDecimal(i.dec)
    && Number(i.ra) === res.ra && Number(i.dec) === res.dec;
  return untouched ? { ra: i.ra.trim(), dec: i.dec.trim() } : { ra: round6(res.ra), dec: round6(res.dec) };
}

// A "warning" means the target is outside the cutout: we hold the request until the person confirms. Cautions and notes never block.
export const blockingWarnings = (res: PositionResult | null): PositionWarning[] => (res?.warnings ?? []).filter((w) => w.severity === "warning");

// The form inputs that use the official coordinates offered by the server.
export function officialInputs(u: UseOfficialCoordinates): PositionInputs {
  return { ra: u.ra_text, dec: u.dec_text, epoch: String(u.epoch), pmRa: String(u.pm_ra_masyr), pmDec: String(u.pm_dec_masyr) };
}

// Degrees with a real minus sign.
export const fmtDeg = (x: number, digits = 7): string => x.toFixed(digits).replace("-", "−");

// Words for the three kinds of position warning.
export const SEVERITY_LABEL: Record<PositionWarning["severity"], string> = { warning: "Warning", caution: "Caution", info: "Note" };

// The sentences of the live region, in reading order: what we understood, what we did to it, then what the person should know.
export function noticeLines(res: PositionResult): string[] {
  const i = res.input;
  const used = res.propagation.to_epoch;
  const typed = i.epoch ?? res.propagation.from_epoch;
  const given = typed != null ? `epoch ${typed} (as given)` : `epoch ${used} (none given, so taken as ${used})`;
  // The degrees are the position as typed, at the epoch the person gave; the sexagesimal text is the position used, at the epoch of the presets.
  // When no proper motion moves it they are the same position, and one line says so; otherwise the two are labelled apart.
  const lines = res.propagation.applied
    ? [`Read as RA ${fmtDeg(i.ra)}° (${res.ra_read_as}) and Dec ${fmtDeg(i.dec)}° (${res.dec_read_as}), ${given}.`]
    : [`Read as RA ${fmtDeg(i.ra)}° (${res.ra_read_as}) and Dec ${fmtDeg(i.dec)}° (${res.dec_read_as}), ${given}: ${res.ra_sexagesimal}, ${res.dec_sexagesimal}.`];
  lines.push(res.propagation.note);
  if (res.propagation.applied) lines.push(`Position used for the archive request: RA ${fmtDeg(res.ra)}°, Dec ${fmtDeg(res.dec)}° (epoch ${used}): ${res.ra_sexagesimal}, ${res.dec_sexagesimal} at epoch ${used}.`);
  return lines;
}
