// A position typed into the star-name box. Numbers are never a name: they are split into the RA text and the Dec text and go to the same position
// service as the form (/position reads decimal degrees and sexagesimal), so the position used is exactly the one typed and no name resolver sees it.
// Pure text handling; the server parser stays the one place that reads the values.

// Patterns: a number, one coordinate token, and a plain number.
const NUM = String.raw`[+-]?\d+(?:\.\d+)?`;
// One coordinate token: 279.23, -7.2424, 08h55m10.8s, -7d14m42.5s, 18:36:56.3, -07:14:42.5, 18h, 38°47′01″. Letters are limited to the unit marks h m s d.
const TOKEN = new RegExp(String.raw`^(?:${NUM}(?:[hdms°'′"″:]|\s)*)+$`, "i");
const PLAIN_NUM = new RegExp(`^${NUM}$`);

/** The RA and Dec texts of a typed position, or null when the text is not a pair of coordinates (then it is a name). */
export function parseTypedPosition(text: string): { ra: string; dec: string } | null {
  const t = text.trim().replace(/\s+/g, " ");
  if (!t || t.length > 64) return null;
  const comma = t.split(/\s*[,;]\s*/);
  if (comma.length === 2 && comma.every((p) => p && TOKEN.test(p))) return { ra: comma[0], dec: comma[1] };
  if (comma.length !== 1) return null;
  const parts = t.split(" ");
  if (!parts.every((p) => /^[+-]?\d/.test(p) || /^[+-]?\d[\d.]*[hdms°'′"″:]/i.test(p))) return null;
  if (parts.length === 2 && parts.every((p) => TOKEN.test(p))) return { ra: parts[0], dec: parts[1] };
  if (parts.length === 6 && parts.every((p) => PLAIN_NUM.test(p))) return { ra: parts.slice(0, 3).join(" "), dec: parts.slice(3).join(" ") };
  // "08h 55m 10.8s -07d 14m 42s": the Dec starts at the first later token with a sign or a degree mark.
  const at = parts.findIndex((p, i) => i > 0 && (/^[+-]/.test(p) || /^\d[\d.]*[d°]/i.test(p)));
  if (at > 0) {
    const ra = parts.slice(0, at).join(" "), dec = parts.slice(at).join(" ");
    if (TOKEN.test(ra) && TOKEN.test(dec)) return { ra, dec };
  }
  return null;
}
