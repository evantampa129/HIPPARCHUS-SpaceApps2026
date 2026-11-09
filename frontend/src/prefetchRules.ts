// HIPPARCHUS: the pure rules of the warm-up of stored results (prefetch.ts). No imports.
// The stored stars that are warmed, and the parts of the connection info this module reads.
export const PREFETCH_IDS = ["rw_aur", "barnard", "wise0855"] as const;
interface Conn { saveData?: boolean; effectiveType?: string }
// False when the visitor saves data or the connection is very slow.
export function mayPrefetch(conn: Conn | undefined): boolean {
  if (!conn) return true;
  if (conn.saveData) return false;
  return !/^(slow-2g|2g)$/.test(conn.effectiveType ?? "");
}

/** The ids to warm: the three above, in that order, that the server stores (stored_epochs > 0) and that are not live or evidence-only presets. */
export function idsToPrefetch(targets: { id: string; live?: boolean; evidence?: unknown; stored_epochs?: number }[]): string[] {
  return PREFETCH_IDS.filter((id) => targets.some((t) => t.id === id && !t.live && !t.evidence && (t.stored_epochs ?? 0) > 0));
}


/** A link that names one of the three stored stars (?star=barnard) asks for that star's stored result at once, in parallel with the list of targets and the server limits,
 *  instead of after them. Never in an embed, never when the link does not open the result by itself (autorun off), never for another id. */
export function warmFromLink(star: string | null | undefined, autorun: boolean, embed: boolean): string | null {
  return !embed && autorun && !!star && (PREFETCH_IDS as readonly string[]).includes(star) ? star : null;
}
