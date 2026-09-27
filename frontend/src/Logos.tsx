// HIPPARCHUS: the cut-out logos of docs/design/HIPPARCHUS_logos_cutout (the original artwork, background removed). They sit directly on the page, never in a box or tile.
// The dark theme uses the *_light files and the light theme the *_dark files; both are in the page and CSS shows the one for the theme (the hidden one is display:none, so it is not read out).
// The page says once, in the footer credits, that the logos are AI-generated.
import markLight from "./assets/logos/hipparchus_mark_light.webp";
import markDark from "./assets/logos/hipparchus_mark_dark.webp";
import wordLight from "./assets/logos/hipparchus_wordmark_light.webp";
import wordDark from "./assets/logos/hipparchus_wordmark_dark.webp";
import nameLight from "./assets/logos/aethenova_name_light.webp";
import nameDark from "./assets/logos/aethenova_name_dark.webp";

const FILES = {
  mark: { light: markLight, dark: markDark, w: 573, h: 310 },
  wordmark: { light: wordLight, dark: wordDark, w: 1162, h: 81 },
  aethenova: { light: nameLight, dark: nameDark, w: 1151, h: 87 },
} as const;

export default function Logo({ kind, alt, className }: { kind: keyof typeof FILES; alt: string; className?: string }) {
  const f = FILES[kind];
  return (
    <>
      <img className={`logo logo-${kind} on-dark ${className ?? ""}`} src={f.light} alt={alt} width={f.w} height={f.h} />
      <img className={`logo logo-${kind} on-light ${className ?? ""}`} src={f.dark} alt={alt} width={f.w} height={f.h} />
    </>
  );
}
