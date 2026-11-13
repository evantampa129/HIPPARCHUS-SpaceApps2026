// HIPPARCHUS: a word with a plain-language explanation that opens on hover, on tap and from the keyboard (Enter or Space), and closes with Escape, on blur or on a tap elsewhere.
import { useEffect, useId, useRef, useState } from "react";
import { GLOSSARY, TermKey } from "./glossary";
import { tr } from "./i18n";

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
        {children ?? tr(g.term)}
      </button>
      {open && <span role="tooltip" id={id} className="term-tip" data-testid="term-tip"><b>{tr(g.term)}.</b> {tr(g.text)}</span>}
    </span>
  );
}
