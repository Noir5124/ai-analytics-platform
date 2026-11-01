import { defineConfig } from "@playwright/test";

// UI_SHOTS=<keys> runs only the screenshot spec (see tests/ui-shots.spec.ts); otherwise it is ignored.
export default defineConfig({
  testDir: "./tests",
  testMatch: process.env.UI_SHOTS ? /ui-shots/ : undefined,
  testIgnore: process.env.UI_SHOTS ? [] : /ui-shots/,
  timeout: 60_000,
  retries: 0,
  reporter: [["list"]],
  use: { channel: process.env.PW_CHANNEL || undefined, baseURL: "http://localhost:5173", trace: "retain-on-failure" },
});
