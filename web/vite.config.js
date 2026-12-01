// Vite settings for the MemoryMesh frontend.
//
// The frontend calls "/api/..." and Vite forwards ("proxies") those requests
// to the FastAPI backend. That way the browser only ever talks to one address,
// and we don't need any special cross-site (CORS) settings.
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// dev.py sets this; 8765 is the default backend port.
const apiPort = process.env.MEMORYMESH_API_PORT || '8765'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${apiPort}`,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''), // "/api/facts" -> "/facts"
      },
      // The API docs page (/api/docs) loads this file from the site root.
      '/openapi.json': { target: `http://127.0.0.1:${apiPort}`, changeOrigin: true },
    },
  },
})
