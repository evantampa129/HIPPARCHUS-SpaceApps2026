// HIPPARCHUS: the 30-second film in a small window on the page itself (owner 2026-12-15, item 11). It is the file Judge Mode uses, with its captions.
// No autoplay and nothing is fetched until the visitor presses play (preload="none"). Escape and the Close button shut it; focus stays inside while it is open
// and goes back to the link that opened it.
import { useEffect, useRef } from "react";

export function VideoModal({ open, onClose, src, captions, returnTo }: { open: boolean; onClose: () => void; src: string; captions: string; returnTo: React.MutableRefObject<HTMLElement | null> }) {
  const box = useRef<HTMLDivElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    close.current?.focus();
    const keys = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); return; }
      if (e.key !== "Tab" || !box.current) return;
      const f = Array.from(box.current.querySelectorAll<HTMLElement>("button, video, [href], [tabindex]:not([tabindex='-1'])")).filter((x) => !x.hasAttribute("disabled"));
      if (f.length === 0) return;
      const first = f[0], last = f[f.length - 1], at = document.activeElement;
      if (e.shiftKey && (at === first || !box.current.contains(at))) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && (at === last || !box.current.contains(at))) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", keys);
    const opener = returnTo.current;
    return () => { document.removeEventListener("keydown", keys); opener?.focus(); };
  }, [open, onClose, returnTo]);
  if (!open) return null;
  return (
    <div className="modal-back" data-testid="video-modal-back" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="HIPPARCHUS, the 30-second video" data-testid="video-modal" ref={box}>
        <div className="modal-head">
          <b>HIPPARCHUS in 30 seconds</b>
          <button type="button" className="btn" ref={close} onClick={onClose} data-testid="video-close">Close</button>
        </div>
        <video controls preload="none" playsInline crossOrigin="anonymous" data-testid="video-player" aria-label="HIPPARCHUS, the 30-second video, with captions">
          <source src={src} type="video/mp4" />
          <track kind="captions" srcLang="en" label="English" src={captions} default />
        </video>
      </div>
    </div>
  );
}
