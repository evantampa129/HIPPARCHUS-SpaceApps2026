// The visible note under an epoch image when pixels on the star are flagged (saturated core, persistence, cosmic rays).
// Pure text from the epoch's own quality issues; no imports so the unit tests load it alone.
// One quality issue of an epoch.
export interface MaskIssue { code: string; message: string }

// The note under an epoch image when flagged pixels were masked; null when none were.
export function maskNote(issues: MaskIssue[]): string | null {
  const i = issues.find((x) => x.code === "flagged_pixels");
  if (!i) return null;
  const saturated = /SATURATED/i.test(i.message);
  return `${saturated ? "Saturated core masked." : "Flagged pixels masked."} They are drawn dark red and never measured. ${i.message}`;
}
