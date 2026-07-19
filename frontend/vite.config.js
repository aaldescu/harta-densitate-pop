import { defineConfig } from "vite";

// Proxy către backend-ul FastAPI în dezvoltare, ca apelurile să fie same-origin.
export default defineConfig({
  server: {
    proxy: {
      "/tiles.pmtiles": "http://127.0.0.1:8000",
      "/search": "http://127.0.0.1:8000",
      "/area": "http://127.0.0.1:8000",
      "/stats": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
    },
  },
});
