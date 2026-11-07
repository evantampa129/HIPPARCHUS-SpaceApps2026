import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";

// In development the backend runs separately. Start it with
//     uvicorn hipparchus.serve:app --port 8077
// (from backend/). serve:app already mounts the old API under /api and the candidate router at
// /api/candidates, so the proxy forwards the path unchanged. Earlier this config stripped /api and
// targeted hipparchus.api:app, which does not have the candidate router: /api/candidates was a 404.
// HIPPARCHUS_API_PORT picks another port, e.g. for the browser tests.
const port = process.env.HIPPARCHUS_API_PORT ?? "8077";

export default defineConfig({
  plugins: [react()],
  // combine-host.html is the test host of the browser suite for the combination views (see src/combineHost.tsx); index.html is the product.
  build: { rollupOptions: { input: { main: resolve(__dirname, "index.html"), combineHost: resolve(__dirname, "combine-host.html") } } },
  server: {
    proxy: {
      "/api": { target: `http://127.0.0.1:${port}` },
    },
  },
});
