import { defineConfig } from '@playwright/test'

const API = 4181
const WEB = 4180

/** Gerçek api, runner ve worker; yalnız modeller sahte. Tarayıcı olarak kurulu Chrome kullanılır, ayrıca indirme gerekmez. */
export default defineConfig({
  testDir: 'tests',
  timeout: 30_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: 4,
  reporter: 'line',
  use: { baseURL: `http://127.0.0.1:${WEB}`, channel: 'chrome', locale: 'tr-TR', trace: 'retain-on-failure' },
  webServer: [
    { command: `cd ../backend && uv run --group ingest python -m tests.e2e_server ${API}`, url: `http://127.0.0.1:${API}/ready`, timeout: 120_000, gracefulShutdown: { signal: 'SIGTERM', timeout: 5000 } },
    { command: `npx vite build && npx vite preview --host 127.0.0.1 --port ${WEB} --strictPort`, url: `http://127.0.0.1:${WEB}`, env: { API_URL: `http://127.0.0.1:${API}` } },
  ],
})
