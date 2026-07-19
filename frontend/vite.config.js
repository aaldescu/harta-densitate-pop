import { defineConfig } from "vite";

// Backend: local (127.0.0.1:8000) sau în Docker (backend:8000, via BACKEND_URL).
const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";

export default defineConfig({
  server: {
    host: true,
    proxy: {
      "/tiles.pmtiles": backend,
      "/search": backend,
      "/area": backend,
      "/stats": backend,
      "/catchment": backend,
      "/huff": backend,
      "/health": backend,
    },
  },
});
