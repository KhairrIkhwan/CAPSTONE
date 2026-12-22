import type { Data } from "./data";

export const monthMY = (value: string) =>
  new Date(Date.parse(value) + 28800000).toISOString().slice(0, 7);

export function dashboardData(data: Data, month: string, student: string) {
  const matches = (id: string) => !student || student === id;
  const enrolments = data.enrolments.filter(
    (e) =>
      matches(e.student) &&
      (!month || monthMY(e.confirmed || e.created_at) === month),
  );
  const ids = new Set(enrolments.map((e) => e.id));
  const learners = new Set(enrolments.map((e) => e.student));
  const refs = new Set(
    data.enrolments.filter((e) => matches(e.student)).map((e) => e.reference),
  );
  const renewals = data.renewals.filter(
    (r) => refs.has(r.reference) && (!month || monthMY(r.end) === month),
  );
  return {
    ...data,
    enrolments,
    renewals,
    students: data.students.filter(
      (s) => matches(s.id) && (!month || learners.has(s.id)),
    ),
    payments: data.payments.filter((p) => ids.has(p.enrolment)),
  };
}

export function dueSoon(data: Data, now = Date.now()) {
  return data.renewals.filter(
    (r) =>
      !r.test &&
      Date.parse(r.end) > now &&
      Date.parse(r.end) <= now + 7 * 86400000,
  );
}

export function metrics(data: Data) {
  return [
    data.students.length,
    data.enrolments.filter((e) => e.status === "CONFIRMED").length,
    data.enrolments.filter((e) => e.status === "PENDING_PAYMENT").length,
    data.payments.reduce((v, p) => v + (p.status === "PAID" ? p.amount : 0), 0),
  ] as const;
}

export function csv(lines: (string | number)[][]) {
  return lines
    .map((line) =>
      line
        .map(
          (v) =>
            '"' +
            String(v)
              .replace(/"/g, '""')
              .replace(/^(?=\s*[=+@-]|[\t\r\n])/, "'") +
            '"',
        )
        .join(","),
    )
    .join("\r\n");
}

export function meetingReport(data: Data, month: string, student: string) {
  const [students, confirmed, pending, paid] = metrics(data);
  return csv([
    [
      "EduFlow tuition overview",
      month || "All months",
      student || "All students",
    ],
    [
      "Exported (MYT)",
      new Date().toLocaleString("en-MY", { timeZone: "Asia/Kuala_Lumpur" }),
    ],
    [
      "Students",
      "Active enrolments",
      "Pending payments",
      "Collected (MYR)",
      "Expiring in 7 days",
    ],
    [students, confirmed, pending, paid, dueSoon(data).length],
    [],
    ["Plan", "Active enrolments"],
    ...data.plans.map((p) => [
      p.name,
      data.enrolments.filter(
        (e) => e.status === "CONFIRMED" && e.snapshot.plan_id === p.id,
      ).length,
    ]),
    [],
    ["Subject", "Reserved seats in selection", "Total capacity"],
    ...data.subjects.map((s) => [s.name, ...seats(data, s.id)]),
    [],
    ["Reference", "Student", "Plan", "Date (MYT)", "Status", "Fee (MYR)"],
    ...data.enrolments.map((e) => [
      e.reference,
      e.snapshot.name,
      e.snapshot.plan,
      new Date(Date.parse(e.confirmed || e.created_at) + 28800000)
        .toISOString()
        .slice(0, 10),
      e.status,
      e.amount,
    ]),
    [],
    ["Expiring within 7 days", "End (MYT)", "Parent decision", "Email"],
    ...dueSoon(data).map((r) => [
      r.reference,
      new Date(r.end).toLocaleString("en-MY", {
        timeZone: "Asia/Kuala_Lumpur",
      }),
      r.decision || "Awaiting reply",
      r.email_status || "scheduled",
    ]),
  ]);
}

export function seats(data: Data, subject: string) {
  const classes = data.classes.filter((c) => c.subject === subject);
  const slots = new Set(classes.map((c) => c.id));
  return [
    data.enrolments
      .filter(
        (e) =>
          e.status === "CONFIRMED" ||
          (e.status === "PENDING_PAYMENT" && !e.renewal_of),
      )
      .reduce(
        (v, e) => v + e.snapshot.classes.filter((c) => slots.has(c.id)).length,
        0,
      ),
    classes.reduce((v, c) => v + c.capacity, 0),
  ] as const;
}

export function downloadCsv(name: string, content: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob(["\ufeff", content], { type: "text/csv;charset=utf-8" }),
  );
  link.download = name + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
