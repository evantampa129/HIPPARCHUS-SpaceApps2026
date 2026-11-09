import { useState } from "react";
import { CARD_H, CARD_W, shareCardLines, shareFileName, type ShareCardInput } from "./shareCard";

// Draws the share card on a canvas from its text lines.
function draw(i: ShareCardInput): HTMLCanvasElement {
  const L = shareCardLines(i);
  const c = document.createElement("canvas"); c.width = CARD_W; c.height = CARD_H;
  const g = c.getContext("2d")!;
  g.fillStyle = "#0d1b2a"; g.fillRect(0, 0, CARD_W, CARD_H);
  g.fillStyle = "#e0e6ee"; g.textBaseline = "top";
  g.font = "600 34px sans-serif"; g.fillText(L.title, 60, 56);
  g.font = "700 96px sans-serif"; g.fillText(L.verdict, 60, 150);
  if (L.number) { g.font = "600 56px sans-serif"; g.fillText(L.number, 60, 290); }
  if (L.sub) { g.font = "28px sans-serif"; g.fillStyle = "#b8c4d4"; g.fillText(L.sub, 60, 370); g.fillStyle = "#e0e6ee"; }
  g.font = "600 28px sans-serif"; g.fillText(L.badge, 60, 440);
  g.font = "24px monospace"; g.fillStyle = "#8fb8e8"; g.fillText(L.link.length > 70 ? L.link.slice(0, 67) + "..." : L.link, 60, 490);
  g.font = "22px sans-serif"; g.fillStyle = "#9aa7b8"; g.fillText(L.footer, 60, 560);
  return c;
}

/** "Share as image": a PNG card with the verdict, the number, the badge and the link, drawn in this browser and saved to the visitor's own device. Nothing is uploaded. */
export function ShareImage({ input }: { input: ShareCardInput }) {
  const [note, setNote] = useState("");
  const go = () => {
    try {
      draw(input).toBlob((b) => {
        if (!b) { setNote("The image could not be made in this browser."); return; }
        const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = shareFileName(input.name); a.click();
        window.setTimeout(() => URL.revokeObjectURL(a.href), 5000);
        setNote("Saved to your device. Nothing was uploaded.");
      }, "image/png");
    } catch { setNote("The image could not be made in this browser."); }
  };
  return (
    <p className="share-image">
      <button type="button" className="btn" onClick={go} data-testid="share-image">Share as image</button>{" "}
      <span className="hint" role="status" data-testid="share-image-note">{note}</span>
    </p>
  );
}
