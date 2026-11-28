import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In development the screens call /api/..., which is forwarded to the FastAPI server.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', rewrite: p => p.replace(/^\/api/, '') } } },
})
