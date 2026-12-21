import { expect, test, type Page } from "@playwright/test";
import dotenv from "dotenv";
import { fileURLToPath } from "node:url";

dotenv.config({ path: fileURLToPath(new URL("../../.env", import.meta.url)) });

type BrowserAudit = {
  consoleErrors: string[];
  pageErrors: string[];
  failedRequests: string[];
  badResponses: string[];
};

const baseUrl = process.env.BASE_URL || "http://localhost:8000";
const shopsUrl = new URL("/rentals/shops/", baseUrl);
const browserAudits = new WeakMap<Page, BrowserAudit>();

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

  const loginUrl = new URL("/accounts/login/?next=/rentals/shops/", baseUrl);
  await page.goto(loginUrl.toString());
  await page.getByRole("textbox", { name: "Email or Username" }).fill(
    requiredEnv("TEST_USER_EMAIL"),
  );
  await page.getByLabel("Password").fill(requiredEnv("TEST_USER_PASSWORD"));

  const loginResponsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname.endsWith("/login/"),
  );
  await page.getByRole("button", { name: /Sign In/ }).click();
  const loginResponse = await loginResponsePromise;
  expect(loginResponse.status()).toBe(302);
  await expect(page).toHaveURL(shopsUrl.toString());
  await expect(page.getByRole("heading", { name: /Shop Management/ })).toBeVisible();
});

test("empty filters list all shops", async ({ page }) => {
  const response = await page.goto(shopsUrl.toString());
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("textbox", { name: /Search by shop name/ })).toHaveValue("");
  await expect(page.getByRole("combobox")).toHaveValue("");

  const filterResponsePromise = page.waitForResponse(
    (candidate) =>
      candidate.request().method() === "GET" &&
      new URL(candidate.url()).pathname === shopsUrl.pathname,
  );
  await page.getByRole("button", { name: "Filter" }).click();
  const filterResponse = await filterResponsePromise;

  expect(filterResponse.status()).toBe(200);
  await expect(page).toHaveURL(/\/rentals\/shops\/\?q=&status=$/);
  await expect(page.getByRole("table").locator("tbody tr")).toHaveCount(4);
  expectHealthyBrowser(page);
});

test("vacant and occupied filters return only matching shops", async ({ page }) => {
  await page.goto(shopsUrl.toString());
  const filter = page.getByRole("button", { name: "Filter" });
  const rows = page.getByRole("table").locator("tbody tr");

  for (const [status, count, expectedStatus] of [
    ["vacant", 1, "Vacant"],
    ["occupied", 3, "Occupied"],
  ] as const) {
    await page.getByRole("combobox").selectOption(status);
    const responsePromise = page.waitForResponse(
      (candidate) =>
        candidate.request().method() === "GET" &&
        new URL(candidate.url()).pathname === shopsUrl.pathname &&
        new URL(candidate.url()).searchParams.get("status") === status,
    );
    await filter.click();
    const response = await responsePromise;

    expect(response.status()).toBe(200);
    await expect(rows).toHaveCount(count);
    for (let index = 0; index < count; index += 1) {
      await expect(rows.nth(index)).toContainText(expectedStatus);
    }
  }
  expectHealthyBrowser(page);
});

test("shop-name search returns its matching row", async ({ page }) => {
  await page.goto(shopsUrl.toString());
  await page.getByRole("textbox", { name: /Search by shop name/ }).fill("Shop-03");

  const responsePromise = page.waitForResponse(
    (candidate) =>
      candidate.request().method() === "GET" &&
      new URL(candidate.url()).pathname === shopsUrl.pathname &&
      new URL(candidate.url()).searchParams.get("q") === "Shop-03",
  );
  await page.getByRole("button", { name: "Filter" }).click();
  const response = await responsePromise;

  expect(response.status()).toBe(200);
  await expect(page.getByRole("table").locator("tbody tr")).toHaveCount(1);
  await expect(page.getByRole("table").locator("tbody tr").first()).toContainText("Shop-03");
  expectHealthyBrowser(page);
});

test("script-like search input is treated as text and returns no matches", async ({ page }) => {
  const search = page.getByRole("textbox", { name: /Search by shop name/ });
  await page.goto(shopsUrl.toString());
  await search.fill("<script>alert(1)</script>");

  const responsePromise = page.waitForResponse(
    (candidate) =>
      candidate.request().method() === "GET" &&
      new URL(candidate.url()).pathname === shopsUrl.pathname &&
      new URL(candidate.url()).searchParams.get("q") === "<script>alert(1)</script>",
  );
  await page.getByRole("button", { name: "Filter" }).click();
  const response = await responsePromise;

  expect(response.status()).toBe(200);
  await expect(search).toHaveValue("<script>alert(1)</script>");
  await expect(page.getByText("No shops found matching your criteria.")).toBeVisible();
  await expect(page.locator("main script")).toHaveCount(0);
  expectHealthyBrowser(page);
});

test("2048-character search input is accepted without server errors", async ({ page }) => {
  const query = "a".repeat(2048);
  const search = page.getByRole("textbox", { name: /Search by shop name/ });
  await page.goto(shopsUrl.toString());
  await expect(search).toHaveAttribute("type", "text");
  await search.fill(query);
  await expect(search).toHaveValue(query);

  const responsePromise = page.waitForResponse(
    (candidate) =>
      candidate.request().method() === "GET" &&
      new URL(candidate.url()).pathname === shopsUrl.pathname &&
      new URL(candidate.url()).searchParams.get("q") === query,
  );
  await page.getByRole("button", { name: "Filter" }).click();
  const response = await responsePromise;

  expect(response.status()).toBe(200);
  await expect(page.getByText("No shops found matching your criteria.")).toBeVisible();
  expectHealthyBrowser(page);
});
