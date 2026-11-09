// HIPPARCHUS: the drawn width of a chart in screen pixels. The chart's viewBox is this wide, so the SVG is shown at scale 1 and a 12 px label stays 12 px
// on a 390 px phone (with a fixed 900-unit viewBox the same label was about 5 px there). Display only.
import { useEffect, useRef, useState } from "react";
// Narrowest, widest and starting width of a chart, in pixels.
export const CHART_MIN = 300, CHART_MAX = 1600, CHART_DEFAULT = 900;
// A measured width kept inside the limits; the starting width when the measure is not usable.
export const clampWidth = (w: number): number => (Number.isFinite(w) && w > 0 ? Math.max(CHART_MIN, Math.min(CHART_MAX, Math.round(w))) : CHART_DEFAULT);
/** The height for a given width: at least 250 units, taller on a narrow screen so the plot itself never gets squeezed. */
export const chartHeight = (w: number, base = 250): number => (w < 520 ? base + 50 : base);
// Returns the width of the element the ref is attached to and keeps it up to date when the window changes.
export function useChartWidth(): [number, React.RefObject<HTMLElement | null>] {
  const ref = useRef<HTMLElement | null>(null);
  const [w, setW] = useState(CHART_DEFAULT);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const read = () => setW(clampWidth(el.clientWidth));
    read();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [w, ref];
}
