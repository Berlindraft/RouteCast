import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig, loadEnv } from 'vite'
import { fileURLToPath } from 'node:url'

export default defineConfig(({ mode }) => {
  const backend = fileURLToPath(new URL('../../bakend3/', import.meta.url))
  const { PORT = '8080' } = loadEnv(mode, backend, 'PORT')
  const proxy = { '/api/routecast': `http://127.0.0.1:${PORT}` }
  return { plugins: [react(), tailwindcss()], server: { proxy }, preview: { proxy } }
})
