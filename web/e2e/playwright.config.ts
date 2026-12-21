// End-to-end tests against a running stack: the API (`make up`, with
// PAYMENT_PROVIDER=fake and the dev seed), customer-web and, for admin-*.spec.ts,
// the admin dashboard with its worker running. See README.md.
import { defineConfig, devices } from "@playwright/test";

export const CUSTOMER_WEB_URL = process.env.E2E_CUSTOMER_WEB_URL ?? "http://localhost:3000";
export const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";
export const ADMIN_URL = process.env.E2E_ADMIN_URL ?? "http://localhost:3001";
const ADMIN_SPECS = /admin-.*\.spec\.ts/;

export default defineConfig({
  testDir: "tests",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1, // one seeded customer: tests share their cart
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: CUSTOMER_WEB_URL,
    locale: "en-US",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "mobile-chromium",
      testIgnore: ADMIN_SPECS,
      use: { ...devices["Pixel 7"], viewport: { width: 360, height: 780 } },
    },
    // The admin dashboard is a desktop tool.
    { name: "admin-desktop-chromium", testMatch: ADMIN_SPECS, use: { ...devices["Desktop Chrome"] } },
  ],
});
