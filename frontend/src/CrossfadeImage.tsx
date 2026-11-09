// HIPPARCHUS: an image that fades in over the one it replaces (the epoch player). Display only; the pixels are the server's PNG, unchanged.
// The previous frame is kept as a background of a hidden span (so there is still exactly one <img>) until the new one has finished fading in.
import { useEffect, useRef, useState } from "react";

// Image that fades from the previous frame to the new one and preloads the next.
export default function CrossfadeImage({ src, alt, className, fadeMs, preload }: { src: string; alt: string; className?: string; fadeMs: number; preload?: string }) {
  const last = useRef(src);
  const [prev, setPrev] = useState<string | null>(null);
  useEffect(() => {
    if (last.current !== src) { if (fadeMs > 0) setPrev(last.current); last.current = src; }
  }, [src, fadeMs]);
  // The next frame is fetched while this one is shown, so a first playback does not wait for each image.
  useEffect(() => { if (preload) { const i = new Image(); i.src = preload; } }, [preload]);
  return (
    <span className="xf" data-testid="crossfade">
      {prev && fadeMs > 0 && <span className="xf-prev" aria-hidden="true" style={{ backgroundImage: `url("${prev}")` }} />}
      <img key={src} src={src} alt={alt} className={`${className ?? ""}${prev && fadeMs > 0 ? " xf-in" : ""}`} style={{ animationDuration: `${fadeMs}ms` }}
        onAnimationEnd={() => setPrev(null)} />
    </span>
  );
}
