// HIPPARCHUS: Entry point: mounts the React app.
// Pipeline stage: Explain. Inputs: none. Outputs: rendered App.
import React, { useEffect } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { LoadBoundary, recoverPreload } from "./lazyIn";
import "./styles.css";
import { loadTheme } from "./theme";

// The stored theme is set before the first paint, so a light-theme visitor does not see the dark page flash.
document.documentElement.dataset.theme = loadTheme();

// The static lockup of index.html goes as soon as the app is on screen: at most a 200 ms fade, never a held-back minimum.
function BootGone() {
  useEffect(() => {
    const b = document.getElementById("boot");
    if (!b) return;
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (still) { b.remove(); return; }
    b.classList.add("boot-out");
    const t = window.setTimeout(() => b.remove(), 160);
    return () => window.clearTimeout(t);
  }, []);
  return null;
}

// Mount the app, with the boot-screen remover beside it.
window.addEventListener("vite:preloadError", recoverPreload);
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <LoadBoundary><App /></LoadBoundary>
    <BootGone />
  </React.StrictMode>,
);
