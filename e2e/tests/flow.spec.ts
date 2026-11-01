import path from "node:path";
import { expect, test } from "@playwright/test";

const SAMPLE = path.resolve(__dirname, "../../samples/delivery_logistics.csv");
const SALES_SAMPLE = path.resolve(__dirname, "../../samples/sales_retail.csv");

test("register -> upload -> roles -> run -> results -> delete", async ({ page }) => {
  const email = `e2e-${Date.now()}@example.com`;
  // force the "not configured" state whatever LLM_PROVIDER is in .env
  await page.route("**/api/chat/status", (r) =>
    r.fulfill({ json: { configured: false, provider: null, model: null, reason: "No assistant provider is configured." } }),
  );

  await page.goto("/register");
  await page.getByLabel("Full name").fill("E2E Tester");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("Str0ng-Passw0rd!x");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/new$/);

  await page.getByRole("checkbox", { name: /Delivery Logistics/ }).click();
  await page.getByRole("checkbox", { name: /Finance/ }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByLabel("Choose dataset file").setInputFiles(SAMPLE);

  await expect(page).toHaveURL(/\/datasets\/[^/]+\/roles$/);
  await expect(page.getByRole("heading", { name: "Review column roles" })).toBeVisible();
  const kpiSection = page.getByRole("rowgroup", { name: "KPI roles" });
  await expect(kpiSection).toBeVisible();
  const row = kpiSection.locator("tr").filter({ has: page.locator('option[value="delivery_time"]:checked') });
  await expect(row).toHaveCount(1);
  await expect(row.getByText("High", { exact: true })).toBeVisible();

  // sidebar collapse persists across reload (also proves session survives reload)
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await expect(page.getByText("Recent runs")).toBeHidden();
  await page.reload();
  await expect(page.getByRole("button", { name: "Expand sidebar" })).toBeVisible();
  await expect(page.getByText("Recent runs")).toBeHidden();
  await expect(page).toHaveURL(/\/roles$/);

  // feature checklist -> run -> results
  await page.getByRole("button", { name: "Expand sidebar" }).click();
  await page.getByRole("link", { name: "Continue" }).click();
  await expect(page).toHaveURL(/\/datasets\/[^/]+\/analyze$/);
  await expect(page.getByRole("checkbox", { name: /Cleaning & preprocessing/ })).toBeDisabled();
  await expect(page.getByRole("checkbox", { name: /Data quality report/ })).toBeChecked();
  // every available analysis is pre-selected: remember which descriptive ones will run
  const analytics = [
    { feature: /^Trends/, section: "Trends" },
    { feature: /^Segments/, section: "Segments" },
    { feature: /^Top and bottom performers/, section: "Top & bottom" },
    { feature: /^Distributions/, section: "Distributions" },
    { feature: /^Correlations/, section: "Correlations" },
  ];
  const selected: string[] = [];
  for (const a of analytics) {
    if (await page.getByRole("checkbox", { name: a.feature }).isChecked()) selected.push(a.section);
  }
  expect(selected.length).toBeGreaterThan(0);
  await expect(page.getByRole("checkbox", { name: /^KPIs/ })).toBeChecked();
  await page.getByRole("button", { name: "Run analysis" }).click();
  await expect(page).toHaveURL(/\/runs\/[^/]+$/);

  const panel = page.getByRole("tabpanel");
  await expect(panel.getByRole("img", { name: /Data quality score \d+\.\d out of 100/ })).toBeVisible({ timeout: 60_000 });
  await expect(panel.getByText("What cleaning did")).toBeVisible();
  await expect(panel.getByText("Outliers flagged")).toBeVisible();
  await expect(panel.getByRole("region", { name: "Key metrics" })).toBeVisible();

  await page.getByRole("tab", { name: "KPIs" }).click();
  await expect(page).toHaveURL(/tab=kpis/);
  const kpiValues = page.getByRole("tabpanel").getByTestId("kpi-value");
  await expect(kpiValues.first()).toBeVisible();
  expect(await kpiValues.count()).toBeGreaterThanOrEqual(3);
  for (const text of await kpiValues.allTextContents()) expect(text.trim()).not.toMatch(/^(—|)$/);

  await page.getByRole("tab", { name: "Analytics" }).click();
  await expect(page).toHaveURL(/tab=analytics/);
  for (const section of selected) {
    const heading = page.getByRole("heading", { name: section, exact: true });
    await expect(heading).toBeVisible();
    await expect(page.locator("section[aria-labelledby]").filter({ has: heading }).locator('section[aria-label], [role="region"][aria-label]').first()).toBeVisible();
  }

  await page.getByRole("tab", { name: "Data Quality" }).click();
  await expect(page).toHaveURL(/tab=quality/);
  await expect(page.getByRole("list", { name: /Quality score by dimension/ })).toBeVisible();

  await page.getByRole("tab", { name: "Cleaning Report" }).click();
  await expect(page.getByRole("table").locator("tbody tr").first()).toBeVisible();

  // force the "not configured" state whatever LLM_PROVIDER is in .env: the drawer explains how to set it up
  await page.getByRole("button", { name: /Ask the assistant/ }).click();
  await expect(page.getByText("The assistant isn't set up yet.")).toBeVisible();
  await page.keyboard.press("Escape");

  const recent = page.getByRole("region", { name: "Recent runs" });
  await expect(recent.getByRole("link", { name: /delivery_logistics/ })).toBeVisible();
  await expect(recent.getByLabel("Status: done")).toBeVisible();

  await page.getByRole("link", { name: "Datasets" }).click();
  await expect(page).toHaveURL(/\/datasets$/);
  await page.getByRole("button", { name: /^More actions for delivery_logistics/ }).click();
  await page.getByRole("menuitem", { name: /Delete dataset/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("No datasets yet")).toBeVisible();

  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/datasets");
  await expect(page).toHaveURL(/\/login$/);
});

test("predict revenue -> forecast -> what-if -> save a scenario", async ({ page }) => {
  test.setTimeout(180_000);
  const email = `e2e-ml-${Date.now()}@example.com`;
  await page.goto("/register");
  await page.getByLabel("Full name").fill("E2E Predictor");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("Str0ng-Passw0rd!x");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/new$/);

  await page.getByRole("checkbox", { name: /Sales \/ Retail/ }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByLabel("Choose dataset file").setInputFiles(SALES_SAMPLE);
  await expect(page).toHaveURL(/\/datasets\/[^/]+\/roles$/);
  await page.getByRole("link", { name: "Continue" }).click();
  await expect(page).toHaveURL(/\/analyze$/);

  // prediction is opt-in and needs a target; forecast and what-if come with their own options
  await expect(page.getByRole("checkbox", { name: /^Prediction/ })).not.toBeChecked();
  await page.getByRole("checkbox", { name: /^Prediction/ }).check();
  await page.getByLabel("Column to predict").selectOption("revenue");
  await expect(page.getByRole("checkbox", { name: /^Forecast/ })).toBeChecked();
  await expect(page.getByRole("checkbox", { name: /^What-if simulator/ })).toBeChecked();
  await expect(page.getByText("Uses the prediction model, or KPI inputs if no model.")).toBeVisible();
  await page.getByRole("button", { name: "Run analysis" }).click();
  await expect(page).toHaveURL(/\/runs\/[^/]+$/);

  await expect(page.getByRole("tab", { name: "Predictions" })).toBeVisible({ timeout: 120_000 });
  await page.getByRole("tab", { name: "Predictions" }).click();
  const panel = page.getByRole("tabpanel");
  await expect(panel.getByTestId("answer-card")).toContainText("Can we predict revenue?", { timeout: 60_000 });
  await expect(panel.getByTestId("answer-sentence")).toBeVisible();
  // the evidence is collapsed until asked for
  await expect(panel.getByTestId("model-headline")).toBeHidden();
  await panel.getByText("How we know this").click();
  await expect(panel.getByTestId("model-headline")).toContainText("Model in use:");
  await expect(panel.getByRole("table")).toContainText("Simple guess");
  await expect(panel.getByTestId("forecast-chart")).toBeVisible();

  // what-if: move the first slider to its far end and the estimate changes
  await page.getByRole("tab", { name: "What-if" }).click();
  const outcome = page.getByTestId("outcome-value");
  await expect(outcome).toBeVisible({ timeout: 30_000 });
  const before = await outcome.textContent();

  // a guided question is one click, and the goal search answers with options or a plain "already there"
  await expect(page.getByRole("group", { name: /^What if / }).first().getByRole("button").first()).toBeVisible();
  await page.getByRole("button", { name: "Find ways" }).click();
  await expect(page.getByTestId("suggestions")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("suggestion-note")).toContainText("not proven causes");

  await page.getByText("Fine-tune inputs").click();
  const slider = page.getByRole("slider").first();
  await slider.press("End"); // End is valid even when max is not on the slider step grid
  await expect(outcome).not.toHaveText(before as string, { timeout: 15_000 });
  await expect(page.getByText("Estimates from a model trained on your data — not guarantees")).toBeVisible();

  await page.getByLabel("Scenario name").fill("Maxed out");
  await page.getByRole("button", { name: "Save scenario" }).click();
  await expect(page.getByRole("list", { name: "Saved scenarios" })).toContainText("Maxed out");

  await page.getByRole("link", { name: "Datasets" }).click();
  await page.getByRole("button", { name: /^More actions for sales_retail/ }).click();
  await page.getByRole("menuitem", { name: /Delete dataset/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("No datasets yet")).toBeVisible();
});

test("command palette: Ctrl+K opens it and Enter jumps to a page", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Full name").fill("E2E Palette");
  await page.getByLabel("Email").fill(`e2e-pal-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill("Str0ng-Passw0rd!x");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/new$/);

  await page.keyboard.press("Control+K");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.type("datasets");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/datasets$/);
  await expect(page.getByRole("dialog")).toBeHidden();

  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
});
