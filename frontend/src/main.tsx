// HIPPARCHUS: Entry point: mounts the React app.
// Pipeline stage: Explain. Inputs: none. Outputs: rendered App.
import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";
import { loadTheme } from "./theme";

// The stored theme is set before the first paint, so a light-theme visitor does not see the dark page flash.
document.documentElement.dataset.theme = loadTheme();

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
