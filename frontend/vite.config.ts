import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development the FastAPI app (port 8000) keeps serving the API; Vite passes /api
// requests through to it, so the browser talks to one address, exactly as in production.
const API = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  server: {
    port: 5173,
    proxy: {
      // changeOrigin: false keeps the browser's Host header (localhost:5173). The short form
      // ('/api': API) rewrites it to 127.0.0.1:8000, and the backend's check against other
      // websites (security.py) then refuses every save made from this address.
      '/api': { target: API, changeOrigin: false },
    },
  },
})
