// Light/dark choice of the page. Import-free so node can test it. The choice is remembered in the browser; without one the page is dark, as it always was.
export type Theme = "dark" | "light";
export const THEME_KEY = "hipparchus.theme";

/** A stored value is only trusted when it is exactly "light" or "dark"; anything else is the default, dark. */
export const resolveTheme = (stored: string | null | undefined): Theme => (stored === "light" ? "light" : "dark");
export const otherTheme = (t: Theme): Theme => (t === "dark" ? "light" : "dark");
/** The label of the button names what pressing it does. */
export const toggleLabel = (t: Theme): string => (t === "dark" ? "Switch to the light theme" : "Switch to the dark theme");

export function loadTheme(): Theme {
  try { return resolveTheme(window.localStorage.getItem(THEME_KEY)); } catch { return "dark"; }
}
export function applyTheme(t: Theme): void {
  document.documentElement.dataset.theme = t;
  try { window.localStorage.setItem(THEME_KEY, t); } catch { /* private mode: the choice holds for this visit */ }
}
