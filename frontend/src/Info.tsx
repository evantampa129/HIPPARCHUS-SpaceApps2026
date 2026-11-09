// HIPPARCHUS: an ⓘ button whose explanation opens on hover, on tap and from the keyboard (Enter or Space) and closes with Escape, on blur or on a tap elsewhere.
// The text is always in the document (hidden while closed) so that aria-describedby on a field can point at it; the button carries the same text as its title and aria-label.
import { useEffect, useId, useRef, useState } from "react";

// Small "i" button that shows an explanation text.
export default function Info({ label, text, id, testId }: { label: string; text: string; id?: string; testId?: string }) {
  const auto = useId();
  const tipId = id ?? auto;
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  return (
    <span className="term info" ref={box} onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button type="button" className="term-btn info-btn" title={text} aria-label={`${label}: ${text}`} aria-expanded={open} data-testid={testId}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); setOpen(true); }} onKeyDown={(e) => { if (e.key === "Escape") setOpen(false); }} onBlur={() => setOpen(false)}>ⓘ</button>
      <span role="tooltip" id={tipId} className="term-tip" hidden={!open}>{text}</span>
    </span>
  );
}
