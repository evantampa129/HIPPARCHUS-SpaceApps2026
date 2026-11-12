// HIPPARCHUS: "Download data": the per-epoch photometry of one result as CSV and as an IVOA VOTable (TOPCAT, Aladin). DISPLAY ONLY: every number is one the
// analysis already holds (the flux of an epoch is the same value the light curve draws: series.ts), the magnitudes use magnitude.ts. Nothing is re-measured.
import { abMag, apertureMicroJy, sigmaMag } from "./magnitude";
import { fluxSeries } from "./series";

// Shapes of the epochs, pairs and result this export reads, and of one output row.
export interface ExIssue { code: string; severity?: string }
export interface ExEpoch { obs_id: string; mjd: number; date_obs: string; wavelength_um: number; usable: boolean; issues?: ExIssue[]; provenance?: { obs?: { detector?: string } } }
interface Ph { flux: number; flux_err: number }
export interface ExPair { a: string; b: string; flux_a: Ph; flux_b: Ph; sr_per_pixel?: number | null }
export interface ExInput { name: string; ra: number; dec: number; detector: string; methodVersion: string; citation: string | null; source: "stored" | "live"; epochs: ExEpoch[]; pairs: ExPair[] }
export interface PhotRow {
  date_utc: string; mjd: number; detector: string; wavelength_um: number;
  flux_mjy_sr: number | null; flux_err_mjy_sr: number | null; m_ab: number | null; m_ab_err: number | null; flag: string; used: "yes" | "no";
}

/** The plain name of a quality flag. A code this table does not know is written with its underscores replaced, never hidden. */
const PLAIN: Record<string, string> = {
  flagged_pixels: "flagged pixels on the target", wavelength_mismatch: "wavelength differs from the other epochs", off_edge: "target too close to the edge of the cutout",
  nan_pixels: "pixels with no value", bad_variance: "unusable noise estimate", saturated: "saturated",
  outside_band: "wavelength outside the nominal band of the detector",
};
/** What the "used" column means, for the VOTable and for any reader of the CSV: one meaning only. */
export const USED_DEFINITION = "used in at least one valid pair";
/** The notes that come with the CSV: what each column is, and what "used" means (the CSV itself carries no comments, so tools read it as it is). */
export function photometryNotes(name: string): string {
  return [`HIPPARCHUS per-epoch photometry of ${name}: notes for the CSV table`, "",
    "Columns: " + HEAD.join(", ") + ".",
    `used: "yes" means the epoch was ${USED_DEFINITION}. "no" means it was in no valid pair; the flag column then gives the reason (for example saturated or flagged pixels, or no partner at the same wavelength).`,
    "flag: the quality flags of the epoch in plain words, or none.",
    "Fluxes are sums over aperture pixels in MJy/sr; magnitudes are AB, aperture only, and are missing when the epoch has no flux.",
    "Student project by team AETHENOVA. Not NASA.", ""].join("\n");
}
export const plainFlag = (code: string): string => PLAIN[code] ?? code.replace(/_/g, " ");

// A number, or null when it is missing or not finite.
const num = (x: number | null | undefined): number | null => (typeof x === "number" && Number.isFinite(x) ? x : null);

// One row per epoch with its flux, AB magnitude, flags and whether it was used.
export function photometryRows(inp: ExInput): PhotRow[] {
  const flux = new Map(fluxSeries(inp.epochs, inp.pairs).map((q) => [q.id, q]));
  const sr = inp.pairs.map((p) => p.sr_per_pixel).find((v) => typeof v === "number" && Number.isFinite(v)) ?? null;
  return inp.epochs.map((e) => {
    const q = flux.get(e.obs_id);
    const f = q ? num(q.y) : null, fe = q ? num(q.err) : null;
    const uj = f !== null ? apertureMicroJy(f, sr) : null;
    const m = uj !== null ? abMag(uj) : null;
    const sm = f !== null && fe !== null ? sigmaMag(fe, f) : null;
    // "used" means ONE thing: the epoch is in at least one valid pair (it has a flux here). A usable epoch with no partner is "no", and says so.
    const used = f !== null;
    const issues = e.issues ?? [];
    const codes = issues.map((i) => plainFlag(i.code));
    // A warning-only epoch (for example outside the nominal band) is kept, never hidden: the flag says whether it really entered a pair.
    const onlyWarnings = issues.every((i) => i.code === "outside_band" || i.severity === "warn");
    if (used && issues.some((i) => i.code === "outside_band")) codes.push("it still entered a valid pair");
    if (!used && onlyWarnings) codes.push("in no valid pair (no partner at the same wavelength)");
    return { date_utc: e.date_obs ?? "", mjd: e.mjd, detector: e.provenance?.obs?.detector ?? inp.detector,
      wavelength_um: e.wavelength_um, flux_mjy_sr: f, flux_err_mjy_sr: fe, m_ab: m, m_ab_err: m !== null ? sm : null, flag: codes.length ? codes.join("; ") : "none", used: used ? "yes" : "no" };
  });
}

