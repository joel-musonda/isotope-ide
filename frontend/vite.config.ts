import { defineConfig } from "vite";

// In development, forward /api requests to the Python backend.
export default defineConfig({
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
