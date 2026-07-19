import { defineConfig } from "vite";

// Proxy către backend-ul FastAPI în dezvoltare, ca apelurile să fie same-origin.
export default defineConfig({
  server: {
    proxy: {
      "/tiles": "http://localhost:8000",
      "/search": "http://localhost:8000",
      "/area": "http://localhost:8000",
      "/stats": "http://localhost:8000",
      "/health": "http://localhost:8000",
    },
  },
});
