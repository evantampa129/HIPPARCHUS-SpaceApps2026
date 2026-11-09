// HIPPARCHUS: the brand marks.
// - The two WORDMARKS (HIPPARCHUS, AETHENOVA) are typeset text in an inline SVG, set in Jost (SIL Open Font Licence, bundled in assets/fonts). No AI is involved in them.
// - The SYMBOL (the "H" with its orbit) is AI-generated artwork: the cut-out of docs/design/HIPPARCHUS_logos_cutout. It always carries a small, readable
//   "AI-generated" watermark (the NASA Space Apps Submission Guide asks for one on AI-generated images). The dark theme uses the *_light file, the light theme the *_dark file.
// The footer credits also say once that the symbol is AI-generated.
import markLight from "./assets/logos/hipparchus_mark_light.webp";
import markDark from "./assets/logos/hipparchus_mark_dark.webp";

export const AI_WATERMARK = "AI-generated";

const MARK = { light: markLight, dark: markDark, w: 573, h: 310 } as const;
// width of the text, in the SVG's own units (textLength pins it, so the wordmark has the same width with any fallback font)
const WORDMARKS = {
  wordmark: { text: "HIPPARCHUS", w: 215, size: 17 },
  aethenova: { text: "by AETHENOVA", w: 250, size: 17 },
} as const;

// Draws one of the partner wordmarks with its alt text.
export function Wordmark({ kind, alt, className }: { kind: keyof typeof WORDMARKS; alt: string; className?: string }) {
  const f = WORDMARKS[kind];
  return (
    <svg className={`logo logo-${kind} wordmark ${className ?? ""}`} viewBox={`0 0 ${f.w} 22`} role="img" aria-label={alt} xmlns="http://www.w3.org/2000/svg">
      <text x="0" y="17" textLength={f.w} lengthAdjust="spacing" fill="currentColor" fontFamily="Jost, Futura, 'Century Gothic', system-ui, sans-serif" fontWeight={600} fontSize={f.size}>{f.text}</text>
    </svg>
  );
}

// Draws the project mark or a partner wordmark.
export default function Logo({ kind, alt, className }: { kind: "mark" | keyof typeof WORDMARKS; alt: string; className?: string }) {
  if (kind !== "mark") return <Wordmark kind={kind} alt={alt} className={className} />;
  return (
    <span className="logo-mark-wrap" data-ai-image="true">
      <img className={`logo logo-mark on-dark ${className ?? ""}`} src={MARK.light} alt={alt} width={MARK.w} height={MARK.h} />
      <img className={`logo logo-mark on-light ${className ?? ""}`} src={MARK.dark} alt={alt} width={MARK.w} height={MARK.h} />
      <span className="ai-watermark" data-testid="ai-watermark">{AI_WATERMARK}</span>
    </span>
  );
}
