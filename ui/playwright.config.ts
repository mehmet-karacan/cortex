import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'

const edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const isolated = resolve('..', '.cortex-management', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
export default defineConfig({
  testDir: './tests',
  use: {
    baseURL: 'http://127.0.0.1:8765',
    launchOptions: existsSync(edge) ? { executablePath: edge } : undefined,
    extraHTTPHeaders: { Authorization: 'Bearer local-test-both' },
  },
  webServer: {
    command: (existsSync(isolated) ? '"' + isolated + '"' : 'python') + ' -m tests.test_t13',
    cwd: '..',
    url: 'http://127.0.0.1:8765',
    reuseExistingServer: false,
  },
})
