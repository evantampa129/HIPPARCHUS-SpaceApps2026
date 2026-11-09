// HIPPARCHUS: Lets a reader inspect the stored cutouts of a candidate pixel by pixel.
// Pipeline stage: Verify. Inputs: /candidates/<id>/cutouts. Outputs: cutout stamps.
import { typo } from "./typography";
import ExposureLinks from "./ExposureLinks";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, get } from "./api";
import { SEQUENTIAL_MAPS, STRETCHES, Stretch, lut, percentile, stretch } from "./imaging";

// Pixel inspector for the stored development-field cutouts of one candidate. The backend decodes the
// flag planes (hipparchus.quality); this component only draws what it is given.

// Reference to one stored cutout of a candidate.
interface CutoutRef { obs_id: string; detector: string | null; mjd_mid: number | null; roles: string[] }
// The answer of the cutout list route.
interface CutoutList { notice: string; candidate_id: string; cutouts: CutoutRef[]; default_stamp_pixels: number }
// One quality-flag plane and how the pipeline treats it.
interface FlagPlane { name: string; bit: number; description: string | null; pipeline_class: "reject" | "warn" | "info"; n_pixels_in_stamp: number; mask: number[][] }
// The pixel stamp of one cutout with its flag planes.
interface Stamp {
  flag_note: string; obs_id: string; size: number; x0: number; y0: number; target_xy: [number, number];
  cutout_shape: [number, number]; image: (number | null)[][]; image_unit: string; mjd: number; wavelength_um: number;
  flag_planes: FlagPlane[]; quality_issues: { code: string; severity: string; message: string }[];
  provenance: { path: string; sha256: string };
}

const CELL = 16;
// Overlays are outlines of different inset and colour, so several planes on one pixel stay readable;
// the plane name is always in the readout, so colour is never the only signal.
const OVERLAY = ["#ff4d4d", "#ffd23f", "#3fe0ff", "#ff7ae0", "#7dff6a", "#ff9a3f", "#b58cff", "#ffffff"];

// Formats a pixel value, using exponent form for very large or small values.
const fmtv = (v: number) => (v !== 0 && (Math.abs(v) < 0.01 || Math.abs(v) >= 1e4) ? v.toExponential(3) : v.toFixed(Math.abs(v) < 1 ? 4 : 3));

