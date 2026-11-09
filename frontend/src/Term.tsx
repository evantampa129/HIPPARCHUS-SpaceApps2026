// HIPPARCHUS: a word with a plain-language explanation that opens on hover, on tap and from the keyboard (Enter or Space), and closes with Escape, on blur or on a tap elsewhere.
import { useEffect, useId, useRef, useState } from "react";
import { GLOSSARY, TermKey } from "./glossary";

// A technical word with its tooltip.
export default function Term({ k, children }: { k: TermKey; children?: React.ReactNode }) {
  const g = GLOSSARY[k];
  const id = useId();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  return (
    <span className="term" ref={box} onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button type="button" className="term-btn" aria-expanded={open} aria-describedby={open ? id : undefined} data-testid={`term-${k}`}
        onClick={(e) => { e.stopPropagation(); setOpen(true); }} onKeyDown={(e) => { if (e.key === "Escape") setOpen(false); }} onBlur={() => setOpen(false)}>
        {children ?? g.term}
      </button>
      {open && <span role="tooltip" id={id} className="term-tip" data-testid="term-tip"><b>{g.term}.</b> {g.text}</span>}
    </span>
  );
}

/** Wraps the first use of each technical word of a plain string in its tooltip, so notes built from text keep their wording and still explain themselves. */
const ALIASES: [RegExp, TermKey][] = [
  [/(?:cautious|conservative) (?:calibration )?floor/i, "cautious"], [/central (?:calibration )?floor/i, "central"], [/calibration floor|floor/i, "floor"],
  [/Benjamini–Hochberg/i, "bh"], [/photon noise/i, "photon"], [/flux ratio|brightness ratio/i, "ratio"], [/flux/i, "flux"], [/\bmagnitudes?\b/i, "magnitude"],
  [/σ|sigma/, "sigma"], [/epochs?\b/i, "epoch"], [/wavelength/i, "wavelength"], [/pairs?\b/i, "pair"], [/saturat\w+/i, "saturated"], [/refused pairs?/i, "refused"],
];
// Wraps technical words of a plain text in their tooltips.
export function Terms({ text }: { text: string }) {
  const used = new Set<TermKey>();
  const out: React.ReactNode[] = [];
  let rest = text, n = 0;
  while (rest) {
    let best: { i: number; len: number; k: TermKey } | null = null;
    for (const [re, k] of ALIASES) {
      if (used.has(k)) continue;
      const m = re.exec(rest);
      if (m && (best === null || m.index < best.i || (m.index === best.i && m[0].length > best.len))) best = { i: m.index, len: m[0].length, k };
    }
    if (!best) { out.push(rest); break; }
    if (best.i > 0) out.push(rest.slice(0, best.i));
    used.add(best.k);
    out.push(<Term key={n++} k={best.k}>{rest.slice(best.i, best.i + best.len)}</Term>);
    rest = rest.slice(best.i + best.len);
  }
  return <>{out}</>;
}
