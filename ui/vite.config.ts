import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: "../src/staff_agent/static", emptyOutDir: true },
  server: { proxy: { "/chat": "http://127.0.0.1:8000", "/pendientes": "http://127.0.0.1:8000", "/aprobaciones": "http://127.0.0.1:8000", "/trazas": "http://127.0.0.1:8000" } },
  test: { environment: "jsdom", setupFiles: ["./src/setupTests.ts"], globals: true },
});
