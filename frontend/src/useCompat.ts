// HIPPARCHUS: which other epochs may be compared with the selected one, apart from the compare view so that the first screen does not load that view.
import { useEffect, useState } from "react";
import { Analysis, Compat, observe } from "./api";

// Compatibility of every other epoch with the reference epoch; null while loading or without a reference.
export function useCompat(r: Analysis | null, ref: string | null) {
  const [data, setData] = useState<Compat | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    setData(null); setErr(null);
    if (!ref || !r) return;
    return observe<Compat>(`/explore/compat/${r.analysis_id}/${encodeURIComponent(ref)}`, setData, setErr);
  }, [r?.analysis_id, ref]);
  return { data, err };
}
