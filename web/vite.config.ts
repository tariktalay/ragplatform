import { readFileSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Host başlığı olduğu gibi geçer: api, isteğin aynı siteden geldiğini onunla denetler.
const api = { target: process.env.API_URL ?? 'http://127.0.0.1:8000', changeOrigin: false }
// Politika tek yerde durur: nginx.conf. Uçtan uca testler de aynı politikayla koşar.
const policy = /Content-Security-Policy "([^"]+)"/.exec(readFileSync(new URL('nginx.conf', import.meta.url), 'utf8'))?.[1] ?? ''

export default defineConfig({
  plugins: [react()],
  build: { assetsInlineLimit: 0 },
  server: { proxy: { '/api': api } },
  preview: { proxy: { '/api': api }, headers: { 'Content-Security-Policy': policy } },
})
