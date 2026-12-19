import { expect, test } from "vitest";
import { schedule, money, initials, label, type Enrolment } from "./data";
// Keep browser-side formatting and Malaysia-time schedule rules deterministic.
test("ringgit and booking state formatting", () => {
  expect(money(1200)).toBe("RM 1,200");
  expect(initials("Nadia Rahman")).toBe("NR");
  expect(label("PENDING_PAYMENT")).toBe("Pending payment");
});
test("only confirmed classes enter the rolling timetable in Malaysia time", () => {
  const record = {
    status: "CONFIRMED",
    snapshot: {
      name: "Adam",
      classes: [
        { day: 0, start: "16:00" },
        { day: 1, start: "19:00" },
      ],
    },
  } as Enrolment;
  expect(
    schedule(
      [record, { ...record, status: "PENDING_PAYMENT" }],
      Date.parse("2026-12-14T09:00:00Z"),
    ).map((x) => x.offset),
  ).toEqual([1, 7]);
});
