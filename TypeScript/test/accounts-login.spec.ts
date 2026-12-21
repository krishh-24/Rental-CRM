import { expect, test } from "@playwright/test";
import dotenv from "dotenv";
import { fileURLToPath } from "node:url";

dotenv.config({ path: fileURLToPath(new URL("../../.env", import.meta.url)) });

function requiredEnv(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`Missing required environment variable: ${name}`);
  }
  return value;
}

const usernameLabel = "Email or Username";
const passwordLabel = "Password";
const baseUrl = process.env.BASE_URL || "http://127.0.0.1:8000";
const loginUrl = new URL("/accounts/login/", baseUrl).toString();
const invalidCredentialsMessage = "Invalid email/username or password. Please try again.";

test.beforeEach(async ({ page }) => {
  page.on("request", (request) => {
    if (request.method() === "POST") {
      console.log(`Request: POST ${new URL(request.url()).pathname}`);
    }
  });
  page.on("response", (response) => {
    const request = response.request();
    if (request.resourceType() === "document") {
      console.log(
        `Document: ${request.method()} ${new URL(response.url()).pathname} ${response.status()}`,
      );
    }
    if (request.method() === "POST") {
      console.log(`Response: POST ${new URL(response.url()).pathname} ${response.status()}`);
    }
  });
  await page.goto(loginUrl);
  await expect(page.getByRole("textbox", { name: usernameLabel })).toBeVisible();
  await expect(page.getByLabel(passwordLabel)).toBeVisible();
});

test("empty required credentials stay on the login form", async ({ page }) => {
  const username = page.getByRole("textbox", { name: usernameLabel });
  const password = page.getByLabel(passwordLabel);

  await expect(username).toHaveAttribute("required", "");
  await expect(password).toHaveAttribute("required", "");
  await expect(username).toHaveValue("");
  await expect(password).toHaveValue("");

  await page.getByRole("button", { name: /Sign In/ }).click();

  await expect(page).toHaveURL(/\/login\/$/);
  await expect(username).toBeVisible();
  await expect(password).toBeVisible();
});

test("invalid email and password show a generic authentication error", async ({ page }) => {
  const username = page.getByRole("textbox", { name: usernameLabel });
  const password = page.getByLabel(passwordLabel);
  await username.fill("invalid@example.invalid");
  await password.fill("Wrong!Pass123");
  await expect(username).toHaveValue("invalid@example.invalid");
  await expect(password).toHaveValue("Wrong!Pass123");

  const responsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname.endsWith("/login/"),
  );
  await page.getByRole("button", { name: /Sign In/ }).click();
  const response = await responsePromise;

  expect(response.status()).toBe(200);
  await expect(page.getByRole("alert")).toContainText(invalidCredentialsMessage);
  await expect(page).toHaveURL(/\/login\/$/);
});

test("maximum-length username input accepts 254 characters and rejects credentials", async ({
  page,
}) => {
  const username = page.getByRole("textbox", { name: usernameLabel });
  const password = page.getByLabel(passwordLabel);
  const boundaryUsername = "a".repeat(254);

  await expect(username).toHaveAttribute("maxlength", "254");
  await username.fill(boundaryUsername);
  await password.fill("Boundary!Pass123");
  await expect(username).toHaveValue(boundaryUsername);

  const responsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname.endsWith("/login/"),
  );
  await page.getByRole("button", { name: /Sign In/ }).click();
  const response = await responsePromise;

  expect(response.status()).toBe(200);
  await expect(page.getByRole("alert")).toContainText(invalidCredentialsMessage);
  await expect(username).toHaveValue(boundaryUsername);
});

test("valid test-user credentials reach the dashboard", async ({ page }) => {
  const email = requiredEnv("TEST_USER_EMAIL");
  const passwordValue = requiredEnv("TEST_USER_PASSWORD");

  await page.getByRole("textbox", { name: usernameLabel }).fill(email);
  await page.getByLabel(passwordLabel).fill(passwordValue);

  const responsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname.endsWith("/login/"),
  );
  await page.getByRole("button", { name: /Sign In/ }).click();
  const response = await responsePromise;

  expect(response.status()).toBe(302);
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { name: /Financial Dashboard/ })).toBeVisible();
});
