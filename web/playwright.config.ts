import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 45000,
  use: {
    actionTimeout: 8000,
    baseURL: process.env.BASE_URL || "http://localhost:3001",
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
  },
});
