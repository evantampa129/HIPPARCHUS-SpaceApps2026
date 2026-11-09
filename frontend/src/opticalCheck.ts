// HIPPARCHUS: pure helpers for the R Draconis optical check (ASAS-SN g band on the SPHEREx dates). No runtime imports.
// Shapes of the stored optical check: one night's value, and the whole check.
export interface OpticalDay { date: string; g: number; n: number }
export interface OpticalCheck {
  name: string; source: string; n_clean_dates: number; n_clean_measurements: number; days: OpticalDay[];
  first: OpticalDay; last: OpticalDay; faintest: OpticalDay; faded_mag: number; brightened_after_faintest_mag: number; net_fainter_mag: number;
  spherex: string; caveat: string; label?: string; acknowledgement?: string;
}

// True when the check has several days and the first, last and faintest ones.
export function validOptical(v: unknown): v is OpticalCheck {
  const o = v as OpticalCheck | null;
  return !!o && Array.isArray(o.days) && o.days.length > 1 && !!o.first && !!o.last && !!o.faintest && typeof o.faded_mag === "number";
}

/** The short statement: SPHEREx gives no measurement; the optical curve is context only. */
export function opticalSentence(o: OpticalCheck): string {
  return `${o.spherex} In the optical (ASAS-SN, g band) ${o.name} faded by ${o.faded_mag.toFixed(2)} mag, from ${o.first.g.toFixed(2)} on ${o.first.date} to ${o.faintest.g.toFixed(2)} on ${o.faintest.date}, then brightened by ${o.brightened_after_faintest_mag.toFixed(2)} mag to ${o.last.g.toFixed(2)} on ${o.last.date}. This neither confirms nor contradicts a SPHEREx result, because there is none.`;
}

/** SVG points (x 0..w, y 0..h, brighter = higher) for the days, spaced by calendar date. */
export function opticalPoints(days: OpticalDay[], w: number, h: number): { x: number; y: number; date: string; g: number }[] {
  const t = days.map((d) => Date.parse(d.date + "T00:00:00Z"));
  const t0 = Math.min(...t), t1 = Math.max(...t);
  const g = days.map((d) => d.g);
  const g0 = Math.min(...g), g1 = Math.max(...g);
  return days.map((d, i) => ({ x: t1 > t0 ? ((t[i] - t0) / (t1 - t0)) * w : 0, y: g1 > g0 ? ((d.g - g0) / (g1 - g0)) * h : h / 2, date: d.date, g: d.g }));
}
