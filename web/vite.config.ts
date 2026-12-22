import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // While developing, pass questions on to the real backend.
  server: { proxy: {
    "/api": "http://127.0.0.1:8000",
    "/ws": { target: "ws://127.0.0.1:8000", ws: true },
  } },
});
