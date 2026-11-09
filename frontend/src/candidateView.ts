// Display-only helpers for the candidate list: filter, sort, and the URL query that keeps the view linkable.
// Nothing scientific happens here: values are shown as the backend returned them.

// The fields of a list row that filtering and sorting read.
export interface ListRow {
  candidate_id: string;
  field: string | null;
  status: { scientific_status: string };
  n_measurements: number;
  max_abs_nominal_significance: number | null;
}

// The columns the list can be sorted by.
export type SortKey = "id" | "significance" | "measurements";
// Sort direction.
export type SortDir = "asc" | "desc";

// The filter, sort and search choices of the list.
export interface ViewState {
  status: string;      // "" = all
  field: string;       // "" = all
  minMeasurements: number; // 0 = no limit
  q: string;           // case-insensitive substring of the candidate id
  sort: SortKey;
  dir: SortDir;
  sel: string;         // selected candidate id, "" = none
}

export const DEFAULT_VIEW: ViewState = { status: "", field: "", minMeasurements: 0, q: "", sort: "id", dir: "asc", sel: "" };

const KEYS = { status: "cs", field: "cf", minMeasurements: "cm", q: "cq", sort: "cso", dir: "cd", sel: "cc" } as const;
const SORTS: SortKey[] = ["id", "significance", "measurements"];

// Keeps the rows that match the status filter and the search text.
export function filterRows<T extends ListRow>(rows: T[], v: ViewState): T[] {
  const q = v.q.trim().toLowerCase();
  return rows.filter((r) =>
    (!v.status || r.status.scientific_status === v.status) &&
    (!v.field || r.field === v.field) &&
    r.n_measurements >= v.minMeasurements &&
    (!q || r.candidate_id.toLowerCase().includes(q)));
}

// Missing values always sort last, whatever the direction. Ties fall back to the id so the order is stable.
export function sortRows<T extends ListRow>(rows: T[], key: SortKey, dir: SortDir): T[] {
  const sign = dir === "asc" ? 1 : -1;
  const val = (r: T): number | string | null =>
    key === "id" ? r.candidate_id : key === "measurements" ? r.n_measurements : r.max_abs_nominal_significance;
  return [...rows].sort((a, b) => {
    const x = val(a), y = val(b);
    if (x == null && y == null) return a.candidate_id.localeCompare(b.candidate_id);
    if (x == null) return 1;
    if (y == null) return -1;
    const c = typeof x === "string" ? x.localeCompare(y as string) : (x as number) - (y as number);
    return c !== 0 ? sign * c : a.candidate_id.localeCompare(b.candidate_id);
  });
}

// The rows to show: filtered, then sorted.
export function visibleRows<T extends ListRow>(rows: T[], v: ViewState): T[] {
  return sortRows(filterRows(rows, v), v.sort, v.dir);
}

// Only non-default values are written, so the plain page has a clean URL.
export function toQuery(v: ViewState): string {
  const p = new URLSearchParams();
  (Object.keys(KEYS) as (keyof ViewState)[]).forEach((k) => {
    if (v[k] !== DEFAULT_VIEW[k]) p.set(KEYS[k], String(v[k]));
  });
  return p.toString();
}

// Unknown or malformed values fall back to the defaults.
export function fromQuery(search: string): ViewState {
  const p = new URLSearchParams(search);
  const n = Number(p.get(KEYS.minMeasurements));
  const sort = p.get(KEYS.sort) as SortKey;
  const dir = p.get(KEYS.dir);
  const sel = p.get(KEYS.sel) ?? "";
  return {
    status: p.get(KEYS.status) ?? "",
    field: p.get(KEYS.field) ?? "",
    minMeasurements: Number.isInteger(n) && n > 0 ? n : 0,
    q: p.get(KEYS.q) ?? "",
    sort: SORTS.includes(sort) ? sort : "id",
    dir: dir === "desc" ? "desc" : "asc",
    sel: /^hc-[0-9a-f]{12}$/.test(sel) ? sel : "",
  };
}

// Replaces the query of a URL and keeps its path and hash (the page keeps its tab in the hash).
export function withQuery(href: string, v: ViewState): string {
  const u = new URL(href);
  u.search = toQuery(v);
  return u.pathname + u.search + u.hash;
}
