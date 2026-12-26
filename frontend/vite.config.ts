import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const backend = process.env.LAB_TARGET_URL ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    // Same origin in development and production, so the simulator iframes just work.
    proxy: { '/api': backend, '/mock': backend },
  },
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: { groups: [{ name: 'charts', test: /node_modules\/(recharts|d3-|victory)/ }] },
      },
    },
  },
})
