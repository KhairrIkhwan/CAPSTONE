/** Reusable dashboard cards, family schedule, enrolment tables, and staff overview. */

import { useState } from "react";
import {
  GraduationCap,
  Calculator,
  Languages,
  FlaskConical,
  BookOpen,
  BookOpenText,
  Landmark,
  Plus,
  ChevronRight,
  ArrowRight,
  Sparkles,
  Wallet,
  Download,
  CalendarDays,
  Users,
  Clock,
  FileCheck2,
} from "lucide-react";
import {
  Data,
  Enrolment,
  Child,
  initials,
  money,
  label,
  date,
  days,
  schedule,
} from "@/lib/data";
import { Illustration } from "./art";
import { Button } from "./ui/button";

/** Choose a familiar subject icon and color for class and plan cards. */
export function SubjectIcon({ name }: { name: string }) {
  const [Icon, color] = (
    {
      Mathematics: [Calculator, "purple"],
      English: [BookOpenText, "orange"],
      Science: [FlaskConical, "green"],
      History: [Landmark, "rose"],
      Mandarin: [Languages, "purple"],
    } as Record<string, [typeof Calculator, string]>
  )[name] || [BookOpen, "sky"];
  return (
    <span className={"badge " + color}>
      <Icon size={21} />
    </span>
  );
}
/** Create a stable color and initials badge from a person's name. */
export function Avatar({ name }: { name: string }) {
  return (
    <span
      className={
        "avatar " +
        ["purple", "sky", "orange", "green", "rose"][name.charCodeAt(0) % 5]
      }
    >
      {initials(name)}
    </span>
  );
}
/** Map enrolment and payment states to a compact status label. */
export function Status({ status }: { status: string }) {
  return (
    <span
      className={
        "pill " +
        (status === "CONFIRMED" || status === "PAID"
          ? "green"
          : status.includes("PENDING")
            ? "orange"
            : "sky")
      }
    >
      <i />
      {label(status)}
    </span>
  );
}
export function Records({
  data,
  show,
  pay = false,
  recent = false,
  more,
}: {
  data: Data;
  show: (ref: string) => void;
  pay?: boolean;
  recent?: boolean;
  more?: () => void;
}) {
  // Filter joined enrolment and payment rows once so tables, empty states, and CSV agree.
  const [query, setQuery] = useState(""),
    [filter, setFilter] = useState("");
  const rows = data.enrolments.map((e) => {
    const p = data.payments.find((p) => p.enrolment === e.id)!;
    return { e, p, state: pay ? p.status : e.status };
  });
  const visible = rows.filter(
    ({ e, state }) =>
      (!filter || state === filter) &&
      [
        e.reference,
        e.snapshot.name,
        e.snapshot.plan,
        ...e.snapshot.classes.map((c) => c.name),
      ]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  function exportCsv() {
    // Quote each cell and download only the records currently shown by the filters.
    const lines = [
      ["Reference", "Student", "Plan", "Date", "Status", "Fee (MYR)"],
      ...visible.map(({ e, state }) => [
        e.reference,
        e.snapshot.name,
        e.snapshot.plan,
        date(e.created_at),
        state,
        String(e.amount),
      ]),
    ];
    const blob = new Blob(
      [
        lines
          .map((line) =>
            line
              .map(
                (v) =>
                  '"' + v.replace(/"/g, '""').replace(/^[=+@-]/, "'$&") + '"',
              )
              .join(","),
          )
          .join("\r\n"),
      ],
      { type: "text/csv" },
    );
    const el = document.createElement("a");
    el.href = URL.createObjectURL(blob);
    el.download = "eduflow.csv";
    el.click();
    URL.revokeObjectURL(el.href);
  }
  return (
    <section className="card overflow-hidden">
      {recent ? (
        <div className="row tabletitle">
          <h2>Recent {pay ? "payments" : "enrolments"}</h2>
          <button className="link" onClick={more}>
            View all <ArrowRight size={15} />
          </button>
        </div>
      ) : (
        <div className="filters">
          <input
            className="max-w-sm flex-1 min-w-40"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search name, subject or reference…"
          />
          <select
            aria-label="Status"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="">All statuses</option>
            {Array.from(new Set(rows.map((x) => x.state))).map((s) => (
              <option value={s} key={s}>
                {label(s)}
              </option>
            ))}
          </select>
          <Button onClick={exportCsv} variant="outline">
            <Download size={16} />
            Export
          </Button>
        </div>
      )}
      <div className="overflow-auto">
        <table>
          <thead>
            <tr>
              <th>Student</th>
              <th>Reference</th>
              <th>Plan</th>
              <th>Date</th>
              <th>Amount</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {visible.slice(0, recent ? 5 : undefined).map(({ e, p, state }) => (
              <tr key={e.id} onClick={() => show(e.reference)}>
                <td>
                  <button className="flex items-center gap-3 font-medium text-ink">
                    <Avatar name={e.snapshot.name} />
                    {e.snapshot.name}
                  </button>
                </td>
                <td>{e.reference}</td>
                <td>{e.snapshot.plan}</td>
                <td>{date((pay && p.paid_at) || e.created_at)}</td>
                <td>{money(e.amount)}</td>
                <td>
                  <Status status={state} />
                </td>
                <td>
                  <ChevronRight size={16} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!visible.length && <p className="empty">No matching records</p>}
    </section>
  );
}
type ViewProps = {
  data: Data;
  go: (s: string) => void;
  show: (ref: string) => void;
};
/** Show a parent's upcoming weekly lessons, family profiles, and pending bookings. */
export function Family({
  data,
  go,
  show,
  name,
  edit,
  enrol,
  full = false,
}: {
  name: string;
  edit: (c?: Child) => void;
  enrol: () => void;
  full?: boolean;
} & ViewProps) {
  const items = schedule(data.enrolments);
  const due = data.enrolments.filter((e) => e.status === "PENDING_PAYMENT");
  const [person, setPerson] = useState("");
  return (
    <>
      {!full && (
        <section className="hero">
          <Illustration />
          <div className="relative">
            <h1>Welcome back, {name}!</h1>
            <p>
              {items.length ? (
                <>
                  Your family has{" "}
                  <strong>
                    {items.length} upcoming{" "}
                    {items.length === 1 ? "class" : "classes"}
                  </strong>{" "}
                  in the next 7 days.
                </>
              ) : (
                "Add a child and find weekly classes for your family."
              )}
            </p>
            <div className="flex gap-3 flex-wrap">
              <Button onClick={enrol}>
                <Plus size={17} />
                Enrol in classes
              </Button>
              <Button onClick={() => go("AI assistant")}>
                <Sparkles size={16} />
                Ask EduFlow AI
              </Button>
            </div>
          </div>
        </section>
      )}
      {!!due.length && !full && (
        <button
          className="row card p-4 font-medium text-left"
          onClick={() => show(due[0].reference)}
        >
          <span>
            {due.length} pending · Complete payment for {due[0].snapshot.name}
          </span>
          <span className="link">
            {money(due[0].amount)}
            <ChevronRight size={16} />
          </span>
        </button>
      )}
      <div className={full ? "" : "family"}>
        <section className="card lessons">
          <div className="row tabletitle">
            <h2>{full ? "Weekly timetable" : "Upcoming classes"}</h2>
            {full ? (
              <select
                aria-label="Filter by child"
                className="max-w-40"
                onChange={(e) => setPerson(e.target.value)}
              >
                <option value="">All children</option>
                {data.students.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            ) : (
              <button onClick={() => go("Schedule")} className="link">
                Full schedule
                <ArrowRight size={15} />
              </button>
            )}
          </div>
          {items
            .filter((c) => !person || c.e.student === person)
            .slice(0, full ? undefined : 4)
            .map((c) => (
              <button
                key={c.e.id + c.id}
                className="lesson"
                onClick={() => show(c.e.reference)}
              >
                <SubjectIcon name={c.name} />
                <span className="grow">
                  <b>{c.name}</b>
                  <em>{c.tutor}</em>
                </span>
                <span className="kid">{c.child}</span>
                <span className="timing">
                  {c.offset === 0
                    ? "Today"
                    : c.offset === 1
                      ? "Tomorrow"
                      : days[c.day]}
                  <em>{c.start} MYT</em>
                </span>
                <ChevronRight size={16} />
              </button>
            ))}
          {!items.length && (
            <p className="empty">Confirmed classes will appear here.</p>
          )}
        </section>
        {!full && (
          <section className="card kids">
            <div className="row tabletitle">
              <h2>My children</h2>
              <button onClick={() => go("My children")} className="link">
                Manage
                <ArrowRight size={15} />
              </button>
            </div>
            {data.students.slice(0, 3).map((s) => (
              <button className="lesson" key={s.id} onClick={() => edit(s)}>
                <Avatar name={s.name} />
                <span className="grow">
                  <b>{s.name}</b>
                  <em>
                    Year {s.year} ·{" "}
                    {items.filter((c) => c.e.student === s.id).length} classes
                  </em>
                </span>
                <ChevronRight size={16} />
              </button>
            ))}
            <Button variant="outline" onClick={() => edit()}>
              <Plus size={16} />
              Add child
            </Button>
          </section>
        )}
      </div>
      {!full && (
        <Records
          data={data}
          show={show}
          pay
          recent
          more={() => go("Payments")}
        />
      )}
    </>
  );
}

/** Summarize staff-visible enrolments and catalogue capacity for administrators. */
export function Overview({ data, show, go }: ViewProps) {
  const confirmed = data.enrolments.filter((e) => e.status === "CONFIRMED");
  const cards = [
    ["Students", data.students.length, Users, "purple"],
    ["Active enrolments", confirmed.length, FileCheck2, "green"],
    [
      "Pending payments",
      data.enrolments.filter((e) => e.status === "PENDING_PAYMENT").length,
      Clock,
      "orange",
    ],
    [
      "Fees collected",
      money(
        data.payments
          .filter((p) => p.status === "PAID")
          .reduce((s, p) => s + p.amount, 0),
      ),
      Wallet,
      "sky",
    ],
  ] as const;
  return (
    <>
      <div className="stats">
        {cards.map(([name, count, Icon, color]) => (
          <section key={name} className="card metric">
            <div className="flex items-center gap-2">
              <span className={"badge " + color}>
                <Icon size={18} />
              </span>
              {name}
            </div>
            <strong className="block mt-4">{count}</strong>
          </section>
        ))}
      </div>
      <div className="family">
        <section className="card p-6 stack">
          <h2>Seats by subject</h2>
          {data.subjects.map((s) => {
            const classes = data.classes.filter((c) => c.subject === s.id);
            const total = classes.reduce((v, c) => v + c.capacity, 0),
              held = total - classes.reduce((v, c) => v + c.available, 0);
            return (
              <div className="flex items-center gap-3" key={s.id}>
                <span className="min-w-32">{s.name}</span>
                <progress value={held} max={total || 1} />
                <b className="whitespace-nowrap">
                  {held} / {total}
                </b>
              </div>
            );
          })}
        </section>
        <section className="card p-6 stack">
          <h2>Enrolments by plan</h2>
          {data.plans.map((p) => (
            <div key={p.id} className="row">
              <span className="flex items-center gap-3">
                <GraduationCap className="text-primary" size={18} />
                {p.name}
              </span>
              <b>
                {confirmed.filter((e) => e.snapshot.plan === p.name).length}
              </b>
            </div>
          ))}
          <button className="row link mt-auto" onClick={() => go("Support")}>
            <CalendarDays size={16} />
            {data.tickets.filter((t) => !t.reply).length} open support requests
            <ArrowRight size={16} />
          </button>
        </section>
      </div>
      <Records data={data} show={show} recent more={() => go("Enrolments")} />
    </>
  );
}
