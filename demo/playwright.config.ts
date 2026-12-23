import { defineConfig } from '@playwright/test';

const appVersion = process.env.APP_VERSION || 'v1';
const defaultPort =
  appVersion === 'v2' ? '3101' : appVersion === 'v3' ? '3102' : appVersion === 'v4' ? '3103' : '3100';
const port = Number(process.env.PORT || defaultPort);
const outputFile =
  appVersion === 'v3' ? 'report_v3.json' : appVersion === 'v4' ? 'report_v4.json' : 'report.json';
const outputDir =
  appVersion === 'v3'
    ? 'test-results-v3'
    : appVersion === 'v4'
      ? 'test-results-v4'
      : 'test-results';

export default defineConfig({
  testDir: './tests',
  outputDir,
  timeout: 5000,
  expect: {
    timeout: 2000,
  },
  retries: 0,
  reporter: [['json', { outputFile }]],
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
