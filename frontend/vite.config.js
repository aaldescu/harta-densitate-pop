import { defineConfig } from "vite";

// Backend: local (127.0.0.1:8000) sau în Docker (backend:8000, via BACKEND_URL).
const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";

// Domenii permise pe dev server (când e expus prin proxy/domeniu).
// Suprascrie cu ALLOWED_HOSTS="a.com,b.com" sau "true" (permite tot).
const allowedHosts =
  process.env.ALLOWED_HOSTS === "true"
    ? true
    : (process.env.ALLOWED_HOSTS?.split(",").map((h) => h.trim()) ?? [
        ".previewrun.de",
      ]);

export default defineConfig({
  server: {
    host: true,
    allowedHosts,
    proxy: {
      "/tiles.pmtiles": backend,
      "/search": backend,
      "/area": backend,
      "/stats": backend,
      "/catchment": backend,
      "/huff": backend,
      "/health": backend,
      "/admin": backend,
    },
  },
});
