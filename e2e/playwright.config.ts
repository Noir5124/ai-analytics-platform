import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 60_000,
  retries: 0,
  reporter: [["list"]],
  use: { channel: process.env.PW_CHANNEL || undefined, baseURL: "http://localhost:5173", trace: "retain-on-failure" },
});
