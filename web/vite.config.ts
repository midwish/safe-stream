import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // While developing, Vite serves the page and passes API calls on to Flask.
  server: { proxy: { "/api": "http://127.0.0.1:5054" } },
  test: { environment: "jsdom" },
});
