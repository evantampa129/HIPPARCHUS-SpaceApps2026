// HIPPARCHUS: the Explore / Science switch. Explore (the default) shows the plain-language answer; Science shows every table and check, and nothing is removed from it.
// The choice is remembered in the browser for this visitor. Import-light so node can test it.
import { useSyncExternalStore } from "react";

// The two modes and the browser storage key that remembers the choice.
export type Mode = "explore" | "science";
export const MODE_KEY = "hipparchus.mode";

// Any stored value other than science means Explore.
export const resolveMode = (stored: string | null | undefined): Mode => (stored === "science" ? "science" : "explore");
// Reads the stored mode; Explore when storage is not available.
const read = (): Mode => { try { return resolveMode(window.localStorage.getItem(MODE_KEY)); } catch { return "explore"; } };

// Current mode and the components waiting to hear of a change.
let mode: Mode = typeof window === "undefined" ? "explore" : read();
const subs = new Set<() => void>();
export const getMode = (): Mode => mode;
// Changes the mode, remembers it and tells every listener.
export function setMode(m: Mode): void {
  mode = m;
  try { window.localStorage.setItem(MODE_KEY, m); } catch { /* private mode: the choice lasts for this visit */ }
  subs.forEach((f) => f());
}
/** Re-renders the caller when the mode changes. */
export const useMode = (): Mode => useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f); }; }, getMode);

// "Aa Paper": the report typeface (Latin Modern) for the page text, remembered the same way.
export const PAPER_KEY = "hipparchus.paper";
// Whether the report typeface was chosen before.
export const loadPaper = (): boolean => { try { return window.localStorage.getItem(PAPER_KEY) === "1"; } catch { return false; } };
// Switches the report typeface on or off and remembers the choice.
export function applyPaper(on: boolean): void {
  document.documentElement.classList.toggle("paper", on);
  try { window.localStorage.setItem(PAPER_KEY, on ? "1" : "0"); } catch { /* private mode */ }
}
