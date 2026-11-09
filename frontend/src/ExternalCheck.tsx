// HIPPARCHUS: RW Aurigae against ASAS-SN. Pipeline stage: Explain.
// Inputs: GET /external_check/{id} (stored evidence file external_check_rw_aur.json; nothing is fetched from the archive). Draws nothing when none exists. Context only, never a confirmation.
import { useEffect, useState } from "react";
import { observe } from "./api";
import { OPTICAL_VS_INFRARED_NOTE } from "./magnitude";
import { typo } from "./typography";
import { ExternalCheck as External, externalPairSentence, plainCaveat, validExternal } from "./externalCheck";

// Loads and shows the stored comparison with the outside ASAS-SN light curve.
export default function ExternalCheck({ id }: { id: string }) {
  const [o, setO] = useState<External | null>(null);
  useEffect(() => {
    setO(null);
    return observe<External>(`/external_check/${id}`, (v) => setO(validExternal(v) ? v : null), () => setO(null));
  }, [id]);
  if (!o) return null;
  return (
    <section className="card" aria-label="Independent check" data-testid="external-check">
      <h2>Independent check: {o.name} against ASAS-SN ground-based data <span className="chip">{o.label}</span></h2>
      <p className="hint">A second telescope that did not take part in this analysis. It is context, not a confirmation.</p>
      <ul data-testid="external-pairs">{o.pairs.map((p) => <li key={p.from + p.to}>{externalPairSentence(p)}</li>)}</ul>
      <p className="hint">Source: {o.service} (stored evidence file, nothing was fetched for this page). {typo(o.caveats.map((c) => plainCaveat(c, o.saturated_rows_after_mjd_60800)).join(" "))}</p>
      <p className="hint" data-testid="optical-vs-infrared-note">{OPTICAL_VS_INFRARED_NOTE}</p>
      <p className="hint">{o.acknowledgement}</p>
    </section>
  );
}