// Lets the visitor look at the stored cutout stamps of a candidate and their flags.
export default function CutoutInspector({ candidateId }: { candidateId: string }) {
  const [list, setList] = useState<CutoutList | null>(null);
  const [obs, setObs] = useState("");
  const [stamp, setStamp] = useState<Stamp | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);   // the server has no stored photo for this exposure (a 404): say so in plain words instead of a raw error
  const [on, setOn] = useState<Set<string>>(new Set());
  const [cmap, setCmap] = useState("viridis");
  const [st, setSt] = useState<Stretch>("asinh");
  const [hover, setHover] = useState<{ i: number; j: number } | null>(null);
  const cv = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const c = new AbortController();
    setList(null); setObs(""); setStamp(null); setErr(null); setOn(new Set());
    get<CutoutList>(`/candidates/${candidateId}/cutouts`, {}, c.signal)
      .then((l) => { if (!c.signal.aborted) { setList(l); setObs(l.cutouts[0]?.obs_id ?? ""); } })
      .catch((e) => { if (!c.signal.aborted) setErr(String(e.message)); });
    return () => c.abort();
  }, [candidateId]);

  useEffect(() => {
    if (!obs) { setStamp(null); return; }
    const c = new AbortController();
    setStamp(null); setErr(null); setMissing(false); setHover(null);
    get<Stamp>(`/candidates/${candidateId}/cutouts/${obs}`, {}, c.signal)
      .then((s) => { if (!c.signal.aborted) setStamp(s); })
      .catch((e) => { if (!c.signal.aborted) { if (e instanceof ApiError && e.status === 404) setMissing(true); else setErr(String(e.message)); } });
    return () => c.abort();
  }, [candidateId, obs]);

  // Colour limits: 1st to 99.5th percentile of the finite values (a display choice, as in the pixel viewer).
  const lim = useMemo(() => {
    if (!stamp) return null;
    const v = stamp.image.flat().filter((x): x is number => x != null && isFinite(x));
    return v.length ? { lo: percentile(v, 1), hi: percentile(v, 99.5) } : null;
  }, [stamp]);

  const n = stamp?.size ?? 0;
  const planes = stamp?.flag_planes ?? [];

  useEffect(() => {
    const canvas = cv.current;
    if (!canvas || !stamp) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const L = lut(cmap);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    // Row 0 of the stamp is the bottom of the sky image (FITS order), so row j is drawn at n-1-j.
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      const v = stamp.image[j][i];
      if (v == null || !lim) ctx.fillStyle = "#464646";
      else {
        const k = Math.round(stretch((v - lim.lo) / (lim.hi - lim.lo || 1), st) * 255);
        ctx.fillStyle = `rgb(${L[k * 3]},${L[k * 3 + 1]},${L[k * 3 + 2]})`;
      }
      ctx.fillRect(i * CELL, (n - 1 - j) * CELL, CELL, CELL);
    }
    let k = 0;
    for (const p of planes) {
      if (!on.has(p.name)) continue;
      ctx.strokeStyle = OVERLAY[k % OVERLAY.length]; ctx.lineWidth = 2;
      const inset = 1 + (k % 4) * 2;
      for (let j = 0; j < n; j++) for (let i = 0; i < n; i++)
        if (p.mask[j][i]) ctx.strokeRect(i * CELL + inset, (n - 1 - j) * CELL + inset, CELL - 2 * inset, CELL - 2 * inset);
      k++;
    }
    // Candidate position: a cross, drawn on top.
    const tx = (stamp.target_xy[0] - stamp.x0 + 0.5) * CELL, ty = (n - (stamp.target_xy[1] - stamp.y0 + 0.5)) * CELL;
    ctx.strokeStyle = "#fff"; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(tx - 6, ty); ctx.lineTo(tx + 6, ty); ctx.moveTo(tx, ty - 6); ctx.lineTo(tx, ty + 6); ctx.stroke();
    if (hover) { ctx.strokeStyle = "#fff"; ctx.setLineDash([3, 2]); ctx.strokeRect(hover.i * CELL + 0.5, (n - 1 - hover.j) * CELL + 0.5, CELL - 1, CELL - 1); ctx.setLineDash([]); }
  }, [stamp, lim, cmap, st, on, hover, n, planes]);

  const at = useCallback((e: React.MouseEvent<HTMLCanvasElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const i = Math.floor(((e.clientX - r.left) / r.width) * n), j = n - 1 - Math.floor(((e.clientY - r.top) / r.height) * n);
    return i >= 0 && i < n && j >= 0 && j < n ? { i, j } : null;
  }, [n]);

  const onKey = (e: React.KeyboardEvent) => {
    const d: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
    if (!d[e.key] || !n) return;
    e.preventDefault();
    const c = hover ?? { i: (n - 1) / 2, j: (n - 1) / 2 };
    setHover({ i: Math.min(n - 1, Math.max(0, c.i + d[e.key][0])), j: Math.min(n - 1, Math.max(0, c.j + d[e.key][1])) });
  };

  const toggle = (name: string) => setOn((s) => { const t = new Set(s); if (!t.delete(name)) t.add(name); return t; });
  const hv = hover && stamp ? { x: stamp.x0 + hover.i, y: stamp.y0 + hover.j, v: stamp.image[hover.j][hover.i], flags: planes.filter((p) => p.mask[hover.j][hover.i]).map((p) => p.name) } : null;
  const colourOf = (name: string) => { const k = planes.filter((p) => on.has(p.name)).findIndex((p) => p.name === name); return k < 0 ? "transparent" : OVERLAY[k % OVERLAY.length]; };

  return (
    <section aria-labelledby="cut-h" style={{ marginTop: 16 }}>
      <h3 id="cut-h">Cutout inspector (development field, stored exposures)</h3>
      <p role="note" style={{ borderLeft: "3px solid var(--warn)", paddingLeft: 10 }} data-testid="flag-note">
        {stamp?.flag_note ?? "TRANSIENT, HALO and the other flag planes are pipeline flags set by the SPHEREx processing. They are not proof of an astrophysical event and not a measurement of one."}
      </p>
      {missing && <p className="err-inline" role="status" data-testid="cutout-missing"><b>This photo is not stored on this server.</b> Pick another exposure in the list, or open the candidate's evidence file.</p>}
      {err && <p className="err-inline" role="alert">Could not load the cutout: {err}</p>}
      {!list && !err && <p role="status">Loading the list of exposures...</p>}
      {list && list.cutouts.length === 0 && <p role="status">No local development-field cutout is listed for this candidate.</p>}
      {list && list.cutouts.length > 0 && (
        <div className="row" style={{ marginBottom: 8 }}>
          <label>Exposure
            <select value={obs} onChange={(e) => { setObs(e.target.value); setOn(new Set()); }} style={{ width: "auto" }} aria-label="Exposure">
              {list.cutouts.map((c) => <option key={c.obs_id} value={c.obs_id}>{c.obs_id} ({c.roles.length} use{c.roles.length === 1 ? "" : "s"})</option>)}
            </select>
          </label>
          <label>Colour map
            <select value={cmap} onChange={(e) => setCmap(e.target.value)} style={{ width: "auto" }}>{SEQUENTIAL_MAPS.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}</select>
          </label>
          <label>Stretch
            <select value={st} onChange={(e) => setSt(e.target.value as Stretch)} style={{ width: "auto" }}>{STRETCHES.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}</select>
          </label>
        </div>
      )}
      {obs && !stamp && !err && !missing && <p role="status">Loading the stamp...</p>}
      {stamp && (
        <div style={{ display: "flex", gap: 18, flexWrap: "wrap", alignItems: "flex-start" }}>
          <div>
            <canvas ref={cv} width={n * CELL} height={n * CELL} tabIndex={0} data-testid="stamp-canvas"
              role="img" aria-label={`${n} by ${n} pixel stamp of ${stamp.obs_id} around the candidate. Use the arrow keys to move between pixels; the value is read out below.`}
              style={{ width: "min(100%, 340px)", imageRendering: "pixelated", border: "1px solid var(--line)", cursor: "crosshair" }}
              onMouseMove={(e) => setHover(at(e))} onMouseLeave={() => setHover(null)} onKeyDown={onKey} />
            {lim && (
              <div style={{ marginTop: 6, fontSize: "0.8rem", maxWidth: 340 }}>
                <div aria-hidden="true" style={{ height: 10, background: `linear-gradient(to right, ${Array.from({ length: 8 }, (_, k) => { const L = lut(cmap); const q = Math.round((stretch(k / 7, st)) * 255); return `rgb(${L[q * 3]},${L[q * 3 + 1]},${L[q * 3 + 2]})`; }).join(",")})` }} />
                <div style={{ display: "flex", justifyContent: "space-between" }}><span>{fmtv(lim.lo)}</span><span>{stamp.image_unit.split(",")[0]}</span><span>{fmtv(lim.hi)}</span></div>
              </div>
            )}
            <p className="sub" style={{ maxWidth: 340 }}>White cross: candidate position (pixel {stamp.target_xy[0].toFixed(2)}, {stamp.target_xy[1].toFixed(2)}). Grey: no value. y increases upward.</p>
            <p role="status" aria-live="polite" data-testid="pixel-readout" style={{ minHeight: "3em", fontSize: "0.88rem" }}>
              {hv ? <>Pixel ({hv.x}, {hv.y}): {hv.v == null ? "no value" : `${fmtv(hv.v)} ${stamp.image_unit.split(",")[0]}`}. Flags set: {hv.flags.length ? hv.flags.join(", ") : "none"}.</> : "Hover a pixel, or focus the image and use the arrow keys."}
            </p>
          </div>
          <fieldset className="cx-flags-box">
            <legend>Flag planes (as named in the file)</legend>
            <p className="sub">{planes.length} planes; the list scrolls.</p>
            <div className="cx-flags" role="group" aria-label="Flag planes, scrollable list" tabIndex={0}>
            {planes.map((p) => (
              <label key={p.name} style={{ flexDirection: "row", alignItems: "center", gap: 6, color: p.n_pixels_in_stamp ? "var(--text)" : "var(--muted)", padding: "2px 0" }} title={p.description ?? undefined}>
                <input type="checkbox" style={{ width: "auto" }} checked={on.has(p.name)} onChange={() => toggle(p.name)} />
                <span aria-hidden="true" style={{ width: 10, height: 10, border: `2px solid ${colourOf(p.name)}`, display: "inline-block" }} />
                <span>{p.name}</span>
                <span className="sub">{p.n_pixels_in_stamp} px; {p.pipeline_class === "reject" ? "rejecting plane" : p.pipeline_class === "warn" ? "warning plane" : "informational"}</span>
              </label>
            ))}
            </div>
          </fieldset>
        </div>
      )}
      {stamp && stamp.quality_issues.length > 0 && (
        <>
          <h4>Checks of this exposure (hipparchus.quality)</h4>
          <ul>{stamp.quality_issues.map((q, i) => <li key={i}>{q.severity}: {typo(q.message)}</li>)}</ul>
        </>
      )}
      {stamp && <p className="sub cx-wrap">Source file <code className="cx-wrap">{stamp.provenance.path}</code>, sha256 (as listed in the manifest) <code className="cx-wrap">{stamp.provenance.sha256}</code>. Image: {stamp.image_unit}.</p>}
      <ExposureLinks obsId={obs || null} />
    </section>
  );
}
