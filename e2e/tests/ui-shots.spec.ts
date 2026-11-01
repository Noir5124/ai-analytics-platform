import fs from "node:fs";
import path from "node:path";
import { expect, test, type Browser, type BrowserContext, type Page } from "@playwright/test";

// Screenshot runner for the UI redesign. Skipped unless UI_SHOTS is set:
//   UI_SHOTS=login,datasets PW_CHANNEL=chrome npx playwright test ui-shots
// Writes D:\FYPP\.superpowers\ui-<page>-<light|dark>.png using a throwaway account that is deleted afterwards.
const KEYS = (process.env.UI_SHOTS ?? "")
  .split(",")
  .map((k) => k.trim())
  .filter(Boolean);
test.skip(KEYS.length === 0, "set UI_SHOTS to a comma list of page keys");

const OUT = path.resolve(__dirname, "../../.superpowers");
const DATA = path.resolve(__dirname, "../../test-data/supply_chain_orders.csv");
const THEMES = ["light", "dark"] as const;
const PASSWORD = "Str0ng-Passw0rd!x";
const AUTH_KEYS = new Set(["login", "register", "login-mobile", "register-mobile"]);
const needsRun = (k: string) => !AUTH_KEYS.has(k);

const MARKDOWN_REPLY =
  "**Revenue** is highest in the north region:\n* Orders from `North` lead by 12%\n* Late deliveries are the main cost driver\n\nStart by checking the late-delivery rate.";

let datasetId = "";
let runId = "";
let context: BrowserContext;
let browserRef: Browser;
const email = `ui-shots-${Date.now()}@example.com`;
const consoleErrors: string[] = [];

async function mockChat(page: Page) {
  await page.route("**/api/chat/status", (r) =>
    r.fulfill({ json: { configured: true, provider: "gemini", model: "gemini-3.5-flash", reason: null } }),
  );
  await page.route("**/api/runs/*/chat/sessions", (r) =>
    r.request().method() === "POST"
      ? r.fulfill({ json: { id: "s1", run_id: runId, provider: "gemini", created_at: new Date().toISOString() } })
      : r.fulfill({ json: [] }),
  );
  await page.route("**/api/chat/sessions/*/messages", (r) =>
    r.request().method() === "POST"
      ? r.fulfill({
          json: {
            id: "m2",
            role: "assistant",
            content: MARKDOWN_REPLY,
            citations: [{ id: "kpi:revenue", label: "Revenue", tab: "kpis" }],
            unverified: ["12%"],
            created_at: new Date().toISOString(),
          },
        })
      : r.fulfill({ json: [] }),
  );
}

async function openPage(key: string, theme: (typeof THEMES)[number]): Promise<Page> {
  const mobile = key.endsWith("-mobile");
  const base = key.replace(/-mobile$/, "");
  const ctx = AUTH_KEYS.has(key) ? await browserRef.newContext({ viewport: mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 } }) : context;
  const page = await ctx.newPage();
  await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
  await page.addInitScript((t) => localStorage.setItem("fyp-theme", t), theme);
  page.on("console", (m) => {
    if (m.type() === "error") consoleErrors.push(`${key}/${theme}: ${m.text()}`);
  });
  const url: Record<string, string> = {
    login: "/login",
    register: "/register",
    new: "/new",
    roles: `/datasets/${datasetId}/roles`,
    analyze: `/datasets/${datasetId}/analyze`,
    overview: `/runs/${runId}`,
    kpis: `/runs/${runId}?tab=kpis`,
    analytics: `/runs/${runId}?tab=analytics`,
    predictions: `/runs/${runId}?tab=predictions`,
    whatif: `/runs/${runId}?tab=whatif`,
    quality: `/runs/${runId}?tab=quality`,
    cleaning: `/runs/${runId}?tab=cleaning`,
    datasets: "/datasets",
    dashboard: "/dashboard",
    settings: "/settings",
    chat: `/runs/${runId}`,
    palette: "/dashboard",
    "run-progress": `/datasets/${datasetId}/analyze`,
  };
  if (base === "chat") await mockChat(page);
  await page.goto(url[base]);
  return page;
}

