import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

// Screen tests: the real screens are rendered in a simulated browser and talk to the real backend (see scripts/run_e2e.py).
export default defineConfig({ plugins: [react()], test: { environment: 'jsdom', include: ['e2e/*.test.jsx'], testTimeout: 30000 } })
