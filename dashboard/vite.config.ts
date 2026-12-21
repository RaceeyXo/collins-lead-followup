import { resolve } from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Tailwind runs as a Vite plugin. Without this, Vite picks up any PostCSS config in a parent folder.
  css: { postcss: {} },
  resolve: {
    alias: {
      "@": resolve(import.meta.dirname, "./src"),
    },
  },
  server: {
    // For `npm run dev`: 127.0.0.1, because uvicorn does not listen on ::1.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
})
