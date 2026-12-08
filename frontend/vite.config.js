import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    // Permite abrir la app desde un tunel de cloudflared
    allowedHosts: ['.trycloudflare.com'],
    // En desarrollo las llamadas a /api se reenvian al backend, asi no hace falta CORS
    proxy: { '/api': 'http://localhost:8000' },
  },
})
