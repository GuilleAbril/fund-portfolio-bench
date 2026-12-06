import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // El backend FastAPI corre en el puerto 8000.
    proxy: {
      "/api": "http://localhost:8000",
    },
  },
});
