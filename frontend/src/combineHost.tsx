// HIPPARCHUS: Stand-alone host page for the exploratory combination views.
// Pipeline stage: Explain. Inputs: /targets and /analyze. Outputs: mounted React tree.
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import EpochCompare, { useCompat } from "./EpochCompare";
import SpectralExplorer from "./SpectralExplorer";
import { Analysis, Target, get } from "./api";
import "./styles.css";

// TEST HOST, not part of the product. It mounts the components that carry the combination views (EpochCompare -> CombinePanel,
// SpectralExplorer -> CoaddSpectrum) without App.tsx, so the browser suite can drive them on the offline SYNTHETIC dataset:
//   /combine-host.html?target=rw_aur            (a preset id of /api/targets)
function Host() {
  const id = new URLSearchParams(location.search).get("target") ?? "rw_aur";
  const [res, setRes] = useState<Analysis | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [ref, setRef] = useState<string | null>(null);
  const compat = useCompat(res, ref);
  useEffect(() => {
    get<Target[]>("/targets", {}).then((ts) => {
      const t = ts.find((x) => x.id === id);
      if (!t) throw new Error(`no preset ${id}`);
      return get<Analysis>("/analyze", { ra: t.ra, dec: t.dec, detector: t.detector });
    }).then(setRes).catch((e) => setErr(String(e.message)));
  }, [id]);
  return (
    <main>
      <h1>Combination views: test host</h1>
      <p className="hint">Test page of the browser suite; the product mounts the same components in App.tsx.</p>
      {err && <p className="err-inline" role="alert">{err}</p>}
      {!res && !err && <p role="status">Loading the analysis…</p>}
      {res && <EpochCompare r={res} refId={ref} onRef={setRef} compat={compat} onPair={() => {}} />}
      {res && <SpectralExplorer res={res} targets={[]} busy={false} onAnalyzeTarget={() => {}} onOpenChannel={() => {}} />}
    </main>
  );
}

// Mount the test host into the page's root element.
createRoot(document.getElementById("root")!).render(<Host />);
