// HIPPARCHUS: the text of the "Share as image" card. Import-free so node can test it. The picture is drawn in the browser; nothing is uploaded.
// What the card is made from, and the lines it prints.
export interface ShareCardInput { name: string; word: string; ratio: number | null; dmText: string | null; badge: string; link: string; showNumber: boolean }
export interface ShareCardLines { title: string; verdict: string; number: string | null; sub: string | null; badge: string; link: string; footer: string }
// Fixed footer text and the size of the picture in pixels.
export const SHARE_FOOTER = "HIPPARCHUS, a student project by team AETHENOVA. Not a NASA product. Data: NASA SPHEREx via IRSA.";
export const CARD_W = 1200, CARD_H = 630;

// The ratio as times brighter or fainter, always above one.
const times = (r: number): string => `×${(r >= 1 ? r : 1 / r).toFixed(2)} ${r >= 1 ? "brighter" : "fainter"}`;
// The lines of the card; the number is left out when the verdict reports no difference.
export function shareCardLines(i: ShareCardInput): ShareCardLines {
  // A number is printed only where the verdict says there is a difference to report (Changed, Not confirmed): next to "No clear change" a ratio would read as a change.
  const ok = i.showNumber && i.ratio !== null && Number.isFinite(i.ratio) && i.ratio > 0;
  return { title: i.name, verdict: i.word, number: ok ? times(i.ratio as number) : null, sub: ok ? i.dmText : null, badge: i.badge, link: i.link, footer: SHARE_FOOTER };
}
/** The file name: letters and digits only. */
export const shareFileName = (name: string): string => `hipparchus_${name.replace(/[^A-Za-z0-9]+/g, "_")}_card.png`;
