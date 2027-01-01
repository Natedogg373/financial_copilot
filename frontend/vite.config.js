import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const rawBase = (process.env.BASE_PATH || '').replace(/\/+$/, '')
const basePath = rawBase === '/' ? '' : rawBase
const apiProxy = { target: 'http://localhost:5001', changeOrigin: true }
const proxy = { '/api': apiProxy }
if (basePath) {
  proxy[`${basePath}/api`] = apiProxy
}

export default defineConfig({
  // Relative asset URLs so one build works at / and at /money/.
  base: './',
  plugins: [
    react(),
    {
      name: 'inject-base-path',
      transformIndexHtml(html, ctx) {
        if (!ctx.server) return html
        return html.replaceAll('%%BASE_PATH%%', basePath)
      },
    },
  ],
  server: {
    port: 5173,
    proxy,
  },
})
