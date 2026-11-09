// HIPPARCHUS: one median image per detector, next to the co-added spectrum. Pipeline stage: Explain. Inputs: GET /combine/{aid}/detector_coadds and detector_coadd.png.
// Display only; the label under each image says it is the median of N epochs of detector D. Fetched only when the button is pressed.
import { useEffect, useState } from "react";
import { API, observe } from "./api";
import { DetectorCoadds as Coadds, coaddImagePath, coaddLabel, coaddListPath, coaddOtherLabel, validCoadds } from "./detectorCoadd";

// Shows the median image of each detector from the server.
export default function DetectorCoadds({ aid, detector, plain = false }: { aid: string; detector?: string; plain?: boolean }) {
  const [open, setOpen] = useState(false);
  const [c, setC] = useState<Coadds | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setOpen(false); setC(null); setErr(null); }, [aid]);
  useEffect(() => {
    if (!open) return;
    return observe<Coadds>(coaddListPath(aid), (v) => (validCoadds(v) ? setC(v) : setErr("The answer was not understood.")), (m) => setErr(m));
  }, [open, aid]);
  return (
    <>
      <button type="button" className="btn" aria-expanded={open} onClick={() => setOpen(!open)} data-testid="open-detector-coadds">{open ? "Hide the co-added images" : "Co-added image per detector"}</button>
      {open && err && <p className="warn" role="status" data-testid="coadd-error">The co-added images could not be made: {err}</p>}
      {open && c && (c.detectors.length === 0
        ? <div data-testid="coadd-none"><p className="hint">No detector has two usable epochs here, so there is nothing to co-add.</p>
            {(c.others ?? []).length > 0 && <ul className="hint" data-testid="coadd-others">{(c.others ?? []).map((o) => <li key={o.detector}>{coaddOtherLabel(o)}</li>)}</ul>}</div>
        : <div data-testid="detector-coadds">
            <div className="coadd-grid">{c.detectors.map((d) => (
              <figure key={d.detector}>
                <img src={`${API}${coaddImagePath(aid, d.detector)}`} alt={coaddLabel(d)} />
                <figcaption className="hint">{coaddLabel(d)}</figcaption>
              </figure>))}</div>
            <p className="hint">{c.note}</p>
            {(c.others ?? []).length > 0 && <ul className="hint" data-testid="coadd-others">{(c.others ?? []).map((o) => <li key={o.detector}>{coaddOtherLabel(o)}</li>)}</ul>}
          </div>)}
    </>
  );
}
