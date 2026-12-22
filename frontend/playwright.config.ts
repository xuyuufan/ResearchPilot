import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:15187";
export default defineConfig({
  testDir: "./tests",
  use: {
    screenshot: "only-on-failure",
    baseURL,
    channel: process.env.PW_CHANNEL || (process.platform === "win32" ? "msedge" : undefined),
  },
  webServer: {
    command: "node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 15187 --strictPort",
    url: baseURL,
    reuseExistingServer: !process.env.CI,
  },
});
