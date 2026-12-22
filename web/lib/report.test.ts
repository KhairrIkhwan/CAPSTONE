import { expect, test } from "vitest";
import { csv, dashboardData, dueSoon, meetingReport, metrics } from "./report";
import type { Data } from "./data";

test("MYT month, student and real expiry filters agree with export", () => {
  const data = {
    students: [{ id: "a" }, { id: "b" }],
    classes: [],
    plans: [],
    subjects: [],
    enrolments: ["a", "b"].map((id) => ({
      id,
      student: id,
      reference: id,
      created_at: "2026-01-30T12:00:00Z",
      confirmed: "2026-01-31T16:01:00Z",
      snapshot: { name: "Student " + id, plan: "Plus" },
      status: "CONFIRMED",
      amount: 210,
    })),
    payments: [
      { enrolment: "a", status: "PAID", amount: 210 },
      { enrolment: "b", status: "PAID", amount: 210 },
    ],
    renewals: [true, false].map((test) => ({
      test,
      reference: "a",
      end: "2026-02-28T16:01:00Z",
    })),
  } as unknown as Data;
  const selected = dashboardData(data, "2026-02", "a");
  expect(metrics(selected)).toEqual([1, 1, 0, 210]);
  expect(selected.renewals).toHaveLength(0);
  const march = dashboardData(data, "2026-03", "a");
  expect(dueSoon(march, Date.parse("2026-02-23T00:00:00Z"))).toHaveLength(1);
  const contents = meetingReport(selected, "2026-02", "Student a");
  expect(contents).toContain("Student a");
  expect(contents).not.toContain("Student b");
  expect(csv([[" =SUM(1)", 'He said "hi"']])).toBe(
    '"\' =SUM(1)","He said ""hi"""',
  );
});
