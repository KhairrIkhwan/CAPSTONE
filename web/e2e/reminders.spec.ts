import { expect, test } from "@playwright/test";
import type { Data } from "../lib/data";

test("Mailpit reminder → signed-out parent → renewal and payment", async ({
  page,
  browser,
  request,
  baseURL,
}) => {
  const inbox = process.env.MAILPIT_URL;
  test.skip(!inbox, "Requires the disposable demo with local Mailpit");
  test.setTimeout(90000);
  const headers = { "x-eduflow": "1" };
  const post = async (path: string, data = {}) => {
    const response = await page.request.post("/api/v1/" + path, {
      headers,
      data,
    });
    expect(response.ok()).toBeTruthy();
    return response.json();
  };
  const cfg = await (await request.get("/api/v1/config")).json();
  expect(cfg.demo && cfg.mail === "Mailpit" && !cfg.stripe).toBeTruthy();
  const email = "demo-" + Date.now() + "@example.org";
  const password = "ExamplePass_" + Date.now();
  await post("auth/register", { name: "Nadia", email, password });
  const child = await post("students", { name: "Aina", year: 2 });
  const workspace: Data = await (
    await page.request.get("/api/v1/workspace")
  ).json();
  const selected = {
    student: child.id,
    plan: workspace.plans[0].id,
    classes: [
      workspace.classes.find((c) => c.year === 2 && c.available > 0)!.id,
    ],
  };
  const quote = await post("enrolments/quote", selected);
  const booking = await post("enrolments", {
    ...selected,
    quote: quote.quote,
    request_key: "book-" + Date.now(),
  });
  await post("payments/" + booking.reference + "/simulate");
  await post("auth/logout");
  const staff = await browser.newPage();
  try {
    const admin = await staff.request.post(
      baseURL + "/api/v1/auth/demo?role=admin",
      { headers },
    );
    expect(admin.ok()).toBeTruthy();
    await staff.goto(baseURL!);
    await staff.getByRole("button", { name: "Students", exact: true }).click();
    await staff.getByLabel("Search families").fill(email);
    await staff.locator(".cards").getByText("Remind parent").click();
    await staff
      .getByLabel("Message", { exact: true })
      .fill("Please check the class timetable.");
    await staff.getByText("Send email & portal reminder").click();
    await expect(staff.getByRole("dialog")).toHaveCount(0);
    await staff
      .getByRole("button", { name: "Enrolments", exact: true })
      .click();
    await staff.getByLabel("Filter renewals").fill(email);
    await staff
      .getByRole("button", { name: "Send reminder", exact: true })
      .click();
    await expect(staff.getByText(/Portal notified/)).toBeVisible();
    const find = async () => {
      const { messages } = await (
        await request.get(inbox + "/api/v1/messages")
      ).json();
      return messages.filter(
        (m: { To: { Address: string }[] }) => m.To[0].Address === email,
      );
    };
    await expect
      .poll(
        async () =>
          (await find()).some((m: { Subject: string }) =>
            m.Subject.includes("Continue EduFlow"),
          ),
        { timeout: 20000 },
      )
      .toBe(true);
    const messages = await find();
    const id = messages.find((m: { Subject: string }) =>
      m.Subject.includes("Continue EduFlow"),
    ).ID;
    const mail = await (
      await request.get(inbox + "/api/v1/message/" + id)
    ).json();
    for (const p of workspace.plans) {
      expect(mail.HTML).toContain("RM " + p.price);
      expect(mail.Text).toContain(p.name);
    }
    expect(mail.HTML).toContain("cid:milo@eduflow");
    await expect
      .poll(
        async () =>
          (await find()).some(
            (m: { Subject: string }) => m.Subject === "A reminder from EduFlow",
          ),
        { timeout: 20000 },
      )
      .toBe(true);
    const link = mail.HTML.match(/href="([^"]+\?renew=EF-[A-F0-9]+)"/)[1];
    expect(link).toBe(baseURL + "/?renew=" + booking.reference);
    await page.goto(link);
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page.getByLabel("Password").fill(password);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(
      page.getByText("Review renewal", { exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: /Continue to payment/ }).click();
    await page.getByRole("button", { name: /Simulate payment/ }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByLabel("Notifications").click();
    await expect(
      page.getByText("Please check the class timetable."),
    ).toBeVisible();
    const updated: Data = await (
      await page.request.get("/api/v1/workspace")
    ).json();
    expect(
      updated.enrolments
        .filter((e) => e.status === "CONFIRMED")
        .map((e) => e.renewal_of),
    ).toEqual([booking.id]);
    expect(updated.payments.filter((p) => p.status === "PAID")).toHaveLength(2);
  } finally {
    await staff.close();
  }
});

test("staff can filter, export and write notes while IT controls stay restricted", async ({
  page,
}) => {
  const signIn = async (role: string) => {
    const response = await page.request.post("/api/v1/auth/demo?role=" + role, {
      headers: { "x-eduflow": "1" },
    });
    expect(response.ok()).toBeTruthy();
    await page.goto("/");
  };
  await signIn("admin");
  await page
    .getByLabel("Filter by student")
    .selectOption({ label: "Amira · Nadia Rahman" });
  await expect(page.locator("tbody")).not.toContainText("Haziq");
  await page
    .getByRole("combobox", { name: "Month", exact: true })
    .selectOption({ index: 1 });
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export meeting CSV" }).click();
  expect((await download).suggestedFilename()).toMatch(
    /^EduFlow-meeting-.*\.csv$/,
  );
  await page.getByRole("button", { name: "Activity", exact: true }).click();
  await expect(page.getByText("Audit log")).toHaveCount(0);
  await page.getByLabel("Staff comment").fill("Follow up Friday");
  await page.getByRole("button", { name: "Add note", exact: true }).click();
  await expect(
    page.getByText(/Staff note · Follow up Friday/).first(),
  ).toBeVisible();
  await signIn("super_admin");
  await page.getByRole("button", { name: "Activity", exact: true }).click();
  await expect(page.getByText("Reported tokens")).toBeVisible();
  await expect(page.getByText("Audit log")).toBeVisible();
  await page.getByRole("button", { name: "Accounts", exact: true }).click();
  await page.getByRole("button", { name: "Add account" }).click();
  const email = "staff" + Date.now() + "@example.org";
  await page.getByLabel("Full name").fill("Test staff");
  await page.getByLabel("Verified email").fill(email);
  await page
    .getByRole("combobox", { name: "Role", exact: true })
    .selectOption("admin");
  await page.getByLabel("Password").fill("DemoOnly" + Date.now());
  await page.getByRole("button", { name: "Save account" }).click();
  const row = page.locator(".row").filter({ hasText: email });
  await expect(row).toContainText("Admin");
  page.once("dialog", (dialog) => dialog.accept());
  await row.getByRole("button", { name: "Remove access" }).click();
  await expect(row).toContainText("Restore access");
  await signIn("parent");
  await expect(
    page.getByRole("button", { name: "FAQ", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Knowledge base" }),
  ).toHaveCount(0);
});
