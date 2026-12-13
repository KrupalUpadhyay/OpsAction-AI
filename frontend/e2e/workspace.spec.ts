import { expect, test } from "@playwright/test";

const email = process.env.E2E_EMAIL;
const password = process.env.E2E_PASSWORD;

test("user can sign in and open a tenant workspace without creating records", async ({ page }) => {
  test.skip(!email || !password, "Set E2E_EMAIL and E2E_PASSWORD for a configured Supabase test account.");
  test.setTimeout(90_000);

  const health = await page.request.get("/api/health");
  expect(health.ok()).toBeTruthy();
  expect(await health.json()).toMatchObject({ status: "healthy", api: "reachable" });

  await page.goto("/");
  await page.getByLabel("Email").fill(email!);
  await page.getByLabel("Password").fill(password!);
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page.getByRole("heading", { name: "Good work starts with evidence." })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("button", { name: "Overview" })).toBeVisible();

  // A clean test account may have no organizations after test data cleanup.
  // Verify its setup screen without submitting the organization-creation form.
  const organizationPicker = page.getByLabel("Select organization");
  if (!(await organizationPicker.inputValue())) {
    await expect(page.getByRole("heading", { name: "Set up your organization" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Create organization" })).toBeVisible();
    return;
  }

  await page.getByRole("button", { name: /Data$/ }).click();
  await expect(page.getByRole("heading", { name: "Retail datasets" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Source documents" })).toBeVisible();

  await page.getByRole("button", { name: /Reports$/ }).click();
  await expect(page.getByRole("heading", { name: "Investigation reports" })).toBeVisible();
});
