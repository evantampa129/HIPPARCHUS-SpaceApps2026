import { useState } from "react";
import type { Analysis } from "./api";
import { citationText } from "./citation";
import { photometryCsv, photometryNotes, photometryRows, photometryVotable, type ExInput } from "./photometryExport";

/** The method version as the repository names it (the same string the Reproduce card shows). */
export const METHOD_VERSION = "the frozen pair check";

// Saves text to a file by clicking a temporary download link.
function save(body: string, mime: string, filename: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([body], { type: mime }));
  a.download = filename; a.click();
  window.setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/** "Download data": the per-epoch photometry as CSV and as a VOTable (TOPCAT, Aladin), built in the browser from the numbers on this page. Nothing is uploaded. */
export function DownloadData({ r, name }: { r: Analysis; name: string }) {
  const [note, setNote] = useState("");
  const input = (): ExInput => ({
    name, ra: r.ra, dec: r.dec, detector: r.detector, methodVersion: METHOD_VERSION, source: r.stored_result || r.stored_example || r.target_evidence ? "stored" : "live",
    citation: citationText(r.epochs as never, { ra: r.ra, dec: r.dec }), epochs: r.epochs as never, pairs: r.comparisons as never,
  });
  const stem = `hipparchus_${name.replace(/[^A-Za-z0-9]+/g, "_")}_photometry`;
  const notes = () => { save(photometryNotes(name), "text/plain", `${stem}_notes.txt`); setNote("Saved the column notes."); };
  const go = (kind: "csv" | "vot") => {
    const inp = input(), rows = photometryRows(inp);
    if (!rows.length) { setNote("There is nothing to download: this result has no epochs."); return; }
    if (kind === "csv") save(photometryCsv(rows), "text/csv", `${stem}.csv`); else save(photometryVotable(inp, rows), "application/x-votable+xml", `${stem}.vot`);
    setNote(`Saved ${rows.length} epochs. Nothing was uploaded.`);
  };
  return (
    <details className="download-data" data-testid="download-data">
      <summary>Download data</summary>
      <p className="hint">One row per epoch: date (ISO and MJD), detector, wavelength, flux and its error, AB magnitude (aperture only) and its error, the quality flag in plain words, and whether the epoch was used. Epochs that were not used have no flux.</p>
      <button type="button" className="btn" onClick={() => go("csv")} data-testid="dl-csv">Table (CSV)</button>{" "}
      <button type="button" className="btn" onClick={() => go("vot")} data-testid="dl-votable">VOTable (TOPCAT, Aladin)</button>{" "}
      <button type="button" className="btn" onClick={notes} data-testid="dl-notes">Column notes (TXT)</button>
      <span className="hint" role="status" data-testid="dl-note">{note}</span>
    </details>
  );
}
