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
test.beforeEach(async ({ page }, testInfo) => {
  // Optionally route API requests to TEST_API, then sign into the seeded demo workspace.
  if (process.env.TEST_API)
    await page.route("**/api/**", (route) => {
      const url = new URL(route.request().url());
      return route.continue({
        url: process.env.TEST_API + url.pathname + url.search,
      });
    });
  // Public-only tests open /chat directly and need no demo session.
  if (testInfo.tags.includes("@guest")) return;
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
  await page.goto("/chat");
  const url = page.url();
  const email = "guest" + Date.now() + "@example.org";
  const password = "GuestPass_" + Date.now();
  const attempts: string[] = [];
  page.on("request", request => {
    if (request.method() === "POST" && request.url().includes("/api/")) {
      const body = request.postData() || "";
      if (body.includes(password)) attempts.push(new URL(request.url()).pathname);
    }
  });
  const submit = page.getByRole("button", {name: "Send guest message"});
  async function reply(field: string, value: string) {
    await page.getByLabel(field, {exact: true}).fill(value);
    await submit.click();
  }
  await reply("Guest message", "List classes for Year 5 Mathematics");
  await expect(page.locator(".exchange").last()).toContainText("Y5");
  await reply("Guest message", "I would like to register");
  await expect(page.getByRole("button", {name: "Continue browsing"})).toBeVisible();
  await expect(page.getByLabel("Full name", {exact: true})).toHaveCount(0);
  await page.getByRole("button", {name: "Register here in chat"}).click();
  await reply("Full name", "Guest Browser");
  await reply("Email", email);
  await expect(page.getByText(email, {exact: true})).toBeVisible();
  await expect(page.getByText("Guest Browser", {exact: true})).toBeVisible();
  await expect(page.getByLabel("Password", {exact: true})).toHaveAttribute("type", "password");
  await reply("Password", password);
  await expect(page.getByLabel("Confirm password", {exact: true})).toHaveAttribute("type", "password");
  await reply("Confirm password", password + "wrong");
  await expect(page.getByRole("alert").filter({hasText:"match"})).toBeVisible();
  await reply("Password", password);
  await reply("Confirm password", password);
  await expect(page.getByRole("region", {name: "Registration summary"})).toContainText(email);
  expect(attempts).toEqual([]);
  await expect(page.getByText(password, {exact: true})).toHaveCount(0);
  await page.getByRole("button", {name: "Confirm account creation"}).click();
  await expect(page.getByText("Signed in as Guest Browser", {exact: false})).toBeVisible();
  expect(attempts).toEqual(["/api/v1/auth/register"]);
  expect(page.url()).toBe(url);
  await expect(page.locator(".exchange").first()).toContainText("List classes for Year 5 Mathematics");
  await page.getByRole("button", {name: "/resume", exact:true}).click();
  const input = page.getByLabel("Message", {exact:true});
  await expect(page.locator(".exchange").last()).toContainText("name");
  await input.fill("GuestChild");
  await page.getByRole("button", {name: "Send", exact:true}).click();
  await input.fill("Basic");
  await page.getByRole("button", {name: "Send", exact:true}).click();
  await expect(page.getByRole("timer")).toBeVisible();
  await page.getByRole("button", {name: "Confirm booking"}).click();
  await page.getByRole("button", {name: "Continue to payment"}).click();
  const payment = page.getByRole("dialog", {name: /Payment · EF-/});
  await expect(payment).toBeVisible();
  await payment.getByRole("button", {name: /Simulate payment ·/}).click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", {name: "Download receipt"}).click();
  expect((await download).suggestedFilename()).toMatch(/receipt\.pdf$/);
  await payment.or(page.getByRole("dialog", {name: /Enrolment · EF-/})).getByText("Back to chat").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(page.url()).toBe(url);
  await page.getByRole("button", {name: "Sign out"}).click();
  await expect(page.getByText("Guest tuition assistant")).toBeVisible();
  await expect(page.getByText(email, {exact: true})).toHaveCount(0);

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

test("guest can choose a plan and keep browsing", {tag: "@guest"}, async ({page}) => {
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

test("guest explores Year 5 and compares plans with quick replies", {tag: "@guest"}, async ({page}) => {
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

test("guest can edit or cancel the registration summary", {tag: "@guest"}, async ({page}) => {
  await page.goto("/chat");
  let submitted = 0;
  page.on("request", request => {
    if (request.method() === "POST" && request.url().includes("/auth/register")) submitted++;
  });
  const send = page.getByRole("button", {name:"Send guest message"});
  await page.getByRole("button", {name:"Ready to register?"}).click();
  await page.getByRole("button", {name:"Continue browsing"}).click();
  await expect(page.getByLabel("Guest message", {exact:true})).toBeEnabled();
  await page.getByRole("button", {name:"Ready to register?"}).click();
  await page.getByRole("button", {name:"Register here in chat"}).click();
  for (const [field, value] of [
    ["Full name", "Edit Parent"], ["Email", "edit@example.org"],
    ["Password", "Temporary123"], ["Confirm password", "Temporary123"],
  ]) {
    await page.getByLabel(field, {exact:true}).fill(value);
    await send.click();
  }
  await page.getByRole("button", {name:"Edit details"}).click();
  await expect(page.getByLabel("Full name", {exact:true})).toHaveValue("Edit Parent");
  await page.getByRole("button", {name:"Cancel registration"}).click();
  await expect(page.getByLabel("Guest message", {exact:true})).toBeEnabled();
  await expect(page.getByRole("button", {name:"Confirm account creation"})).toHaveCount(0);
  expect(submitted).toBe(0);
});

test("admin reminders appear on the correct parent's home page", async ({ page, browser }) => {
  // Keep the original family session while staff use their own browser context.
  const staff = await browser.newPage();
  try {
    const url = new URL(page.url());
    const login = await staff.request.post(new URL("/api/v1/auth/demo?role=admin", url).href, {
      headers: { "x-eduflow": "1" },
    });
    expect(login.ok()).toBeTruthy();
    await staff.goto(url.href);
    await staff.getByText("Enrolments", { exact: true }).first().click();
    const panel = staff.getByRole("region", { name: "Subscription renewals" });
    await panel.getByLabel("Filter renewals").fill("Nadia Rahman");
    await panel.getByRole("button", { name: "Schedule 3-min test" }).first().click();
    await expect(panel.getByText("Test", { exact: true })).toBeVisible();
    await panel.getByRole("button", { name: "Send reminder" }).first().click();
    await expect(panel.getByText(/Portal notified/)).toBeVisible();

    await page.reload();
    const family = page.getByRole("region", { name: "Subscription renewals" });
    await expect(family).toBeVisible();
    await expect(family.getByText("Test", {exact:true})).toHaveCount(0);
    await family.getByRole("button", { name: "Continue next month" }).click();
    await expect(family.getByText("Preference · Continue next month")).toBeVisible();
  } finally {
    await staff.close();
  }
});
