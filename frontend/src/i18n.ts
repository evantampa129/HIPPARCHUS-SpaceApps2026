// HIPPARCHUS: the English / Greek switch. English is the source: tr("English sentence") returns it unchanged in English and its entry in EL (i18n.el.ts) in Greek.
// A missing Greek entry shows the English sentence, never a blank, and tests/i18n.test.mjs fails when a sentence that the page can show has no entry.
import { useSyncExternalStore } from "react";
import { EL } from "./i18n.el";

export type Lang = "en" | "el";
const KEY = "hipparchus.lang";
const read = (): Lang => { try { return window.localStorage.getItem(KEY) === "el" ? "el" : "en"; } catch { return "en"; } };
let lang: Lang = typeof window === "undefined" ? "en" : read();
const subs = new Set<() => void>();

export const getLang = (): Lang => lang;
export function setLang(l: Lang): void {
  lang = l;
  try { window.localStorage.setItem(KEY, l); } catch { /* private mode: the choice lasts for this visit */ }
  if (typeof document !== "undefined") document.documentElement.lang = l;
  subs.forEach((f) => f());
}
/** Re-renders the caller when the language changes. */
export const useLang = (): Lang => useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f); }; }, getLang);
if (typeof document !== "undefined") document.documentElement.lang = lang;

/** The sentence in the current language; {name} placeholders are filled from vars. */
export function tr(en: string, vars?: Record<string, string | number>): string {
  const s = lang === "el" ? EL[en] ?? en : en;
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m)) : s;
}
