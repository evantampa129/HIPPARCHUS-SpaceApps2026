// HIPPARCHUS: "Save this result". Pure text builders for the one-page print view and the plain-text and CSV downloads.
// Pipeline stage: Explain. Inputs: what the result screen already shows. Outputs: strings. No computation and nothing stored on the server.

// Everything the print view and the downloads need, taken from the result screen.
export interface SaveInfo {
  name: string; title: string; answer: string; kindLabel: string;
  imageA?: string; imageB?: string; dateA?: string; dateB?: string;
  chartSvg?: string;
  numbers: [string, string][];          // label, value (with its condition)
  source: string; dois: string[];
  link: string;
}

// Fixed lines of method, disclaimer and citation used by every format.
export const METHOD_LINE = "Method: the frozen pair check. Detection threshold 5σ.";
export const DISCLAIMER = "Experimental. Student project by team AETHENOVA. Not NASA.";
export const cite = (i: SaveInfo) => `AETHENOVA team (2026). HIPPARCHUS result for ${i.name}. Method: the frozen pair check. ${i.link}`;

/** The source line of a result: the release of EACH photo of the pair shown (one release when both are from it), never the first photo's release for both. */
export function photoSource(a?: { provenance?: { obs?: { release?: string } } }, b?: { provenance?: { obs?: { release?: string } } }): string {
  const ra = a?.provenance?.obs?.release, rb = b?.provenance?.obs?.release;
  if (ra && rb && ra !== rb) return `Earlier photo: SPHEREx ${ra}; later photo: SPHEREx ${rb}. NASA/IPAC IRSA archive.`;
  const one = ra ?? rb;
  return one ? `SPHEREx ${one}, NASA/IPAC IRSA archive.` : "SPHEREx, NASA/IPAC IRSA archive.";
}

// Escape text for HTML.
const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/** The one-page print view: a standalone HTML document sized for one A4 page. */
export function printHtml(i: SaveInfo, autoPrint = true): string {
  const imgs = i.imageA && i.imageB
    ? `<div class="ph"><figure><img src="${esc(i.imageA)}" alt="${esc(i.name)}, earlier photo"><figcaption>Earlier · ${esc(i.dateA ?? "")}</figcaption></figure><figure><img src="${esc(i.imageB)}" alt="${esc(i.name)}, later photo"><figcaption>Later · ${esc(i.dateB ?? "")}</figcaption></figure></div>`
    : "";
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>HIPPARCHUS · ${esc(i.name)}</title>
<style>
@page { size: A4; margin: 14mm; }
/* The print page is a separate document: it uses the system colours and one system font, so it prints in black on white. */
:root { --font-print: system-ui, sans-serif; }
* { box-sizing: border-box; }
body { font-size: 11pt; line-height: 1.4; font-family: var(--font-print); color: CanvasText; margin: 0; padding: 14mm; max-width: 182mm; }
h1 { font-size: 18pt; margin: 0 0 4pt; } .badge { display: inline-block; border: 1px solid CanvasText; border-radius: 4pt; padding: 1pt 6pt; font-weight: 600; margin-bottom: 8pt; }
.ph { display: flex; gap: 8pt; margin: 8pt 0; } .ph figure { margin: 0; flex: 1; } .ph img { width: 100%; max-height: 60mm; object-fit: contain; background: #000; } .ph figcaption { font-size: 9pt; }
table { border-collapse: collapse; width: 100%; font-size: 10pt; } td { border-top: 1px solid GrayText; padding: 2pt 4pt; vertical-align: top; } td:first-child { width: 38%; color: GrayText; }
.chart svg { width: 100%; max-height: 45mm; } .small { font-size: 9pt; color: GrayText; } .foot { margin-top: 8pt; border-top: 2px solid CanvasText; padding-top: 4pt; }
.bar { margin-bottom: 10pt; } .bar button { font-size: 12pt; padding: 6pt 12pt; margin-right: 6pt; }
@media print { .bar { display: none; } body { padding: 0; } }
</style></head><body>
<div class="bar"><button onclick="window.print()">Print or save as PDF</button><button id="sh" hidden onclick="navigator.share({title:document.title,url:'${esc(i.link)}'})">Share</button></div>
<p class="small">HIPPARCHUS · SPHEREx photos compared fairly</p>
<h1>${esc(i.title)}</h1><div class="badge">${esc(i.kindLabel)}</div>
<p>${esc(i.answer)}</p>${imgs}
${i.chartSvg ? `<div class="chart">${i.chartSvg}</div>` : ""}
<table>${i.numbers.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("")}</table>
<p class="small"><b>Source.</b> ${esc(i.source)}${i.dois.length ? " DOI: " + i.dois.map(esc).join(", ") + "." : ""}</p>
<p class="small"><b>Method.</b> ${esc(METHOD_LINE)} <b>Result link.</b> ${esc(i.link)}</p>
<p class="small"><b>How to cite.</b> ${esc(cite(i))}</p>
<p class="foot small">${esc(DISCLAIMER)}</p>
<script>if(navigator.share){var b=document.getElementById("sh");if(b)b.hidden=false}${autoPrint ? ";window.addEventListener('load',function(){setTimeout(function(){window.print()},400)})" : ""}</script>
</body></html>`;
}

// The plain-text download.
export function textFile(i: SaveInfo): string {
  return [`HIPPARCHUS result: ${i.title}`, i.kindLabel, "", i.answer, "", ...i.numbers.map(([k, v]) => `${k}: ${v}`), "",
    `Source: ${i.source}${i.dois.length ? ` (DOI ${i.dois.join(", ")})` : ""}`, METHOD_LINE, `Link: ${i.link}`, `Cite: ${cite(i)}`, DISCLAIMER, ""].join("\n");
}

// The CSV download: a name column and a value column.
export function csvFile(i: SaveInfo): string {
  const q = (s: string) => `"${s.replace(/"/g, '""')}"`;
  return ["name,value", ...[["star", i.name], ["result", i.kindLabel], ["answer", i.answer], ...i.numbers, ["source", i.source], ["method", METHOD_LINE], ["link", i.link]] .map(([k, v]) => `${q(k)},${q(v)}`)].join("\n") + "\n";
}
