import { defineConfig } from '@playwright/test';

const appVersion = process.env.APP_VERSION || 'v1';
const port = Number(process.env.PORT || (appVersion === 'v2' ? '3101' : '3100'));

export default defineConfig({
  testDir: './tests',
  timeout: 5000,
  expect: {
    timeout: 2000,
  },
  retries: 0,
  reporter: [['json', { outputFile: 'report.json' }]],
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: `node app/server.mjs --version=${appVersion} --port=${port}`,
    url: `http://127.0.0.1:${port}/health`,
    reuseExistingServer: false,
    timeout: 10000,
  },
});
