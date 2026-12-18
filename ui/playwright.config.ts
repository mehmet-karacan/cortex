import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'

const edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const isolated = resolve('..', '.cortex-management', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
const python = process.env.CORTEX_TEST_PYTHON || (existsSync(isolated) ? isolated : 'python')
const baseURL = 'http://127.0.0.1:' + (process.env.CORTEX_UI_TEST_PORT || '8765')
export default defineConfig({
  testDir: './tests',
  // The browser fixture shares a mutable project and worker across test files.
  workers: 1,
  use: {
    baseURL,
    launchOptions: existsSync(edge) ? { executablePath: edge } : undefined,
    extraHTTPHeaders: { Authorization: 'Bearer local-test-both' },
  },
  webServer: {
    command: '"' + python + '" -m tests.test_t13',
    cwd: '..',
    url: baseURL,
    reuseExistingServer: false,
    timeout: 240_000,
  },
})
