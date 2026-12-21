import { expect, Page, test } from "@playwright/test";
import dotenv from "dotenv";
import { fileURLToPath } from "node:url";

dotenv.config({ path: fileURLToPath(new URL("../../.env", import.meta.url)) });

type BrowserAudit = {
  consoleErrors: string[];
  pageErrors: string[];
  failedRequests: string[];
  badResponses: string[];
};

const browserAudits = new WeakMap<Page, BrowserAudit>();
const baseUrl = process.env.BASE_URL || "http://localhost:8000";
const dashboardUrl = new URL("/accounts/dashboard/", baseUrl);

function requiredEnv(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`Missing required environment variable: ${name}`);
  }
  return value;
}

function expectHealthyBrowser(page: Page): void {
  const audit = browserAudits.get(page);
  expect(audit).toBeDefined();
  expect(audit?.consoleErrors).toEqual([]);
  expect(audit?.pageErrors).toEqual([]);
  expect(audit?.failedRequests).toEqual([]);
  expect(audit?.badResponses).toEqual([]);
}

test.beforeEach(async ({ page }) => {
  const audit: BrowserAudit = {
    consoleErrors: [],
    pageErrors: [],
    failedRequests: [],
    badResponses: [],
  };
  browserAudits.set(page, audit);

  page.on("console", (message) => {
    if (message.type() === "error") audit.consoleErrors.push(message.text());
  });
  page.on("pageerror", (error) => audit.pageErrors.push(error.message));
  page.on("requestfailed", (request) => {
    audit.failedRequests.push(`${request.method()} ${request.url()}`);
  });
  page.on("response", (response) => {
    if (response.status() >= 400) {
      audit.badResponses.push(`${response.status()} ${response.url()}`);
    }
  });

  await page.goto(new URL("/login/?next=/accounts/dashboard/", baseUrl).toString());
  await page.getByRole("textbox", { name: "Email or Username" }).fill(requiredEnv("TEST_USER_EMAIL"));
  await page.getByLabel("Password").fill(requiredEnv("TEST_USER_PASSWORD"));

  const loginResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/login/",
  );
  await page.getByRole("button", { name: /Sign In/ }).click();
  const loginResponse = await loginResponsePromise;
  expect(loginResponse.status()).toBe(302);
  await expect(page).toHaveURL(dashboardUrl.toString());
  await expect(page.getByRole("heading", { name: /Financial Dashboard/ })).toBeVisible();
});

test("authenticated dashboard shows its summaries, charts, and operational tables", async ({
  page,
}) => {
  await expect(page.getByRole("heading", { name: /Financial Dashboard/ })).toBeVisible();
  await expect(page.getByRole("group", { name: "Dashboard Date Filters" })).toBeVisible();
  await expect(page.getByText("Available Balance", { exact: true })).toBeVisible();
  await expect(page.getByText("Income This Month", { exact: true })).toBeVisible();
  await expect(page.getByText("Expenses This Month", { exact: true })).toBeVisible();
  await expect(page.getByText("Recent Transactions", { exact: true })).toBeVisible();
  await expect(page.getByText("Pending Rent Payments", { exact: true })).toBeVisible();
  await expect(page.getByText("Overdue Tenants", { exact: true })).toBeVisible();
  await expect(page.getByText("Upcoming Rent Due Dates", { exact: true })).toBeVisible();
  await expect(page.getByText("Shop Occupancy Overview", { exact: true })).toBeVisible();
  expectHealthyBrowser(page);
});

test("date preset links load Today, This Month, and This Year", async ({ page }) => {
  for (const period of ["today", "this_month", "this_year"]) {
    const responsePromise = page.waitForResponse(
      (response) =>
        response.request().method() === "GET" &&
        new URL(response.url()).pathname === dashboardUrl.pathname &&
        new URL(response.url()).searchParams.get("period") === period,
    );
    const linkName = {
      today: "Today",
      this_month: "This Month",
      this_year: "This Year",
    }[period];
    await page.getByRole("link", { name: linkName }).click();
    const response = await responsePromise;
    expect(response.status()).toBe(200);
    await expect(page).toHaveURL(new RegExp(`[?&]period=${period}$`));
    await expect(page.getByRole("heading", { name: /Financial Dashboard/ })).toBeVisible();
  }
  expectHealthyBrowser(page);
});

test("empty custom date range is blocked by required-field validation", async ({ page }) => {
  await page.getByRole("button", { name: /Custom/ }).click();
  const dates = page.getByRole("textbox");
  const fromDate = dates.nth(0);
  const toDate = dates.nth(1);

  await expect(fromDate).toHaveAttribute("required", "");
  await expect(toDate).toHaveAttribute("required", "");
  await fromDate.fill("");
  await toDate.fill("");
  await page.getByRole("button", { name: /Apply Filter/ }).click();

  await expect(page).toHaveURL(dashboardUrl.toString());
  expect(await fromDate.evaluate((element) => (element as HTMLInputElement).validity.valueMissing))
    .toBe(true);
  expect(await toDate.evaluate((element) => (element as HTMLInputElement).validity.valueMissing))
    .toBe(true);
  expectHealthyBrowser(page);
});

test("custom date filter accepts a single-day boundary range", async ({ page }) => {
  await page.getByRole("button", { name: /Custom/ }).click();
  const dates = page.getByRole("textbox");
  await dates.nth(0).fill("2025-02-28");
  await dates.nth(1).fill("2025-02-28");

  const responsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "GET" &&
      new URL(response.url()).pathname === dashboardUrl.pathname &&
      new URL(response.url()).searchParams.get("date_from") === "2025-02-28",
  );
  await page.getByRole("button", { name: /Apply Filter/ }).click();
  const response = await responsePromise;

  expect(response.status()).toBe(200);
  await expect(page).toHaveURL(
    /period=custom&date_from=2025-02-28&date_to=2025-02-28$/,
  );
  await expect(page.locator("main")).toContainText("28 Feb 2025 – 28 Feb 2025");
  expectHealthyBrowser(page);
});

test("malformed date query parameters do not break dashboard rendering", async ({ page }) => {
  const response = await page.goto(
    new URL(
      "/accounts/dashboard/?period=custom&date_from=not-a-date&date_to=9999-99-99",
      baseUrl,
    ).toString(),
  );

  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { name: /Financial Dashboard/ })).toBeVisible();
  await expect(page.getByText("Shop Occupancy Overview", { exact: true })).toBeVisible();
  expectHealthyBrowser(page);
});
