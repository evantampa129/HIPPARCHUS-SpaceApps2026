// Light/dark choice of the page. Import-free so node can test it. The choice is remembered in the browser; without one the system setting decides (dark when it cannot be read).
// The two themes and the browser storage key that remembers the choice.
export type Theme = "dark" | "light";
export const THEME_KEY = "hipparchus.theme";

/** A stored value is only trusted when it is exactly "light" or "dark"; anything else is the default, dark. */
export const resolveTheme = (stored: string | null | undefined): Theme => (stored === "light" ? "light" : "dark");
// The theme a toggle switches to.
export const otherTheme = (t: Theme): Theme => (t === "dark" ? "light" : "dark");
/** The label of the button names what pressing it does. */
export const toggleLabel = (t: Theme): string => (t === "dark" ? "Switch to the light theme" : "Switch to the dark theme");

/** The system setting, used only when the visitor has not chosen: light when the system asks for it, else dark. */
export function systemTheme(): Theme {
  try { return window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark"; } catch { return "dark"; }
}
/** The saved choice; without one, the system setting. index.html applies the same rule before the first paint. */
export function loadTheme(): Theme {
  let stored: string | null = null;
  try { stored = window.localStorage.getItem(THEME_KEY); } catch { /* blocked storage: no saved choice */ }
  return stored === "light" || stored === "dark" ? stored : systemTheme();
}
// Sets the theme on the page and remembers it.
export function applyTheme(t: Theme): void {
  document.documentElement.dataset.theme = t;
  try { window.localStorage.setItem(THEME_KEY, t); } catch { /* private mode: the choice holds for this visit */ }
}
