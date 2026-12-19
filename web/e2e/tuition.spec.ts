import { test, expect, type Page } from "@playwright/test";
// Browser journeys exercise the user-visible portal against an isolated demo API.
async function newFamily(page: Page) {
  // Create a real test parent so booking, chat, and account flows use family permissions.
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByText("Register as a parent").click();
  await page.getByLabel("Full name").fill("Browser Parent");
  await page
    .getByLabel("Email", { exact: true })
    .fill("browser" + Date.now() + "@example.org");
  await page.getByLabel("Password").fill("ExamplePass_" + Date.now());
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText(/Welcome back, Browser/)).toBeVisible();
}
test.beforeEach(async ({ page }) => {
  // Optionally route API requests to TEST_API, then sign into the seeded demo workspace.
  if (process.env.TEST_API)
    await page.route("**/api/**", (route) => {
      const url = new URL(route.request().url());
      return route.continue({
        url: process.env.TEST_API + url.pathname + url.search,
      });
    });
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Open demo workspace" }).click();
  await expect(page.getByText(/Welcome back, Nadia/)).toBeVisible();
});
test("Malay chat to payment, receipt, notification and admin dashboard", async ({
  page,
}) => {
  await newFamily(page);
  await page.getByText("Ask EduFlow AI").click();
  await page.getByText(/Saya nak daftar Adam/).click();
  await expect(page.getByText(/Cipta profil anak/)).toContainText("RM 120");
  await page.getByText("Confirm booking").click();
  await page.getByText("Continue to payment").click();
  const ref = (
    await page.getByRole("dialog").getByRole("heading").first().innerText()
  ).split(" · ")[1];
  await page.getByText(/Simulate payment ·/).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByLabel("Notifications").click();
  await page.getByText(/Payment received/).click();
  await expect(page.getByText("Download receipt")).toBeVisible();
  const downloaded = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download receipt" }).click();
  const receipt = await downloaded;
  expect(receipt.suggestedFilename()).toBe(ref + "-receipt.pdf");
  expect(await receipt.failure()).toBeNull();
  await page.getByLabel("Close", { exact: true }).click();
  await page.locator(".demo").click();
  await page.getByRole("button", { name: "Admin", exact: true }).click();
  await expect(page.getByText("Tuition overview")).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: ref })).toContainText(
    "Confirmed",
  );
});
test("manual enrolment without AI and cancellation", async ({ page }) => {
  await newFamily(page);
  await page.getByText("Add child", { exact: true }).click();
  await page.getByLabel("Child’s name").fill("Maya");
  await page.getByText("Save profile").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByText("Enrol in classes").click();
  await page.getByText("Mathematics", { exact: false }).first().click();
  await page.getByText(/Basic/).first().click();
  await page.getByText("Review booking").click();
  await page.getByText("Confirm and continue").click();
  await page.getByText("Cancel reservation").click();
  await page.getByText("Confirm cancellation").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator("tbody")).toContainText("Cancelled");
});
test("mobile navigation and citations", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByLabel("Toggle sidebar").click();
  await page.locator("nav").getByText("AI assistant").click();
  await page.getByText("What is the refund policy?").click();
  await expect(page.locator("summary").first()).toContainText("Refunds");
  await page.getByRole("button", { name: "New chat" }).click();
});

test("booking countdown expires and review renews the proposal", async ({
  page,
}) => {
  await newFamily(page);
  await page.clock.install();
  await page.getByText("Ask EduFlow AI").click();
  await page.getByText(/Saya nak daftar Adam/).click();
  await expect(page.getByRole("timer")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm booking" })).toBeEnabled();
  await page.clock.fastForward(301_000);
  await expect(page.getByText("Booking confirmation has expired.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm booking" })).toBeDisabled();
  await page.getByRole("button", { name: "Review booking again" }).click();
  await expect(page.getByRole("timer")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm booking" })).toBeEnabled();
});

test("password login rejects incorrect credentials and survives reload", async ({
  page,
}) => {
  const email = "acceptance" + Date.now() + "@example.org";
  const password = "ExamplePass_" + Date.now();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByText("Guest tuition assistant")).toBeVisible();
  await expect(page.locator("nav")).toHaveCount(0);
  await page.getByRole("button", { name: "Register as a parent", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Create parent account" })).toBeVisible();
  await page.getByLabel("Full name").fill("Acceptance Parent");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText(/Welcome back, Acceptance/)).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByText("Guest tuition assistant")).toBeVisible();
  await expect(page.locator("nav")).toHaveCount(0);
  await page.reload();
  await expect(page.getByText("Guest tuition assistant")).toBeVisible();
  await expect(page.locator("nav")).toHaveCount(0);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  const loginForm = page.locator("form").filter({ has: page.getByLabel("Password") });
  await loginForm.getByLabel("Email", { exact: true }).fill(email);
  await loginForm.getByLabel("Password").fill("IncorrectPassword");
  await loginForm.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(loginForm.getByRole("alert")).toHaveText(
    "Incorrect email or password",
  );
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.locator("nav")).toHaveCount(0);
  await loginForm.getByLabel("Password").fill(password);
  await loginForm.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByText(/Welcome back, Acceptance/)).toBeVisible();
  await page.reload();
  await expect(page.getByText(/Welcome back, Acceptance/)).toBeVisible();
  await expect(page.locator("nav").getByRole("button", { name: "My children" })).toBeVisible();
  await expect(page.locator("nav").getByRole("button", { name: "Accounts" })).toHaveCount(0);
});