// Column names, the value formatter and the row-to-cells step shared by the CSV and the VOTable.
const HEAD = ["date_utc", "mjd", "detector", "wavelength_um", "flux_mjy_per_sr_aperture_sum", "flux_error_mjy_per_sr", "m_ab", "m_ab_error", "flag", "used"] as const;
const cell = (v: number | string | null, digits?: number): string => v === null ? "" : typeof v === "number" ? (digits ? v.toPrecision(digits) : String(v)) : v;
const rowValues = (r: PhotRow): (string)[] => [cell(r.date_utc), cell(r.mjd), cell(r.detector), cell(r.wavelength_um), cell(r.flux_mjy_sr, 9), cell(r.flux_err_mjy_sr, 9), cell(r.m_ab, 6), cell(r.m_ab_err, 6), cell(r.flag), cell(r.used)];
// Quote a CSV field that holds a comma, quote or line break.
const csvq = (s: string) => /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
// The rows as CSV text.
export function photometryCsv(rows: PhotRow[]): string {
  return [HEAD.join(","), ...rows.map((r) => rowValues(r).map(csvq).join(","))].join("\n") + "\n";
}

// Escape text for an XML attribute or element.
const xml = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
/** VOTable 1.4: one TABLE with ten FIELDs and a PARAM block (target, position, method version, citation, provenance). Empty cells are written as empty TD (a null). */
export function photometryVotable(inp: ExInput, rows: PhotRow[]): string {
  const par = (name: string, value: string, extra = "") => `  <PARAM name="${name}" datatype="char" arraysize="*" value="${xml(value)}"${extra}/>`;
  const fld = (name: string, type: string, extra = "", desc = "") => `   <FIELD name="${name}" datatype="${type}"${type === "char" ? ' arraysize="*"' : ""}${extra}${desc ? `><DESCRIPTION>${xml(desc)}</DESCRIPTION></FIELD>` : "/>"}`;
  const td = (r: PhotRow) => `    <TR>${rowValues(r).map((v) => (v === "" ? "<TD/>" : `<TD>${xml(v)}</TD>`)).join("")}</TR>`;
  return [
    `<?xml version="1.0" encoding="UTF-8"?>`,
    `<VOTABLE version="1.4" xmlns="http://www.ivoa.net/xml/VOTable/v1.3">`,
    ` <RESOURCE name="HIPPARCHUS photometry" type="results">`,
    `  <DESCRIPTION>Per-epoch aperture photometry of one SPHEREx target from HIPPARCHUS, a student project of team AETHENOVA (not a NASA product). Fluxes are sums over aperture pixels; magnitudes are AB, aperture only.</DESCRIPTION>`,
    par("target", inp.name, ' ucd="meta.id;src"'),
    `  <PARAM name="ra" datatype="double" unit="deg" ucd="pos.eq.ra;meta.main" value="${inp.ra}"/>`,
    `  <PARAM name="dec" datatype="double" unit="deg" ucd="pos.eq.dec;meta.main" value="${inp.dec}"/>`,
    par("detector", inp.detector),
    par("method_version", inp.methodVersion),
    par("citation", inp.citation ?? "not available for this result"),
    par("provenance", inp.source === "stored" ? "stored result: read from files held by this server" : "live quick look: images fetched from the archive for this run"),
    `  <TABLE name="photometry">`,
    fld("date_utc", "char", ' ucd="time.epoch"'), fld("mjd", "double", ' unit="d" ucd="time.epoch"'), fld("detector", "char"), fld("wavelength_um", "double", ' unit="um" ucd="em.wl"'),
    fld("flux_mjy_per_sr_aperture_sum", "double", ' unit="MJy/sr" ucd="phot.flux.density"'), fld("flux_error_mjy_per_sr", "double", ' unit="MJy/sr" ucd="stat.error;phot.flux.density"'),
    fld("m_ab", "double", ' unit="mag" ucd="phot.mag"'), fld("m_ab_error", "double", ' unit="mag" ucd="stat.error;phot.mag"'), fld("flag", "char", ' ucd="meta.code.qual"'), fld("used", "char", ' ucd="meta.code"', USED_DEFINITION + '; every "no" says why in the flag column'),
    `   <DATA><TABLEDATA>`, ...rows.map(td), `   </TABLEDATA></DATA>`, `  </TABLE>`, ` </RESOURCE>`, `</VOTABLE>`, ``,
  ].join("\n");
}
