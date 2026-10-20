import path from "node:path";
import { expect, test } from "@playwright/test";

const SAMPLE = path.resolve(__dirname, "../../samples/delivery_logistics.csv");

test("register → upload → roles review → delete", async ({ page }) => {
  const email = `e2e-${Date.now()}@example.com`;

  await page.goto("/register");
  await page.getByLabel("Full name").fill("E2E Tester");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("Str0ng-Passw0rd!x");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/new$/);

  await page.getByRole("radio", { name: /Delivery Logistics/ }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByLabel("Choose dataset file").setInputFiles(SAMPLE);

  await expect(page).toHaveURL(/\/datasets\/[^/]+\/roles$/);
  await expect(page.getByRole("heading", { name: "Review column roles" })).toBeVisible();
  const roleSelect = page.locator('select[aria-label^="Role for "]').filter({ has: page.locator('option[value="delivery_time"]:checked') });
  const row = page.locator("tr").filter({ has: roleSelect });
  await expect(row).toHaveCount(1);
  await expect(row.getByText("High", { exact: true })).toBeVisible();

  // sidebar collapse persists across reload (also proves session survives reload)
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await expect(page.getByText("Recent Runs")).toBeHidden();
  await page.reload();
  await expect(page.getByRole("button", { name: "Expand sidebar" })).toBeVisible();
  await expect(page.getByText("Recent Runs")).toBeHidden();
  await expect(page).toHaveURL(/\/roles$/);

  await page.getByRole("link", { name: "Datasets" }).click();
  await expect(page).toHaveURL(/\/datasets$/);
  await page.getByRole("button", { name: /^Delete delivery_logistics/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("No datasets yet")).toBeVisible();

  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/datasets");
  await expect(page).toHaveURL(/\/login$/);
});