test("demo role navigation separates parent, admin and super admin", async ({
  page,
}) => {
  const nav = page.locator("nav");
  const accounts = nav.getByRole("button", { name: "Accounts" });
  const students = nav.getByRole("button", { name: "Students" });
  const activity = nav.getByRole("button", { name: "Activity" });
  const family = nav.getByRole("button", { name: "My children" });
  await expect(family).toBeVisible();
  await expect(students).toHaveCount(0);
  await expect(activity).toHaveCount(0);
  await expect(accounts).toHaveCount(0);

  await page.locator(".demo").click();
  await page.getByRole("button", { name: "Admin", exact: true }).click();
  await expect(page.getByText("Tuition overview")).toBeVisible();
  await expect(students).toBeVisible();
  await expect(activity).toBeVisible();
  await expect(accounts).toHaveCount(0);
  await expect(family).toHaveCount(0);

  await page.locator(".demo").click();
  await page.getByRole("button", { name: "Super admin", exact: true }).click();
  await expect(accounts).toBeVisible();

  await page.locator(".demo").click();
  await page.getByRole("button", { name: "Parent", exact: true }).click();
  await expect(page.getByText(/Welcome back, Nadia/)).toBeVisible();
  await expect(family).toBeVisible();
  await expect(students).toHaveCount(0);
  await expect(activity).toHaveCount(0);
  await expect(accounts).toHaveCount(0);
});


test("anonymous web consultation before parent registration", async ({page}) => {
  await page.getByRole("button", {name: "Sign out"}).click();
  await expect(page.getByText("Guest tuition assistant")).toBeVisible();
  await page.getByRole("button", {name: "Show monthly plans and fees"}).click();
  await expect(page.getByText(/Basic.*RM 120/)).toBeVisible();
  await page.getByRole("button", {name: "Ready to register?"}).click();
  await expect(page.getByText("What is your full name?")).toBeVisible();
  await page.getByLabel("Full name", {exact: true}).fill("Guest Browser");
  await page.getByRole("button", {name: "Send guest message"}).click();
  await page.getByLabel("Email", {exact: true}).fill("guest" + Date.now() + "@example.org");
  await page.getByRole("button", {name: "Send guest message"}).click();
  const password = "GuestPass_" + Date.now();
  await expect(page.getByLabel("Password", {exact: true})).toHaveAttribute("type", "password");
  await page.getByLabel("Password", {exact: true}).fill(password);
  await expect(page.getByText(password, {exact: true})).toHaveCount(0);
  await page.getByRole("button", {name: "Send guest message"}).click();
  await expect(page.getByText("Parent portal")).toBeVisible();
  await expect(page.getByRole("heading", {name: "AI assistant"})).toBeVisible();
});

test("shareable public chat remains accessible even with an existing portal session", async ({page}) => {
  await page.goto("/chat");
  await expect(page.getByText("Guest tuition assistant")).toBeVisible();
  await expect(page.getByText("Parent portal")).toHaveCount(0);
  const input = page.getByRole("textbox", { name: "Guest message", exact: true });
  await input.fill("List classes for Year 4, Mathematics");
  await page.getByRole("button", {name: "Send guest message"}).click();
  await expect(page.locator(".exchange").last()).toContainText("Y4");
  await input.fill("How much per month?");
  await page.getByRole("button", {name: "Send guest message"}).click();
  await expect(page.locator(".exchange").last()).toContainText("RM 120");
});

test("Telegram registration does not silently link an existing demo account", async ({page}) => {
  await page.goto("/chat");
  await page.goto("/#telegram=" + "a".repeat(32));
  await expect(page.getByRole("heading", {name: "Continue in Telegram"})).toBeVisible();
  await expect(page.getByRole("button", {name: "Continue with this account"})).toHaveCount(0);
  await page.getByRole("button", {name: "Use another account"}).click();
  await expect(page.getByRole("heading", {name: "Create parent account"})).toBeVisible();
});

test("guest can choose a plan and keep browsing", async ({page}) => {
  await page.goto("/chat");
  const input = page.getByRole("textbox", {name: "Guest message", exact: true});
  const send = page.getByRole("button", {name: "Send guest message"});
  for (const [question, expected] of [
    ["salam", "pembantu AI"],
    ["Show monthly plans", "Basic"],
    ["Basic", "RM 120"],
    ["thanks", "welcome"],
  ]) {
    await input.fill(question);
    await send.click();
    await expect(page.locator(".exchange").last()).toContainText(expected);
  }
  await expect(page.getByLabel("Full name", {exact: true})).toHaveCount(0);
});

test("guest explores Year 5 and compares plans with quick replies", async ({page}) => {
  await page.goto("/chat");
  await page.getByLabel("Guest message", {exact: true}).fill("hi");
  await page.getByRole("button", {name: "Send guest message"}).click();
  await page.getByRole("button", {name: "Browse subjects"}).click();
  await page.getByRole("button", {name: "Browse Year 5"}).click();
  await expect(page.locator(".exchange").last()).toContainText("Year 5");
  await page.getByRole("button", {name: "Y5 · Mathematics"}).click();
  await page.getByRole("button", {name: "Meet the tutors"}).click();
  await expect(page.locator(".exchange").last()).toContainText("teaches");
  await page.getByRole("button", {name: "Compare plans"}).click();
  const reply = page.locator(".exchange").last();
  for (const plan of ["Basic", "Plus", "Complete"]) await expect(reply).toContainText(plan);
});
