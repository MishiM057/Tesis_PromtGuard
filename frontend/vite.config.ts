import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // En desarrollo, las peticiones a /api se reenvían a FastAPI; así el navegador no necesita CORS.
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
