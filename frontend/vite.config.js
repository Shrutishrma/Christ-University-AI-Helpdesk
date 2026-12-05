import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In development the React app (port 5173) forwards /api calls to the FastAPI backend (port 8000).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': 'http://localhost:8000' } },
})