async function prepare(page: Page, base: string) {
  if (base === "chat") {
    await page.getByRole("button", { name: /Ask the assistant/ }).click();
    await page.getByRole("textbox", { name: "Message" }).fill("Where is revenue highest?");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByText("Start by checking the late-delivery rate.")).toBeVisible();
  } else if (base === "palette") {
    await page.keyboard.press("Control+K");
    await page.keyboard.type("data");
  } else if (base === "run-progress") {
    await page.getByRole("button", { name: "Run analysis" }).click();
    await expect(page).toHaveURL(/\/runs\/[^/]+$/);
  } else if (base === "login" || base === "register") {
    await expect(page.getByRole("button", { name: base === "login" ? "Sign in" : "Create account" })).toBeVisible();
  } else if (["predictions", "whatif"].includes(base)) {
    await page.waitForLoadState("networkidle");
  } else {
    await page.waitForLoadState("networkidle");
  }
  await page.waitForTimeout(700); // let charts finish animating
}

test.describe.serial("ui screenshots", () => {
  test.setTimeout(240_000);

  test.beforeAll(async ({ browser }) => {
    test.setTimeout(300_000);
    browserRef = browser;
    fs.mkdirSync(OUT, { recursive: true });
    if (!KEYS.some(needsRun)) return;
    context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();
    await page.goto("/register");
    await page.getByLabel("Full name").fill("UI Shots");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page).toHaveURL(/\/new$/);
    await page.getByRole("checkbox", { name: /Supply Chain/ }).click();
    await page.getByRole("checkbox", { name: /Sales \/ Retail/ }).click();
    await page.getByRole("button", { name: "Next" }).click();
    await page.getByLabel("Choose dataset file").setInputFiles(DATA);
    await expect(page).toHaveURL(/\/datasets\/([^/]+)\/roles$/, { timeout: 60_000 });
    datasetId = page.url().match(/\/datasets\/([^/]+)\/roles/)![1];
    await page.getByRole("link", { name: "Continue" }).click();
    await expect(page).toHaveURL(/\/analyze$/);
    const predict = page.getByRole("checkbox", { name: /^Prediction/ });
    if (await predict.isEnabled()) {
      await predict.check();
      const target = page.getByLabel("Column to predict");
      const values = await target.locator("option").evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value).filter(Boolean));
      if (values.length) await target.selectOption(values.includes("revenue") ? "revenue" : values[0]);
    }
    await page.getByRole("button", { name: "Run analysis" }).click();
    await expect(page).toHaveURL(/\/runs\/([^/]+)$/);
    runId = page.url().match(/\/runs\/([^/?]+)/)![1];
    try {
      await expect(page.getByRole("img", { name: /Data quality score/ })).toBeVisible({ timeout: 150_000 });
    } catch (e) {
      await page.screenshot({ path: path.join(OUT, "ui-setup-failure.png") });
      throw e;
    }
    await page.close();
  });

  for (const key of KEYS) {
    for (const theme of THEMES) {
      test(`${key} ${theme}`, async () => {
        const page = await openPage(key, theme);
        await prepare(page, key.replace(/-mobile$/, ""));
        await page.screenshot({ path: path.join(OUT, `ui-${key}-${theme}.png`), fullPage: key !== "palette" && key !== "chat" });
        if (AUTH_KEYS.has(key)) await page.context().close();
        else await page.close();
      });
    }
  }

  test.afterAll(async () => {
    test.setTimeout(90_000);
    if (!context) return;
    const page = await context.newPage();
    await page.goto("/settings");
    await page.getByRole("button", { name: "Delete account" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Password").fill(PASSWORD);
    await dialog.getByRole("button", { name: "Delete account" }).click();
    await expect(page).toHaveURL(/\/login$/, { timeout: 30_000 });
    await context.close();
    if (consoleErrors.length) console.log("console errors:\n" + consoleErrors.join("\n"));
  });
});
